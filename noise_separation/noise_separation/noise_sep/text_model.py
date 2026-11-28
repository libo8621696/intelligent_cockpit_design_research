"""ONNX 原生可导出的文本条件模型。

设计目标
--------
1. **图内文字理解**：部署端只传 UTF-8 字节，编码/解析/融合全部发生在 ONNX
   图内；图只用 ``Gather / Conv / LayerNormalization / ReduceMean / ReduceMax /
   Mul / Add / Softmax / Equal / Cast / Where / Pow / MatMul`` 等原生算子，
   opset 17 即可导出。
2. **数字能落到字段**：:class:`~noise_sep.slots.NumericSlotDecoder` 在图内把
   「18000 英尺」「俯仰角为 5 度」这类数值绑定到 12 维飞行参数；本模块再把
   解码值与卷积文本编码器的预测融合。文字中写明的字段用解码值，未写明的
   字段用学习预测。
3. **向后兼容**：声学主干仍是原来的
   :class:`~noise_sep.networks.LightweightNoiseSynthesizer`；当
   ``use_text=0`` 且覆盖掩码全 1 时，结果与纯数值模型**逐位一致**。
4. **可训练**：``text_adapter`` 以零初始化接入 16 维声学输入，训练起点等价旧
   模型；文本头用 (文字 → 参数/阶段) 监督，数值槽解码器无需训练。

融合优先级（由强到弱）
----------------------
1. API 显式覆盖（``param_mask`` / ``stage_mask``，例如前端滑杆）；
2. 需求文字中明确写出的数值（``slots["mask"]`` / ``slots["stage_mask"]``）；
3. 文本编码器学习到的预测（``params_pred`` / ``stage_probs``）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import torch
import torch.nn as nn
import torch.nn.functional as F

from .networks import LightweightNoiseSynthesizer
from .slots import NumericSlotDecoder
from .stages import NUM_STAGES
from .tokenizer import PAD_ID, VOCAB_SIZE

# 参数在归一化空间里的合理范围；图内 Clip，防止异常句子给出荒谬参数
PARAM_CLIP = 8.0
# masked_max 的填充值：用有限大负数而非 -inf，避免 fp16 下溢出
_MASK_FILL = -1.0e4


class TextConvBlock(nn.Module):
    """``Conv1d → LayerNorm(通道维) → SiLU → Dropout``（保持 ``[B,C,L]`` 布局）。

    ``nn.LayerNorm`` 只作用于最后一维，直接接在 Conv1d 后会误把时间轴当特征
    维；这里在块内转置，保证图内得到的是 ONNX ``LayerNormalization``。
    """

    def __init__(self, in_dim: int, out_dim: int, kernel_size: int, dilation: int,
                 dropout: float = 0.0):
        super().__init__()
        padding = dilation * (kernel_size - 1) // 2
        self.conv = nn.Conv1d(
            in_dim, out_dim, kernel_size, padding=padding, dilation=dilation
        )
        self.norm = nn.LayerNorm(out_dim)
        self.act = nn.SiLU()
        self.dropout = nn.Dropout(dropout) if dropout > 0 else nn.Identity()

    def forward(self, x: torch.Tensor) -> torch.Tensor:  # [B,C,L]
        x = self.conv(x)
        x = self.norm(x.transpose(1, 2)).transpose(1, 2)
        return self.dropout(self.act(x))


class TextEncoder(nn.Module):
    """字节序列 ``[B,L] int64`` → 定长句向量 ``[B, 2*width]``。

    * ``Embedding(259, embed_dim, padding_idx=0)`` → 图内 ``Gather``；
    * 3 层膨胀一维卷积（膨胀率 1/2/4，感受野约 45 字节，覆盖「大推力爬升」
      这类短语）；数字的**上下文**（「英尺」「度」「节」）由卷积建模；
    * mask 在图内由 ``ids != PAD_ID`` 生成，做 masked mean + masked max 池化。

    数值本身不靠卷积记忆，而由 :class:`~noise_sep.slots.NumericSlotDecoder`
    精确解码——两者互补：卷积负责语义（阶段、推力、措辞），解码器负责量值。
    """

    def __init__(
        self,
        embed_dim: int = 96,
        conv_channels: Sequence[int] = (96, 128, 128),
        kernel_size: int = 5,
        dilations: Sequence[int] = (1, 2, 4),
        dropout: float = 0.1,
        vocab_size: int = VOCAB_SIZE,
    ):
        super().__init__()
        channels = list(int(c) for c in conv_channels)
        if len(channels) != len(dilations):
            raise ValueError("conv_channels 与 dilations 长度必须一致")
        self.embed = nn.Embedding(vocab_size, int(embed_dim), padding_idx=PAD_ID)
        # 小方差初始化：字节 id 差异大，默认 N(0,1) 会让首层激活过大
        nn.init.normal_(self.embed.weight, std=0.02)
        with torch.no_grad():
            self.embed.weight[PAD_ID].zero_()

        layers = []
        in_dim = int(embed_dim)
        for out_dim, dilation in zip(channels, dilations):
            layers.append(
                TextConvBlock(in_dim, out_dim, kernel_size, dilation, dropout)
            )
            in_dim = out_dim
        self.conv = nn.Sequential(*layers)
        self.out_dim = in_dim

    def forward(self, ids: torch.Tensor, mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        if ids.dim() != 2:
            raise ValueError("ids 需为 [B,L]")
        if mask is None:  # 图内生成，保证 text_bytes 是唯一文字输入
            mask = (ids != PAD_ID).to(torch.float32)
        hidden = self.embed(ids.long())                      # [B,L,D]
        hidden = hidden.transpose(1, 2)                      # [B,D,L]
        hidden = self.conv(hidden)                           # [B,C,L]
        hidden = hidden.transpose(1, 2)                      # [B,L,C]

        m = mask.unsqueeze(2)                                # [B,L,1]（正轴，ONNX 导出安全）
        denom = m.sum(dim=1).clamp(min=1.0)
        mean = (hidden * m).sum(dim=1) / denom               # [B,C]
        masked = hidden + (1.0 - m) * _MASK_FILL
        maximum = masked.max(dim=1).values                   # [B,C]
        return torch.cat([mean, maximum], dim=-1)            # [B,2C]


class TextConditionHead(nn.Module):
    """句向量 + 数值槽 → (归一化参数, 阶段 logits, 声学适配残差)。

    数值槽解码结果作为**输入特征**一并喂入，使学习头能学到「句子已给出的
    高度应该与未给出的 N1 如何搭配」；但它不会覆盖解码值——覆盖发生在
    :meth:`TextConditionedNoiseSynthesizer.fuse` 的优先级合并中。
    """

    def __init__(
        self,
        pooled_dim: int,
        param_dim: int = 12,
        num_stages: int = NUM_STAGES,
        adapter_dim: int = 16,
        use_adapter: bool = True,
        use_slots: bool = True,
    ):
        super().__init__()
        self.param_dim = int(param_dim)
        self.num_stages = int(num_stages)
        self.use_adapter = bool(use_adapter)
        self.use_slots = bool(use_slots)
        # 适配残差要**逐元素**加到 16 维条件向量上，因此输出维度必须严格等于
        # ``param_dim + num_stages``。旧实现允许任意值，直到 fuse() 里
        # torch.cat([params, stage]) + adapter 才抛形状错误，定位成本高。
        expected_adapter = int(param_dim) + int(num_stages)
        if self.use_adapter and int(adapter_dim) != expected_adapter:
            raise ValueError(
                f"adapter_dim({adapter_dim}) 必须等于 param_dim+num_stages"
                f"({param_dim}+{num_stages}={expected_adapter})"
            )
        # 槽特征：归一化值 + 存在 mask + 阶段概率 + 阶段存在标志
        slot_dim = (
            self.param_dim * 2 + self.num_stages + 1 if self.use_slots else 0
        )
        in_dim = int(pooled_dim) + slot_dim
        self.trunk = nn.Sequential(
            nn.Linear(in_dim, in_dim), nn.LayerNorm(in_dim), nn.SiLU()
        )
        self.param_head = nn.Linear(in_dim, param_dim)
        self.stage_head = nn.Linear(in_dim, num_stages)
        self.adapter = nn.Linear(in_dim, adapter_dim) if use_adapter else None
        if self.adapter is not None:
            # 零初始化：训练起点与旧数值模型完全等价
            nn.init.zeros_(self.adapter.weight)
            nn.init.zeros_(self.adapter.bias)

    def forward(
        self, pooled: torch.Tensor, slots: Optional[Dict[str, torch.Tensor]] = None
    ) -> Dict[str, torch.Tensor]:
        features = [pooled]
        if self.use_slots and slots is not None:
            features.extend(
                [
                    slots["values_norm"],
                    slots["mask"],
                    slots["stage_probs"],
                    slots["stage_mask"],
                ]
            )
        hidden = self.trunk(torch.cat(features, dim=-1))
        out = {
            "params": self.param_head(hidden),
            "stage_logits": self.stage_head(hidden),
            "hidden": hidden,
        }
        out["adapter"] = (
            self.adapter(hidden)
            if self.adapter is not None
            else pooled.new_zeros((pooled.shape[0], self.param_dim + self.num_stages))
        )
        return out


class TextConditionedNoiseSynthesizer(nn.Module):
    """文字条件 + 可选数值覆盖 → 声学预测（与旧合成器输出字典一致）。

    Args:
        acoustic: 已加载权重的 :class:`LightweightNoiseSynthesizer`。
        embed_dim / conv_channels / dilations / dropout: 文本编码器结构。
        use_slots: 是否启用图内数值槽解码（默认开启）。

    ``forward`` 参数（均为 batch 维在前的张量）::

        text_ids         int64   [B,L]   token id（``byte + 3``，0 为 PAD）
        params_override  float32 [B,12]  （已归一化）
        param_mask       float32 [B,12]  1 = 采用覆盖值
        stage_override   float32 [B,4]   one-hot
        stage_mask       float32 [B,1]   1 = 采用覆盖阶段
        use_text         float32 [B,1]   0 = 关闭文本分支

    返回 ``{"template","modulation","leq","params_pred","stage_probs","stage",
    "params_fused","slot_values","slot_mask","slot_stage_probs"}``。

    ``params_fused`` 是最终真正喂给声学主干的归一化参数，
    ``slot_values`` / ``slot_mask`` 是图内从文字中解析出的物理量与字段
    存在标志，可用于部署端审计「文字里的数字是否被如实采用」。
    """

    def __init__(
        self,
        acoustic: LightweightNoiseSynthesizer,
        *,
        embed_dim: int = 96,
        conv_channels: Sequence[int] = (96, 128, 128),
        dilations: Sequence[int] = (1, 2, 4),
        kernel_size: int = 5,
        dropout: float = 0.1,
        adapter_dim: int = 16,
        use_adapter: bool = True,
        use_slots: bool = True,
        slot_length: int = 192,
        slot_window: int = 24,
        param_clip: float = PARAM_CLIP,
    ):
        super().__init__()
        self.acoustic = acoustic
        self.param_dim = int(acoustic.param_dim)
        self.num_stages = int(acoustic.num_stages)
        self.param_clip = float(param_clip)
        self.use_slots = bool(use_slots)
        self.text_encoder = TextEncoder(
            embed_dim=embed_dim,
            conv_channels=conv_channels,
            kernel_size=kernel_size,
            dilations=dilations,
            dropout=dropout,
        )
        self.slots = (
            NumericSlotDecoder(
                length=int(slot_length),
                window=int(slot_window),
                feature_keys=_feature_keys(self.param_dim),
                num_stages=self.num_stages,
            )
            if self.use_slots
            else None
        )
        # 归一化统计量随模型导出为 initializer，部署端不传 12 维统计量
        self.register_buffer(
            "slot_mean", torch.zeros(self.param_dim, dtype=torch.float32)
        )
        self.register_buffer(
            "slot_std", torch.ones(self.param_dim, dtype=torch.float32)
        )
        self.text_head = TextConditionHead(
            pooled_dim=self.text_encoder.out_dim * 2,
            param_dim=self.param_dim,
            num_stages=self.num_stages,
            adapter_dim=adapter_dim,
            use_adapter=use_adapter,
            use_slots=self.use_slots,
        )

    # ------------------------------------------------------------- encoding
    def slot_decode(self, text_ids: torch.Tensor) -> Dict[str, torch.Tensor]:
        """token id → 槽解码结果；槽关闭时返回全零的占位张量。"""
        if self.slots is None:
            batch = text_ids.shape[0]
            dtype = self.slot_mean.dtype
            return {
                "values": torch.zeros(batch, self.param_dim, dtype=dtype),
                "values_norm": torch.zeros(batch, self.param_dim, dtype=dtype),
                "mask": torch.zeros(batch, self.param_dim, dtype=dtype),
                "stage_probs": torch.full(
                    (batch, self.num_stages), 1.0 / self.num_stages, dtype=dtype
                ),
                "stage_mask": torch.zeros(batch, 1, dtype=dtype),
            }
        # 槽解码器接收**原始 UTF-8 字节**（``id - BYTE_OFFSET``，PAD 保持 0），
        # 与训练/部署两端共用同一套文字编码，不需要额外的词表资产。
        from .tokenizer import BYTE_OFFSET

        byte = torch.clamp(text_ids - BYTE_OFFSET, min=0, max=255)
        # 槽解码器使用固定长度缓冲矩阵；这里把任意 L 对齐到该长度，
        # 保证同一张 ONNX 图既能吃 batch 内 padding 的短句，也能吃满长句。
        width = int(self.slots.length)
        if byte.shape[1] < width:
            byte = F.pad(byte, (0, width - byte.shape[1]))
        elif byte.shape[1] > width:
            byte = byte[:, :width]
        out = self.slots(byte)
        # 用模型缓冲区里的统计量替换槽解码器自带的默认值（保持部署一致）
        values_norm = (out["values"] - self.slot_mean) / torch.where(
            self.slot_std < 1e-6, torch.ones_like(self.slot_std), self.slot_std
        )
        out["values_norm"] = values_norm
        return out

    def encode_text(
        self, text_ids: torch.Tensor
    ) -> Dict[str, torch.Tensor]:
        slots = self.slot_decode(text_ids)
        pooled = self.text_encoder(text_ids)
        head = self.text_head(pooled, slots)
        return {**head, **slots}

    def fuse(
        self,
        params_override: torch.Tensor,
        param_mask: torch.Tensor,
        stage_override: torch.Tensor,
        stage_mask: torch.Tensor,
        use_text: torch.Tensor,
        text_out: Dict[str, torch.Tensor],
    ) -> Dict[str, torch.Tensor]:
        """按「覆盖 > 文字数值 > 学习预测」的优先级融合条件。"""
        params_pred = torch.clamp(text_out["params"], -self.param_clip, self.param_clip)
        stage_probs = torch.softmax(text_out["stage_logits"], dim=-1)

        # 文字数值：仅 use_text=1 时有效
        slot_mask = text_out["mask"] * use_text
        slot_stage_mask = text_out["stage_mask"] * use_text
        slot_params = text_out["values_norm"]
        slot_stage = text_out["stage_probs"]

        # 层级合并：先覆盖数值，再文字数值，最后学习预测
        params = torch.where(
            param_mask > 0.5, params_override, params_pred
        )
        params = torch.where(slot_mask > 0.5, slot_params, params)
        stage = torch.where(
            stage_mask > 0.5, stage_override, stage_probs
        )
        stage = torch.where(slot_stage_mask > 0.5, slot_stage, stage)

        feat16 = torch.cat([params, stage], dim=-1) + use_text * text_out["adapter"]
        return {
            "feat16": feat16,
            "params_pred": params_pred,
            "stage_probs": stage_probs,
            "stage": stage,
            "params_fused": params,
        }

    # ------------------------------------------------------------- forward
    def forward(
        self,
        text_ids: torch.Tensor,
        params_override: torch.Tensor,
        param_mask: torch.Tensor,
        stage_override: torch.Tensor,
        stage_mask: torch.Tensor,
        use_text: torch.Tensor,
    ) -> Dict[str, torch.Tensor]:
        text_out = self.encode_text(text_ids)
        fused = self.fuse(
            params_override, param_mask, stage_override, stage_mask, use_text, text_out
        )
        out = self.acoustic.forward_features(fused["feat16"])
        out.update(
            {
                "params_pred": fused["params_pred"],
                "stage_probs": fused["stage_probs"],
                "stage_logits": text_out["stage_logits"],
                "stage": fused["stage"],
                "params_fused": fused["params_fused"],
                "slot_values": text_out["values"],
                "slot_mask": text_out["mask"],
                "slot_stage_probs": text_out["stage_probs"],
            }
        )
        return out

    # ------------------------------------------------------------ helpers
    def forward_params(
        self, params: torch.Tensor, stage_onehot: torch.Tensor
    ) -> Dict[str, torch.Tensor]:
        """纯数值路径（与旧模型逐位一致），供回归测试与 numeric 变体复用。"""
        return self.acoustic(params, stage_onehot)

    def text_parameters(self) -> list:
        """文本分支参数（Stage A 只训练这部分）。"""
        params = list(self.text_encoder.parameters()) + list(self.text_head.parameters())
        return params

    def acoustic_parameters(self) -> list:
        return list(self.acoustic.parameters())

    def set_normalizer(self, mean: Sequence[float], std: Sequence[float]) -> None:
        """写入 12 维参数归一化统计量（会随 ``state_dict`` 持久化）。"""
        with torch.no_grad():
            self.slot_mean.copy_(torch.as_tensor(mean, dtype=self.slot_mean.dtype))
            self.slot_std.copy_(torch.as_tensor(std, dtype=self.slot_std.dtype))

    @classmethod
    def from_checkpoint(
        cls,
        checkpoint: Dict[str, Any],
        *,
        text_config: Optional[Dict[str, Any]] = None,
        device: str | torch.device = "cpu",
    ) -> "TextConditionedNoiseSynthesizer":
        """从训练 checkpoint 构建；兼容只有 ``"model"`` 的旧 checkpoint。

        checkpoint 结构（schema 2.0）::

            {"model": <纯声学 state_dict>,
             "text": {"encoder": ..., "head": ..., "slots": ..., "buffers": ...},
             "normalizer": {"mean": [...], "std": [...]}, ...}

        旧 checkpoint 缺 ``"text"`` 时，文本分支以随机初始化加载，
        由训练流程负责恢复或重新训练。
        """
        text_config = dict(text_config or {})
        meta = checkpoint.get("metadata") or {}
        meta_text = meta.get("text") or {}
        synth_cfg = (checkpoint.get("config") or {}).get("synth", {})
        if isinstance(synth_cfg, dict):
            meta_text = {**synth_cfg.get("text", {}), **meta_text}
        merged = {**meta_text, **text_config}

        acoustic = LightweightNoiseSynthesizer(
            param_dim=int(meta.get("param_dim", len(meta.get("feature_keys", [0] * 12)))),
            num_stages=int(meta.get("num_stages", NUM_STAGES)),
            n_fft=int(meta.get("n_fft", 2048)),
            time_frames=int(meta.get("time_frames", 641)),
            hidden=tuple(meta.get("hidden", [256, 512, 1024])),
            rank=int(meta.get("rank", 32)),
            time_rank=int(meta.get("time_rank", 8)),
        )
        acoustic.load_state_dict(checkpoint["model"])
        model = cls(
            acoustic,
            embed_dim=int(merged.get("embed_dim", 96)),
            conv_channels=tuple(merged.get("conv_channels", [96, 128, 128])),
            dilations=tuple(merged.get("dilations", [1, 2, 4])),
            kernel_size=int(merged.get("conv_kernel", merged.get("kernel_size", 5))),
            dropout=float(merged.get("dropout", 0.1)),
            adapter_dim=int(merged.get("adapter_dim", 16)),
            use_adapter=bool(merged.get("adapter", True)),
            use_slots=bool(merged.get("use_slots", True)),
            slot_length=int(merged.get("text_max_len", meta.get("text_max_len", 192))),
            slot_window=int(merged.get("slot_window", 24)),
        )
        text_state = checkpoint.get("text") or {}
        if "encoder" in text_state:
            model.text_encoder.load_state_dict(text_state["encoder"])
        if "head" in text_state:
            model.text_head.load_state_dict(text_state["head"])
        if "slots" in text_state:
            model.slots.load_state_dict(text_state["slots"])
        buffers = text_state.get("buffers") or {}
        if buffers:
            model.load_state_dict(buffers, strict=False)
        normalizer = checkpoint.get("normalizer") or meta.get("normalizer") or {}
        mean, std = normalizer.get("mean"), normalizer.get("std")
        if mean is not None and std is not None:
            model.set_normalizer(mean, std)
        elif model.slots is not None:
            # 槽解码器在无统计量时退化为「原值」，与训练端保持一致
            model.set_normalizer(
                model.slots.value_mean.tolist(), model.slots.value_std.tolist()
            )
        return model.to(device).eval()

    def text_state_dict(self) -> Dict[str, Any]:
        buffers = {
            key: value
            for key, value in self.state_dict().items()
            if key in ("slot_mean", "slot_std")
        }
        return {
            "encoder": self.text_encoder.state_dict(),
            "head": self.text_head.state_dict(),
            "slots": self.slots.state_dict() if self.slots is not None else {},
            "buffers": buffers,
        }

    def count_text_parameters(self) -> int:
        return sum(p.numel() for p in self.text_parameters())


def _feature_keys(param_dim: int) -> List[str]:
    from .database import FEATURE_KEYS

    keys = list(FEATURE_KEYS[: int(param_dim)])
    if len(keys) < int(param_dim):  # pragma: no cover - 非标准维度
        keys += [f"param_{i}" for i in range(len(keys), int(param_dim))]
    return keys


__all__ = [
    "PARAM_CLIP",
    "TextConditionHead",
    "TextConditionedNoiseSynthesizer",
    "TextEncoder",
]

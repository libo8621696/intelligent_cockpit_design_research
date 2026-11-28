"""文本 → 音频 + 频谱的**单张 ONNX 图**封装。

为什么需要这一层
----------------
原有导出脚本只把「数值合成器」导出为 ONNX（``flight_params [B,12]`` +
``flight_stage [B,4]`` → 谱模板 / 调制 / Leq）。自然语言需求文字必须先在
Python 侧解析成 12 维参数（``scenario.py`` 的 kNN + ISA 规则），因此
**ONNX 模型本身并不支持文字输入**，与「部署端只传文本」的需求不符。

本模块把三段计算串成同一张静态图：

1. **文字编码**（:class:`~noise_sep.text_model.TextConditionedNoiseSynthesizer`）
   —— UTF-8 字节 ``[B,L]`` 在图内变成 token id（``byte + 3``，0 为 PAD），
   经膨胀卷积编码器与两个头得到 12 维归一化参数 + 4 维阶段概率；
2. **声学合成**（:class:`~noise_sep.networks.LightweightNoiseSynthesizer`）
   —— 融合后的 16 维条件 → 三路谱模板 / 时域调制 / 三路 LAeq；
3. **音频与频谱渲染**（:class:`~noise_sep.render_graph.SpectralRenderer`）
   —— 确定性相位 + iSTFT 得到 5 s 双通道波形，并直接算出声谱图与
   1/3 倍频程带级。

图输入::

    text_bytes  int64  [B, L]   UTF-8 字节（0–255），右侧补 0；0 视为 PAD
    audio_seed  int64  [B]      相位纹理种子（同一输入 + 同一种子完全可复现）

图输出（全部为 float32）::

    audio            [B, 2, N]      24 bit PCM 前的浮点波形（|x| ≤ 1）
    spectrogram_db   [B, Fs, Ts]    相对声谱图（峰值 0 dB，下限 −100 dB）
    third_octave_db  [B, 31]        A 计权 1/3 倍频程带级 dB(A)（通道平均口径）
    leq              [B, 3]         三路分量 LAeq dB(A)
    total_leq        [B]            三路能量和的 LAeq（双通道，含满幅保护修正）
    stage_probs      [B, 4]         图内**学习分支**推断的飞行阶段概率
    params_norm      [B, 12]        归一化空间参数（**融合后**，文字数值优先）
    params_abs       [B, 12]        反归一化后的物理量（dB(A)/%/度/节/英尺）
    stage_fused      [B, 4]         融合后的阶段概率（文字阶段关键字优先）
    slot_values      [B, 12]        图内从文字解析出的物理量（审计用）
    slot_mask        [B, 12]        1 = 该字段在文字中被明确写出

输入输出名字与 ``scripts/export_onnx.py``、:class:`TextOnnxEngine` 严格一致。
``params_norm`` / ``params_abs`` 是**最终喂给声学主干的条件**（而不是文本头
的纯学习预测）；句子写明的字段在图内被数值槽解码器覆盖，因此部署端可以
用它审计「文字里的数字是否被如实采用」。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn

from .render_graph import RenderConfig, SpectralRenderer
from .spectrum import SpectrumData, THIRD_OCTAVE_CENTERS
from .stages import NUM_STAGES
from .text_model import TextConditionedNoiseSynthesizer
from .tokenizer import BYTE_OFFSET, PAD_ID

TEXT_INPUT_NAMES = ("text_bytes", "audio_seed")
TEXT_OUTPUT_NAMES = (
    "audio",
    "spectrogram_db",
    "third_octave_db",
    "leq",
    "total_leq",
    "stage_probs",
    "params_norm",
    "params_abs",
    "stage_fused",
    "slot_values",
    "slot_mask",
)


def encode_text_bytes(text: str, max_len: int = 192) -> np.ndarray:
    """需求文字 → 图输入 ``text_bytes``（int64 ``[max_len]``，右侧补 0）。

    图内编码为 ``id = byte + 3``（``tokenizer.BYTE_OFFSET``），PAD=0。
    与 :class:`noise_sep.tokenizer.ByteTokenizer` 的码表一致，但**不加**
    BOS/EOS（图内只需「有效字节 + PAD」两态，减少动态索引）。
    NFKC 规范化同样在 Python 侧完成（全角数字/标点 → 半角），与训练
    数据生成使用同一套 ``unicodedata.normalize("NFKC", …)``。
    """
    import unicodedata

    payload = unicodedata.normalize("NFKC", str(text)).strip().encode("utf-8")
    payload = payload[: int(max_len)]
    out = np.zeros(int(max_len), dtype=np.int64)
    out[: payload.__len__()] = np.frombuffer(payload, dtype=np.uint8).astype(np.int64)
    return out


def encode_text_batch(texts: Sequence[str], max_len: int = 192):
    """批量编码，返回 ``(text_bytes [B,L] int64, text_len [B] int64)``。"""
    rows = [encode_text_bytes(t, max_len) for t in texts]
    if not rows:
        return np.zeros((0, max_len), dtype=np.int64), np.zeros((0,), dtype=np.int64)
    batch = np.stack(rows, axis=0)
    lengths = np.asarray([int(np.count_nonzero(r)) for r in rows], dtype=np.int64)
    return batch, lengths


class TextToAudioModel(nn.Module):
    """文字条件模型 + 声学合成器 + 图内渲染器的**整体**封装。"""

    def __init__(
        self,
        text_model: TextConditionedNoiseSynthesizer,
        renderer: Optional[SpectralRenderer] = None,
        *,
        mean: Optional[torch.Tensor] = None,
        std: Optional[torch.Tensor] = None,
        render_config: Optional[RenderConfig] = None,
    ):
        super().__init__()
        self.text_model = text_model
        self.renderer = renderer or SpectralRenderer(render_config or RenderConfig())
        param_dim = int(text_model.param_dim)
        stages = int(text_model.num_stages)
        self.register_buffer(
            "param_mean",
            torch.zeros(param_dim) if mean is None else torch.as_tensor(mean, dtype=torch.float32),
        )
        self.register_buffer(
            "param_std",
            torch.ones(param_dim) if std is None else torch.as_tensor(std, dtype=torch.float32),
        )
        # 文本路径不采用数值覆盖：掩码全 0 → 参数/阶段完全来自文字；
        # use_text 恒为 1，让文本适配残差参与融合。
        self.register_buffer("_ones", torch.ones(1))

    # ------------------------------------------------------------------ core
    def text_ids(self, text_bytes: torch.Tensor) -> torch.Tensor:
        """``[B,L]`` 原始字节 → token id；0（PAD）保持 0，其余加偏移。"""
        valid = (text_bytes != 0).to(torch.int64)
        return text_bytes * valid + BYTE_OFFSET * valid

    def forward(
        self, text_bytes: torch.Tensor, audio_seed: torch.Tensor
    ) -> Tuple[torch.Tensor, ...]:
        text_bytes = text_bytes.to(torch.int64)
        ids = self.text_ids(text_bytes)
        batch = ids.shape[0]
        dtype = self.param_mean.dtype
        text_out = self.text_model.encode_text(ids)
        params_zero = torch.zeros(batch, self.text_model.param_dim, dtype=dtype)
        stage_zero = torch.zeros(batch, self.text_model.num_stages, dtype=dtype)
        mask_zero = torch.zeros(batch, 1, dtype=dtype)
        mask_one = self._ones.reshape(1, 1).expand(batch, 1).to(dtype)
        fused = self.text_model.fuse(
            params_zero, mask_zero, stage_zero, mask_zero, mask_one, text_out,
        )
        acoustic = self.text_model.acoustic.forward_features(fused["feat16"])
        render = self.renderer(
            acoustic["template"],
            acoustic["modulation"],
            acoustic["leq"],
            audio_seed.to(torch.int64),
        )
        # 「融合后」的条件才是真正驱动声学的 16 维输入：
        # 文字写明的字段取槽解码值，未写明的字段取文本头预测。
        params_norm = fused["params_fused"]
        params_abs = params_norm * self.param_std + self.param_mean
        return (
            render.audio,
            render.spectrogram_db,
            render.third_octave_db,
            render.leq,
            render.total_leq,
            fused["stage_probs"],
            params_norm,
            params_abs,
            fused["stage"],
            text_out["values"],
            text_out["mask"],
        )


# --------------------------------------------------------------------------- #
#                       从 checkpoint 构建 / 元数据                             #
# --------------------------------------------------------------------------- #
TEXT_MODEL_KIND = "text-to-audio/1.0"


def build_text_model_from_checkpoint(
    checkpoint: Dict[str, Any],
    *,
    text_config: Optional[Dict[str, Any]] = None,
    render_config: Optional[RenderConfig] = None,
    device: str | torch.device = "cpu",
) -> TextToAudioModel:
    """从训练 checkpoint 构建完整文本模型（含渲染器与归一化统计量）。"""
    text_model = TextConditionedNoiseSynthesizer.from_checkpoint(
        checkpoint, text_config=text_config, device="cpu"
    )
    meta = checkpoint.get("metadata") or {}
    norm = (checkpoint.get("normalizer") or meta.get("normalizer") or {})
    mean = norm.get("mean")
    std = norm.get("std")
    render_cfg = render_config or render_config_from_metadata(meta)
    model = TextToAudioModel(
        text_model,
        SpectralRenderer(render_cfg),
        mean=None if mean is None else torch.tensor(mean, dtype=torch.float32),
        std=None if std is None else torch.tensor(std, dtype=torch.float32),
        render_config=render_cfg,
    )
    return model.to(device).eval()


def render_config_from_metadata(meta: Dict[str, Any]) -> RenderConfig:
    render = dict(meta.get("render") or {})
    return RenderConfig(
        sample_rate=int(render.get("sample_rate", meta.get("sample_rate", 65_536))),
        duration_sec=float(render.get("duration_sec", 5.0)),
        n_fft=int(render.get("n_fft", meta.get("n_fft", 2048))),
        hop_length=int(render.get("hop_length", meta.get("hop_length", 512))),
        source_bins=int(meta.get("n_fft", 2048)) // 2 + 1,
        time_frames=int(meta.get("time_frames", 641)),
        phase_mode=str(render.get("phase_mode", "sign")),
        leq_range=tuple(render.get("leq_range", (40.0, 120.0))),
        spectrogram_fft=int(render.get("spectrogram_fft", 2048)),
        spectrogram_frames=int(render.get("spectrogram_frames", meta.get("time_frames", 641))),
    )


# --------------------------------------------------------------------------- #
#                    图输出 → 画图用的 SpectrumData                             #
# --------------------------------------------------------------------------- #
def spectrum_data_from_outputs(
    spectrogram_db: np.ndarray,
    third_octave_db: np.ndarray,
    *,
    sample_rate: int,
    n_fft: int = 2048,
    hop_length: int = 512,
) -> SpectrumData:
    """把 ONNX 图输出的频谱张量包装成画图用的 :class:`SpectrumData`。

    图内频谱是「按预测谱模板算出的设计谱」（峰值归一 0 dB）；部署端若想看
    真实生成波形的频谱，用 :func:`noise_sep.spectrum.compute_spectra` 对
    ``result.audio`` 再算一次即可（见 ``TextSynthesisResult.measured_spectra``）。
    """
    spec = np.asarray(spectrogram_db, dtype=np.float32)
    freqs = np.fft.rfftfreq(int(n_fft), 1.0 / float(sample_rate)).astype(np.float64)
    if freqs.size != spec.shape[0]:  # pragma: no cover - 非标准 n_fft 配置
        freqs = np.linspace(0.0, sample_rate / 2.0, spec.shape[0])
    times = np.arange(spec.shape[-1], dtype=np.float64) * (
        hop_length / float(sample_rate)
    )
    return SpectrumData(
        frequencies=freqs,
        times=times,
        spectrogram_db=spec,
        third_octave_centers=np.asarray(THIRD_OCTAVE_CENTERS, dtype=np.float64),
        third_octave_db=np.asarray(third_octave_db, dtype=np.float32).reshape(-1),
    )


__all__ = [
    "TEXT_INPUT_NAMES",
    "TEXT_MODEL_KIND",
    "TEXT_OUTPUT_NAMES",
    "TextToAudioModel",
    "build_text_model_from_checkpoint",
    "encode_text_batch",
    "encode_text_bytes",
    "render_config_from_metadata",
    "spectrum_data_from_outputs",
]

"""网络结构。

1. :class:`MultichannelTDCN` —— 时域多通道改进型 ConvTasNet（TDCN++）分离器。

   * 自由一维卷积编码器：``kernel_size=128``、``stride=64``，把 327680 点
     双通道波形降到 5121 帧的 256 维隐空间（文档 §「时域多通道改进型
     ConvTasNet 架构参数配置」）；
   * ``num_repeats × num_blocks`` 的膨胀深度卷积块，膨胀率 1→2^(B-1)，
     感受野覆盖低频 BPF 与高频气动湍流；
   * 逐源 / 逐麦克风 / 逐隐维的 **sigmoid 掩码**，解码器与编码器权重绑定；
   * 时域混合物一致性投影（magsq 加权），保证三路分量严格加和回双通道混合。

   实现参考 ``sound-separation-master/models/train``（TDCN++ 与
   mixture consistency），并把文档给出的 ``kernel_size=128 / stride=64``
   作为默认值。

2. :class:`LightweightNoiseSynthesizer` —— 减法合成器的**时变**幅度谱预测器。

   输入 12 维飞行参数 + 4 维飞行阶段 One-Hot（共 16 维），输出三路声源在
   2 通道下的：

   * 归一化**频域模板** ``[B,3,2,1025]``（每个 (源,通道) 在频率轴上归一化，
     由低秩基 ``[3, rank, 2050]`` 生成，避免稠密 2050 维输出头）；
   * **时域调制曲线** ``[B,3,2,641]``（由共享低秩时间基
     ``[3,2,K,641]`` 生成，刻画 5 s 内能量起伏，而文档原方案是全时不变的）；
   * 三路 **LAeq 预测** ``[B,3]``，用于把合成结果标定到真实声压级。

   部署端用随机相位 × 预测幅度谱 + iSTFT 在 CPU 上重构 65.536 kHz 双通道
   波形。模型总量约 4–5 MB，满足文档「约 4.2 MB」的轻量化约束。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from .stages import NUM_STAGES


# --------------------------------------------------------------------------- #
#                             时域分离网络                                      #
# --------------------------------------------------------------------------- #
class ConvEncoder(nn.Module):
    """一维自由卷积编码器（Conv1d，权重即自由滤波器组）。"""

    def __init__(self, in_chan: int, channels: int, kernel_size: int, stride: int):
        super().__init__()
        self.conv = nn.Conv1d(in_chan, channels, kernel_size, stride=stride, bias=False)
        nn.init.kaiming_normal_(self.conv.weight, nonlinearity="linear")

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.conv(x)

    def output_length(self, length: int) -> int:
        return 1 + (length - self.conv.kernel_size[0]) // self.conv.stride[0]


class ConvDecoder(nn.Module):
    """转置卷积解码器；可传入编码器权重实现权重绑定。"""

    def __init__(self, channels: int, out_chan: int, kernel_size: int, stride: int):
        super().__init__()
        self.deconv = nn.ConvTranspose1d(channels, out_chan, kernel_size, stride=stride, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.deconv(x)

    @torch.no_grad()
    def tie_to(self, encoder: ConvEncoder) -> None:
        if encoder.conv.weight.shape != self.deconv.weight.shape:
            raise ValueError("编码器/解码器权重形状不一致，无法绑定")
        self.deconv.weight.copy_(encoder.conv.weight)

    def untie(self) -> None:
        """取消权重绑定（解码器独立训练，可提升重建质量但参数翻倍）。"""
        self.deconv.weight = nn.Parameter(self.deconv.weight.detach().clone())


class TDCNBlock(nn.Module):
    """TDCN++ 残差块：1×1 升维 → 激活 → 归一化 → 深度膨胀卷积 → 1×1 回投影。

    采用 ``GroupNorm(1, ·)`` 实现逐样本的通道归一化（对 batch size 不敏感，
    与 LayerNorm 等价），因此单卡小 batch 或多卡 DDP 下行为一致。
    """

    def __init__(
        self,
        channels: int,
        bottleneck: int,
        kernel_size: int = 3,
        dilation: int = 1,
        norm_type: str = "group",
        activation: str = "prelu",
    ):
        super().__init__()
        self.in_conv = nn.Conv1d(channels, bottleneck, 1)
        self.activation = _make_activation(activation)
        self.norm = _make_norm(norm_type, bottleneck)
        # 'same' 填充：保证膨胀卷积后帧数不变
        padding = dilation * (kernel_size - 1) // 2
        self.depthwise = nn.Conv1d(
            bottleneck, bottleneck, kernel_size,
            dilation=dilation, padding=padding, groups=bottleneck,
        )
        self.out_conv = nn.Conv1d(bottleneck, channels, 1)

    def forward(self, x: torch.Tensor, skip: torch.Tensor | None = None):
        residual = x
        y = self.activation(self.in_conv(x))
        y = self.norm(y)
        y = self.depthwise(y)
        y = self.activation(y)
        y = self.out_conv(y)
        out = residual + y
        if skip is None:
            return out, None
        return out, skip + y


def _make_activation(name: str) -> nn.Module:
    if name == "relu":
        return nn.ReLU()
    if name == "prelu":
        return nn.PReLU()
    raise ValueError(f"未知激活函数: {name}")


def _make_norm(name: str, channels: int) -> nn.Module:
    if name == "group":
        return nn.GroupNorm(1, channels)
    if name == "batchnorm":
        return nn.BatchNorm1d(channels)
    if name == "none":
        return nn.Identity()
    raise ValueError(f"未知归一化: {name}")


class TDCN(nn.Module):
    """膨胀卷积分离主干（repeats × blocks，每个 repeat 的膨胀率翻倍）。"""

    def __init__(
        self,
        channels: int,
        bottleneck: int,
        kernel_size: int = 3,
        num_blocks: int = 8,
        num_repeats: int = 4,
        norm_type: str = "group",
        activation: str = "prelu",
        skip_connections: bool = False,
    ):
        super().__init__()
        blocks: List[TDCNBlock] = []
        for _ in range(num_repeats):
            for b in range(num_blocks):
                blocks.append(
                    TDCNBlock(channels, bottleneck, kernel_size, dilation=2**b,
                              norm_type=norm_type, activation=activation)
                )
        self.blocks = nn.ModuleList(blocks)
        self.skip_connections = skip_connections
        self.skip_proj = nn.Conv1d(channels, channels, 1) if skip_connections else None

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        skip = x if self.skip_connections else None
        for block in self.blocks:
            x, skip = block(x, skip)
        if self.skip_proj is not None and skip is not None:
            x = x + self.skip_proj(skip)
        return x


class MultichannelTDCN(nn.Module):
    """多麦克风时域分离器（MC-MixIT 主干）。

    Args:
        n_src: 输出声源数（文档规定为 3：气动 / 发动机 / 环控）。
        in_chan: 麦克风通道数（双麦 = 2）。
        channels: 编码器隐维度，默认 256。
        bottleneck: 每块内部 1×1 压缩维度，默认 128。
        kernel_size / stride: 编码器窗长/步长，文档规定 128 / 64。
        num_blocks / num_repeats: 膨胀卷积块数量（膨胀率 1…2^(blocks-1)）。
        mask_activation: ``sigmoid``（文档）或 ``relu`` / ``softmax``。
        mixture_consistency: ``magsq``（默认）、``uniform`` 或空串（关闭）。
        mask_nonlinear: 同 ``mask_activation``，保留旧参数名。
        decode_tie: 解码器是否与编码器权重绑定（默认是）。
    """

    def __init__(
        self,
        n_src: int = 3,
        in_chan: int = 2,
        channels: int = 256,
        bottleneck: int = 128,
        kernel_size: int = 128,
        stride: int = 64,
        num_blocks: int = 8,
        num_repeats: int = 4,
        mask_activation: str = "sigmoid",
        mixture_consistency: str = "magsq",
        norm_type: str = "group",
        activation: str = "prelu",
        decode_tie: bool = True,
        skip_connections: bool = False,
        mask_nonlinear: Optional[str] = None,
    ):
        super().__init__()
        if in_chan < 1:
            raise ValueError("in_chan 必须 >= 1")
        if mask_nonlinear is not None:
            mask_activation = mask_nonlinear
        self.n_src = n_src
        self.in_chan = in_chan
        self.channels = channels
        self.kernel_size = kernel_size
        self.stride = stride
        self.mask_activation = mask_activation
        self.mixture_consistency = mixture_consistency

        self.encoder = ConvEncoder(in_chan, channels, kernel_size, stride)
        self.bottleneck = nn.Conv1d(channels, bottleneck, 1)
        self.core = TDCN(
            bottleneck, bottleneck, kernel_size=3,
            num_blocks=num_blocks, num_repeats=num_repeats,
            norm_type=norm_type, activation=activation,
            skip_connections=skip_connections,
        )
        self.mask_head = nn.Conv1d(bottleneck, n_src * in_chan * channels, 1)
        self.decoder = ConvDecoder(channels, in_chan, kernel_size, stride)
        if decode_tie:
            self.decoder.tie_to(self.encoder)

    # ------------------------------------------------------------------ core
    def encode(self, mixture: torch.Tensor) -> torch.Tensor:
        """``[B,M,T]`` → 编码器系数 ``[B,C,T']``（ReLU 保证非负）。"""
        return F.relu(self.encoder(mixture))

    def _mask_activations(self, logits: torch.Tensor) -> torch.Tensor:
        if self.mask_activation == "sigmoid":
            return torch.sigmoid(logits)
        if self.mask_activation == "relu":
            return F.relu(logits)
        if self.mask_activation == "softmax":
            return torch.softmax(logits, dim=1)
        raise ValueError(f"未知掩码激活: {self.mask_activation}")

    def separate(self, mixture: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """返回 ``(分源波形 [B,S,M,T], 掩码 [B,S,M,C,T'])``。"""
        raw = mixture
        if mixture.dim() == 2:  # 兼容 ``[M,T]`` 单样本输入
            raw = mixture.unsqueeze(0)
        batch, mics, length = raw.shape
        if mics != self.in_chan:
            raise ValueError(f"输入通道数 {mics} 与模型 in_chan={self.in_chan} 不符")
        coeffs = self.encode(raw)  # [B,C,T']
        z = self.bottleneck(coeffs)
        z = self.core(z)
        mask_logits = self.mask_head(z)
        mask_logits = mask_logits.view(
            batch, self.n_src, mics, self.channels, mask_logits.shape[-1]
        )
        masks = self._mask_activations(mask_logits)  # [B,S,M,C,T']
        masked = masks * coeffs.unsqueeze(1).unsqueeze(2)
        flat = masked.reshape(batch * self.n_src * mics, self.channels, masked.shape[-1])
        wav = self.decoder(flat)
        wav = wav.view(batch, self.n_src, mics, -1)
        wav = _fit_length(wav, length)
        if mixture.dim() == 2:
            wav = wav.squeeze(0)
        return wav, masks

    # ------------------------------------------------- mixture consistency
    def apply_mixture_consistency(
        self, mixture: torch.Tensor, sources: torch.Tensor
    ) -> torch.Tensor:
        """最小二乘投影：使 ``sum_sources = mixture``。

        ``magsq`` 权重按各源能量平方分配残差（Google mixture consistency 论文
        的加权投影）；``uniform`` 等分；空串则原样返回。
        """
        mode = self.mixture_consistency
        if not mode:
            return sources
        squeeze = mixture.dim() == 2
        mix = mixture.unsqueeze(0) if squeeze else mixture
        mix = mix.unsqueeze(1)  # [B,1,M,T]
        if mode == "magsq":
            w = torch.mean(sources**2, dim=(2, 3), keepdim=True) + 1e-8
            w = w / (w.sum(dim=1, keepdim=True) + 1e-12)
        elif mode == "uniform":
            w = 1.0 / self.n_src
        else:
            raise ValueError(f"未知 mixture_consistency: {mode}")
        estimate = sources.sum(dim=1, keepdim=True)
        sources = sources + w * (mix - estimate)
        return sources.squeeze(0) if squeeze else sources

    def forward(self, mixture: torch.Tensor, consistency: bool = True) -> torch.Tensor:
        sources, _ = self.separate(mixture)
        if consistency:
            sources = self.apply_mixture_consistency(mixture, sources)
        return sources

    def forward_with_masks(self, mixture: torch.Tensor, consistency: bool = True):
        sources, masks = self.separate(mixture)
        if consistency:
            sources = self.apply_mixture_consistency(mixture, sources)
        return sources, masks

    def num_frames(self, length: int) -> int:
        """给定波形长度时的编码器帧数（用于形状校验）。"""
        return self.encoder.output_length(length)


def _fit_length(x: torch.Tensor, length: int) -> torch.Tensor:
    if x.shape[-1] > length:
        return x[..., :length]
    if x.shape[-1] < length:
        return F.pad(x, (0, length - x.shape[-1]))
    return x


# --------------------------------------------------------------------------- #
#                         轻量化幅度谱合成器                                    #
# --------------------------------------------------------------------------- #
class LightweightNoiseSynthesizer(nn.Module):
    """减法合成器的**时变**幅度谱预测网络（约 4–5 MB）。

    输入：``params`` ``[B,12]``（已标准化）、``stage_onehot`` ``[B,4]``。
    输出（:meth:`forward` 返回的字典）：

    * ``template`` ``[B,3,2,F]`` —— 每个 (源,通道) 的频率模板，
      ``softmax`` 归一化（沿频率求和为 1），只表达**谱形状**；
    * ``modulation`` ``[B,3,2,T]`` —— 时域调制曲线，时间维均值为 1，
      表达 5 s 内的能量起伏（文档原方案的静态展开无法表达这一点）；
    * ``leq`` ``[B,3]`` —— 三路 LAeq 预测（dB(A)），部署端据此把合成结果
      标定到物理声压级。

    缩放系数的处理：模板只含形状，绝对电平由 ``leq`` 决定；这样网络不必
    同时拟合"谱形状"和"绝对能量"这两个量级相差 10^11 的目标。

    Args:
        param_dim: 飞行参数维度（文档规定 12）。
        num_stages: 飞行阶段数（文档规定 4）。
        n_fft: STFT 窗长 → ``F = n_fft//2+1`` 个频点。
        time_frames: 5 s / hop 的帧数（hop=512 → 641）。
        hidden: MLP 各层宽度。
        rank: 频域低秩基的秩（控制参数量）。
        time_rank: 时间基的秩。
    """

    N_SRC = 3

    def __init__(
        self,
        param_dim: int = 12,
        num_stages: int = NUM_STAGES,
        n_fft: int = 2048,
        time_frames: int = 641,
        hidden: Sequence[int] = (256, 512, 1024),
        rank: int = 32,
        time_rank: int = 8,
        dropout: float = 0.0,
    ):
        super().__init__()
        self.param_dim = param_dim
        self.num_stages = num_stages
        self.n_fft = n_fft
        self.freq_bins = n_fft // 2 + 1
        self.time_frames = time_frames
        self.rank = rank
        self.time_rank = time_rank
        self.n_src = self.N_SRC
        self.n_chan = 2

        layers: List[nn.Module] = []
        in_dim = param_dim + num_stages
        for width in hidden:
            layers.append(nn.Linear(in_dim, width))
            layers.append(nn.LayerNorm(width))
            layers.append(nn.SiLU())
            if dropout > 0:
                layers.append(nn.Dropout(dropout))
            in_dim = width
        self.trunk = nn.Sequential(*layers)
        self.project = nn.Linear(in_dim, 256)

        # 频域基：每个 (源) 一组 rank 个频域基向量，再按通道拆成两部分
        self.spectral_basis = nn.Parameter(
            torch.randn(self.n_src, rank, self.n_chan * self.freq_bins) * 0.02
        )
        self.coef_spec = nn.Linear(256, self.n_src * rank)
        # 时间基：每个 (源,通道) 一组 time_rank 条归一化基曲线
        self.temporal_basis = nn.Parameter(
            torch.randn(self.n_src, self.n_chan, time_rank, time_frames) * 0.02
        )
        self.coef_time = nn.Linear(256, self.n_src * self.n_chan * time_rank)
        self.head_leq = nn.Linear(256, self.n_src)
        # Leq 输出做一次仿射标定：直接回归 58–95 dB 会让初始误差高达 70 dB
        # （Huber/10 后仍有 6+），前几十步几乎都在学一个常数。用可训练的
        # bias(≈78 dB) + gain(≈15) 把初始点放到数据分布中心，收敛快一个量级。
        self.leq_bias = nn.Parameter(torch.tensor(78.0))
        self.leq_gain = nn.Parameter(torch.tensor(15.0))

    def forward(
        self, params: torch.Tensor, stage_onehot: torch.Tensor
    ) -> Dict[str, torch.Tensor]:
        if params.dim() != 2 or stage_onehot.dim() != 2:
            raise ValueError("params/stage_onehot 需为二维张量")
        return self.forward_features(torch.cat([params, stage_onehot], dim=-1))

    def forward_features(self, feat16: torch.Tensor) -> Dict[str, torch.Tensor]:
        """由 16 维条件向量 ``[B, param_dim+num_stages]`` 生成声学预测。

        文本条件模型会把「文字预测参数 + 阶段 + 适配残差」融合成同形状的
        16 维向量后调用本方法，从而与纯数值路径共享完全相同的声学头。
        """
        if feat16.dim() != 2:
            raise ValueError("feat16 需为二维张量")
        batch = feat16.shape[0]
        feat = self.trunk(feat16)
        feat = torch.relu(self.project(feat))

        # --- 频域模板 ---
        coef = self.coef_spec(feat).view(batch, self.n_src, self.rank)
        # [B,S,rank] @ [S,rank,2F] → [B,S,2F]
        spec = torch.einsum("bsr,srf->bsf", coef, self.spectral_basis)
        spec = spec.view(batch, self.n_src, self.n_chan, self.freq_bins)
        template = torch.softmax(spec, dim=-1)  # 沿频率归一化

        # --- 时域调制 ---
        coef_t = self.coef_time(feat).view(
            batch, self.n_src, self.n_chan, self.time_rank
        )
        mod = torch.einsum("bsck,sckt->bsct", coef_t, self.temporal_basis)
        mod = torch.exp(torch.clamp(mod, -2.0, 2.0))
        mod = mod / (mod.mean(dim=-1, keepdim=True) + 1e-8)

        leq = self.leq_bias + self.leq_gain * self.head_leq(feat)  # [B,3]

        return {"template": template, "modulation": mod, "leq": leq}

    # ------------------------------------------------------------- helpers
    def count_parameters(self) -> int:
        return sum(p.numel() for p in self.parameters())

    def size_mb(self) -> float:
        return self.count_parameters() * 4 / 1e6

    def magnitude_spectrogram(self, template: torch.Tensor, modulation: torch.Tensor) -> torch.Tensor:
        """由模板与时域调制生成 ``[B,3,2,F,T]`` 相对幅度谱（形状 × 起伏）。"""
        # 显式正轴：负轴在 torch.onnx 静态图导出时会被错误换算成 axes=1
        return template.unsqueeze(4) * modulation.unsqueeze(3)


# --------------------------------------------------------------------------- #
#                           频域工具（torch）                                   #
# --------------------------------------------------------------------------- #
@dataclass
class STFTConfig:
    n_fft: int = 2048
    hop_length: int = 512
    sample_rate: int = 65536

    @property
    def freq_bins(self) -> int:
        return self.n_fft // 2 + 1

    @property
    def num_frames(self) -> int:
        """5 s 波形在该配置下的 STFT 帧数（center=True）。"""
        return 1 + (self.sample_rate * 5) // self.hop_length


def stft(x: torch.Tensor, n_fft: int, hop_length: int, window: torch.Tensor) -> torch.Tensor:
    """对 ``[..., T]`` 做复数 STFT，返回 ``[..., F, frames]``。"""
    shape = x.shape
    flat = x.reshape(-1, shape[-1])
    spec = torch.stft(
        flat, n_fft=n_fft, hop_length=hop_length, window=window,
        center=True, pad_mode="reflect", return_complex=True,
    )
    return spec.view(*shape[:-1], spec.shape[-2], spec.shape[-1])


def istft(
    spec: torch.Tensor,
    n_fft: int,
    hop_length: int,
    window: torch.Tensor,
    length: int,
) -> torch.Tensor:
    """复数 STFT ``[..., F, frames]`` → ``[..., T]``。

    某些加速器后端对复数 iSTFT 的支持不完整（曾出现过算子库报错）。这里先
    尝试设备端实现，失败则回退到 CPU 计算后再搬回原设备，保证 L20/V100
    与其他后端都能继续。
    """
    shape = spec.shape
    flat = spec.reshape(-1, shape[-2], shape[-1])
    try:
        wav = torch.istft(
            flat, n_fft=n_fft, hop_length=hop_length, window=window,
            center=True, length=length,
        )
    except RuntimeError:
        device = flat.device
        win_cpu = window.detach().to("cpu")
        wav = torch.istft(
            flat.detach().to("cpu"), n_fft=n_fft, hop_length=hop_length,
            window=win_cpu, center=True, length=length,
        ).to(device)
    return wav.view(*shape[:-2], wav.shape[-1])

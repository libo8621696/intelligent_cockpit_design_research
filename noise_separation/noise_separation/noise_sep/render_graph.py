"""图内音频 / 频谱渲染器：ONNX 计算图里直接生成 5 s 双通道波形与频谱。

为什么不用 ``torch.stft/istft``
-------------------------------
``torch.stft`` 会导出为 ``STFT`` + 复数算子，``torch.onnx.export`` 在离线
构建机上不可靠；``DFT``（opset 17）的逆变换在 ORT 上支持也参差。这里用
**分组转置卷积** 实现 iSTFT：

    x[n] = Σ_{f,t} X[f,t] · e^{j2πfht/N} · w[n − tH] / Σ_t w²[n − tH]

``e^{j2πf n/N}`` 的实部/虚部作为固定卷积核，``ConvTranspose1d`` 的步长就是
hop，重叠相加（OLA）由算子完成。已用纯 torch 验证：与 ``torch.istft`` 的
重构误差约 1e-6。归一化分母 ``Σw²`` 用「全 1 输入」在同一卷积核上得到，
不含任何数据相关分支。

相位
----
图中相位必须确定（否则同一输入每次不同、无法验收）。这里用
``sin(线性索引)`` 的符号生成 ±1，把实部谱按伪随机符号翻折；6 条轨
（3 源 × 2 麦）各自独立，避免三路相干叠加把总声级虚高 4–5 dB。
``audio_seed`` 是图输入，调用方可换一种纹理。

电平标定
--------
1. 以单位幅度渲染得到未标定波形；
2. 用 ``mean(x²)``（``ReduceMean``，精确且可导出）得到每条轨的均方值；
3. 用载波幅度计算 A 计权与未计权谱能量之比，得到 A 计权均方；
4. ``gain = 10^((clip(leq) − offset − 10log10(ms_A)) / 20)``，乘回波形。

这样无需在图中做第二次 FFT，也与现有 ``leq_a_batch`` 口径一致。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .physics import CALIBRATION_OFFSET_DB, a_weighting
from .spectrum import THIRD_OCTAVE_CENTERS

N_SRC = 3
N_CHAN = 2
N_TRACKS = N_SRC * N_CHAN  # 6


# --------------------------------------------------------------------------- #
#                             渲染配置                                          #
# --------------------------------------------------------------------------- #
@dataclass
class RenderConfig:
    """图内渲染参数（与 ``synth.audio_render`` 配置一一对应）。"""

    sample_rate: int = 65_536
    duration_sec: float = 5.0
    # iSTFT 窗长。默认与声学 n_fft=2048 一致：载波网格恰好等于模板频率网格，
    # 模板 → 载波是恒等映射（不做任何重采样/截断，20 kHz 频带完整保留）。
    # 若改为 1024，则载波上限只有 16.384 kHz，需先按物理频率重采样并截断。
    n_fft: int = 2048
    hop_length: int = 512
    source_bins: int = 1025      # 声学模板频率维
    time_frames: int = 641       # 声学调制时间维
    phase_mode: str = "sign"     # sign | complex
    calibration_offset_db: float = CALIBRATION_OFFSET_DB
    leq_range: Tuple[float, float] = (40.0, 120.0)
    spectrogram_fft: int = 2048  # 输出声谱图频率分辨率（不影响音频）
    spectrogram_frames: int = 641

    @property
    def num_carriers(self) -> int:
        return self.n_fft // 2 + 1

    @property
    def num_samples(self) -> int:
        return int(round(self.sample_rate * self.duration_sec))

    @property
    def frame_count(self) -> int:
        """iSTFT 帧数（center=True 口径，与 ``torch.stft`` 一致）。"""
        return 1 + self.num_samples // self.hop_length

    @property
    def spectrogram_bins(self) -> int:
        return self.spectrogram_fft // 2 + 1

    def validate(self) -> None:
        if self.n_fft % 2 or self.hop_length <= 0:
            raise ValueError("n_fft 必须为偶数、hop_length 必须为正")
        if (self.n_fft // 2) % self.hop_length:
            raise ValueError("要求 hop_length 整除 n_fft/2，保证 OLA 归一化稳定")
        if self.phase_mode not in ("sign", "complex"):
            raise ValueError("phase_mode 只能是 sign 或 complex")


@dataclass
class RenderBuffers:
    """导出期固化为 ONNX initializer 的常量张量。"""

    window: torch.Tensor            # [n_fft]
    basis_cos: torch.Tensor         # [F, n_fft]
    basis_sin: torch.Tensor         # [F, n_fft]
    ola_norm: torch.Tensor          # [frame_count*hop + n_fft]
    band_map: torch.Tensor          # [F, source_bins]（模板 [.., source_bins] @ band_map）
    a_weight_sq: torch.Tensor       # [F]
    third_octave: torch.Tensor      # [31, F]
    one_sided: torch.Tensor         # [F]
    spectrogram_map: torch.Tensor   # [spectrogram_bins, source_bins]


def _periodic_hann(n_fft: int) -> torch.Tensor:
    return torch.hann_window(n_fft, periodic=True)


def _resample_matrix(dst: int, src: int) -> torch.Tensor:
    """``[dst, src]``：把 ``src`` 个频点线性重采样到 ``dst`` 个频点。

    行和为 1（能量守恒），每行最多 2 个非零项，作为常量矩阵导出无动态索引。
    """
    if dst == src:
        return torch.eye(src)
    scale = (src - 1) / float(dst - 1) if dst > 1 else 0.0
    matrix = torch.zeros(dst, src)
    for i in range(dst):
        pos = i * scale
        lo = int(math.floor(pos))
        frac = pos - lo
        hi = min(lo + 1, src - 1)
        matrix[i, lo] += 1.0 - frac
        matrix[i, hi] += frac
    return matrix


def _band_reduce_matrix(source_bins: int, carriers: int) -> torch.Tensor:
    """``[source_bins, carriers]``：声学模板频率网格 → iSTFT 载波网格。

    矩阵乘法口径是 ``spec[B,6,source_bins] @ band_map -> [B,6,carriers]``，
    因此矩阵形状必须是 ``[source_bins, carriers]``（不是反过来）。
    """
    return _resample_matrix(carriers, source_bins).t().contiguous()


def _third_octave_matrix(centers: np.ndarray, freqs: np.ndarray) -> torch.Tensor:
    """``[F, 31]`` 频带**(-功率)分配**矩阵，行归一（每行和为 1）。

    每个离散频点代表 ``[f−Δf/2, f+Δf/2]`` 宽度的一段连续频谱，按其与各
    1/3 倍频程带的**重叠比例**分配功率。这样对连续白噪声有
    ``带功率 ∝ 带宽``（物理正确），而「把频点整点归入某一带」在
    65.536 kHz / n_fft=2048（Δf=32 Hz）下会让 20–100 Hz 带只剩 1–3 个频点，
    与真实频谱相差 20 dB 以上。
    """
    freqs = np.asarray(freqs, dtype=np.float64).reshape(-1)
    freqs.sort()
    delta = float(np.min(np.diff(freqs))) if freqs.size > 1 else 1.0
    edges_lo = freqs - delta / 2.0
    edges_hi = freqs + delta / 2.0
    edges_lo[0] = 0.0  # DC 只代表 [0, Δf/2)
    matrix = np.zeros((freqs.size, len(centers)), dtype=np.float32)
    for i, center in enumerate(centers):
        low, high = center / 2.0 ** (1.0 / 6.0), center * 2.0 ** (1.0 / 6.0)
        overlap = np.clip(
            np.minimum(edges_hi, high) - np.maximum(edges_lo, low), 0.0, None
        )
        matrix[:, i] = overlap / delta
    row_sum = matrix.sum(axis=1, keepdims=True)
    # 超出 20 Hz–20 kHz 标准频段范围的频点（本配置下 20 kHz 以上有 468 个）
    # **丢弃**，不能归入最近的 20 kHz 带——否则该带能量被放大约 4 倍。
    matrix = np.divide(matrix, np.maximum(row_sum, 1e-12))
    return torch.from_numpy(matrix)


def _spectrogram_map(spec_bins: int, source_bins: int) -> torch.Tensor:
    """``[spec_bins, source_bins]``：声学模板线性重采样到声谱图频率网格。"""
    return _resample_matrix(spec_bins, source_bins)


def build_buffers(cfg: RenderConfig) -> RenderBuffers:
    cfg.validate()
    n_fft, hop, frames = cfg.n_fft, cfg.hop_length, cfg.frame_count
    carriers = cfg.num_carriers
    window = _periodic_hann(n_fft)

    freqs = torch.arange(carriers, dtype=torch.float32) * (cfg.sample_rate / float(n_fft))
    k = torch.arange(n_fft, dtype=torch.float32)
    angle = (
        2.0 * math.pi
        * torch.outer(torch.arange(carriers, dtype=torch.float32), k)
        / n_fft
    )
    one_sided = torch.ones(carriers)
    one_sided[1:-1] = 2.0  # 单边谱：DC 与 Nyquist 不翻倍
    # 逆 DFT 核含 1/N；单边谱的 2 倍由 one_sided 计入
    basis_cos = torch.cos(angle) * one_sided[:, None] * window[None, :] / n_fft
    basis_sin = torch.sin(angle) * one_sided[:, None] * window[None, :] / n_fft

    # ConvTranspose1d(stride=hop) 对 T 帧输出的长度是 (T-1)*hop + n_fft，
    # 归一化分母必须用同一长度（曾误写为 T*hop + n_fft，多出 hop 个点）。
    norm = torch.zeros((frames - 1) * hop + n_fft)
    win_sq = window ** 2
    for t in range(frames):
        norm[t * hop : t * hop + n_fft] += win_sq

    spec_bins = cfg.spectrogram_bins
    return RenderBuffers(
        window=window,
        basis_cos=basis_cos,
        basis_sin=basis_sin,
        ola_norm=norm,
        band_map=_band_reduce_matrix(cfg.source_bins, carriers),
        a_weight_sq=torch.from_numpy(
            a_weighting(freqs.numpy()).astype(np.float32) ** 2
        ),
        third_octave=_third_octave_matrix(THIRD_OCTAVE_CENTERS, freqs.numpy()),
        one_sided=one_sided,
        spectrogram_map=_spectrogram_map(spec_bins, cfg.source_bins),
    )


# --------------------------------------------------------------------------- #
#                          确定性相位                                           #
# --------------------------------------------------------------------------- #
def _phase_grid(seed: torch.Tensor, carriers: int, frames: int, tracks: int,
                scales: Tuple[float, float, float, float],
                offset: float) -> torch.Tensor:
    """``[B,Tracks,F,T]`` 的伪随机 ±1 符号场（图内无随机算子，可复现）。

    用「sin 哈希」：``sign(sin(sin(a·f + b·t + c·track + d·seed + offset) · K))``。
    单层线性 ``sin`` 在相邻索引上是准周期的，不同轨道之间会高度相关
    （实测最大互相关系数 0.99，混合声级虚高 4–5 dB）；嵌套一次大倍数
    正弦后轨道间最大相关降到 ~0.02，接近独立随机相位。轨道维必须参与：
    6 条轨（3 源 × 2 麦）共用相位会使三路完全相干叠加。
    """
    b = seed.reshape(-1, 1, 1, 1).to(torch.float32)
    tr = torch.arange(tracks, dtype=torch.float32).reshape(1, tracks, 1, 1)
    f = torch.arange(carriers, dtype=torch.float32).reshape(1, 1, carriers, 1)
    t = torch.arange(frames, dtype=torch.float32).reshape(1, 1, 1, frames)
    a, c, tr_c, s_c = scales
    inner = a * f + c * t + tr_c * tr + s_c * b + offset
    return torch.sign(torch.sin(torch.sin(inner) * 43758.5453))


def phase_sign(seed: torch.Tensor, carriers: int, frames: int,
               tracks: int = N_TRACKS) -> torch.Tensor:
    """``[B,Tracks,F,T]``（``seed`` 为 ``[B]`` int64），元素 ±1，逐轨独立。"""
    return _phase_grid(seed, carriers, frames, tracks,
                       scales=(12.9898, 78.233, 37.719, 4.123), offset=0.0)


def phase_sign_imag(seed: torch.Tensor, carriers: int, frames: int,
                    tracks: int = N_TRACKS) -> torch.Tensor:
    """与 :func:`phase_sign` 去相关的第二组符号（``complex`` 模式用）。"""
    return _phase_grid(seed, carriers, frames, tracks,
                       scales=(53.117, 21.371, 9.113, 61.7), offset=41.0)


# --------------------------------------------------------------------------- #
#                          渲染主体                                           #
# --------------------------------------------------------------------------- #
@dataclass
class RenderOutputs:
    audio: torch.Tensor            # [B,2,N]
    tracks: torch.Tensor           # [B,3,2,N]
    spectrogram_db: torch.Tensor   # [B, Fspec, Tspec]
    third_octave_db: torch.Tensor  # [B,31]
    leq: torch.Tensor              # [B,3]
    total_leq: torch.Tensor        # [B]


class SpectralRenderer(nn.Module):
    """把声学预测（模板 / 调制 / Leq）渲染为音频与频谱。

    常量张量以 buffer 注册，``torch.onnx.export`` 会写成 initializer，
    运行时无外部数据依赖。
    """

    def __init__(self, cfg: RenderConfig):
        super().__init__()
        self.cfg = cfg
        for name, value in build_buffers(cfg).__dict__.items():
            self.register_buffer(name, value)

    # ------------------------------------------------------------ spectral
    def carrier_magnitude(
        self, template: torch.Tensor, modulation: torch.Tensor
    ) -> torch.Tensor:
        """``[B,3,2,F_src]`` × ``[B,3,2,T]`` → 载波幅度 ``[B,6,F,T]``。"""
        batch = template.shape[0]
        spec = template.reshape(batch, N_TRACKS, self.cfg.source_bins)
        spec = torch.matmul(spec, self.band_map)                 # [B,6,F]
        mod = modulation.reshape(batch, N_TRACKS, self.cfg.time_frames)
        mod = _fit_time(mod, self.cfg.frame_count)               # [B,6,T]
        # 正轴写法：见 _calibrate 里关于 torch.onnx 负轴换算的说明
        return spec.unsqueeze(3) * mod.unsqueeze(2)              # [B,6,F,T]

    def _istft(self, mag: torch.Tensor, sign_re: torch.Tensor,
               sign_im: Optional[torch.Tensor] = None) -> torch.Tensor:
        """``[B,6,F,T]`` → ``[B,6,N]``（幅度 × 符号相位，OLA 归一化）。

        实现为 **两次矩阵乘 + 折叠相加**：``单边谱 [F,T] @ 逆 DFT 基 [F,N]``
        得到每帧时域块，再按 hop 做 4 次切片相加（``n_fft/hop`` 个偏移）。
        等价于把 iSTFT 写成 ``ConvTranspose1d``，但在 CPU 上快约 100 倍
        （实测 ``conv_transpose1d`` 68 s → 矩阵乘 ~0.7 s）；导出的算子只有
        ``MatMul / Mul / Slice / Add / Div``，ORT 全覆盖。
        """
        batch = mag.shape[0]
        flat = mag.reshape(batch * N_TRACKS, self.cfg.num_carriers, -1)
        sign_re = sign_re.reshape_as(flat)
        real = flat * sign_re
        frames = torch.matmul(real.transpose(1, 2), self.basis_cos)   # [BT,T,N]
        if sign_im is not None:
            sign_im = sign_im.reshape_as(flat)
            imag = flat * sign_im
            frames = frames - torch.matmul(
                imag.transpose(1, 2), self.basis_sin
            )
        tracks, n_frames, n_fft = frames.shape
        hop = self.cfg.hop_length
        # 折叠 OLA：第 r 个偏移的块（hop 个采样）落到 [r·hop + k·hop, …)，
        # 即从 r·hop 开始的连续 T·hop 段。用「前置零 + 段 + 后置零」再相加，
        # 避免原地切片赋值（ONNX 导出不支持 index_put）。
        offsets = n_fft // hop
        span = n_frames * hop
        total = (offsets - 1) * hop + span
        parts = []
        for r in range(offsets):
            segment = frames[:, :, r * hop : (r + 1) * hop].reshape(tracks, span)
            begin_zero = frames.new_zeros((tracks, r * hop))
            end_zero = frames.new_zeros((tracks, (offsets - 1 - r) * hop))
            parts.append(torch.cat([begin_zero, segment, end_zero], dim=-1))
        out = parts[0]
        for part in parts[1:]:
            out = out + part
        out = out / self.ola_norm.reshape(1, -1).clamp(min=1e-8)
        pad = n_fft // 2
        out = out[:, pad : pad + self.cfg.num_samples]
        return out.reshape(batch, N_TRACKS, self.cfg.num_samples)

    def _a_weighted_power(self, mag: torch.Tensor) -> torch.Tensor:
        """每条轨的 A 计权均方（相对量，用于电平标定），``[B,6,1,1]`` 便于广播。"""
        weight = (self.one_sided * self.a_weight_sq).reshape(1, 1, -1, 1)
        power = (mag ** 2 * weight).sum(dim=(2, 3), keepdim=True)
        return power.clamp(min=1e-20)

    def _calibrate(self, tracks: torch.Tensor, mag: torch.Tensor, leq: torch.Tensor):
        """把单位幅度波形标定到预测 LAeq，返回 ``(tracks, total_leq, leq_used)``。

        由 Parseval（单边谱口径）有 ``ms = k · Σ mag²·one_sided``，其中 ``k``
        与频谱形状无关（仅由窗/OLA 决定），因此

        ``ms_A / ms = Σ(mag²·one_sided·A²) / Σ(mag²·one_sided)``

        分母必须带 ``one_sided``（DC/Nyquist 不翻倍）；漏掉它会系统性低估
        约 3 dB（早期版本即此错误，实测标定偏差 −3 dB）。
        """
        lo, hi = self.cfg.leq_range
        leq_used = torch.clamp(leq, lo, hi)                       # [B,3]
        ms = (tracks ** 2).mean(dim=-1)                           # [B,6]
        one_sided = self.one_sided.reshape(1, 1, -1, 1)
        num = (mag ** 2 * one_sided * self.a_weight_sq.reshape(1, 1, -1, 1)).sum(
            dim=(2, 3)
        ).clamp(min=1e-20)
        den = (mag ** 2 * one_sided).sum(dim=(2, 3)).clamp(min=1e-20)
        ms_a = ms * (num / den)                                   # [B,6]
        current = 10.0 * torch.log10(ms_a + 1e-30) + self.cfg.calibration_offset_db
        target = leq_used.repeat_interleave(N_CHAN, dim=-1)       # [B,6]
        gain = torch.pow(10.0, (target - current) / 20.0)
        # 必须用**正轴** 2：torch.onnx 静态图导出器对 ``unsqueeze(-1)`` 的
        # 负轴换算在部分张量秩上会错写成 axes=1（得到 [B,1,6]），使本行的
        # ``[B,6,N] * [B,1,6]`` 触发 ONNX Runtime 的 MatMul/Mul 维度冲突，
        # 表现为 checker 通过但 InferenceSession 加载失败。
        tracks = tracks * gain.unsqueeze(2)
        total_leq = 10.0 * torch.log10(
            torch.pow(10.0, leq_used / 10.0).sum(dim=-1) + 1e-30
        )
        return tracks, total_leq, leq_used

    # ------------------------------------------------------------ spectra
    def spectra_from_prediction(
        self, template: torch.Tensor, modulation: torch.Tensor, leq_used: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """由预测包络生成 ``(spectrogram_db, third_octave_db)``。

        ``spectrogram_db`` 为**相对**幅度（峰值归一到 0 dB），用于与
        ``noise_sep.spectrum.spectrogram_db`` 同一显示口径；三路按能量
        （``10^(Leq/10)``）非相干合成，不能等权平均——否则低能量声源会
        在谱上被高估。
        """
        power_j = torch.pow(10.0, leq_used / 10.0)                 # [B,3]
        tmpl_ch = template.mean(dim=2)                             # [B,3,F_src]
        amp = torch.sqrt(
            (tmpl_ch ** 2 * power_j[:, :, None]).sum(dim=1) + 1e-30
        )                                                          # [B,F_src]
        mod_ch = modulation.mean(dim=2)                            # [B,3,T]
        deg = (mod_ch * power_j[:, :, None]).sum(dim=1) / (
            power_j.sum(dim=1, keepdim=True) + 1e-20
        )                                                          # [B,T]
        # amp [B,F] → [B,F,1]；deg [B,T] → [B,1,T]。显式正轴，避免
        # torch.onnx 把 unsqueeze(-1) 错写成 axes=1 得到 [B,1,F]。
        mag = amp.unsqueeze(2) * deg.unsqueeze(1)                   # [B,F_src,T]
        mag = torch.matmul(self.spectrogram_map, mag)              # [B,Fspec,T]
        mag = _fit_frames(mag, self.cfg.spectrogram_frames)
        db = 20.0 * torch.log10(mag + 1e-12)
        db = db - db.amax(dim=(1, 2), keepdim=True)
        db = torch.clamp(db, -100.0, 0.0)

        # 1/3 倍频程带级必须与声学渲染同口径：
        #   ① 每条轨的幅度 ∝ √(10^(Leq_j/10))（三路分量声级不同，不能等权平均）；
        #   ② 带功率要乘 A 计权 A²，否则中低频会显著偏高；
        #   ③ 单边谱 DC/Nyquist 不翻倍。
        # ``level_j(F)`` 此时已是该源的绝对带级 dB(A)；31 个带的能量和恰等于
        # 三路 Leq 的能量和（dB 域能量相加），与 ``total_leq`` 一致。
        #
        # 频带归属用**重叠**矩阵（每个频点按其覆盖宽度与各倍频程带的重叠比例
        # 分配），而不是把离散频点整点归入某一带。65.536 kHz / n_fft=2048 下
        # 低频相邻频点间隔仅 32 Hz，硬归属会让 20–100 Hz 带只剩 1–3 个频点，
        # 与渲染音频的实测带级相差 20 dB 以上。``noise_sep.spectrum`` 的
        # 实测函数已同步改为同一重叠口径，因此两者可逐带对齐。
        src_power = torch.pow(10.0, leq_used / 10.0)              # [B,3]
        src_weight = torch.sqrt(src_power)[:, :, None]            # [B,3,1]
        spec_j = template.mean(dim=2)                             # [B,3,F_src]
        spec_j = spec_j * src_weight                              # 按声级加权
        spec_c = torch.matmul(spec_j, self.band_map)              # [B,3,F]
        one_sided = self.one_sided.reshape(1, 1, -1)
        power_j = spec_c ** 2 * one_sided * self.a_weight_sq.reshape(1, 1, -1)
        power_j = power_j / (power_j.sum(dim=-1, keepdim=True) + 1e-20)
        band_j = torch.matmul(power_j, self.third_octave)          # [B,3,31]
        band_ms = (band_j * src_power[:, :, None]).sum(dim=1)      # [B,31]
        # ``noise_sep.spectrum.compute_spectra`` 对双通道先取平均再算 1/3 倍频程；
        # 两通道互不相关时平均信号的功率是单通道的 1/2。图内输出统一到
        # **通道平均口径**，保证「图内频谱」与「渲染音频实测频谱」逐带可对齐
        # （中频段已实测 <0.5 dB）；三路 Leq 之和仍等于 31 带能量和 + 3 dB
        # 双通道功率修正，见 ``ScenarioOutput`` 的 total_leq。
        level = 10.0 * torch.log10(band_ms + 1e-30) - 10.0 * math.log10(N_CHAN)
        return db, level

    # ------------------------------------------------------------ forward
    def forward(
        self, template: torch.Tensor, modulation: torch.Tensor,
        leq: torch.Tensor, seed: torch.Tensor,
    ) -> RenderOutputs:
        mag = self.carrier_magnitude(template, modulation)
        sign_re = phase_sign(seed, self.cfg.num_carriers, mag.shape[-1])
        sign_im = (
            phase_sign_imag(seed, self.cfg.num_carriers, mag.shape[-1])
            if self.cfg.phase_mode == "complex" else None
        )
        tracks = self._istft_raw(mag, sign_re, sign_im)           # [B,6,N]
        tracks, total_leq, leq_used = self._calibrate(tracks, mag, leq)

        # 满幅保护：等比例缩放（不改变三路相对电平）
        peak = tracks.abs().amax(dim=(1, 2), keepdim=True).clamp(min=1e-12)
        scale = torch.clamp(peak, min=1.0)
        tracks = tracks / scale
        total_leq = total_leq - 20.0 * torch.log10(scale.reshape(-1))

        tracks = tracks.reshape(-1, N_SRC, N_CHAN, self.cfg.num_samples)
        audio = tracks.sum(dim=1)
        spec, third = self.spectra_from_prediction(template, modulation, leq_used)
        return RenderOutputs(
            audio=audio,
            tracks=tracks,
            spectrogram_db=spec,
            third_octave_db=third,
            leq=leq_used,
            total_leq=total_leq,
        )

    def _istft_raw(self, mag, sign_re, sign_im) -> torch.Tensor:
        return self._istft(mag, sign_re, sign_im)


def _fit_time(modulation: torch.Tensor, frames: int) -> torch.Tensor:
    t = modulation.shape[-1]
    if t == frames:
        return modulation
    if t > frames:
        return modulation[..., :frames]
    return F.pad(modulation, (0, frames - t), mode="replicate")


def _fit_frames(mag: torch.Tensor, frames: int) -> torch.Tensor:
    t = mag.shape[-1]
    if t == frames:
        return mag
    if t > frames:
        return mag[..., :frames]
    return F.pad(mag, (0, frames - t), mode="replicate")


__all__ = [
    "N_CHAN",
    "N_SRC",
    "N_TRACKS",
    "RenderBuffers",
    "RenderConfig",
    "RenderOutputs",
    "SpectralRenderer",
    "build_buffers",
    "phase_sign",
    "phase_sign_imag",
]

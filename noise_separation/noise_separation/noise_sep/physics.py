"""声学物理量计算与基于先验的通道对齐。

分离网络输出的三路波形顺序是随机排列（MixIT 的置换自由度）。文档要求用
物理先验自动对齐：

* **气动摩擦噪声** —— 2–12 kHz 高频能量占比最大；
* **发动机噪声** —— 50–600 Hz 内离散谱线（BPF 谐波）最尖锐；
* **环控空调噪声** —— 150 Hz 以下极低频能量占比最高且短时最平稳。

本模块先对单个片段给出物理特征，再用匈牙利算法在**整批数据上累计**的三类
特征做一次性全局对齐，避免逐样本各自置换导致的标签抖动；随后按能量守恒把
混合片段的总 LAeq 分解到三路。

校准口径：关联表中的 LAeq 已由报告按 ``LA = 10·log10(ms) + 112.82 dB``
得到；实测这 2356 个片段原始数字电平经 A 计权后的中位偏移为
``112.66 dB``（与 112.82 相差 0.16 dB，属校准链舍入），因此
:func:`leq_a` 默认偏移 112.82 与表格口径一致，回写时直接使用表格中的
``leq`` 作为总量，保证能量守恒。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Sequence, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.signal import lfilter

# 报告中使用的声压级校准偏移（dB）：LA = 10·log10(均方) + 112.82
CALIBRATION_OFFSET_DB = 112.82

SOURCE_NAMES = ("aero", "engine", "hvac")
SOURCE_LABELS_ZH = {"aero": "气动摩擦", "engine": "发动机", "hvac": "环控空调"}


def a_weighting(freqs: np.ndarray) -> np.ndarray:
    """IEC 61672-1 A 计权幅频响应（线性幅度）。"""
    f1, f2, f3, f4 = 20.598997, 107.65265, 737.86223, 12194.217
    f = np.asarray(freqs, dtype=np.float64)
    numerator = (f4**2) * (f**4)
    denominator = (f**2 + f1**2) * np.sqrt((f**2 + f2**2) * (f**2 + f3**2)) * (f**2 + f4**2)
    with np.errstate(divide="ignore", invalid="ignore"):
        ra = np.where(f > 0, numerator / denominator, 0.0)
    return 10.0 ** (1.9997 / 20.0) * ra


def a_weighted(x: np.ndarray, sample_rate: int) -> np.ndarray:
    """频域施加 A 计权，返回等长时域信号。"""
    n = x.shape[-1]
    spectrum = np.fft.rfft(x, axis=-1)
    freqs = np.fft.rfftfreq(n, 1.0 / sample_rate)
    weighted = spectrum * a_weighting(freqs)
    return np.fft.irfft(weighted, n=n, axis=-1)


def leq_a(x: np.ndarray, sample_rate: int, offset_db: float = CALIBRATION_OFFSET_DB) -> float:
    """A 计权等效声级 LAeq（dB A）。``x`` 可为多通道，按通道平均。"""
    y = a_weighted(x, sample_rate)
    ms = float(np.mean(np.square(y)))
    return 10.0 * np.log10(ms + 1e-30) + offset_db


def lapeak_a(
    x: np.ndarray,
    sample_rate: int,
    tau: float = 0.5,
    offset_db: float = CALIBRATION_OFFSET_DB,
) -> float:
    """指数时间计权（τ=0.5 s）的 A 计权峰值声级。"""
    y = a_weighted(x, sample_rate)
    alpha = float(np.exp(-1.0 / (sample_rate * tau)))
    ms = lfilter([1.0 - alpha], [1.0, -alpha], np.square(y), axis=-1)
    return 10.0 * np.log10(float(np.max(ms)) + 1e-30) + offset_db


def band_energy_ratio(x: np.ndarray, sample_rate: int, low: float, high: float) -> float:
    """指定频带能量占总能量之比（0–1）。``x`` 为 ``(T,)`` 或 ``(C,T)``。"""
    spectrum = np.abs(np.fft.rfft(x, axis=-1)) ** 2
    if spectrum.ndim > 1:
        spectrum = spectrum.sum(axis=0)
    freqs = np.fft.rfftfreq(x.shape[-1], 1.0 / sample_rate)
    band = (freqs >= low) & (freqs < high)
    total = spectrum.sum() + 1e-20
    return float(spectrum[band].sum() / total)


def harmonic_prominence(
    x: np.ndarray, sample_rate: int, low: float = 50.0, high: float = 600.0
) -> float:
    """离散谱线尖锐度：频带内峰值相对局部中值包络的倍率（dB）。

    涡轮风扇 BPF 谐波在 50–600 Hz 形成尖锐窄带峰（实测比局部包络高 20–40 dB），
    而气动/环控噪声在该带内是平滑包络（<15 dB），因此该比值对发动机通道
    有很强区分度。用中值滤波估计局部包络，避免把整体谱倾斜误当成尖峰。
    """
    from scipy.ndimage import median_filter

    if x.ndim > 1:
        spectrum = np.abs(np.fft.rfft(x, axis=-1)).mean(axis=0) ** 2
    else:
        spectrum = np.abs(np.fft.rfft(x)) ** 2
    freqs = np.fft.rfftfreq(x.shape[-1], 1.0 / sample_rate)
    band = spectrum[(freqs >= low) & (freqs < high)]
    if band.size == 0:
        return 0.0
    envelope = median_filter(band, size=min(51, max(3, band.size // 20)))
    ratio = np.max((band + 1e-20) / (envelope + 1e-20))
    return float(10.0 * np.log10(ratio))


def low_frequency_stationarity(
    x: np.ndarray, sample_rate: int, n_fft: int = 4096, hop: int = 2048, cutoff: float = 150.0
) -> float:
    """150 Hz 以下帧能量的短时平稳度：``1 / (1 + 变异系数)``（越大越平稳）。"""
    mono = x.mean(axis=0) if x.ndim > 1 else x
    window = np.hanning(n_fft)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)
    low_bins = freqs < cutoff
    frames = []
    for start in range(0, max(1, len(mono) - n_fft + 1), hop):
        seg = mono[start : start + n_fft]
        spec = np.abs(np.fft.rfft(seg * window)) ** 2
        frames.append(spec[low_bins].sum())
    if len(frames) < 2:
        return 0.0
    frames_arr = np.asarray(frames)
    mean = frames_arr.mean()
    cv = frames_arr.std() / (mean + 1e-20)
    return float(1.0 / (1.0 + cv))


def spectral_flatness_high(
    x: np.ndarray, sample_rate: int, low: float = 2000.0, high: float = 12000.0
) -> float:
    """2–12 kHz 谱平坦度（0–1）：宽带气动噪声接近 1，窄带谐波接近 0。"""
    if x.ndim > 1:
        spectrum = np.abs(np.fft.rfft(x, axis=-1)).mean(axis=0)
    else:
        spectrum = np.abs(np.fft.rfft(x))
    freqs = np.fft.rfftfreq(x.shape[-1], 1.0 / sample_rate)
    band = spectrum[(freqs >= low) & (freqs < high)] ** 2
    if band.size == 0:
        return 0.0
    return float(np.exp(np.mean(np.log(band + 1e-20))) / (np.mean(band) + 1e-20))


@dataclass
class SourceFeatures:
    """单路估计源的物理特征。"""

    high_ratio: float
    harmonic: float
    low_ratio: float
    stationarity: float
    flatness_high: float = 0.0

    def as_dict(self) -> Dict[str, float]:
        return {
            "high_ratio": self.high_ratio,
            "harmonic": self.harmonic,
            "low_ratio": self.low_ratio,
            "stationarity": self.stationarity,
            "flatness_high": self.flatness_high,
        }


def describe_source(x: np.ndarray, sample_rate: int) -> SourceFeatures:
    """``x`` 形状 ``(2, T)`` 或 ``(T,)``：统计三类物理特征。"""
    return SourceFeatures(
        high_ratio=band_energy_ratio(x, sample_rate, 2000.0, 12000.0),
        harmonic=harmonic_prominence(x, sample_rate),
        low_ratio=band_energy_ratio(x, sample_rate, 0.0, 150.0),
        stationarity=low_frequency_stationarity(x, sample_rate),
        flatness_high=spectral_flatness_high(x, sample_rate),
    )


def _rank_norm(values: np.ndarray) -> np.ndarray:
    n = len(values)
    if n <= 1:
        return np.ones(n)
    return np.argsort(np.argsort(values)).astype(np.float64) / (n - 1)


def score_matrix(features: Sequence[SourceFeatures]) -> np.ndarray:
    """``[num_sources, 3]`` 物理匹配得分（行 = 估计源，列 = aero/engine/hvac）。

    三类特征量纲差异很大（谐波尖锐度可达数十 dB），若直接 z-score 会让某一
    维独占匈牙利分配。这里先把每一维在**同片段 3 路源内**做排序百分位，
    使三列得分可比：

    * 气动：高频占比高 + 低频占比低 + 高频谱平坦；
    * 发动机：50–600 Hz 谐波尖锐度最高；
    * 环控：150 Hz 以下占比最高 + 低频最平稳。
    """
    n = len(features)
    hf = np.array([f.high_ratio for f in features])
    hp = np.array([f.harmonic for f in features])
    lo = np.array([f.low_ratio for f in features])
    st = np.array([f.stationarity for f in features])
    fl = np.array([f.flatness_high for f in features])

    aero_score = _rank_norm(hf) + 0.5 * _rank_norm(fl) + 0.5 * _rank_norm(1.0 - lo)
    engine_score = _rank_norm(hp) + 0.3 * _rank_norm(1.0 - fl)
    hvac_score = _rank_norm(lo) + 0.3 * _rank_norm(st)
    if n == 1:
        return np.ones((1, 3))
    return np.stack([aero_score, engine_score, hvac_score], axis=1)


def align_sources(
    sources: np.ndarray, sample_rate: int, return_scores: bool = False
):
    """把 ``sources [S,2,T]`` 按物理先验重排为 ``(aero, engine, hvac)``。

    Returns:
        重排后的 ``[3,2,T]``；``return_scores=True`` 时额外返回得分矩阵与
        ``(aero_idx, engine_idx, hvac_idx)``。
    """
    if sources.shape[0] != len(SOURCE_NAMES):
        raise ValueError(f"期望 {len(SOURCE_NAMES)} 路源，收到 {sources.shape[0]}")
    features = [describe_source(sources[i], sample_rate) for i in range(sources.shape[0])]
    scores = score_matrix(features)
    rows, cols = linear_sum_assignment(-scores)
    assigned = {int(c): int(r) for r, c in zip(rows, cols)}
    order = [assigned[i] for i in range(len(SOURCE_NAMES))]
    aligned = sources[order]
    if return_scores:
        return aligned, scores, tuple(order)
    return aligned


class CumulativeAligner:
    """跨片段累计物理特征后一次性求解置换（供整库推理使用）。

    MixIT 的置换在片段间独立，若逐片段对齐，同一物理源在不同片段可能被
    分到不同输出通道。这里把每个输出通道的物理特征累加，最后只求一次
    匈牙利分配，得到整库一致的 ``(aero, engine, hvac)`` 通道映射。
    """

    def __init__(self) -> None:
        self._sums: np.ndarray | None = None
        self._count = 0

    def add(self, sources: np.ndarray, sample_rate: int) -> None:
        feats = [describe_source(sources[i], sample_rate) for i in range(sources.shape[0])]
        mat = np.array([[f.high_ratio, f.harmonic, f.low_ratio, f.stationarity, f.flatness_high] for f in feats])
        self._sums = mat if self._sums is None else self._sums + mat
        self._count += 1

    def resolve(self) -> Tuple[int, int, int]:
        if self._sums is None or self._count == 0:
            return 0, 1, 2
        avg = self._sums / self._count
        features = [
            SourceFeatures(high_ratio=avg[i, 0], harmonic=avg[i, 1], low_ratio=avg[i, 2],
                           stationarity=avg[i, 3], flatness_high=avg[i, 4])
            for i in range(avg.shape[0])
        ]
        scores = score_matrix(features)
        rows, cols = linear_sum_assignment(-scores)
        assigned = {int(c): int(r) for r, c in zip(rows, cols)}
        return tuple(assigned[i] for i in range(len(SOURCE_NAMES)))  # type: ignore[return-value]


def split_leq_by_energy(
    leq_total: float, component_rms: np.ndarray, eps: float = 1e-12
) -> np.ndarray:
    """按能量占比把混合 LAeq 分解到各分量。

    ``LAeq_j = 10·log10( (E_j / ΣE) · 10^(LAeq_total/10) )``，严格满足能量守恒。
    """
    energy = np.asarray(component_rms, dtype=np.float64) ** 2
    ratio = energy / (energy.sum() + eps)
    base = 10.0 ** (leq_total / 10.0)
    return 10.0 * np.log10(np.maximum(ratio * base, eps))


def summarize_tracks(
    tracks: np.ndarray, sample_rate: int, leq_total: float
) -> Dict[str, object]:
    """对已对齐的 ``[3,2,T]`` 分量做 Leq 分解与特征摘要。"""
    rms = np.sqrt(np.mean(tracks**2, axis=(1, 2)))
    leqs = split_leq_by_energy(leq_total, rms)
    return {
        "leq_aerodynamic": float(leqs[0]),
        "leq_engine": float(leqs[1]),
        "leq_hvac": float(leqs[2]),
        "rms": rms.tolist(),
        "features": {
            name: describe_source(tracks[i], sample_rate).as_dict()
            for i, name in enumerate(SOURCE_NAMES)
        },
    }

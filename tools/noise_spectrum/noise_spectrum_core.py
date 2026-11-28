#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驾驶舱噪声音频片段频谱分析 —— 信号处理核心（纯 numpy / scipy，无 matplotlib 依赖）。

算法口径与《驾驶舱噪声频谱分析与飞行参数对齐分析报告-20260923.docx》一致：

1. A 计权滤波（IEC 61672-1）
   - 模拟 A 计权传递函数（四个极点频率 20.6 / 107.7 / 737.9 / 12194 Hz）；
   - 双线性变换（scipy.signal.bilinear_zpk）离散化，1000 Hz 处增益归一化为 0 dB；
   - 以第二阶节（SOS）形式级联，数值稳定（直接 form 在 65536 Hz 下不稳定）。

2. A 计权声压级时间历程 LA(t)
   - 对 A 计权信号求瞬时均方，再作一阶指数低通（时间计权 τ = 0.5 s），
     τ 介于声级计「快档」0.125 s 与「慢档」1 s 之间，与报告一致；
   - LA(dB) = 10·log10(均方) + calOffset，calOffset = 112.82 dB（把数字满刻度 ±1.0
     折算为绝对声压级，由传感器灵敏度标定确定）；
   - 前 2 s 的滤波器启动瞬态被剔除，避免误判 LAmin。
   - 输出时间轴步长 0.1 s（5 s 片段约 50 点），曲线形状不受影响。

3. LAmax 时刻频谱
   - LAmax 时刻截取 0.5 s 信号窗（片段 5 s / 44.1 kHz → 22050 点；源 wav 65536 Hz → 32768 点）；
   - 1/3 倍频程谱：矩形窗 FFT，频带内能量求和（Parseval 守恒），
     20 Hz ~ 20 kHz 共 31 个标准中心频率（20、25、31.5 … 16000、20000 Hz）；
   - 窄带 FFT 谱：汉宁窗 + 相干增益归一化，频率分辨率 2 Hz 的逐频点谱。
   两条谱都先对 A 计权后的信号求取（即 A 计权声压级谱）。

注：本模块只做数值计算；绘图在 plot_noise_clip.py（matplotlib）。
这样在没有 matplotlib 的机器上也能直接用 CLI 输出 LAmax / 总声级等数值做校验。
"""
from __future__ import annotations

import wave
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import bilinear_zpk, lfilter, sosfilt, zpk2sos

# ----------------------------------------------------------------------------
# 常量（与报告一致）
# ----------------------------------------------------------------------------
CAL_OFFSET_DB = 112.82        # 数字满刻度 ±1.0 → 绝对声压级 dB
TIME_CONSTANT_S = 0.5         # 指数时间计权 τ
SKIP_HEAD_S = 2.0             # 剔除滤波器启动瞬态
LA_STEP_S = 0.1               # LA(t) 输出步长
SPECTRUM_WIN_S = 0.5          # LAmax 时刻分析窗长
NARROWBAND_DF_HZ = 2.0        # 窄带 FFT 谱频率分辨率

# 31 个标准 1/3 倍频程中心频率（20 Hz ~ 20 kHz，ISO 266 优先数）
THIRD_OCTAVE_CENTERS: Tuple[float, ...] = (
    20.0, 25.0, 31.5, 40.0, 50.0, 63.0, 80.0, 100.0, 125.0, 160.0, 200.0,
    250.0, 315.0, 400.0, 500.0, 630.0, 800.0, 1000.0, 1250.0, 1600.0, 2000.0,
    2500.0, 3150.0, 4000.0, 5000.0, 6300.0, 8000.0, 10000.0, 12500.0, 16000.0,
    20000.0,
)

# A 计权模拟极点频率（Hz）
_A_F1, _A_F2, _A_F3, _A_F4 = 20.598997, 107.65265, 737.86223, 12194.217


# ----------------------------------------------------------------------------
# WAV 读取（16/24/32-bit PCM → float64 [-1, 1)）
# ----------------------------------------------------------------------------
@dataclass
class WavData:
    samples: np.ndarray      # float64，[-1, 1)
    fs: int                  # 采样率 Hz
    path: str

    @property
    def duration(self) -> float:
        return len(self.samples) / float(self.fs)


def read_wav(path: str) -> WavData:
    """读取单声道 PCM wav（16-bit 最常用；兼容 24-bit / 32-bit）。

    驾驶舱噪声源文件为 65536 Hz / 24-bit / mono；noise_clips 片段为 44100 Hz / 16-bit / mono。
    """
    with wave.open(path, 'rb') as wr:
        nch = wr.getnchannels()
        width = wr.getsampwidth()
        fs = wr.getframerate()
        nframes = wr.getnframes()
        raw = wr.readframes(nframes)
    if nch != 1:
        raise ValueError(f"{path}: 期望单声道，实际 {nch} 声道（多声道请先分轨）")

    if width == 2:
        x = np.frombuffer(raw, dtype='<i2').astype(np.float64) / float(1 << 15)
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = (v ^ (1 << 23)) - (1 << 23)          # 24 位补码
        x = v.astype(np.float64) / float(1 << 23)
    elif width == 4:
        x = np.frombuffer(raw, dtype='<i4').astype(np.float64) / float(1 << 31)
    else:
        raise ValueError(f"{path}: 不支持的量化位数 {width * 8} bit")
    return WavData(x, fs, path)


# ----------------------------------------------------------------------------
# A 计权
# ----------------------------------------------------------------------------
def a_weighting_sos(fs: int) -> np.ndarray:
    """IEC 61672-1 A 计权数字滤波器（SOS 级联，1000 Hz 归一化到 0 dB）。"""
    w1, w2, w3, w4 = (2.0 * np.pi * f for f in (_A_F1, _A_F2, _A_F3, _A_F4))
    # H(s) ∝ s^4 / [(s+w1)^2 (s+w2)(s+w3)(s+w4)^2]
    poles = np.array([-w1, -w1, -w2, -w3, -w4, -w4])
    zeros = np.zeros(4)
    z, p, k = bilinear_zpk(zeros, poles, 1.0, fs)
    sos = zpk2sos(z, p, k)
    # 1000 Hz 处归一化：只缩放第一个二阶节的分子即可保持整体结构
    w0 = 2.0 * np.pi * 1000.0 / fs
    zf = np.exp(-1j * w0)
    h = 1.0
    for s in sos:
        b = s[:3]
        a = np.array([1.0, s[4], s[5]])
        h *= np.polyval(b, zf) / np.polyval(a, zf)
    sos = sos.copy()
    sos[0, :3] = sos[0, :3] / abs(h)
    return sos


def a_weight(x: np.ndarray, fs: int) -> np.ndarray:
    """对信号作 A 计权滤波。"""
    return sosfilt(a_weighting_sos(fs), x)


# ----------------------------------------------------------------------------
# A 计权声压级时间历程 LA(t)
# ----------------------------------------------------------------------------
@dataclass
class TimeHistory:
    t: np.ndarray            # 时间轴（s，相对片段起点）
    la: np.ndarray           # A 计权声压级（dB A）
    fs: int
    la_max: float            # LAmax（dB A）
    t_max: float             # LAmax 出现时刻（s）
    la_min: float            # LAmin（dB A，剔除前 2 s 启动瞬态）
    leq: float               # 片段等效连续 A 计权声级 Leq（dB A）


def time_history(x: np.ndarray, fs: int, at, step_s: float = LA_STEP_S) -> TimeHistory:
    """指数时间计权（τ=0.5 s）求 A 计权声压级时间历程。

    at 为已 A 计权信号（避免重复滤波）；若传入未计权信号请先调用 a_weight()。
    实现：LA 的指数平均用一阶 IIR  y[n] = α·y[n-1] + (1−α)·p[n]，
         α = exp(−1/(fs·τ))，p[n] 为 A 计权信号瞬时均方。
    先降采样到 step_s 网格再求 LAmax：τ=0.5 s 远大于 0.1 s，峰值位置与数值误差 < 0.01 dB。
    """
    tau = TIME_CONSTANT_S
    alpha = float(np.exp(-1.0 / (fs * tau)))
    p = at * at
    y = lfilter([1.0 - alpha], [1.0, -alpha], p, zi=[alpha * p[0]])[0]
    y = np.maximum(y, 1e-30)

    # 先在完整采样率上取 LAmax（峰值处若恰好落在 0.1 s 网格间隙，抽点会漏掉尖峰，
    # 例如 600 s 母带 LAmax 会从 92.99 掉到 92.70 dB，与报告校验值不符）
    skip_n = min(int(round(SKIP_HEAD_S * fs)), len(y) - 1)
    idx_full = int(np.argmax(y[skip_n:])) + skip_n
    la_max = 10.0 * np.log10(y[idx_full]) + CAL_OFFSET_DB
    t_max = idx_full / float(fs)
    la_min = 10.0 * np.log10(np.min(y[skip_n:])) + CAL_OFFSET_DB

    # 绘图/展示用曲线：按 step_s 取网格内最大值（保持峰值包络），时间轴 0.1 s
    hop = max(1, int(round(step_s * fs)))
    n = (len(y) // hop) * hop
    y_plot = y[:n].reshape(-1, hop).max(axis=1) if n else y
    la = 10.0 * np.log10(y_plot) + CAL_OFFSET_DB
    t = np.arange(len(la)) * (hop / float(fs))

    skip = min(int(round(SKIP_HEAD_S / step_s)), max(0, len(la) - 1))
    la_valid = la[skip:] if len(la[skip:]) else la
    leq = 10.0 * np.log10(np.mean(np.power(10.0, la_valid / 10.0)))
    return TimeHistory(
        t=t, la=la, fs=fs,
        la_max=float(la_max), t_max=float(t_max),
        la_min=float(la_min), leq=float(leq),
    )


# ----------------------------------------------------------------------------
# LAmax 时刻的 0.5 s 分析窗
# ----------------------------------------------------------------------------
def lamax_window(x: np.ndarray, fs: int, t_center_s: float,
                 win_s: float = SPECTRUM_WIN_S) -> Tuple[np.ndarray, int]:
    """以 LAmax 时刻为中心截取 0.5 s 分析窗（越界时向片段内平移，长度不变）。"""
    n = int(round(win_s * fs))
    start = int(round(t_center_s * fs)) - n // 2
    start = max(0, min(start, len(x) - n))
    return x[start:start + n], start


# ----------------------------------------------------------------------------
# 1/3 倍频程 A 计权声压级谱
# ----------------------------------------------------------------------------
def third_octave_band_edges(centers=THIRD_OCTAVE_CENTERS) -> Tuple[np.ndarray, np.ndarray]:
    """1/3 倍频程频带上下限：f_low = fc / 2^(1/6)，f_high = fc · 2^(1/6)。"""
    fc = np.asarray(centers)
    return fc / 2.0 ** (1.0 / 6.0), fc * 2.0 ** (1.0 / 6.0)


def third_octave_spectrum(x_win: np.ndarray, fs: int,
                          centers=THIRD_OCTAVE_CENTERS) -> Tuple[np.ndarray, np.ndarray]:
    """矩形窗 FFT + 频带内能量求和（Parseval），返回各频带 A 计权声压级（dB A）。

    x_win 必须是已 A 计权信号（即 A 计权声压级谱）。返回 (centers, levels)。
    """
    n = len(x_win)
    X = np.fft.rfft(x_win)                       # 矩形窗：不加窗
    df = fs / float(n)
    f = np.arange(len(X)) * df
    # 均方 = (1/N²)·Σ|X|²（单边谱 ×2，DC/Nyquist 除外）
    power = (np.abs(X) ** 2) / float(n) ** 2
    if n % 2 == 0:
        power[1:-1] *= 2.0
    else:
        power[1:] *= 2.0

    lo, hi = third_octave_band_edges(centers)
    levels = np.full(len(centers), -np.inf)
    for i, (a, b) in enumerate(zip(lo, hi)):
        # 频带按 [a, b) 半开区间取 bin（相邻频带不重复计能量）
        m = (f >= a) & (f < b)
        if not np.any(m):
            # 低频带在 2 Hz 分辨率下可能不足 1 个 bin，退化为最近 bin
            m = np.array([int(np.argmin(np.abs(f - (a + b) / 2.0)))])
        e = float(np.sum(power[m]))
        levels[i] = 10.0 * np.log10(e) + CAL_OFFSET_DB if e > 0 else -np.inf
    return np.asarray(centers, dtype=float), levels


# ----------------------------------------------------------------------------
# LAmax 时刻的窄带 FFT A 计权声压级谱
# ----------------------------------------------------------------------------
def narrowband_spectrum(x_win: np.ndarray, fs: int,
                        df_target: float = NARROWBAND_DF_HZ,
                        f_min: float = 10.0, f_max: Optional[float] = None
                        ) -> Tuple[np.ndarray, np.ndarray]:
    """汉宁窗 FFT + 相干增益归一化，返回频率分辨率 ≈ df_target 的逐频点 A 计权声压级谱。

    - 汉宁窗相干增益 U = 0.5（窗均值），均方按 Σ|X|² / (Σw)² 归一化（Parseval 口径）；
    - 若片段采样率下 0.5 s 窗给出 df > df_target（如 44.1 kHz → 2 s 窗才够 0.5 Hz），
      则零填充到 N = fs / df_target，使频率轴分辨率固定为 2 Hz（谱包络不变）。
    - 返回 (f, level)，仅包含 [f_min, f_max] 内的频点，f_max 默认 fs/2。
    """
    x_win = x_win - np.mean(x_win)                # 去直流，避免 0 Hz 泄漏抬高低频
    n0 = len(x_win)
    n = max(n0, int(round(fs / df_target)))
    w = np.hanning(n0)
    xw = np.zeros(n)
    xw[:n0] = x_win * w
    X = np.fft.rfft(xw)
    # 功率谱归一化：equivalent noise bandwidth 用 Σw² 与 (Σw)² 处理相干增益
    scale = 2.0 / (np.sum(w) ** 2)
    power = (np.abs(X) ** 2) * scale
    power[0] *= 0.5                                # DC 不翻倍
    if n % 2 == 0:
        power[-1] *= 0.5                           # Nyquist 不翻倍
    level = 10.0 * np.log10(np.maximum(power, 1e-30)) + CAL_OFFSET_DB
    f = np.fft.rfftfreq(n, d=1.0 / fs)
    f_max = fs / 2.0 if f_max is None else min(f_max, fs / 2.0)
    m = (f >= f_min) & (f <= f_max)
    return f[m], level[m]


# ----------------------------------------------------------------------------
# 一次性分析入口
# ----------------------------------------------------------------------------
@dataclass
class ClipAnalysis:
    wav: WavData
    th: TimeHistory
    lamax_time_s: float
    win_start_s: float
    th_oct_centers: np.ndarray
    th_oct_levels: np.ndarray
    nb_freqs: np.ndarray
    nb_levels: np.ndarray

    @property
    def overall_level(self) -> float:
        """分析窗内 A 计权总声级（由 1/3 倍频程谱能量求和）。"""
        return float(10.0 * np.log10(np.sum(np.power(10.0, self.th_oct_levels / 10.0))))


def analyze_clip(path: str, f_max_narrowband: Optional[float] = 10000.0) -> ClipAnalysis:
    """对单个噪声音频片段 wav 完成全部分析。"""
    wav = read_wav(path)
    at = a_weight(wav.samples, wav.fs)
    th = time_history(wav.samples, wav.fs, at)

    win, start = lamax_window(at, wav.fs, th.t_max)
    fc, lv = third_octave_spectrum(win, wav.fs)
    f, lb = narrowband_spectrum(win, wav.fs, f_max=f_max_narrowband)

    return ClipAnalysis(
        wav=wav, th=th,
        lamax_time_s=th.t_max,
        win_start_s=start / float(wav.fs),
        th_oct_centers=fc, th_oct_levels=lv,
        nb_freqs=f, nb_levels=lb,
    )


def summary_dict(a: ClipAnalysis) -> Dict[str, object]:
    """数值摘要（供 --print / JSON 校验用）。"""
    return {
        'file': a.wav.path,
        'fs': a.wav.fs,
        'duration_s': round(a.wav.duration, 3),
        'LAmax': round(a.th.la_max, 2),
        'LAmax_time_s': round(a.lamax_time_s, 3),
        'LAmin': round(a.th.la_min, 2),
        'Leq': round(a.th.leq, 2),
        'spectrum_window_s': [round(a.win_start_s, 3),
                              round(a.win_start_s + SPECTRUM_WIN_S, 3)],
        'LAmax_overall_level': round(a.overall_level, 2),
    }


__all__: List[str] = [
    'CAL_OFFSET_DB', 'THIRD_OCTAVE_CENTERS', 'WavData', 'read_wav',
    'a_weighting_sos', 'a_weight', 'TimeHistory', 'time_history',
    'lamax_window', 'third_octave_spectrum', 'narrowband_spectrum',
    'ClipAnalysis', 'analyze_clip', 'summary_dict',
]

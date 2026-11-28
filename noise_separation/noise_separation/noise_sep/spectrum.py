"""音频频谱分析与 PNG 绘图（NumPy + Pillow，无需 matplotlib）。

对外提供两类图：

* **声谱图（spectrogram）** —— 5 s 双通道音频的时频能量热图；
* **A 计权 1/3 倍频程谱** —— 各频带 LAeq（dB(A)），用于核对“气动 / 发动机 /
  环控”三类噪声的频段分布。

同时返回原始数组（``SpectrumData``），部署端可写 NPZ 或在 API 中返回。
Pillow 在所有离线环境均可用（项目已用它生成噪声库频谱页），因此这里不依赖
matplotlib。
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .physics import CALIBRATION_OFFSET_DB, a_weighting

# 标准 1/3 倍频程中心频率（Hz）
THIRD_OCTAVE_CENTERS = np.asarray(
    [
        20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160,
        200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
        2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000,
    ],
    dtype=np.float64,
)

_BG = (18, 20, 28)
_FG = (225, 230, 240)
_MUTED = (150, 158, 175)
_GRID = (58, 64, 82)


@dataclass
class SpectrumData:
    frequencies: np.ndarray          # [F] STFT 频点 (Hz)
    times: np.ndarray                # [T] 帧时刻 (s)
    spectrogram_db: np.ndarray       # [F,T] 相对幅度 dB（最大值归一为 0）
    third_octave_centers: np.ndarray  # [B] Hz
    third_octave_db: np.ndarray      # [B] LAeq dB(A)


# --------------------------------------------------------------------------- #
#                              频谱计算                                        #
# --------------------------------------------------------------------------- #
def _mono(audio: np.ndarray) -> np.ndarray:
    x = np.asarray(audio, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=0)
    return x.reshape(-1)


def stft_magnitude(
    audio: np.ndarray, sample_rate: int, n_fft: int = 2048, hop_length: int = 512
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``[C,N]`` → ``(freqs [F], times [T], magnitude [F,T])``（center=True）。"""
    x = _mono(audio)
    if x.size < n_fft:
        x = np.pad(x, (0, n_fft - x.size))
    pad = n_fft // 2
    padded = np.pad(x, (pad, pad), mode="reflect")
    n_frames = 1 + (padded.size - n_fft) // hop_length
    shape = (n_frames, n_fft)
    strides = (padded.strides[0] * hop_length, padded.strides[0])
    frames = np.lib.stride_tricks.as_strided(padded, shape=shape, strides=strides)
    window = np.hanning(n_fft + 1)[:-1]
    spectrum = np.fft.rfft(frames * window, axis=-1)
    magnitude = np.abs(spectrum).T  # [F, T]
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sample_rate)
    times = np.arange(n_frames) * hop_length / float(sample_rate)
    return freqs, times, magnitude


def spectrogram_db(
    audio: np.ndarray, sample_rate: int, n_fft: int = 2048, hop_length: int = 512
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    freqs, times, magnitude = stft_magnitude(audio, sample_rate, n_fft, hop_length)
    db = 20.0 * np.log10(magnitude + 1e-12)
    db -= float(db.max())
    return freqs, times, np.clip(db, -100.0, 0.0)


def third_octave_spectrum(
    audio: np.ndarray,
    sample_rate: int,
    centers: np.ndarray = THIRD_OCTAVE_CENTERS,
    offset_db: float = CALIBRATION_OFFSET_DB,
) -> Tuple[np.ndarray, np.ndarray]:
    """A 计权 1/3 倍频程带声级（dB(A)），口径与 :func:`noise_sep.physics.leq_a` 一致。

    频带归属按「频点覆盖区间与各带的重叠比例」分配功率（与
    :func:`noise_sep.render_graph._third_octave_matrix` 完全一致）。65.536 kHz
    / n_fft=2048 下 Δf=32 Hz，若把频点整点归入某一带，20–100 Hz 带只剩
    1–3 个频点，与合成图（ONNX 图内频谱）对不上；重叠分配对连续白噪声有
    ``带功率 ∝ 带宽``，与合成端的图内口径严格一致。
    """
    x = _mono(audio)
    n = x.size
    if n == 0:
        raise ValueError("音频为空")
    spectrum = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sample_rate)
    power = (np.abs(spectrum) ** 2) * (a_weighting(freqs) ** 2)
    delta = 1.0 / (n / float(sample_rate))  # 频率分辨率 sr/n

    levels = np.empty(len(centers), dtype=np.float64)
    for i, center in enumerate(centers):
        low = center / 2.0 ** (1.0 / 6.0)
        high = center * 2.0 ** (1.0 / 6.0)
        edges_lo = freqs - delta / 2.0
        edges_hi = freqs + delta / 2.0
        edges_lo[0] = 0.0
        overlap = np.clip(np.minimum(edges_hi, high) - np.maximum(edges_lo, low), 0.0, None)
        weight = overlap / delta
        # 标准 1/3 倍频程只到 20 kHz；更高的频点（本配置下最多 12.3 kHz）不进
        # 任何带，否则 20 kHz 带的能量会被 20–32.8 kHz 的频点放大数倍。
        if weight.sum() <= 0.0:
            nearest = int(np.argmin(np.abs(freqs - center)))
            weight = np.zeros_like(freqs)
            weight[nearest] = 1.0
        # 单边谱：正频率乘 2；DC/Nyquist 不在 1/3 倍频程带内，忽略。
        mean_square = 2.0 * float((power * weight).sum()) / float(n) ** 2
        levels[i] = 10.0 * math.log10(mean_square + 1e-30) + offset_db
    finite = np.isfinite(levels)
    if np.any(finite):
        levels[~finite] = float(np.min(levels[finite])) - 20.0
    else:
        levels[:] = -60.0
    return centers.copy(), levels


def compute_spectra(
    audio: np.ndarray, sample_rate: int, *, n_fft: int = 2048, hop_length: int = 512
) -> SpectrumData:
    freqs, times, db = spectrogram_db(audio, sample_rate, n_fft, hop_length)
    centers, levels = third_octave_spectrum(audio, sample_rate)
    return SpectrumData(
        frequencies=freqs,
        times=times,
        spectrogram_db=db,
        third_octave_centers=centers,
        third_octave_db=levels,
    )


# --------------------------------------------------------------------------- #
#                              Pillow 绘图                                     #
# --------------------------------------------------------------------------- #
_COLOR_STOPS = np.asarray(
    [
        [0.00, 4, 4, 28],
        [0.15, 20, 40, 120],
        [0.35, 0, 120, 180],
        [0.55, 0, 180, 120],
        [0.72, 160, 210, 60],
        [0.86, 250, 200, 40],
        [1.00, 240, 60, 30],
    ],
    dtype=np.float64,
)


def _colormap(values: np.ndarray) -> np.ndarray:
    t = np.clip(np.asarray(values, dtype=np.float64), 0.0, 1.0)
    x = _COLOR_STOPS[:, 0]
    channels = [np.interp(t, x, _COLOR_STOPS[:, i]) for i in (1, 2, 3)]
    return np.stack(channels, axis=-1).astype(np.uint8)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover - 老版本 Pillow
        return ImageFont.load_default()


def _draw_text(draw, xy, text, *, size=14, fill=_FG, anchor="la"):
    try:
        draw.text(xy, text, fill=fill, font=_font(size), anchor=anchor)
    except TypeError:  # pragma: no cover
        draw.text(xy, text, fill=fill, font=_font(size))


def _nice_freq_ticks(max_freq: float):
    raw = np.linspace(0.0, max_freq, 9)
    step = 2000.0 if max_freq <= 32_768 else 4000.0
    ticks = np.arange(0.0, max_freq + 1.0, step)
    return ticks


def render_spectrogram_png(data: SpectrumData, sample_rate: int) -> bytes:
    """渲染声谱图 PNG 字节流。"""
    width, height = 1200, 700
    left, right, top, bottom = 120, 150, 78, 85
    plot_w = width - left - right
    plot_h = height - top - bottom

    normalized = (data.spectrogram_db + 80.0) / 80.0
    rgb = _colormap(normalized)
    rgb = np.flipud(rgb)  # 高频在上
    heatmap = Image.fromarray(rgb, mode="RGB").resize((plot_w, plot_h), Image.BILINEAR)

    canvas = Image.new("RGB", (width, height), _BG)
    draw = ImageDraw.Draw(canvas)
    canvas.paste(heatmap, (left, top))
    draw.rectangle([left, top, left + plot_w, top + plot_h], outline=_GRID, width=1)

    _draw_text(draw, (left, 26), "Cockpit noise spectrogram (channel mean)", size=22)
    _draw_text(
        draw,
        (left, 54),
        "STFT magnitude, normalized to peak; 80 dB display range",
        size=13,
        fill=_MUTED,
    )

    # --- X: time -----------------------------------------------------------
    duration = float(data.times[-1]) if data.times.size else 0.0
    for t in np.linspace(0.0, duration, 6):
        x = left + (t / duration if duration > 0 else 0.0) * plot_w
        draw.line([x, top + plot_h, x, top + plot_h + 6], fill=_MUTED, width=1)
        _draw_text(draw, (x, top + plot_h + 12), f"{t:.1f}", size=13, fill=_MUTED, anchor="ma")
    _draw_text(draw, (left + plot_w / 2, height - 30), "Time (s)", size=15, anchor="ma")

    # --- Y: frequency ------------------------------------------------------
    max_freq = sample_rate / 2.0
    for f in _nice_freq_ticks(max_freq):
        y = top + plot_h * (1.0 - f / max_freq)
        draw.line([left - 6, y, left, y], fill=_MUTED, width=1)
        label = f"{f / 1000:.0f}k" if f >= 1000 else "0"
        _draw_text(draw, (left - 12, y), label, size=13, fill=_MUTED, anchor="rm")
    _draw_text(draw, (10, top + plot_h / 2), "Frequency (Hz)", size=15, anchor="lm")

    # --- colorbar ----------------------------------------------------------
    bar_x = left + plot_w + 34
    bar_w = 22
    gradient = np.linspace(1.0, 0.0, plot_h)[:, None]
    bar_rgb = _colormap(np.repeat(gradient, bar_w, axis=1))
    canvas.paste(Image.fromarray(bar_rgb, mode="RGB"), (bar_x, top))
    draw.rectangle([bar_x, top, bar_x + bar_w, top + plot_h], outline=_GRID, width=1)
    for db_level in (0, -20, -40, -60, -80):
        # 色条顶端 = 0 dB（最亮），底端 = -80 dB（最暗）
        y = top + plot_h * (-db_level) / 80.0
        draw.line([bar_x + bar_w, y, bar_x + bar_w + 5, y], fill=_MUTED, width=1)
        _draw_text(draw, (bar_x + bar_w + 10, y), f"{db_level}", size=12, fill=_MUTED, anchor="lm")
    _draw_text(draw, (bar_x + bar_w / 2, top - 22), "dB", size=13, fill=_MUTED, anchor="ma")

    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()


def render_third_octave_png(data: SpectrumData, sample_rate: int) -> bytes:
    """渲染 A 计权 1/3 倍频程谱 PNG 字节流。"""
    del sample_rate  # 采样率只影响数据计算，绘图不再需要
    width, height = 1200, 700
    left, right, top, bottom = 120, 50, 88, 110
    plot_w = width - left - right
    plot_h = height - top - bottom

    centers = np.asarray(data.third_octave_centers, dtype=np.float64)
    levels = np.asarray(data.third_octave_db, dtype=np.float64)
    finite = np.isfinite(levels)
    if not np.any(finite):
        levels = np.full_like(levels, -60.0)
        finite = np.ones_like(levels, dtype=bool)
    low = 5.0 * math.floor((float(np.min(levels[finite])) - 3.0) / 5.0)
    high = 5.0 * math.ceil((float(np.max(levels[finite])) + 3.0) / 5.0)
    if high - low < 20.0:
        high = low + 20.0

    x_log = np.log10(centers)
    x_min, x_max = float(x_log.min()), float(x_log.max())

    def x_of(center: float) -> float:
        return left + (math.log10(center) - x_min) / (x_max - x_min) * plot_w

    def y_of(level: float) -> float:
        return top + plot_h * (1.0 - (level - low) / (high - low))

    canvas = Image.new("RGB", (width, height), _BG)
    draw = ImageDraw.Draw(canvas)
    _draw_text(draw, (left, 26), "A-weighted 1/3-octave band levels", size=22)
    _draw_text(
        draw,
        (left, 54),
        "Synthesized cabin noise, LAeq per band (dB(A))",
        size=13,
        fill=_MUTED,
    )

    # horizontal grid
    step = 10.0 if (high - low) <= 80 else 20.0
    level = low
    while level <= high + 1e-6:
        y = y_of(level)
        draw.line([left, y, left + plot_w, y], fill=_GRID, width=1)
        _draw_text(draw, (left - 12, y), f"{level:.0f}", size=13, fill=_MUTED, anchor="rm")
        level += step

    # bars
    bar_width = max(3.0, plot_w / len(centers) * 0.62)
    for center, level in zip(centers, levels):
        x = x_of(center)
        y = y_of(level)
        color = tuple(int(v) for v in _colormap(np.array([(level - low) / (high - low)])).reshape(3))
        draw.rectangle(
            [x - bar_width / 2, y, x + bar_width / 2, top + plot_h],
            fill=color,
            outline=color,
        )

    # x ticks at standard octave points
    for center in (20, 31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000):
        x = x_of(center)
        draw.line([x, top + plot_h, x, top + plot_h + 6], fill=_MUTED, width=1)
        label = f"{center / 1000:g}k" if center >= 1000 else f"{center:g}"
        _draw_text(draw, (x, top + plot_h + 12), label, size=12, fill=_MUTED, anchor="ma")

    draw.rectangle([left, top, left + plot_w, top + plot_h], outline=_GRID, width=1)
    _draw_text(draw, (left + plot_w / 2, height - 36), "1/3-octave center frequency (Hz)", size=15, anchor="ma")
    _draw_text(draw, (10, top + plot_h / 2), "Level (dB(A))", size=15, anchor="lm")

    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()


__all__ = [
    "THIRD_OCTAVE_CENTERS",
    "SpectrumData",
    "compute_spectra",
    "render_spectrogram_png",
    "render_third_octave_png",
    "spectrogram_db",
    "stft_magnitude",
    "third_octave_spectrum",
]

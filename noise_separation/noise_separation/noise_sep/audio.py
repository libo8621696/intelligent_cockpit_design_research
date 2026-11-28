"""WAV 音频读写。

原始 ``noise_clips`` 是每通道独立的 16 bit / 44.1 kHz 单声道 5 s 片段
（``recording_N_chX_segYYYY.wav``），而模型要求 24 bit / 65.536 kHz 双声道。
本模块只依赖标准库 ``wave`` 与 numpy/scipy，不依赖 soundfile/torchaudio，
以保证在离网 ARM 服务器上也能运行。
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

import numpy as np
from scipy.signal import resample_poly

SAMPLE_RATE = 65_536
DURATION_SEC = 5.0
NUM_SAMPLES = int(SAMPLE_RATE * DURATION_SEC)  # 327680
NUM_CHANNELS = 2


@dataclass(frozen=True)
class WavInfo:
    sample_rate: int
    channels: int
    sample_width: int
    num_frames: int

    @property
    def duration(self) -> float:
        return self.num_frames / self.sample_rate


def read_wav(path: str | Path, dtype: str = "float32") -> Tuple[np.ndarray, int]:
    """读取 PCM WAV，返回 ``(channels, samples)`` float 数组与采样率。

    支持 16/24/32 bit PCM。24 bit 按 ``2**23`` 归一化。
    """
    with wave.open(str(path), "rb") as fh:
        info = WavInfo(
            sample_rate=fh.getframerate(),
            channels=fh.getnchannels(),
            sample_width=fh.getsampwidth(),
            num_frames=fh.getnframes(),
        )
        raw = fh.readframes(info.num_frames)

    data = _pcm_to_float(raw, info.sample_width)
    data = data.reshape(-1, info.channels).T
    if dtype == "float32":
        data = data.astype(np.float32)
    return data, info.sample_rate


def wav_info(path: str | Path) -> WavInfo:
    with wave.open(str(path), "rb") as fh:
        return WavInfo(
            sample_rate=fh.getframerate(),
            channels=fh.getnchannels(),
            sample_width=fh.getsampwidth(),
            num_frames=fh.getnframes(),
        )


def _pcm_to_float(raw: bytes, sample_width: int) -> np.ndarray:
    if sample_width == 2:
        return np.frombuffer(raw, dtype="<i2").astype(np.float64) / 2.0**15
    if sample_width == 3:
        buf = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        # 小端 3 字节 → int32，再做符号扩展
        values = buf[:, 0] | (buf[:, 1] << 8) | (buf[:, 2] << 16)
        values = np.where(values & 0x800000, values - 0x1000000, values)
        return values.astype(np.float64) / 2.0**23
    if sample_width == 4:
        return np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2.0**31
    raise ValueError(f"不支持的量化位深: {sample_width * 8} bit")


def _float_to_pcm24(data: np.ndarray) -> bytes:
    """``(channels, samples)`` 浮点 → 24 bit little-endian interleaved PCM。"""
    clipped = np.clip(data.T, -1.0, 1.0)
    ints = np.round(clipped * (2.0**23 - 1)).astype("<i4")
    raw = np.ascontiguousarray(ints).view(np.uint8).reshape(-1, 4)
    return raw[:, :3].tobytes()


def write_wav(path: str | Path, data: np.ndarray, sample_rate: int) -> None:
    """写出 PCM_24 WAV，``data`` 形状为 ``(channels, samples)``。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    channels = 1 if data.ndim == 1 else data.shape[0]
    if channels not in (1, 2):
        raise ValueError(f"仅支持 1/2 通道，收到 {channels}")
    payload = _float_to_pcm24(data.reshape(1, -1) if data.ndim == 1 else data)
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(channels)
        fh.setsampwidth(3)
        fh.setframerate(sample_rate)
        fh.writeframes(payload)


def wav_bytes(data: np.ndarray, sample_rate: int) -> bytes:
    """``(channels, samples)`` float → 24 bit PCM WAV 字节流（内存中打包）。

    微服务用 ``StreamingResponse`` 直接广播该字节流，避免落盘 I/O。
    """
    channels = 1 if data.ndim == 1 else data.shape[0]
    if channels not in (1, 2):
        raise ValueError(f"仅支持 1/2 通道，收到 {channels}")
    payload = _float_to_pcm24(data.reshape(1, -1) if data.ndim == 1 else data)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as fh:
        fh.setnchannels(channels)
        fh.setsampwidth(3)
        fh.setframerate(sample_rate)
        fh.writeframes(payload)
    return buffer.getvalue()


def resample(
    data: np.ndarray, src_rate: int, dst_rate: int = SAMPLE_RATE
) -> np.ndarray:
    """多相滤波重采样（保频谱，抗混叠），输入 ``(channels, samples)``。"""
    if src_rate == dst_rate:
        return data.astype(np.float32)
    from math import gcd

    g = gcd(src_rate, dst_rate)
    return resample_poly(data, dst_rate // g, src_rate // g, axis=-1).astype(
        np.float32
    )


def fit_length(
    data: np.ndarray, num_samples: int = NUM_SAMPLES
) -> np.ndarray:
    """裁剪或补零到固定长度。"""
    if data.shape[-1] >= num_samples:
        return data[..., :num_samples]
    pad = num_samples - data.shape[-1]
    return np.pad(data, ((0, 0), (0, pad)))


def stereo_pair(ch1: np.ndarray, ch2: np.ndarray) -> np.ndarray:
    """把两路单声道拼成 ``(2, samples)`` 立体声。"""
    return np.stack([ch1, ch2], axis=0)[:, :NUM_SAMPLES]


def load_stereo(
    ch1_path: str | Path, ch2_path: str | Path, num_samples: int = NUM_SAMPLES
) -> np.ndarray:
    """读取 0.5 m 间距双麦克风片段并统一到 65.536 kHz / 固定长度。

    支持两种存盘方式：

    * **立体声文件**：``ch1_path`` 已是 2 通道，且 ``ch2_path`` 与它相同
      （或未提供）——直接取前两通道；
    * **分立单声道文件**：``ch1_path`` / ``ch2_path`` 各是一个麦克风的
      单声道文件——分别重采样后拼成 ``(2, N)``。

    立体声文件若多于 2 通道只取前两路；若只有 1 通道且未提供第二路，按文档
    要求**直接报错**（静默复制会破坏空间信息）。已是 65.536 kHz 时跳过重采样。
    """
    if ch2_path is None or Path(ch2_path) == Path(ch1_path):
        data, sr = read_wav(ch1_path)
        if data.shape[0] >= 2:
            stereo = data[:2]
            if sr != SAMPLE_RATE:
                stereo = resample(stereo, sr)
            return fit_length(stereo, num_samples).astype(np.float32)
        # 文档硬性要求：没有第二通道时必须报错，不能静默复制（会丢失 0.5 m
        # 阵列的空间信息，让 SCM 损失失去意义）。
        raise ValueError(
            f"音频为单通道且未提供第二通道: {ch1_path}。"
            "请先用 scripts/prepare_wavs.py 配对为双通道立体声。"
        )
    else:
        ch1, sr1 = read_wav(ch1_path)
        ch2, sr2 = read_wav(ch2_path)
        ch1, ch2 = ch1[0:1], ch2[0:1]
    if sr1 != SAMPLE_RATE:
        ch1 = resample(ch1, sr1)
    if sr2 != SAMPLE_RATE:
        ch2 = resample(ch2, sr2)
    ch1 = fit_length(ch1, num_samples)
    ch2 = fit_length(ch2, num_samples)
    return np.concatenate([ch1, ch2], axis=0).astype(np.float32)


def scale_by_dbfs(data: np.ndarray, target_dbfs: float) -> np.ndarray:
    """按 RMS 把信号缩放到给定 dBFS（24 bit 全幅 = 0 dBFS）。"""
    rms = float(np.sqrt(np.mean(np.square(data)))) + 1e-12
    current = 20.0 * np.log10(rms)
    gain = 10.0 ** ((target_dbfs - current) / 20.0)
    return (data * gain).astype(np.float32)

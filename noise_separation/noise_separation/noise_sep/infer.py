"""部署期推理：16 维参数 → 5 s / 65.536 kHz / 24 bit 双通道噪声。

文档 §「基于 SciPy 的脱机实时相位重构机制」的工程化实现：

1. 轻量合成器前向得到三路 ``template [3,2,F]``、``modulation [3,2,T]``、
   ``leq [3]``；
2. 生成双通道高斯白噪声基底，取其 STFT 的随机相位；
3. 幅度谱 ``|X| = template · modulation`` 与随机相位在复数域相乘；
4. 逆 STFT 恢复三路时域波形，并按预测 Leq 做物理电平标定；
5. 三路相加、峰值保护，写 24 bit PCM 立体声 WAV。

本模块不依赖 torchaudio / soundfile：STFT/ISTFT 用 NumPy 实现，WAV 读写用
标准库 ``wave``，因此可在地面站普通 CPU 上离线运行。ONNX Runtime 可用时
优先走静态图；否则自动回退到 PyTorch（结果一致，仅启动稍慢）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import torch

from .audio import write_wav, wav_bytes
from .config import resolve
from .database import FEATURE_KEYS
from .networks import LightweightNoiseSynthesizer
from .physics import a_weighting
from .stages import NUM_STAGES, STAGE_NAMES
from .text_to_audio import TEXT_INPUT_NAMES, TEXT_OUTPUT_NAMES

SOURCE_NAMES = ("aero", "engine", "hvac")


# --------------------------------------------------------------------------- #
#                        NumPy STFT / iSTFT（CPU 部署）                          #
# --------------------------------------------------------------------------- #
def _hann(n_fft: int) -> np.ndarray:
    """周期 Hann 窗（与 ``torch.hann_window(periodic=True)`` 一致）。"""
    return np.hanning(n_fft + 1)[:-1].astype(np.float32)


def _frame(x: np.ndarray, n_fft: int, hop: int, center: bool = True):
    """``[C,N]`` → ``(frames [C,T,n_fft], pad, length)``。"""
    x = np.atleast_2d(x)
    length = x.shape[-1]
    pad = n_fft // 2 if center else 0
    if pad:
        x = np.pad(x, ((0, 0), (pad, pad)), mode="reflect")
    n_frames = 1 + (x.shape[-1] - n_fft) // hop
    shape = (x.shape[0], n_frames, n_fft)
    strides = (x.strides[0], x.strides[1] * hop, x.strides[1])
    frames = np.lib.stride_tricks.as_strided(x, shape=shape, strides=strides)
    return frames.copy(), pad, length


def stft_numpy(x: np.ndarray, n_fft: int = 2048, hop_length: int = 512) -> np.ndarray:
    """``[C,N]`` → 复数谱 ``[C,F,T]``（center=True，帧数 1+N//hop）。"""
    frames, _, _ = _frame(x, n_fft, hop_length, center=True)
    window = _hann(n_fft)
    # rfft 作用在帧内时间轴 → [C,T,F]；统一转成 [C,F,T]，与 torch.stft 一致
    return np.fft.rfft(frames * window, n=n_fft, axis=-1).transpose(0, 2, 1).astype(np.complex64)


def istft_numpy(spec: np.ndarray, n_fft: int, hop_length: int, length: int) -> np.ndarray:
    """复数谱 ``[C,F,T]`` → ``[C,length]``（加权 overlap-add 精确重构）。

    逐帧 Python 循环在 641 帧 × 6 通道下要 0.8 s；这里利用 ``hop`` 整除关系
    把 overlap-add 改写成「每 hop 一段的整块相加」（最多 4 段），全程向量化。
    """
    spec = np.atleast_3d(spec)
    channels, _, n_frames = spec.shape
    window = _hann(n_fft)
    frames = np.fft.irfft(
        spec.transpose(0, 2, 1), n=n_fft, axis=-1
    ).astype(np.float32) * window  # [C,T,N]
    total = n_frames * hop_length + n_fft
    out = np.zeros((channels, total), dtype=np.float32)
    norm = np.zeros(total, dtype=np.float32)
    win_sq = window**2
    for off in range(0, n_fft, hop_length):
        span = min(hop_length, n_fft - off)
        view = out[:, off : off + n_frames * hop_length].reshape(
            channels, n_frames, hop_length
        )
        view[:, :, :span] += frames[:, :, off : off + span]
        norm[off : off + n_frames * hop_length].reshape(n_frames, hop_length)[
            :, :span
        ] += win_sq[off : off + span]
    out /= np.maximum(norm, 1e-8)
    # center=True 时前后各补了 n_fft//2，重构后要裁掉这段
    pad = n_fft // 2
    return out[:, pad : pad + length]


# --------------------------------------------------------------------------- #
#                               合成引擎                                        #
# --------------------------------------------------------------------------- #
@dataclass
class SynthesisResult:
    audio: np.ndarray            # [2,N] float32
    tracks: np.ndarray           # [3,2,N] float32
    template: np.ndarray         # [3,2,F]
    modulation: np.ndarray       # [3,2,T]
    leq: np.ndarray              # [3] 预测分量 Leq
    total_leq: float             # 合成混合物的实测 LAeq
    elapsed_ms: float

    def to_wav_bytes(self, sample_rate: int) -> bytes:
        return wav_bytes(self.audio, sample_rate)


class SynthesisEngine:
    """PyTorch 合成引擎（训练权重 → 波形）。"""

    def __init__(
        self,
        checkpoint: str | Path,
        *,
        device: str | torch.device = "cpu",
        normalizer: str | Path | None = None,
        num_threads: int = 1,
    ):
        # 单条 16 维输入的前向很小，PyTorch 默认多线程的调度开销反而占主导
        # （实测 8 线程 103 ms → 1 线程 43 ms）。部署端固定单线程。
        if num_threads:
            torch.set_num_threads(int(num_threads))
        self.checkpoint = Path(checkpoint)
        ckpt = torch.load(self.checkpoint, map_location="cpu", weights_only=False)
        meta = ckpt.get("metadata") or {}
        cfg = ckpt.get("config") or {}
        synth_cfg = cfg.get("synth", {}) if isinstance(cfg, dict) else {}
        self.metadata: Dict[str, Any] = {
            "feature_keys": meta.get("feature_keys", FEATURE_KEYS),
            "stage_names": meta.get("stage_names", list(STAGE_NAMES)),
            "num_stages": meta.get("num_stages", NUM_STAGES),
            "sample_rate": meta.get("sample_rate", 65_536),
            "n_fft": meta.get("n_fft", synth_cfg.get("n_fft", 2048)),
            "hop_length": meta.get("hop_length", synth_cfg.get("hop_length", 512)),
            "time_frames": meta.get("time_frames", synth_cfg.get("time_frames", 641)),
            "hidden": meta.get("hidden", synth_cfg.get("hidden", [256, 512, 1024])),
            "rank": meta.get("rank", synth_cfg.get("rank", 32)),
            "time_rank": meta.get("time_rank", synth_cfg.get("time_rank", 8)),
            "calibration_offset_db": meta.get("calibration_offset_db", 112.82),
        }
        self.device = torch.device(device)
        self.model = LightweightNoiseSynthesizer(
            param_dim=len(self.metadata["feature_keys"]),
            num_stages=int(self.metadata["num_stages"]),
            n_fft=int(self.metadata["n_fft"]),
            time_frames=int(self.metadata["time_frames"]),
            hidden=tuple(self.metadata["hidden"]),
            rank=int(self.metadata["rank"]),
            time_rank=int(self.metadata["time_rank"]),
        )
        self.model.load_state_dict(ckpt["model"])
        self.model.to(self.device).eval()

        norm_payload = meta.get("normalizer")
        if normalizer is not None:
            with Path(normalizer).open("r", encoding="utf-8") as fh:
                norm_payload = json.load(fh)
        if norm_payload is None:
            norm_path = self.checkpoint.parent / "normalizer.json"
            if norm_path.exists():
                with norm_path.open("r", encoding="utf-8") as fh:
                    norm_payload = json.load(fh)
        if norm_payload is None:
            raise ValueError("checkpoint/metadata 中缺少参数归一化统计量")
        self.mean = np.asarray(norm_payload["mean"], dtype=np.float32)
        self.std = np.asarray(norm_payload["std"], dtype=np.float32)

    # ------------------------------------------------------------- predict
    @torch.no_grad()
    def predict(
        self, params: Sequence[float] | np.ndarray, stage_idx: int
    ) -> Dict[str, np.ndarray]:
        params = np.asarray(params, dtype=np.float32).reshape(-1)
        if params.size != self.mean.size:
            raise ValueError(f"飞行参数维度 {params.size} != {self.mean.size}")
        if not np.isfinite(params).all():
            raise ValueError("飞行参数包含 NaN/Inf")
        if not 0 <= int(stage_idx) < int(self.metadata["num_stages"]):
            raise ValueError(f"stage_idx 越界: {stage_idx}")
        normed = (params - self.mean) / np.where(self.std < 1e-6, 1.0, self.std)
        onehot = np.zeros(int(self.metadata["num_stages"]), dtype=np.float32)
        onehot[int(stage_idx)] = 1.0
        out = self.model(
            torch.from_numpy(normed[None]).to(self.device),
            torch.from_numpy(onehot[None]).to(self.device),
        )
        return {k: v.detach().cpu().numpy()[0] for k, v in out.items()}

    # -------------------------------------------------------------- render
    def render(
        self,
        params: Sequence[float] | np.ndarray,
        stage_idx: int,
        *,
        duration_sec: float | None = None,
        random_seed: Optional[int] = None,
        leq_range: Sequence[float] = (40.0, 120.0),
    ) -> SynthesisResult:
        start = time.perf_counter()
        pred = self.predict(params, stage_idx)
        sr = int(self.metadata["sample_rate"])
        n_fft = int(self.metadata["n_fft"])
        hop = int(self.metadata["hop_length"])
        length = int(round((duration_sec or 5.0) * sr))
        result = render_from_prediction(
            pred, sr=sr, n_fft=n_fft, hop_length=hop, length=length,
            calibration_offset_db=float(self.metadata["calibration_offset_db"]),
            random_seed=random_seed, leq_range=leq_range,
        )
        return replace(result, elapsed_ms=(time.perf_counter() - start) * 1000.0)


def _fit_signal(x: np.ndarray, length: int) -> np.ndarray:
    if x.shape[-1] >= length:
        return x[..., :length]
    return np.pad(x, (0, length - x.shape[-1]))


def leq_a_batch(x: np.ndarray, sr: int, offset_db: float = 112.82) -> np.ndarray:
    """批量 LAeq（频域 Parseval，避免逐轨 irfft）。

    与 :func:`noise_sep.physics.leq_a` 数值等价（误差 <1e-6 dB），但少一次
    逆 FFT，6 条轨一起算约省 0.1 s。``x`` 形状 ``[..., N]``。
    """
    x = np.asarray(x, dtype=np.float32)
    n = x.shape[-1]
    spec = np.fft.rfft(x, axis=-1)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    weight = a_weighting(freqs) ** 2
    power = (spec.real**2 + spec.imag**2) * weight
    # Parseval：偶数长度时 DC 与 Nyquist 不乘 2，其余频点乘 2；
    # 奇数长度没有独立 Nyquist 点。
    if n % 2 == 0:
        total = power[..., 0] + power[..., -1] + 2.0 * power[..., 1:-1].sum(axis=-1)
    else:
        total = power[..., 0] + 2.0 * power[..., 1:].sum(axis=-1)
    ms = total / float(n) ** 2
    return 10.0 * np.log10(ms + 1e-30) + offset_db


def _stft_phase(
    sr: int, n_fft: int, hop_length: int, length: int, channels: int = 6,
    random_seed: Optional[int] = None, phase_mode: str = "uniform",
):
    """返回 ``(phase [channels,F,T], inverse_callable)``。

    每个「声源 × 麦克风」用**独立**的随机相位：若三路共用同一相位，三路
    会完全相干叠加，混合声压级会比能量和虚高 4–5 dB，也不符合三个物理声源
    相互独立的假设。通道数默认 6 = 3 源 × 2 麦。

    ``phase_mode="uniform"``（默认）直接生成独立均匀相位——白高斯噪声的
    STFT 系数相位正是 iid 均匀分布，二者统计等价，但省掉 6 通道 STFT/angle
    的 ~250 ms；``"white"`` 保留文档原文的「白噪声基底取相位」实现。

    该主机实测 torch 的 C++ STFT/iSTFT 比纯 SciPy/NumPy 路径快 2–4 倍；
    若环境没有 torch（纯部署镜像只装 NumPy/SciPy），自动退回 SciPy，再退回
    NumPy 精确重构。
    """
    rng = np.random.default_rng(random_seed)
    freq_bins = n_fft // 2 + 1
    n_frames = 1 + length // hop_length
    if phase_mode == "uniform":
        # torch.exp(1j·θ) 在 3.9M 点上约 13 ms，而 np.exp(1j*θ) 要 210 ms
        generator = None
        if random_seed is not None:
            generator = torch.Generator().manual_seed(int(random_seed))
        theta = (torch.rand((channels, freq_bins, n_frames), generator=generator)
                 * (2.0 * np.pi) - np.pi)
        phase = torch.exp(1j * theta).to(torch.complex64).numpy()

        def inverse_uniform(complex_spec: np.ndarray) -> np.ndarray:
            try:
                window = torch.hann_window(n_fft)
                with torch.no_grad():
                    wav = torch.istft(
                        torch.from_numpy(np.ascontiguousarray(complex_spec)),
                        n_fft, hop_length, window=window, center=True, length=length,
                    )
                return wav.numpy()
            except Exception:  # pragma: no cover
                return istft_numpy(complex_spec, n_fft, hop_length, length)

        return phase, inverse_uniform

    white = rng.standard_normal((channels, length)).astype(np.float32)
    try:
        window = torch.hann_window(n_fft)
        spec = torch.stft(
            torch.from_numpy(white), n_fft, hop_length, window=window,
            center=True, return_complex=True,
        )
        phase = torch.exp(1j * torch.angle(spec)).numpy().astype(np.complex64)

        def inverse(complex_spec: np.ndarray) -> np.ndarray:
            with torch.no_grad():
                wav = torch.istft(
                    torch.from_numpy(np.ascontiguousarray(complex_spec)),
                    n_fft, hop_length, window=window, center=True, length=length,
                )
            return wav.numpy()

        return phase, inverse
    except Exception:  # pragma: no cover - 无 torch 的极端部署镜像
        try:
            from scipy import signal as _signal

            noverlap = n_fft - hop_length
            _, _, spec = _signal.stft(
                white, fs=sr, nperseg=n_fft, noverlap=noverlap,
                boundary="zeros", padded=True,
            )
            phase = np.exp(1j * np.angle(spec)).astype(np.complex64)

            def inverse(complex_spec: np.ndarray) -> np.ndarray:
                _, wav = _signal.istft(
                    complex_spec, fs=sr, nperseg=n_fft, noverlap=noverlap,
                    boundary="zeros",
                )
                return wav.astype(np.float32)

            return phase, inverse
        except ImportError:
            phase = np.exp(1j * np.angle(stft_numpy(white, n_fft, hop_length)))

            def inverse(complex_spec: np.ndarray) -> np.ndarray:
                return istft_numpy(complex_spec, n_fft, hop_length, length)

            return phase, inverse


def render_from_prediction(
    pred: Dict[str, np.ndarray],
    *,
    sr: int,
    n_fft: int,
    hop_length: int,
    length: int,
    calibration_offset_db: float,
    random_seed: Optional[int] = None,
    leq_range: Sequence[float] = (40.0, 120.0),
) -> SynthesisResult:
    """把网络预测的幅度包络 + 随机相位重构为双通道时域波形。"""
    template = np.asarray(pred["template"], dtype=np.float32)   # [3,2,F]
    modulation = np.asarray(pred["modulation"], dtype=np.float32)  # [3,2,T]
    leq_pred = np.asarray(pred["leq"], dtype=np.float32).reshape(-1)

    phase, inverse = _stft_phase(
        sr, n_fft, hop_length, length, channels=6, random_seed=random_seed
    )

    frames = phase.shape[-1]
    # 预测时间轴与本次请求时长对齐（训练统一 5 s；短请求做截断/补边）
    mod = _fit_time(modulation, frames)
    mag = template[..., None] * mod[:, :, None, :]  # [3,2,F,T]
    if mag.shape[-2] != phase.shape[-2] or mag.shape[-1] != phase.shape[-1]:
        raise RuntimeError(f"幅度谱形状 {mag.shape} 与相位 {phase.shape} 不一致")

    lo, hi = float(leq_range[0]), float(leq_range[1])
    leq_used = np.clip(leq_pred, lo, hi)

    # 一次性把 3 源 × 2 通道的复数谱拼成 [6,F,T]，一次 iSTFT 完成（torch/SciPy
    # 内部对通道维向量化，比逐轨循环快 3–5 倍）
    specs = (mag.reshape(6, mag.shape[-2], mag.shape[-1]) * phase)
    wavs = _fit_signal(inverse(specs), length)
    # 用预测 Leq 做绝对电平标定（dB(A) 域增益）
    current = leq_a_batch(wavs, sr, offset_db=calibration_offset_db)  # [6]
    target = np.repeat(leq_used, 2)
    gains = 10.0 ** ((target - current) / 20.0)
    tracks = (wavs * gains[:, None]).reshape(3, 2, length)

    mix = tracks.sum(axis=0)
    peak = float(np.max(np.abs(mix))) + 1e-12
    # 三路独立随机相位，互相关项在 5 s 上近似为零 → 总能量可直接按分量能量
    # 相加，省掉一次 327680 点 FFT。峰值保护后等比例回退同样的 dB 数。
    total_leq = float(
        10.0 * np.log10(np.sum(10.0 ** (leq_used / 10.0)) + 1e-30)
    )
    if peak > 1.0:  # 24 bit 满幅保护；等比例缩放不改变三路相对电平
        mix = mix / peak
        tracks = tracks / peak
        total_leq -= 20.0 * np.log10(peak)
    return SynthesisResult(
        audio=mix.astype(np.float32),
        tracks=tracks.astype(np.float32),
        template=template,
        modulation=modulation,
        leq=leq_used,
        total_leq=float(total_leq),
        elapsed_ms=0.0,
    )


def _fit_time(modulation: np.ndarray, frames: int) -> np.ndarray:
    t = modulation.shape[-1]
    if t == frames:
        return modulation
    if t > frames:
        return modulation[..., :frames]
    return np.pad(modulation, ((0, 0), (0, 0), (0, frames - t)), mode="edge")


# --------------------------------------------------------------------------- #
#                                  ONNX                                        #
# --------------------------------------------------------------------------- #
class _OnnxWrapper(torch.nn.Module):
    """把 dict 输出改成元组，便于 ONNX 静态图导出。"""

    def __init__(self, model: LightweightNoiseSynthesizer):
        super().__init__()
        self.model = model

    def forward(self, params, stage):
        out = self.model(params, stage)
        return out["template"], out["modulation"], out["leq"]


def export_onnx(
    checkpoint: str | Path,
    output: str | Path,
    *,
    opset: int = 17,
    verify: bool = True,
) -> Path:
    """导出静态 ONNX 计算图，并把归一化/元数据写到同目录 ``synth_metadata.json``。"""
    engine = SynthesisEngine(checkpoint)
    wrapper = _OnnxWrapper(engine.model).eval()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    dummy_p = torch.zeros(1, len(engine.metadata["feature_keys"]))
    dummy_s = torch.zeros(1, int(engine.metadata["num_stages"]))
    dummy_s[0, 0] = 1.0
    export_kwargs = dict(
        input_names=["flight_params", "flight_stage"],
        output_names=["template", "modulation", "leq"],
        dynamic_axes={
            "flight_params": {0: "batch_size"},
            "flight_stage": {0: "batch_size"},
            "template": {0: "batch_size"},
            "modulation": {0: "batch_size"},
            "leq": {0: "batch_size"},
        },
        opset_version=opset,
        do_constant_folding=True,
    )
    try:
        try:
            # torch ≥2.5 需要显式关闭 dynamo（静态图更稳）；旧版本没有该参数
            torch.onnx.export(
                wrapper, (dummy_p, dummy_s), str(output), dynamo=False, **export_kwargs
            )
        except TypeError:
            torch.onnx.export(wrapper, (dummy_p, dummy_s), str(output), **export_kwargs)
    except Exception as exc:
        raise RuntimeError(
            "ONNX 导出失败：PyTorch 导出器需要 `onnx` 包。请在有网的构建机"
            "执行 `pip install onnx onnxruntime` 后重试；离线部署仍可直接使用 "
            "PyTorch 引擎（noise_sep.infer.SynthesisEngine）。"
        ) from exc
    meta_path = output.parent / "synth_metadata.json"
    with meta_path.open("w", encoding="utf-8") as fh:
        json.dump(
            {**engine.metadata, "normalizer": {"mean": engine.mean.tolist(), "std": engine.std.tolist()}},
            fh,
            ensure_ascii=False,
            indent=2,
        )
    if verify:
        try:
            import onnx

            onnx.checker.check_model(str(output))
        except ImportError:
            pass
    return output


# --------------------------------------------------------------------------- #
#                MC-MixIT 噪声分离模型（TDCN++）ONNX 导出                       #
# --------------------------------------------------------------------------- #
class _SeparationOnnxWrapper(torch.nn.Module):
    """固定 ``consistency=True``，避免 ONNX 把 Python bool 当成第二个图输入。"""

    def __init__(self, model: torch.nn.Module):
        super().__init__()
        self.model = model

    def forward(self, mixture: torch.Tensor) -> torch.Tensor:
        return self.model(mixture, True)


def export_separation_onnx(
    checkpoint: str | Path,
    output: str | Path,
    *,
    length: int = 327680,
    sample_rate: int = 65536,
    wave_scale: float = 0.5,
    opset: int = 17,
    verify: bool = True,
) -> Path:
    """把 MC-MixIT 训练得到的分离器导出为 ONNX 静态图。

    输入 ``mixture [B,2,length]``（已按 ``data.wave_scale`` 缩放的 5 s 双麦
    混合波形），输出 ``sources [B,3,2,length]``（气动 / 发动机 / 环控三路，
    已做 mixture consistency 投影，三路之和等于输入）。

    这样「噪声分离模型」与「文本生成模型」共用同一条 ONNX → 动态 INT8 →
    ORT 运行期门禁的交付链，``quantize_onnx()`` 可直接作用于本函数的产物。

    长度刻意固定：ORT 动态 INT8 对 Conv1d / ConvTranspose1d 的静态形状最稳，
    而生产噪声库片段本来就统一为 5 s / 65536 Hz / 327680 点。
    """
    from .extract import load_separator  # 延迟导入：extract 不导入 infer，避免耦合

    length = int(length)
    if length <= 0:
        raise ValueError("length 必须为正整数")
    model = load_separator(checkpoint, torch.device("cpu"))
    wrapper = _SeparationOnnxWrapper(model).eval()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(1, model.in_chan, length, dtype=torch.float32)

    kwargs = dict(
        input_names=["mixture"],
        output_names=["sources"],
        opset_version=opset,
        do_constant_folding=True,
    )
    try:
        # torch ≥2.6 默认走 dynamo；分离器是标准 Conv1d 图，TorchScript
        # trace 更轻、与旧版 onnxruntime 兼容性更好。
        torch.onnx.export(wrapper, (dummy,), str(output), dynamo=False, **kwargs)
    except TypeError:  # torch < 2.5 没有 dynamo 参数
        torch.onnx.export(wrapper, (dummy,), str(output), **kwargs)

    meta = {
        "schema": "cockpit-separation-onnx/1.0",
        "checkpoint": str(checkpoint),
        "inputs": {"mixture": [1, model.in_chan, length]},
        "outputs": {"sources": [1, model.n_src, model.in_chan, length]},
        "source_names": list(SOURCE_NAMES),
        "sample_rate": int(sample_rate),
        "length": length,
        "wave_scale": float(wave_scale),
        "mixture_consistency": model.mixture_consistency,
        "opset": int(opset),
        "exporter": "torchscript",
    }
    with (output.parent / "separation_metadata.json").open("w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)

    if verify:
        try:
            import onnx

            onnx.checker.check_model(str(output))
        except ImportError:
            pass
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("分离模型导出后的运行期门禁需要 onnxruntime") from exc
        session = ort.InferenceSession(str(output), providers=["CPUExecutionProvider"])
        got = session.run(["sources"], {"mixture": dummy.numpy()})[0]
        expected = wrapper(dummy).detach().numpy()
        if got.shape != expected.shape:
            raise RuntimeError(f"分离 ONNX 输出形状 {got.shape} != PyTorch {expected.shape}")
        if not np.isfinite(got).all():
            raise RuntimeError("分离 ONNX 输出含 NaN/Inf")
        maxdiff = float(np.abs(got - expected).max())
        if maxdiff > 1e-3:
            raise RuntimeError(f"分离 ONNX 与 PyTorch 输出偏差过大: {maxdiff}")
        print(f"  [gate] separation ONNX maxdiff={maxdiff:.3e} shape={tuple(got.shape)}")
    return output


def quantize_onnx(
    onnx_path: str | Path,
    output: str | Path,
    *,
    per_channel: bool = False,
    reduce_range: bool = False,
    weight_type: str = "QInt8",
    exclude_nodes: Sequence[str] = (),
) -> Path:
    """把 FP32 ONNX 合成为 **动态 INT8** 量化模型（CPU 部署）。

    动态量化只量化权重（激活动态计算 scale/zero-point），无需校准数据集，
    适合本项目的 MLP / 低秩矩阵乘法主干；输入输出接口与 FP32 模型完全一致，
    部署引擎无需改动。需要 ``onnxruntime``（内含
    ``onnxruntime.quantization``），缺失时抛出带安装提示的 ``RuntimeError``。

    ``exclude_nodes`` 用于排除不适合 INT8 的算子（文本模型导出后会把
    ``Embedding/Gather``、卷积与渲染图里的 MatMul 放进该列表）。
    """
    try:
        from onnxruntime.quantization import QuantType, quantize_dynamic
    except ImportError as exc:  # pragma: no cover - 取决于部署环境
        raise RuntimeError(
            "INT8 量化需要 onnxruntime：请 `pip install onnxruntime`，"
            "或在有网构建机生成量化模型后拷入内网。"
        ) from exc
    onnx_path = Path(onnx_path)
    output = Path(output)
    if not onnx_path.is_file():
        raise FileNotFoundError(f"找不到待量化的 ONNX 模型: {onnx_path}")
    output.parent.mkdir(parents=True, exist_ok=True)
    weight_enum = getattr(QuantType, weight_type, QuantType.QInt8)

    # dynamo 导出器会往图里写入优化阶段的中间 ``value_info``；其中部分在
    # ORT 的 quant_pre_process（图优化 + 重新 shape inference）后与真实形状
    # 冲突，直接量化会抛
    #   ``Inferred shape and existing shape differ in dimension 0: (77) vs (12)``
    # 量化前清掉这些中间声明，让 shape inference 从干净图重新生成。
    clean_path = output.with_name(output.stem + ".clean.onnx")
    try:
        import onnx

        graph = onnx.load(str(onnx_path))
        del graph.graph.value_info[:]
        onnx.save(graph, str(clean_path))
        model_input = str(clean_path)
    except ImportError:  # pragma: no cover - onnx 缺失时退回原始路径
        model_input = str(onnx_path)
        clean_path = None

    kwargs = dict(
        model_input=model_input,
        model_output=str(output),
        per_channel=per_channel,
        reduce_range=reduce_range,
        weight_type=weight_enum,
    )
    exclude = [str(name) for name in exclude_nodes]
    if exclude:
        kwargs["nodes_to_exclude"] = exclude
    try:
        quantize_dynamic(**kwargs)
    except TypeError:  # 旧版 onnxruntime 无 nodes_to_exclude 参数
        kwargs.pop("nodes_to_exclude", None)
        quantize_dynamic(**kwargs)
    finally:
        if clean_path is not None and clean_path.exists():
            clean_path.unlink()
    if not output.is_file():
        raise RuntimeError(f"INT8 量化未产出模型: {output}")
    # 量化图也必须能被 ORT 真正加载并跑通，避免交付「量化成功但不可用」的模型
    import onnxruntime as ort

    session = ort.InferenceSession(str(output), providers=["CPUExecutionProvider"])
    dummy = {}
    for item in session.get_inputs():
        dims = [d if isinstance(d, int) and d > 0 else 1 for d in item.shape]
        # 文本模型是 int64 字节/种子，数值模型是 float32 参数，按图声明建 feed
        dtype = np.int64 if "int64" in item.type else np.float32
        dummy[item.name] = np.zeros(dims, dtype=dtype)
    values = session.run(None, dummy)
    if not np.isfinite(np.asarray(values[0])).all():
        raise RuntimeError("INT8 量化模型输出含 NaN/Inf")
    return output


def text_quantization_exclusions(onnx_path: str | Path) -> List[str]:
    """文本单图里不适合动态 INT8 的算子名（导出后按图自动收集）。

    * ``Gather``：字节词表查表，INT8 词向量会让同义字产生量化噪声；
    * ``Conv`` / ``ConvTranspose``：文本编码器的膨胀卷积，动态量化收益小、
      误差大；
    * 渲染图里的大 ``MatMul``（逆 DFT 基）：基矩阵动态范围大，INT8 会带来
      可闻的量化噪声。
    """
    try:
        import onnx
    except ImportError:  # pragma: no cover - 无 onnx 时由量化步骤整体跳过
        return []
    model = onnx.load(str(onnx_path))
    names: List[str] = []
    for node in model.graph.node:
        label = node.name or node.output[0]
        if node.op_type in ("Gather", "Conv", "ConvTranspose"):
            names.append(label)
        elif node.op_type == "MatMul":
            # 逆 DFT 基 / 频带映射这类大常量矩阵不做动态量化
            for init in model.graph.initializer:
                if init.name in node.input:
                    # TensorProto.dims 是 repeated int64（元素是纯 int），不是
                    # ValueInfo 里的 TensorShapeProto.Dimension，没有 dim_value
                    # 属性。旧写法会抛 ``'int' object has no attribute
                    # 'dim_value'``，让导出脚本误报「ONNX 导出失败」。
                    dims = list(init.dims)
                    if dims and max(dims) >= 2048:
                        names.append(label)
                        break
    return names


class OnnxSynthesisEngine:
    """ONNX Runtime 推理引擎（CPU），接口与 :class:`SynthesisEngine` 一致。"""

    def __init__(
        self,
        onnx_path: str | Path,
        *,
        metadata: str | Path | None = None,
    ):
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - 取决于部署环境
            raise RuntimeError(
                "未安装 onnxruntime；请 `pip install onnxruntime`，"
                "或改用 PyTorch 引擎（infer.SynthesisEngine）"
            ) from exc
        self.session = ort.InferenceSession(
            str(onnx_path), providers=["CPUExecutionProvider"]
        )
        meta_path = Path(metadata) if metadata else Path(onnx_path).parent / "synth_metadata.json"
        with meta_path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        self.metadata = payload
        self.mean = np.asarray(payload["normalizer"]["mean"], dtype=np.float32)
        self.std = np.asarray(payload["normalizer"]["std"], dtype=np.float32)

    def predict(self, params, stage_idx: int) -> Dict[str, np.ndarray]:
        params = np.asarray(params, dtype=np.float32).reshape(1, -1)
        onehot = np.zeros((1, int(self.metadata["num_stages"])), dtype=np.float32)
        onehot[0, int(stage_idx)] = 1.0
        normed = (params - self.mean) / np.where(self.std < 1e-6, 1.0, self.std)
        template, modulation, leq = self.session.run(
            None, {"flight_params": normed, "flight_stage": onehot}
        )
        return {
            "template": template[0],
            "modulation": modulation[0],
            "leq": leq[0],
        }

    def render(self, params, stage_idx: int, *, duration_sec=None, random_seed=None,
               leq_range=(40.0, 120.0)) -> SynthesisResult:
        start = time.perf_counter()
        pred = self.predict(params, stage_idx)
        sr = int(self.metadata.get("sample_rate", 65536))
        length = int(round((duration_sec or 5.0) * sr))
        result = render_from_prediction(
            pred,
            sr=sr,
            n_fft=int(self.metadata.get("n_fft", 2048)),
            hop_length=int(self.metadata.get("hop_length", 512)),
            length=length,
            calibration_offset_db=float(self.metadata.get("calibration_offset_db", 112.82)),
            random_seed=random_seed,
            leq_range=leq_range,
        )
        return replace(result, elapsed_ms=(time.perf_counter() - start) * 1000.0)


def load_deployment_engine(
    cfg,
    *,
    prefer_onnx: bool = True,
    prefer_quantized: bool = True,
):
    """按 **INT8 ONNX → FP32 ONNX → PyTorch** 顺序加载部署引擎。

    ``cfg`` 为 :class:`noise_sep.config.Config`；该函数同时供
    :mod:`noise_sep.service` 与 :mod:`noise_sep.scenario` 使用。
    """
    onnx_path = resolve(cfg.get("service.onnx_path", "runs/synth/noise_synthesizer.onnx"))
    quantized_path = resolve(
        cfg.get("service.quantized_onnx_path", "runs/synth/noise_synthesizer.int8.onnx")
    )
    metadata = resolve(cfg.get("service.metadata", "runs/synth/synth_metadata.json"))
    meta_arg = metadata if metadata.exists() else None
    candidates = (
        [quantized_path, onnx_path] if prefer_quantized else [onnx_path, quantized_path]
    )
    if prefer_onnx:
        for candidate in candidates:
            if not candidate.exists():
                continue
            try:
                return OnnxSynthesisEngine(candidate, metadata=meta_arg)
            except Exception as exc:  # pragma: no cover - 取决于部署环境
                print(f"[engine] ONNX 引擎 {candidate.name} 不可用（{exc}）")
    checkpoint = resolve(cfg.get("synth.checkpoint", "runs/synth/best.pt"))
    if not checkpoint.exists():
        raise FileNotFoundError(
            f"找不到合成器权重 {checkpoint}；请先运行 `python -m noise_sep.train_synth`"
        )
    return SynthesisEngine(checkpoint, device="cpu")


# --------------------------------------------------------------------------- #
#                     文本 → 音频 + 频谱：导出 / 量化 / 推理                     #
# --------------------------------------------------------------------------- #
TEXT_ONNX_METADATA = "text_model_metadata.json"


def export_text_model_onnx(
    checkpoint: str | Path,
    output: str | Path,
    *,
    opset: int = 17,
    verify: bool = True,
    metadata_path: str | Path | None = None,
    seq_len: int | None = None,
) -> Path:
    """把「文本 → 音频 + 频谱」整体导出为**一张**静态 ONNX 图。

    图输入 ``text_bytes [B,L] int64`` 与 ``audio_seed [B] int64``；输出见
    :data:`~noise_sep.text_to_audio.TEXT_OUTPUT_NAMES`。归一化统计量已固化
    为图内 initializer，部署端无需再传 12 维参数。

    注意：本环境若未安装 ``onnx``，导出会失败并给出明确提示；
    训练好的 checkpoint 可直接用 :class:`TextModelEngine`（PyTorch）推理。
    """
    import torch

    from .text_to_audio import (
        TEXT_MODEL_KIND,
        build_text_model_from_checkpoint,
        encode_text_bytes,
    )

    ckpt = torch.load(str(checkpoint), map_location="cpu", weights_only=False)
    model = build_text_model_from_checkpoint(ckpt)
    # 导出前切断参数别名：``TextEncoder`` 的 ``embed.weight`` 与 ``nn.Embedding``
    # 共享同一个 Parameter，torch.onnx 导出器会把它当成同一个 initializer
    # 处理，实测会在部分 torch 版本上产生 shape 推断告警。克隆一份无副作用。
    embed = model.text_model.text_encoder.embed
    embed.weight = torch.nn.Parameter(embed.weight.detach().clone())
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    length = int(seq_len or (ckpt.get("metadata") or {}).get("text_max_len", 192))
    dummy_text = torch.from_numpy(
        encode_text_bytes("现在在18000英尺高度，开始大推力爬升", length)[None]
    )
    dummy_seed = torch.zeros(1, dtype=torch.int64)
    dynamic_axes = {"text_bytes": {0: "batch_size"}, "audio_seed": {0: "batch_size"}}
    for name in TEXT_OUTPUT_NAMES:
        dynamic_axes[name] = {0: "batch_size"}
    kwargs = dict(
        input_names=list(TEXT_INPUT_NAMES),
        output_names=list(TEXT_OUTPUT_NAMES),
        dynamic_axes=dynamic_axes,
        opset_version=opset,
        do_constant_folding=True,
    )
    errors: List[str] = []
    exporter = ""
    # ① 首选 dynamo 导出器（torch ≥ 2.6 + onnxscript）。它基于 torch.export，
    #    生成的图里没有 TorchScript trace 的「动态 Pad / 负 Unsqueeze 轴换算」
    #    等形状推断陷阱，ONNX Runtime 可以稳定加载。
    try:
        torch.onnx.export(
            model.eval(), (dummy_text, dummy_seed), str(output),
            input_names=list(TEXT_INPUT_NAMES),
            output_names=list(TEXT_OUTPUT_NAMES),
            dynamo=True,
            opset_version=max(int(opset), 18),
            optimize=True,
            verify=False,
        )
        exporter = "dynamo"
    except Exception as exc:  # pragma: no cover - 老 torch / 缺 onnxscript
        errors.append(f"dynamo: {type(exc).__name__}: {exc}")
        # ② 回退到 TorchScript 静态图（老训练机可用，形状约束更严）
        try:
            try:
                torch.onnx.export(
                    model.eval(), (dummy_text, dummy_seed), str(output),
                    dynamo=False, **kwargs,
                )
            except TypeError:
                torch.onnx.export(
                    model.eval(), (dummy_text, dummy_seed), str(output), **kwargs
                )
            exporter = "torchscript"
        except Exception as exc2:
            errors.append(f"torchscript: {type(exc2).__name__}: {exc2}")
    if not exporter:
        raise RuntimeError(
            "文本模型 ONNX 导出失败（两种导出器都失败）。\n  "
            + "\n  ".join(errors)
            + "\n请在有网构建机执行 `pip install onnx onnxscript onnxruntime`；"
            "离线部署可暂用 PyTorch 引擎（noise_sep.infer.TextModelEngine）。"
        )
    if not output.is_file():
        raise RuntimeError("ONNX 导出器未生成文件（导出器返回了内存模型）；请升级 torch/onnxscript")

    # torch.onnx dynamo 会把大 initializer 写成 <model>.onnx.data（external data），
    # .onnx 只留图结构与 location 引用。若离线包漏带这个 sidecar，部署端 ORT 会报
    #   "filesystem error: cannot get file size ... [model/xxx.onnx.data]"。
    # 导出后立即内联成单文件，让后续量化 / 打包 / 部署都不再依赖 sidecar。
    try:
        from .onnx_external import external_locations, inline_external_data

        locations = external_locations(output)
        if locations:
            inline_external_data(output, remove_sidecars=True)
            print(
                f"[onnx] 已内联 external data {locations} -> 单文件 {output.name}",
                flush=True,
            )
    except ImportError:  # pragma: no cover - 构建机缺 onnx
        print("[warn] 未安装 onnx，跳过 external data 内联；打包脚本会兜底处理", flush=True)

    meta = dict(ckpt.get("metadata") or {})
    payload = {
        "schema": TEXT_MODEL_KIND,
        "inputs": list(TEXT_INPUT_NAMES),
        "outputs": list(TEXT_OUTPUT_NAMES),
        "text_max_len": length,
        "feature_keys": meta.get("feature_keys", FEATURE_KEYS),
        "stage_names": meta.get("stage_names", list(STAGE_NAMES)),
        "num_stages": int(meta.get("num_stages", NUM_STAGES)),
        "source_names": list(SOURCE_NAMES),
        "sample_rate": int(meta.get("sample_rate", 65536)),
        "n_fft": int(meta.get("n_fft", 2048)),
        "hop_length": int(meta.get("hop_length", 512)),
        "time_frames": int(meta.get("time_frames", 641)),
        "duration_sec": float((meta.get("render") or {}).get("duration_sec", 5.0)),
        "spectrogram_bins": int(meta.get("n_fft", 2048)) // 2 + 1,
        "third_octave_centers": [float(v) for v in _third_octave_centers()],
        "normalizer": (ckpt.get("normalizer") or meta.get("normalizer")),
        "text": meta.get("text", {}),
        "tokenizer": meta.get("tokenizer", {"tokenizer": "byte-utf8-v1", "byte_offset": 3}),
        "opset": opset,
        # 部署端约定：audio[2,sr*5] / spectrogram_db[F,T] / third_octave_db[31]
        "output_shapes": {
            "audio": [2, int(meta.get("sample_rate", 65536)) * int(
                round(float((meta.get("render") or {}).get("duration_sec", 5.0)))
            )],
            "spectrogram_db": [
                int(meta.get("n_fft", 2048)) // 2 + 1,
                int(meta.get("time_frames", 641)),
            ],
            "third_octave_db": [int(len(_third_octave_centers()))],
        },
        "quantization": {
            "type": "dynamic_int8",
            "excluded_ops": ["Gather", "Conv", "ConvTranspose"],
        },
    }
    target = Path(metadata_path) if metadata_path else output.parent / TEXT_ONNX_METADATA
    target.parent.mkdir(parents=True, exist_ok=True)
    payload["exporter"] = exporter
    payload["onnx_inputs"] = list(TEXT_INPUT_NAMES)
    payload["onnx_outputs"] = list(TEXT_OUTPUT_NAMES)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    if verify:
        try:
            import onnx

            onnx.checker.check_model(str(output))
        except ImportError:
            pass
        # 关键门禁：``onnx.checker`` 通过 ≠ ONNX Runtime 能加载。历史版本曾
        # 交付过「checker OK、InferenceSession 报 MatMul 维度冲突」的坏图，
        # 因此这里必须真正建会话、跑一次、并与 PyTorch 逐输出对拍。
        try:
            import onnxruntime as ort
        except ImportError:  # pragma: no cover - 构建机缺依赖时至少保留 checker
            print("[warn] 未安装 onnxruntime，跳过 ONNX 运行期门禁（强烈建议安装）")
        else:
            session = ort.InferenceSession(
                str(output), providers=["CPUExecutionProvider"]
            )
            names = [item.name for item in session.get_outputs()]
            missing = [name for name in TEXT_OUTPUT_NAMES if name not in names]
            if missing:
                raise RuntimeError(f"导出图缺少输出 {missing}，不是 text-to-audio 模型")
            feeds = {
                "text_bytes": dummy_text.numpy(),
                "audio_seed": dummy_seed.numpy(),
            }
            values = session.run(names, feeds)
            produced = dict(zip(names, values))
            for name, value in produced.items():
                if not np.isfinite(np.asarray(value)).all():
                    raise RuntimeError(f"ONNX 输出 {name} 含 NaN/Inf")
            with torch.no_grad():
                reference = model(dummy_text, dummy_seed)
            for name, tensor in zip(TEXT_OUTPUT_NAMES, reference):
                a = np.asarray(tensor.detach().cpu().numpy(), dtype=np.float64)
                b = np.asarray(produced[name], dtype=np.float64).reshape(a.shape)
                if name == "audio":
                    # 伪随机相位对 sin() 的浮点实现敏感：ORT 与 PyTorch 的
                    # 纹理可不同，但 RMS / 谱 / 电平必须一致。
                    rms_a = float(np.sqrt((a ** 2).mean())) or 1.0
                    rms_b = float(np.sqrt((b ** 2).mean()))
                    if abs(rms_b - rms_a) / rms_a > 0.05:
                        raise RuntimeError(
                            f"ONNX 音频 RMS 与 PyTorch 偏差过大: {rms_a} vs {rms_b}"
                        )
                elif float(np.abs(a - b).max()) > 1e-2:
                    raise RuntimeError(
                        f"ONNX 输出 {name} 与 PyTorch 不一致: "
                        f"maxdiff={float(np.abs(a - b).max())}"
                    )
    return output


def _third_octave_centers():
    from .spectrum import THIRD_OCTAVE_CENTERS

    return THIRD_OCTAVE_CENTERS


@dataclass
class TextSynthesisResult:
    """文本推理结果（与 :class:`SynthesisResult` 字段兼容，并附频谱预测）。

    ``params_abs`` / ``stage_fused`` 是**融合后**的条件：文字里写明的字段
    由图内数值槽解码器覆盖，未写明的字段由文本头预测。``slot_mask`` 标明
    哪些字段来自文字，便于审计。
    """

    audio: np.ndarray                 # [2,N] float32
    spectrogram_db: np.ndarray        # [F,T]
    third_octave_db: np.ndarray       # [31]
    leq: np.ndarray                   # [3]
    total_leq: float
    stage_probs: np.ndarray           # [4] 学习分支阶段概率
    params_norm: np.ndarray           # [12] 融合后（归一化）
    params_abs: np.ndarray            # [12] 融合后（物理量）
    stage_fused: Optional[np.ndarray] = None   # [4] 融合后阶段概率
    slot_values: Optional[np.ndarray] = None   # [12] 文字解析值
    slot_mask: Optional[np.ndarray] = None     # [12] 1 = 文字明确给出
    elapsed_ms: float = 0.0

    @property
    def stage_idx(self) -> int:
        source = self.stage_fused if self.stage_fused is not None else self.stage_probs
        return int(np.argmax(source))

    def to_wav_bytes(self, sample_rate: int) -> bytes:
        return wav_bytes(self.audio, sample_rate)

    def as_features(self) -> Dict[str, float]:
        return {
            key: float(value)
            for key, value in zip(FEATURE_KEYS, np.asarray(self.params_abs).reshape(-1))
        }

    def stated_features(self) -> Dict[str, float]:
        """只返回文字中明确写出的字段（部署端审计「数字是否被采用」）。"""
        if self.slot_mask is None or self.slot_values is None:
            return {}
        return {
            key: float(value)
            for key, value, mask in zip(
                FEATURE_KEYS,
                np.asarray(self.slot_values).reshape(-1),
                np.asarray(self.slot_mask).reshape(-1),
            )
            if float(mask) > 0.5
        }

    def measured_spectra(self, sample_rate: int):
        """对**实际生成波形**重新计算频谱（``SpectrumData``）。

        与图内 ``spectrogram_db`` 的差别：图内是「按预测谱模板算出的设计谱」，
        这里是渲染波形的实测谱。两者频带级已实测对齐（中频段 <1 dB），
        但 FFT 长度不同会带来低频 1/3 倍频程的差异，验收以实测谱为准。
        """
        from .spectrum import compute_spectra

        return compute_spectra(np.asarray(self.audio), sample_rate)

    def spectrum_pngs(self, sample_rate: int, *, measured: bool = True):
        """返回 ``(spectrogram_png, third_octave_png)`` 字节流。"""
        from .spectrum import render_spectrogram_png, render_third_octave_png
        from .text_to_audio import spectrum_data_from_outputs

        if measured:
            data = self.measured_spectra(sample_rate)
        else:
            data = spectrum_data_from_outputs(
                self.spectrogram_db, self.third_octave_db, sample_rate=sample_rate
            )
        return (
            render_spectrogram_png(data, sample_rate),
            render_third_octave_png(data, sample_rate),
        )


def _postprocess_text_outputs(payload: Dict[str, np.ndarray], sample_rate: int) -> TextSynthesisResult:
    audio = np.asarray(payload["audio"], dtype=np.float32)

    def _opt(name: str):
        value = payload.get(name)
        return None if value is None else np.asarray(value, dtype=np.float32).reshape(-1)

    return TextSynthesisResult(
        audio=audio,
        spectrogram_db=np.asarray(payload["spectrogram_db"], dtype=np.float32),
        third_octave_db=np.asarray(payload["third_octave_db"], dtype=np.float32),
        leq=np.asarray(payload["leq"], dtype=np.float32).reshape(-1),
        total_leq=float(np.asarray(payload["total_leq"]).reshape(-1)[0]),
        stage_probs=np.asarray(payload["stage_probs"], dtype=np.float32).reshape(-1),
        params_norm=np.asarray(payload["params_norm"], dtype=np.float32).reshape(-1),
        params_abs=np.asarray(payload["params_abs"], dtype=np.float32).reshape(-1),
        stage_fused=_opt("stage_fused"),
        slot_values=_opt("slot_values"),
        slot_mask=_opt("slot_mask"),
    )


def fit_text_duration(
    result: TextSynthesisResult,
    duration_sec: Optional[float],
    sample_rate: int,
    *,
    fade_ms: float = 20.0,
) -> TextSynthesisResult:
    """图内固定渲染 5 s；这里把结果裁/拼到请求时长。

    * 更短：直接截断（并裁对应比例的频谱时间轴）；
    * 更长：循环拼接，接缝处做 20 ms 交叉淡化，避免爆音。

    频谱（``spectrogram_db`` 时间轴按 hop 缩放）只做近似裁剪；验收用的
    ``measured_spectra()`` 始终基于真实波形重新计算，不受这里影响。
    """
    if duration_sec is None:
        return result
    sr = int(sample_rate)
    target = int(round(float(duration_sec) * sr))
    current = result.audio.shape[-1]
    if target <= 0 or target == current:
        return result
    if target < current:
        audio = result.audio[..., :target]
    else:
        fade = max(1, min(int(round(fade_ms * 1e-3 * sr)), current // 4))
        repeats = int(np.ceil(target / current))
        pieces = []
        window = np.ones(current, dtype=np.float32)
        window[:fade] = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        window[-fade:] = np.linspace(1.0, 0.0, fade, dtype=np.float32)
        for index in range(repeats):
            piece = result.audio
            if index:  # 后续片段淡入，与前一片淡出段无重叠相加，避免电平起伏
                piece = piece * window[None, :]
            pieces.append(piece)
        audio = np.concatenate(pieces, axis=-1)[..., :target]
    # 图内频谱时间轴 = 1 + N/hop，按采样点比例裁剪
    frames = result.spectrogram_db.shape[-1]
    new_frames = max(1, int(round(frames * target / current)))
    new_frames = min(new_frames, frames)
    spec = result.spectrogram_db[..., :new_frames]
    updated = replace(
        result,
        audio=audio.astype(np.float32),
        spectrogram_db=spec.astype(np.float32),
    )
    return updated


class TextModelEngine:
    """PyTorch 版「文本 → 音频 + 频谱」引擎（离线回退路径）。

    Args:
        checkpoint: ``runs/text_synth/best.pt``（schema 2.0）或
            :func:`quantize_text_model_torch` 生成的 ``*.int8.pt``。
        quantized: 是否使用 PyTorch 动态 INT8 权重。``None`` 时按文件名
            （``.int8.pt``）与 checkpoint 里的 ``quantization`` 字段自动判断。
    """

    def __init__(
        self,
        checkpoint: str | Path,
        *,
        device: str | torch.device = "cpu",
        num_threads: int = 1,
        metadata: str | Path | None = None,
        quantized: bool | None = None,
    ):
        if num_threads:
            torch.set_num_threads(int(num_threads))
        ckpt = torch.load(str(checkpoint), map_location="cpu", weights_only=False)
        if quantized is None:
            quantized = bool(ckpt.get("quantization")) or str(checkpoint).endswith(".int8.pt")
        self.metadata = dict(ckpt.get("metadata") or {})
        if metadata is not None and Path(metadata).exists():
            with Path(metadata).open("r", encoding="utf-8") as fh:
                self.metadata.update(json.load(fh))
        self.metadata.setdefault("sample_rate", 65_536)
        self.metadata.setdefault("text_max_len", 192)
        self.quantized = bool(quantized)
        if self.quantized:
            self.model = _load_quantized_text_model(ckpt, device)
        else:
            from .text_to_audio import build_text_model_from_checkpoint

            self.model = build_text_model_from_checkpoint(ckpt, device=device)
        self.device = torch.device(device)
        self.metadata["quantization"] = (
            ckpt.get("quantization") or {"type": "dynamic_int8"}
            if self.quantized
            else ckpt.get("quantization") or {}
        )
        # 与 ONNX 引擎保持同一套属性，服务层无需分支
        self.input_names = list(TEXT_INPUT_NAMES)
        self.output_names = list(TEXT_OUTPUT_NAMES)

    @torch.no_grad()
    def synthesize(
        self, text: str, *, seed: int | None = None, duration_sec: float | None = None
    ) -> TextSynthesisResult:
        from .text_to_audio import encode_text_bytes

        max_len = int(self.metadata.get("text_max_len", 192))
        text_bytes = torch.from_numpy(encode_text_bytes(text, max_len)[None]).to(self.device)
        audio_seed = torch.tensor([0 if seed is None else int(seed)], device=self.device)
        if audio_seed.dtype != torch.int64:
            audio_seed = audio_seed.long()
        start = time.perf_counter()
        outputs = self.model(text_bytes, audio_seed)
        names = TEXT_OUTPUT_NAMES
        payload = {
            name: value.detach().cpu().numpy()[0] for name, value in zip(names, outputs)
        }
        sr = int(self.metadata["sample_rate"])
        result = _postprocess_text_outputs(payload, sr)
        result = fit_text_duration(result, duration_sec, sr)
        return replace(result, elapsed_ms=(time.perf_counter() - start) * 1000.0)

    def synthesize_batch(
        self, texts: Sequence[str], *, seeds: Optional[Sequence[int]] = None
    ) -> List[TextSynthesisResult]:
        """与 :class:`TextOnnxEngine` 同接口的逐条批量推理。"""
        if seeds is not None and len(seeds) != len(texts):
            raise ValueError("seeds 数量必须与 texts 一致")
        return [
            self.synthesize(text, seed=None if seeds is None else int(seeds[i]))
            for i, text in enumerate(texts)
        ]


class TextOnnxEngine:
    """ONNX Runtime 版「文本 → 音频 + 频谱」引擎（与 :class:`TextModelEngine` 同接口）。"""

    def __init__(
        self,
        onnx_path: str | Path,
        *,
        metadata: str | Path | None = None,
        num_threads: int = 1,
    ):
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - 取决于部署环境
            raise RuntimeError(
                "未安装 onnxruntime；请 `pip install onnxruntime`，"
                "或改用 PyTorch 引擎（infer.TextModelEngine）"
            ) from exc
        options = ort.SessionOptions()
        if num_threads:
            options.intra_op_num_threads = int(num_threads)
            options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(onnx_path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        meta_path = (
            Path(metadata) if metadata else Path(onnx_path).parent / TEXT_ONNX_METADATA
        )
        try:
            with meta_path.open("r", encoding="utf-8") as fh:
                self.metadata = json.load(fh)
        except FileNotFoundError:  # pragma: no cover - 最小离线包可只带 .onnx
            print(f"[warn] 未找到元数据 {meta_path}，使用内置默认值")
            self.metadata = {}
        self.metadata.setdefault("sample_rate", 65_536)
        self.metadata.setdefault("text_max_len", 192)
        # 以**图本身**的输入输出名称为准：旧版导出的模型没有新增的审计输出，
        # 若直接按 metadata 请求会抛 InvalidArgument 而不是优雅退化。
        graph = self.session.get_inputs()
        self.input_names = [item.name for item in graph]
        self.output_names = [item.name for item in self.session.get_outputs()]
        missing = [name for name in TEXT_INPUT_NAMES if name not in self.input_names]
        if missing:
            raise ValueError(
                f"{onnx_path} 缺少输入 {missing}，不是 text-to-audio 文本模型；"
                "请用 `python scripts/export_onnx.py --model text` 重新导出。"
            )

    def _run(self, text_bytes: np.ndarray, audio_seed: np.ndarray) -> Dict[str, np.ndarray]:
        feeds = {"text_bytes": text_bytes, "audio_seed": audio_seed}
        extra = [name for name in self.input_names if name not in feeds]
        if extra:  # pragma: no cover - 兼容未来新增的输入
            raise ValueError(f"未知图输入 {extra}")
        outputs = self.session.run(self.output_names, feeds)
        return {
            name: value[0] for name, value in zip(self.output_names, outputs)
        }

    def synthesize(
        self, text: str, *, seed: int | None = None, duration_sec: float | None = None
    ) -> TextSynthesisResult:
        from .text_to_audio import encode_text_bytes

        max_len = int(self.metadata.get("text_max_len", 192))
        text_bytes = encode_text_bytes(text, max_len)[None]
        audio_seed = np.asarray([0 if seed is None else int(seed)], dtype=np.int64)
        start = time.perf_counter()
        payload = self._run(text_bytes, audio_seed)
        sr = int(self.metadata.get("sample_rate", 65536))
        result = _postprocess_text_outputs(payload, sr)
        result = fit_text_duration(result, duration_sec, sr)
        return replace(result, elapsed_ms=(time.perf_counter() - start) * 1000.0)

    def synthesize_batch(
        self, texts: Sequence[str], *, seeds: Optional[Sequence[int]] = None
    ) -> List[TextSynthesisResult]:
        """批量推理：逐条送进图（**兼容固定 batch=1 的 dynamo 导出图**）。

        dynamo 导出器（torch ≥ 2.6）生成的图把 batch 固定为 1；旧 TorchScript
        路径虽声明了动态 batch，但两张图必须共用一套调用代码。这里统一逐条
        调用 :meth:`synthesize`，代价是 N 次会话前向，换来「任何导出器产出的
        模型都能批量用」。单条请求的耗时不变。
        """
        if seeds is not None and len(seeds) != len(texts):
            raise ValueError("seeds 数量必须与 texts 一致")
        return [
            self.synthesize(text, seed=None if seeds is None else int(seeds[i]))
            for i, text in enumerate(texts)
        ]


def load_text_engine(
    cfg,
    *,
    prefer_onnx: bool = True,
    prefer_quantized: bool = True,
):
    """按 **INT8 ONNX → FP32 ONNX → PyTorch INT8 → PyTorch FP32** 顺序加载文本模型。"""
    onnx_path = resolve(cfg.get("text_service.onnx_path", "runs/text_synth/text_noise_synthesizer.onnx"))
    quantized_path = resolve(
        cfg.get("text_service.quantized_onnx_path", "runs/text_synth/text_noise_synthesizer.int8.onnx")
    )
    metadata = resolve(cfg.get("text_service.metadata", "runs/text_synth/text_model_metadata.json"))
    meta_arg = metadata if metadata.exists() else None
    candidates = ([quantized_path, onnx_path] if prefer_quantized else [onnx_path, quantized_path])
    if prefer_onnx:
        for candidate in candidates:
            if not candidate.exists():
                continue
            try:
                print(f"[engine] 文本 ONNX 引擎: {candidate.name}")
                return TextOnnxEngine(candidate, metadata=meta_arg)
            except Exception as exc:  # pragma: no cover - 取决于部署环境
                print(f"[engine] 文本 ONNX 模型 {candidate.name} 不可用（{exc}）")
    checkpoint = resolve(cfg.get("text_synth.checkpoint", "runs/text_synth/best.pt"))
    quantized_checkpoint = Path(str(checkpoint)).with_suffix(".int8.pt")
    torch_candidates = (
        [quantized_checkpoint, Path(checkpoint)]
        if prefer_quantized
        else [Path(checkpoint), quantized_checkpoint]
    )
    for candidate in torch_candidates:
        if not candidate.exists():
            continue
        print(f"[engine] 文本 PyTorch 引擎: {candidate}")
        return TextModelEngine(candidate, device="cpu")
    raise FileNotFoundError(
        f"找不到文本模型权重 {checkpoint}（或其 INT8 版本 {quantized_checkpoint}）；"
        "请先运行 `python -m noise_sep.train_text`"
    )


def quantize_text_model_torch(
    checkpoint: str | Path,
    output: str | Path | None = None,
) -> Path:
    """PyTorch 动态 INT8 量化（仅 ``nn.Linear``），产出 ``*.int8.pt``。

    为什么保留这条路径：ONNX 动态量化需要 ``onnxruntime``，而目标机是纯内网、
    可能不允许再装依赖。PyTorch 动态量化只用已安装的 torch，且实测
    （详见 ``tools/…`` 与 README 的量化验收表）音频/频谱误差在可接受范围，
    因此作为离线环境的**首选可验证量化路径**，ONNX INT8 仍是部署首选。

    默认输出 ``<checkpoint 同目录>/<stem>.int8.pt``。
    """
    checkpoint = Path(checkpoint)
    if not checkpoint.is_file():
        raise FileNotFoundError(f"找不到 checkpoint: {checkpoint}")
    ckpt = torch.load(str(checkpoint), map_location="cpu", weights_only=False)
    from .text_to_audio import build_text_model_from_checkpoint

    model = build_text_model_from_checkpoint(ckpt, device="cpu").eval()
    quantized = torch.ao.quantization.quantize_dynamic(
        model, {torch.nn.Linear}, dtype=torch.qint8
    )
    out = Path(output) if output else checkpoint.with_suffix(".int8.pt")
    out.parent.mkdir(parents=True, exist_ok=True)
    state = dict(ckpt)
    state["quantized_model"] = quantized.state_dict()
    state["quantization"] = {
        "type": "dynamic_int8",
        "targets": ["torch.nn.Linear"],
        "dtype": "qint8",
    }
    torch.save(state, out)
    return out


def _load_quantized_text_model(ckpt: Dict[str, Any], device):
    from .text_to_audio import build_text_model_from_checkpoint

    model = build_text_model_from_checkpoint(ckpt, device="cpu")
    quantized = torch.ao.quantization.quantize_dynamic(
        model, {torch.nn.Linear}, dtype=torch.qint8
    )
    state = ckpt.get("quantized_model")
    if state is None:
        # 兼容直接保存了 dynamic 模型的旧文件
        state = ckpt.get("model_state_dict")
    if state is not None:
        quantized.load_state_dict(state)
    return quantized.to(device).eval()


# --------------------------------------------------------------------------- #
#                                  CLI                                         #
# --------------------------------------------------------------------------- #
def _params_from_args(args: argparse.Namespace) -> tuple[np.ndarray, int, dict]:
    if args.record is not None:
        db_path = Path(args.database) if args.database else resolve(
            "data/noise_database.json"
        )
        with db_path.open("r", encoding="utf-8") as fh:
            db = json.load(fh)
        rec = db["records"][args.record]
        params = np.array([rec[k] for k in FEATURE_KEYS], dtype=np.float32)
        return params, int(rec["stage_idx"]), rec
    if args.params:
        if Path(args.params).exists():
            with Path(args.params).open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
        else:
            payload = json.loads(args.params)
        stage = int(payload.get("stage_idx", args.stage))
        params = np.array([float(payload[k]) for k in FEATURE_KEYS], dtype=np.float32)
        return params, stage, payload
    raise SystemExit("需要 --record 或 --params（JSON 文件/内联 JSON）")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="参数化噪声合成与 ONNX 导出")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--checkpoint", default=None)
    p.add_argument("--database", default=None,
                   help="记录来源数据库（默认 data/noise_database.json）")
    p.add_argument("--record", type=int, default=None, help="用数据库中第 N 条记录参数做演示")
    p.add_argument("--params", default=None, help="12 维参数 JSON（内联或文件路径）")
    p.add_argument("--stage", type=int, default=0)
    p.add_argument("--out", default="runs/synth/demo.wav")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--export-onnx", action="store_true")
    p.add_argument("--onnx", default=None,
                   help="FP32 ONNX 输出路径（默认取配置 synth.onnx_path）")
    p.add_argument("--quantize", action="store_true",
                   help="导出后生成动态 INT8 量化模型（需 onnxruntime）")
    p.add_argument("--quantized-onnx", default=None,
                   help="INT8 输出路径（默认取配置 synth.quantized_onnx_path）")
    p.add_argument("--opset", type=int, default=17)
    p.add_argument("--save-tracks", action="store_true", help="同时保存三路分离轨")
    return p


def main(argv=None) -> None:
    from .config import Config

    args = build_parser().parse_args(argv)
    cfg = Config.from_file(args.config)
    checkpoint = args.checkpoint or resolve(cfg["synth.checkpoint"])
    if args.export_onnx:
        onnx_path = args.onnx or resolve(cfg.get("synth.onnx_path", "runs/synth/noise_synthesizer.onnx"))
        try:
            out = export_onnx(checkpoint, onnx_path, opset=args.opset)
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            raise SystemExit(1)
        print(f"ONNX 已导出: {out}（{out.stat().st_size / 1e6:.2f} MB）")
        if args.quantize:
            quantized = args.quantized_onnx or resolve(
                cfg.get("synth.quantized_onnx_path", "runs/synth/noise_synthesizer.int8.onnx")
            )
            try:
                qout = quantize_onnx(out, quantized)
            except Exception as exc:
                print(f"INT8 量化失败: {exc}", file=sys.stderr)
                raise SystemExit(1)
            print(f"INT8 量化模型: {qout}（{qout.stat().st_size / 1e6:.2f} MB）")
        return

    engine = SynthesisEngine(checkpoint, device="cpu")
    params, stage, payload = _params_from_args(args)
    leq_range = tuple(cfg.get("infer.leq_range", [40.0, 120.0]))
    seed = args.seed if args.seed is not None else cfg.get("infer.random_seed")
    result = engine.render(params, stage, random_seed=seed, leq_range=leq_range)
    out = Path(args.out)
    write_wav(out, result.audio, int(engine.metadata["sample_rate"]))
    print(
        f"已生成 {out}  {result.audio.shape[1] / engine.metadata['sample_rate']:.1f} s  "
        f"{engine.metadata['sample_rate']} Hz / 24 bit / 2 ch  "
        f"分量 Leq={np.round(result.leq, 2).tolist()} dB(A)  "
        f"混合 Leq={result.total_leq:.2f} dB(A)  用时 {result.elapsed_ms:.1f} ms"
    )
    if args.save_tracks:
        for i, name in enumerate(SOURCE_NAMES):
            write_wav(out.with_name(f"{out.stem}_{name}.wav"), result.tracks[i],
                      int(engine.metadata["sample_rate"]))
        print("三路分量已保存: " + ", ".join(SOURCE_NAMES))


if __name__ == "__main__":
    main()

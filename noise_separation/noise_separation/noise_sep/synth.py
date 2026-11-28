"""合成器标签：把分离结果压缩成「谱模板 + 时域调制 + 三路 Leq」。

为什么不在训练时直接读整张幅度谱？
    5 s @ 65.536 kHz、``n_fft=2048`` 的双通道三路幅度谱是
    ``3×2×1025×641 ≈ 3.9M`` 个点；整库 2356 条约 18 GB（float16），
    DataLoader 每取一个 batch 都要解压十几兆，训练会被 I/O 拖死。

    实际监督信号只需要两个低维投影：

    * **谱模板** ``template[s,c,f]`` —— 对时间取均值后沿频率归一化，
      表达「这个声源在这个飞行状态下长什么样」（BPF 谐波 / 宽带气动 /
      低频环控）；
    * **时域调制** ``modulation[s,c,t]`` —— 对频率取均值后沿时间归一化，
      表达 5 s 内能量的起伏（文档原方案是全时不变的，这里补上时变性）；
    * **分量 Leq** ``leq[s]`` —— 绝对声压级，由分离能量占比 × 混合 Leq
      分解得到，合成时用它把随机相位波形标定回物理 dB(A)。

    三者合计约 1 万个点/片段，压缩后 ~20 KB，整库 < 50 MB。

本模块同时提供 :class:`SynthesizerDataset` 与按录音切分工具，供
:mod:`noise_sep.train_synth` 使用。
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
from torch.utils.data import Dataset

from .database import FEATURE_KEYS, write_json
from .networks import stft
from .stages import NUM_STAGES

SOURCE_NAMES: Tuple[str, str, str] = ("aero", "engine", "hvac")


# --------------------------------------------------------------------------- #
#                       1. 从分离波形生成紧凑标签                                  #
# --------------------------------------------------------------------------- #
def spectral_labels(
    tracks: np.ndarray,
    *,
    n_fft: int = 2048,
    hop_length: int = 512,
    time_frames: int = 641,
    dtype: str = "float16",
) -> Dict[str, np.ndarray]:
    """三路分离波形 ``[3,2,T]`` → 紧凑监督标签。

    Returns:
        ``template [3,2,F]``（沿频率和为 1）、
        ``modulation [3,2,time_frames]``（沿时间均值为 1）、
        ``leq`` 由调用方另行提供（这里不计算，避免重复 A 计权）。
    """
    tracks = np.asarray(tracks, dtype=np.float32)
    if tracks.ndim != 3 or tracks.shape[0] != 3:
        raise ValueError(f"tracks 需为 [3,2,T]，收到 {tracks.shape}")
    x = torch.from_numpy(tracks)
    window = torch.hann_window(n_fft)
    spec = stft(x, n_fft, hop_length, window)  # [3,2,F,T]
    mag = spec.abs().numpy()

    template = mag.mean(axis=-1)  # [3,2,F]
    template = template / (template.sum(axis=-1, keepdims=True) + 1e-8)

    modulation = mag.mean(axis=-2)  # [3,2,T]
    modulation = modulation / (modulation.mean(axis=-1, keepdims=True) + 1e-8)
    modulation = _fit_time_axis(modulation, time_frames)

    return {
        "template": template.astype(dtype),
        "modulation": modulation.astype(dtype),
    }


def _fit_time_axis(modulation: np.ndarray, time_frames: int) -> np.ndarray:
    """把时间轴裁/补到 ``time_frames``（不同 STFT 实现可能差 1–4 帧）。"""
    t = modulation.shape[-1]
    if t == time_frames:
        return modulation
    if t > time_frames:
        return modulation[..., :time_frames]
    pad = time_frames - t
    return np.pad(modulation, ((0, 0), (0, 0), (0, pad)), mode="edge")


def build_synth_database(
    separated_json: str | Path,
    output_json: str | Path | None = None,
    *,
    limit: int = 0,
) -> Dict[str, Any]:
    """从 ``separated_database.json`` 抽取合成器训练所需的紧凑数据库。

    只保留 12 维参数、阶段、三路 Leq 与标签文件路径；原始分离库仍保留完整
    溯源信息。标签文件由 :mod:`noise_sep.extract` 写盘。
    """
    separated_json = Path(separated_json)
    with separated_json.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    records = payload["records"]
    if limit:
        records = records[:limit]

    out_records: List[Dict[str, Any]] = []
    missing = 0
    for rec in records:
        label = rec.get("label_path")
        if not label:
            missing += 1
            continue
        out_records.append(
            {
                "file_path": rec["file_path"],
                "recording": rec.get("recording"),
                "segment": rec.get("segment"),
                "stage_idx": int(rec["stage_idx"]),
                "leq": float(rec["leq"]),
                "leq_aerodynamic": float(rec["leq_aerodynamic"]),
                "leq_engine": float(rec["leq_engine"]),
                "leq_hvac": float(rec["leq_hvac"]),
                "label_path": label,
                **{key: float(rec[key]) for key in FEATURE_KEYS},
            }
        )
    if not out_records:
        raise RuntimeError(
            f"{separated_json} 中没有 label_path；请先用新版 extract 重新分离"
        )

    out = {
        "schema": "noise-synth-database/1.0",
        "source_database": separated_json.name,
        "sample_rate": payload.get("sample_rate", 65_536),
        "n_fft": payload.get("n_fft", 2048),
        "hop_length": payload.get("hop_length", 512),
        "time_frames": int(payload.get("time_frames", 641)),
        "feature_keys": FEATURE_KEYS,
        "stage_names": payload.get(
            "stage_names", ["ground", "takeoff_climb", "cruise", "descent_approach"]
        ),
        "num_stages": int(payload.get("num_stages", NUM_STAGES)),
        "num_records": len(out_records),
        "skipped_without_label": missing,
        "records": out_records,
    }
    if output_json is not None:
        write_json(out, output_json)
    return out


# --------------------------------------------------------------------------- #
#                            2. 合成器训练数据集                                 #
# --------------------------------------------------------------------------- #
class SynthesizerDataset(Dataset):
    """读取紧凑标签，返回 ``(params, stage_onehot, template, modulation, leq)``。

    Args:
        synth_json: :func:`build_synth_database` 生成的 ``synth_database.json``。
        normalizer: 12 维参数归一化器（必须与分离阶段一致）。
        records: 记录子集（训练/验证划分）。
        n_fft / time_frames: 形状校验与必要时的裁剪/补齐。
        augment: 训练时对参数加极小高斯噪声（防止 MLP 对离散参数点过拟合）。
    """

    def __init__(
        self,
        synth_json: str | Path,
        *,
        normalizer,
        records: Optional[Sequence[Dict[str, Any]]] = None,
        n_fft: int = 2048,
        time_frames: int = 641,
        augment: bool = False,
        augment_std: float = 0.01,
        seed: int = 0,
    ):
        self.synth_json = Path(synth_json)
        with self.synth_json.open("r", encoding="utf-8") as fh:
            self.meta = json.load(fh)
        self.root = self.synth_json.parent
        self.records: List[Dict[str, Any]] = list(records or self.meta["records"])
        if not self.records:
            raise RuntimeError("合成器数据集为空")
        self.normalizer = normalizer
        self.feature_keys = list(self.meta.get("feature_keys", FEATURE_KEYS))
        self.n_fft = int(n_fft)
        self.freq_bins = self.n_fft // 2 + 1
        self.time_frames = int(time_frames)
        self.augment = augment
        self.augment_std = float(augment_std)
        self.seed = int(seed)
        self._rng = np.random.default_rng(seed)

    def set_epoch(self, epoch: int) -> None:
        """每个 epoch 重播种参数增强噪声；配合每 epoch 重新 fork 的 worker 生效。"""
        self._rng = np.random.default_rng(self.seed + int(epoch) * 7_919)

    def __len__(self) -> int:
        return len(self.records)

    def _load_label(self, rec: Dict[str, Any]):
        path = Path(rec["label_path"])
        if not path.is_absolute():
            path = self.root / path
        if not path.exists():
            raise FileNotFoundError(f"合成器标签缺失: {path}")
        with np.load(path) as data:
            template = data["template"].astype(np.float32)
            modulation = data["modulation"].astype(np.float32)
        template = _fit_freq_axis(template, self.freq_bins)
        modulation = _fit_time_axis(modulation, self.time_frames)
        return template, modulation

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        rec = self.records[idx]
        template, modulation = self._load_label(rec)

        params = np.array([float(rec[k]) for k in self.feature_keys], dtype=np.float32)
        params = self.normalizer.normalize(params)
        if self.augment:
            params = params + self._rng.normal(0.0, self.augment_std, params.shape).astype(
                np.float32
            )

        onehot = np.zeros(int(self.meta.get("num_stages", NUM_STAGES)), dtype=np.float32)
        onehot[int(rec["stage_idx"])] = 1.0

        leq = np.array(
            [rec["leq_aerodynamic"], rec["leq_engine"], rec["leq_hvac"]],
            dtype=np.float32,
        )
        return {
            "params": torch.from_numpy(params),
            "stage": torch.from_numpy(onehot),
            "template": torch.from_numpy(template),
            "modulation": torch.from_numpy(modulation),
            "leq": torch.from_numpy(leq),
            "idx": torch.tensor(idx, dtype=torch.long),
        }


def _fit_freq_axis(template: np.ndarray, freq_bins: int) -> np.ndarray:
    f = template.shape[-1]
    if f == freq_bins:
        return template
    if f > freq_bins:
        return template[..., :freq_bins]
    # 低频补零、高频补零；然后重新归一化，保持「频率和为 1」的语义
    pad = freq_bins - f
    out = np.pad(template, ((0, 0), (0, 0), (0, pad)), mode="constant")
    return out / (out.sum(axis=-1, keepdims=True) + 1e-8)


@dataclass
class SynthSplit:
    train_records: List[Dict[str, Any]]
    val_records: List[Dict[str, Any]]
    train_recordings: List[str]
    val_recordings: List[str]


def split_synth_records(
    payload: Dict[str, Any], val_fraction: float = 0.1, seed: int = 0
) -> SynthSplit:
    """按录音切分合成器训练/验证集（与分离阶段同样的防泄漏原则）。"""
    records = list(payload["records"])
    recordings = sorted(
        {r["recording"] for r in records}, key=lambda x: int(str(x).split("_")[1])
    )
    if len(recordings) < 2:
        raise ValueError("录音数不足 2，无法切分合成器验证集")
    rng = random.Random(seed)
    shuffled = recordings[:]
    rng.shuffle(shuffled)
    n_val = max(1, min(len(shuffled) - 1, int(round(len(shuffled) * val_fraction))))
    val_set = set(shuffled[:n_val])
    train_records = [r for r in records if r["recording"] not in val_set]
    val_records = [r for r in records if r["recording"] in val_set]
    return SynthSplit(
        train_records=train_records,
        val_records=val_records,
        train_recordings=sorted(set(recordings) - val_set, key=lambda x: int(x.split("_")[1])),
        val_recordings=sorted(val_set, key=lambda x: int(x.split("_")[1])),
    )


def normalizer_from_records(records: Sequence[Dict[str, Any]]):
    """从记录拟合归一化器（仅当分离阶段的 normalizer.json 缺失时兜底）。"""
    from .dataset import ParameterNormalizer

    return ParameterNormalizer.fit(records, FEATURE_KEYS)

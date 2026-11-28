"""PyTorch 数据集：JSON 结构化数据库 → MoM（混合物之混合物）自监督样本。

数据库由 :mod:`noise_sep.sql_database` 从仓库根 ``backend/cockpit.db`` 与
``backend/noise_clips`` 构建。每条记录带 ``file_path``（ch1）与 ``ch2_path``
（ch2）两个**16 bit / 44.1 kHz 单声道 5 s** 片段；:func:`noise_sep.audio.load_stereo`
负责重采样到 65.536 kHz 并拼成 ``(2, 327680)`` 双通道。


每个样本返回：``m1``、``m2``、``mom = m1 + m2``、两组 12 维飞行参数、两个阶段
索引。MoM 的构造遵循 MC-MixIT 的思路，并针对本任务做了三点工程约束：

1. **同阶段配对**：从与 ``m1`` 相同飞行阶段的记录中抽取 ``m2``。不同阶段
   叠加会制造现实中不存在的声学状态（例如地面慢车 + 起飞大推力），让空间
   一致性损失学到错误的签名；阶段分组正是文档所列 4 类物理场景
   （``data.stage_grouped=false`` 可关闭做消融）。
2. **按录音划分、无泄漏**：同一条 recording 的相邻片段强相关，训练/验证必须
   按 recording 切分。划分通过 :func:`split_records` 得到**全局记录下标**，
   两个子集各自持有自己的记录视图，避免旧实现先把记录过滤掉再按下标索引
   造成的错位与泄漏。
3. **可复现随机性**：每个 worker 独立随机数发生器，种子由
   ``seed + epoch + worker_id`` 派生，DDP 下各进程不重复；验证集固定配对。

输入缩放：两个混合相加后的峰值理论可达 1.3（单段峰值实测 ≤0.64），会碰到
±1.0 满幅。``wave_scale`` 把波形整体乘以一个**全局统一**常数（默认 0.5），
不改变片段的相对电平，也不改变 ``leq`` 标签与音频的对应关系；推理与回写
阶段用同一常数还原。
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import torch
from torch.utils.data import Dataset

from .audio import NUM_SAMPLES, SAMPLE_RATE, load_stereo
from .config import WORKSPACE_ROOT, resolve_data
from .database import FEATURE_KEYS, load_database
from .stages import NUM_STAGES

DEFAULT_WAVE_SCALE = 0.5


class ParameterNormalizer:
    """按**训练集**统计量做 z-score，均值/标准差随 checkpoint 一起持久化。

    推理端（ONNX/FastAPI）必须使用同一份统计量；``normalize``/``denormalize``
    保证训练与部署一致。用训练集拟合可避免验证集信息泄漏。
    """

    def __init__(self, mean: np.ndarray | Sequence[float], std: np.ndarray | Sequence[float]):
        self.mean = np.asarray(mean, dtype=np.float32)
        self.std = np.asarray(std, dtype=np.float32)

    @classmethod
    def fit(
        cls, records: Sequence[Dict[str, Any]], keys: Sequence[str] = FEATURE_KEYS
    ) -> "ParameterNormalizer":
        if not records:
            raise ValueError("无法用空记录拟合归一化器")
        values = np.array([[float(r[k]) for k in keys] for r in records], dtype=np.float64)
        mean = values.mean(axis=0)
        std = values.std(axis=0)
        std = np.where(std < 1e-6, 1.0, std)
        return cls(mean, std)

    def normalize(self, values: np.ndarray) -> np.ndarray:
        return ((values - self.mean) / self.std).astype(np.float32)

    def denormalize(self, values: np.ndarray) -> np.ndarray:
        return (values * self.std + self.mean).astype(np.float32)

    @property
    def feature_keys(self) -> List[str]:
        return list(FEATURE_KEYS)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "feature_keys": list(FEATURE_KEYS),
            "mean": self.mean.tolist(),
            "std": self.std.tolist(),
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ParameterNormalizer":
        return cls(payload["mean"], payload["std"])

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with Path(path).open("w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str | Path) -> "ParameterNormalizer":
        with Path(path).open("r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))


def resolve_audio_path(path: str | Path, audio_root: str | Path | None = None) -> Path:
    """解析数据库中的 ``file_path`` / ``ch2_path``。

    优先级：绝对路径 → 相对 ``audio_root``（显式给定且拼接结果存在）→
    :func:`noise_sep.config.resolve_data`（``./backend/noise_clips/...``，相对
    仓库根）。显式 ``audio_root`` 时会把路径中已包含的数据根名（如
    ``noise_clips`` / ``wav_data``）之前的部分裁掉，避免 ``noise_clips/noise_clips``
    双重拼接。
    """
    p = Path(path)
    if p.is_absolute():
        return p
    parts = list(p.parts)
    if parts and parts[0] == ".":
        parts = parts[1:]
    if audio_root is not None:
        root = Path(audio_root)
        trimmed = list(parts)
        for idx, part in enumerate(parts):
            if part == root.name:
                trimmed = parts[idx + 1:]
                break
        candidate = root.joinpath(*trimmed)
        if candidate.exists():
            return candidate
    return resolve_data(p)


class MMomDataset(Dataset):
    """多通道 MixIT 数据集。

    Args:
        json_path: 富数据库（``noise_database.json``）路径。
        audio_root: 覆盖 ``file_path`` 的解析根目录；``None`` 时按工程根目录解析。
        records: 可选的记录子集（训练/验证划分用）。默认使用数据库全部可用记录。
        normalizer: 参数归一化器；``None`` 时由当前 ``records`` 现算（仅应在
            训练集上这样用）。
        stage_grouped: 是否强制 ``m2`` 与 ``m1`` 同阶段。
        exclude_missing: 跳过音频缺失或被标记 ``excluded`` 的记录。
        random_second: 是否随机抽取 ``m2``（验证集关闭以获得确定性）。
        wave_scale: 波形整体缩放系数（训练与推理必须一致）。
        seed: 随机种子。
    """

    def __init__(
        self,
        json_path: str | Path,
        *,
        audio_root: str | Path | None = None,
        records: Optional[Sequence[Dict[str, Any]]] = None,
        normalizer: Optional[ParameterNormalizer] = None,
        stage_grouped: bool = True,
        exclude_missing: bool = True,
        random_second: bool = True,
        wave_scale: float = DEFAULT_WAVE_SCALE,
        seed: int = 0,
    ):
        json_path = Path(json_path)
        db = load_database(json_path)
        self.meta: Dict[str, Any] = db
        self.json_path = json_path
        self.audio_root = Path(audio_root) if audio_root is not None else None
        pool = list(records) if records is not None else list(db["records"])
        if exclude_missing:
            pool = [r for r in pool if r.get("audio_exists", True) and not r.get("excluded", False)]
        if not pool:
            raise RuntimeError(f"{json_path} 中没有可用音频记录")
        self.records: List[Dict[str, Any]] = pool
        self.feature_keys = db.get("feature_keys", FEATURE_KEYS)
        self.normalizer = normalizer or ParameterNormalizer.fit(pool, self.feature_keys)
        self.stage_grouped = stage_grouped
        self.random_second = random_second
        self.wave_scale = float(wave_scale)
        self.seed = seed
        self._epoch = 0
        self._rng: Optional[random.Random] = None

        self.num_samples = int(db.get("num_samples_per_clip", NUM_SAMPLES))
        self.sample_rate = int(db.get("sample_rate", SAMPLE_RATE))

        self.params = np.array(
            [[float(r[k]) for k in self.feature_keys] for r in pool], dtype=np.float32
        )
        self.stages = np.array([int(r["stage_idx"]) for r in pool], dtype=np.int64)
        self.index_by_stage: Dict[int, np.ndarray] = {
            s: np.flatnonzero(self.stages == s) for s in range(NUM_STAGES)
        }
        self._rgbs_pool = np.arange(len(pool))

    # ------------------------------------------------------------------ utils
    def set_epoch(self, epoch: int) -> None:
        """DDP/多 worker：每个 epoch 调用一次，使抽样不同且可复现。"""
        self._epoch = int(epoch)
        self._rng = None

    def _rng_for_call(self) -> random.Random:
        if self._rng is None:
            worker = torch.utils.data.get_worker_info()
            worker_id = worker.id if worker is not None else 0
            self._rng = random.Random(self.seed * 1_000_003 + self._epoch * 7_919 + worker_id)
        return self._rng

    def feature_vector(self, idx: int, normalize: bool = True) -> np.ndarray:
        vec = self.params[idx]
        return self.normalizer.normalize(vec) if normalize else vec

    def raw_features(self, idx: int) -> np.ndarray:
        return self.params[idx].copy()

    def stage_onehot(self, idx: int) -> np.ndarray:
        vec = np.zeros(NUM_STAGES, dtype=np.float32)
        vec[int(self.stages[idx])] = 1.0
        return vec

    def pair_partner(self, idx: int) -> int:
        """确定性配对伙伴（``idx+1`` 环绕），用于验证/推理与静态导出。"""
        n = len(self.records)
        return (idx + 1) % n

    def _pick_second(self, idx: int) -> int:
        """选择构成 MoM 的第二个混合片段。"""
        n = len(self.records)
        if n < 2:
            return idx
        if not self.random_second:
            return self.pair_partner(idx)
        rng = self._rng_for_call()
        if self.stage_grouped:
            stage = int(self.stages[idx])
            pool = self.index_by_stage.get(stage, self._rgbs_pool)
            if len(pool) < 2:
                pool = self._rgbs_pool
        else:
            pool = self._rgbs_pool
        choice = int(pool[rng.randrange(len(pool))])
        if choice == idx:
            # 取池内下一个，绝不与自身配对
            pos = int(np.flatnonzero(pool == idx)[0]) if idx in pool else -1
            choice = int(pool[(pos + 1) % len(pool)])
        return choice

    # ---------------------------------------------------------------- dunder
    def __len__(self) -> int:
        return len(self.records)

    def record(self, idx: int) -> Dict[str, Any]:
        return self.records[idx]

    def load_audio(self, idx: int) -> torch.Tensor:
        rec = self.records[idx]
        ch1 = resolve_audio_path(rec["file_path"], self.audio_root)
        ch2_raw = rec.get("ch2_path")
        ch2 = resolve_audio_path(ch2_raw, self.audio_root) if ch2_raw else ch1
        if not ch1.exists():
            raise FileNotFoundError(f"数据库中记录的 wav 不存在: {ch1}")
        wav = load_stereo(ch1, ch2 if ch2 != ch1 else ch1, self.num_samples)
        return torch.from_numpy(wav * self.wave_scale)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        jdx = self._pick_second(idx)
        m1 = self.load_audio(idx)
        m2 = self.load_audio(jdx)
        return {
            "m1": m1,
            "m2": m2,
            "mom": m1 + m2,
            "params1": torch.from_numpy(self.feature_vector(idx)),
            "params2": torch.from_numpy(self.feature_vector(jdx)),
            "stage1": torch.from_numpy(self.stage_onehot(idx)),
            "stage2": torch.from_numpy(self.stage_onehot(jdx)),
            "idx1": torch.tensor(idx, dtype=torch.long),
            "idx2": torch.tensor(jdx, dtype=torch.long),
        }


@dataclass
class Split:
    """按录音划分的结果：两组的**全局记录下标**。"""

    train_idx: List[int]
    val_idx: List[int]
    train_recordings: List[str]
    val_recordings: List[str] = field(default_factory=list)


def split_records(
    db: Dict[str, Any],
    val_fraction: float = 0.1,
    seed: int = 0,
    exclude_missing: bool = True,
) -> Split:
    """按录音划分训练/验证集（防止同一录音片段泄漏到两侧）。

    Returns:
        :class:`Split`，``*_idx`` 指向 ``db["records"]`` 的**原始下标**。
    """
    records = list(db["records"])
    usable = [
        i for i, r in enumerate(records)
        if not exclude_missing or (r.get("audio_exists", True) and not r.get("excluded", False))
    ]
    recordings = sorted(
        {records[i]["recording"] for i in usable}, key=lambda x: int(x.split("_")[1])
    )
    if len(recordings) < 2:
        raise ValueError("录音数量不足 2，无法划分训练/验证集")
    rng = random.Random(seed)
    shuffled = recordings[:]
    rng.shuffle(shuffled)
    n_val = max(1, min(len(shuffled) - 1, int(round(len(shuffled) * val_fraction))))
    val_rec = set(shuffled[:n_val])
    train_rec = set(shuffled[n_val:])
    train_idx = [i for i in usable if records[i]["recording"] in train_rec]
    val_idx = [i for i in usable if records[i]["recording"] in val_rec]
    return Split(
        train_idx=train_idx,
        val_idx=val_idx,
        train_recordings=sorted(train_rec, key=lambda x: int(x.split("_")[1])),
        val_recordings=sorted(val_rec, key=lambda x: int(x.split("_")[1])),
    )


def make_datasets(
    json_path: str | Path,
    *,
    val_fraction: float = 0.1,
    seed: int = 0,
    audio_root: str | Path | None = None,
    stage_grouped: bool = True,
    wave_scale: float = DEFAULT_WAVE_SCALE,
    exclude_missing: bool = True,
) -> tuple[MMomDataset, MMomDataset, ParameterNormalizer, Split]:
    """构建训练/验证数据集。

    归一化器只在**训练集**上拟合；验证集按全局下标取记录，配对固定。
    """
    db = load_database(json_path)
    split = split_records(db, val_fraction=val_fraction, seed=seed, exclude_missing=exclude_missing)
    all_records = db["records"]
    train_records = [all_records[i] for i in split.train_idx]
    val_records = [all_records[i] for i in split.val_idx]
    normalizer = ParameterNormalizer.fit(train_records)
    train_set = MMomDataset(
        json_path, audio_root=audio_root, records=train_records,
        normalizer=normalizer, stage_grouped=stage_grouped,
        random_second=True, wave_scale=wave_scale, seed=seed,
    )
    val_set = MMomDataset(
        json_path, audio_root=audio_root, records=val_records,
        normalizer=normalizer, stage_grouped=stage_grouped,
        random_second=False, wave_scale=wave_scale, seed=seed,
    )
    return train_set, val_set, normalizer, split

"""文本分支训练数据：飞行参数记录 → (需求文字, 12 维目标, 字段掩码)。

数据来源与 :mod:`noise_sep.synth` 相同：``synth_database.json`` 的每条记录都
带有 12 维飞行参数、阶段与三路 Leq；:class:`~noise_sep.text_templates.
ScenarioTemplateGenerator` 按记录改写出一条中文需求文字。

要点
----
1. **不泄漏声级**：模板默认不写 Leq（``include_leq=False``），Leq 是声学标签；
2. **字段掩码**：句子明确写出的字段 → ``stated_mask=1``，由世界知识推断的
   字段 → ``stated_mask=0``，损失里降权（见
   :class:`~noise_sep.losses.TextConditionLoss`）；
3. **防泄漏**：训练/验证按录音切分（沿用 :func:`split_synth_records`），
   因此验证集句子不会来自训练录音；
4. **确定性**：同一条记录在同一个 ``epoch`` 下生成的句子固定，便于复现与
   验证集早停；训练时每个 epoch 换一组模板。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
from torch.utils.data import Dataset

from .database import FEATURE_KEYS
from .stages import NUM_STAGES
from .text_templates import ScenarioTemplateGenerator, TextSample

# 模板字段 → 12 维参数键
FIELD_TO_KEYS: Dict[str, Tuple[str, ...]] = {
    "stage": (),
    "alt": ("alt", "hp"),
    "cas": ("ias",),
    "tas": ("tas",),
    "mach": ("mach",),
    "pitch": ("pitch",),
    "roll": ("roll",),
    "n1": ("N1",),
    "n2": ("N2",),
    "sat": ("sat",),
    "tat": ("tat",),
    "leq": ("leq",),
}


def stated_mask_from_fields(
    stated_fields: Sequence[str], feature_keys: Sequence[str] = FEATURE_KEYS
) -> np.ndarray:
    """模板字段名列表 → 与 ``feature_keys`` 对齐的 0/1 掩码。"""
    mask = np.zeros(len(feature_keys), dtype=np.float32)
    index = {key: i for i, key in enumerate(feature_keys)}
    for field in stated_fields:
        for key in FIELD_TO_KEYS.get(str(field), ()):
            if key in index:
                mask[index[key]] = 1.0
    return mask


@dataclass
class TextRecord:
    """一条可直接训练的文本样本（渲染成张量前的中间形态）。"""

    text: str
    params: np.ndarray          # [12] 物理量
    stage_idx: int
    stated_mask: np.ndarray     # [12] float32
    record_key: str


class TextSynthesizerDataset(Dataset):
    """文本条件合成器数据集（``Dataset`` 接口）。

    Args:
        synth_json: ``synth_database.json``；只用到其中的 12 维参数 / 阶段，
            三路 Leq 会作为可选声学监督（``use_leq_targets``）。
        normalizer: 12 维参数归一化器（与声学合成器同一份）。
        records: 记录子集（训练/验证划分）。
        max_len: 文字字节上限（与 ONNX 图一致）。
        variants: 每个 epoch 使用的模板变体序列。
        seed: 模板随机种子。
        augment: 是否对参数加极小高斯噪声（防止对离散数值过拟合）。
    """

    def __init__(
        self,
        synth_json: str | Path,
        *,
        normalizer,
        records: Optional[Sequence[Dict[str, Any]]] = None,
        max_len: int = 192,
        variants: Sequence[str] = ("full", "medium", "sparse"),
        seed: int = 0,
        augment: bool = False,
        augment_std: float = 0.01,
        epoch: int = 0,
        with_labels: bool = False,
    ):
        self.synth_json = Path(synth_json)
        with self.synth_json.open("r", encoding="utf-8") as fh:
            self.meta = json.load(fh)
        self.records: List[Dict[str, Any]] = list(records or self.meta["records"])
        if not self.records:
            raise RuntimeError("文本数据集为空")
        self.normalizer = normalizer
        self.feature_keys = list(self.meta.get("feature_keys", FEATURE_KEYS))
        self.max_len = int(max_len)
        self.variants = tuple(variants) or ("full",)
        self.seed = int(seed)
        self.augment = bool(augment)
        self.augment_std = float(augment_std)
        self.epoch = int(epoch)
        self.with_labels = bool(with_labels)
        self.generator = ScenarioTemplateGenerator(seed=self.seed)
        self._rng = np.random.default_rng(self.seed + self.epoch * 7_919)
        # 声学标签（谱模板 / 时域调制）复用声学合成器的数据集，避免重复实现。
        # joint 阶段才需要，Stage A 不加载（省掉整库标签 I/O）。
        self._labels = None

    def _acoustic_labels(self, idx: int):
        """返回该条记录的 ``(template, modulation)``；Stage A 不加载标签。

        ``with_labels=False``（默认）时返回零张量：Stage A 的损失只用到
        ``params_pred`` / ``stage_logits``，但 DataLoader 仍然要求每个样本
        有形状一致的张量。旧实现此处直接返回 ``None``，随后
        ``labels["template"]`` 抛 ``TypeError``，导致文本训练在 Stage A
        下无法启动。
        """
        if not self.with_labels:
            freq_bins = int(self.meta.get("n_fft", 2048)) // 2 + 1
            time_frames = int(self.meta.get("time_frames", 641))
            return {
                "template": np.zeros((3, 2, freq_bins), dtype=np.float32),
                "modulation": np.ones((3, 2, time_frames), dtype=np.float32),
            }
        if self._labels is None:
            from .synth import SynthesizerDataset

            self._labels = SynthesizerDataset(
                self.synth_json,
                normalizer=self.normalizer,
                records=self.records,
                n_fft=int(self.meta.get("n_fft", 2048)),
                time_frames=int(self.meta.get("time_frames", 641)),
                augment=False,
                seed=self.seed,
            )
        return self._labels[idx]

    # ------------------------------------------------------------------ api
    def set_epoch(self, epoch: int) -> None:
        self.epoch = int(epoch)
        self._rng = np.random.default_rng(self.seed + self.epoch * 7_919)

    def __len__(self) -> int:
        return len(self.records)

    def sample(self, idx: int, *, epoch: Optional[int] = None) -> TextRecord:
        rec = self.records[idx]
        epoch = self.epoch if epoch is None else int(epoch)
        variant = self.variants[idx % len(self.variants)]
        sample: TextSample = self.generator.sample(
            rec, variant, index=idx, epoch=epoch + idx
        )
        params = np.array([float(rec[k]) for k in self.feature_keys], dtype=np.float32)
        return TextRecord(
            text=sample.text,
            params=params,
            stage_idx=int(rec["stage_idx"]),
            stated_mask=stated_mask_from_fields(sample.stated_fields, self.feature_keys),
            record_key=sample.record_key,
        )

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        record = self.sample(idx)
        from .text_to_audio import encode_text_bytes

        ids = encode_text_bytes(record.text, self.max_len)
        params = self.normalizer.normalize(record.params)
        if self.augment:
            params = params + self._rng.normal(
                0.0, self.augment_std, params.shape
            ).astype(np.float32)
        onehot = np.zeros(int(self.meta.get("num_stages", NUM_STAGES)), dtype=np.float32)
        onehot[record.stage_idx] = 1.0

        rec = self.records[idx]
        leq = np.array(
            [rec["leq_aerodynamic"], rec["leq_engine"], rec["leq_hvac"]],
            dtype=np.float32,
        )
        labels = self._acoustic_labels(idx)
        return {
            "text_ids": torch.from_numpy(ids.astype(np.int64)),
            "params": torch.from_numpy(params.astype(np.float32)),
            "params_abs": torch.from_numpy(record.params.astype(np.float32)),
            "stage": torch.from_numpy(onehot),
            "stage_idx": torch.tensor(record.stage_idx, dtype=torch.long),
            "stated_mask": torch.from_numpy(record.stated_mask),
            "leq": torch.from_numpy(leq),
            "template": labels["template"],
            "modulation": labels["modulation"],
            "idx": torch.tensor(idx, dtype=torch.long),
        }


__all__ = [
    "FIELD_TO_KEYS",
    "TextRecord",
    "TextSynthesizerDataset",
    "stated_mask_from_fields",
]

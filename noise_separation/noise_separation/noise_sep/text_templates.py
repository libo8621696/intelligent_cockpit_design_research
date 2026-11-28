"""由飞行参数记录合成中文「任务场景需求」文字，用于训练文本分支。

为什么需要模板生成
------------------
数据库里的 2376 条记录只有 12 维数值参数，没有自然语言。要让 ONNX 图内的
文本编码器真正学会「大推力爬升」对应高 N1、「下降进近」对应低推力等语义，
必须构造 (文字, 参数, 阶段) 配对。这里按字段池随机改写，生成三种信息量：

* ``full``   —— 5–7 个字段齐全（高度、空速、俯仰、推力/阶段等）；
* ``medium`` —— 3–4 个字段；
* ``sparse`` —— 1–2 个字段（只保留阶段/推力线索，避免句子完全不可辨识）。

要点：

1. **确定性**：每条记录的模板由 ``sha256(seed, recording, segment, variant,
   epoch)`` 播种，不依赖文件遍历顺序，训练/验证集构成稳定且可复现。
2. **防泄漏**：训练/验证按录音切分（沿用 :func:`split_synth_records`），
   因此验证集句子不可能来自训练录音。
3. **不泄漏声级**：默认绝不把 Leq 写进文字（Leq 是声学标签）。
4. **覆盖解析器词表**：阶段/推力同义词与 ``scenario._STAGE_KEYWORDS`` /
   ``_HIGH_THRUST`` 等一致，保证生成的句子对现有正则解析器也可解析，
   便于做“文字 → 结构化字段”的监督与端到端回归。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .stages import NUM_STAGES

FT_PER_M = 3.280839895

# --------------------------------------------------------------------------- #
#                        词池（与 scenario.py 语义一致）                         #
# --------------------------------------------------------------------------- #
_STAGE_CLAUSES: Tuple[Tuple[int, Tuple[str, ...]], ...] = (
    (0, ("现在在地面滑行", "飞机处于地面慢车状态", "当前在地面等待起飞",
         "正在跑道滑跑阶段", "地面滑行段")),
    (1, ("开始大推力爬升", "正在起飞爬升", "飞机处于上升阶段",
         "当前在爬升过程中", "正在复飞拉起", "处于起飞推力状态")),
    (2, ("当前处于巡航阶段", "飞机稳定平飞", "正在航路巡航",
         "当前为巡航状态", "处于平飞段")),
    (3, ("开始下降进近", "正在下滑进近", "飞机处于下降阶段",
         "当前在下高过程", "准备着陆下滑", "进入进近段")),
)

_HIGH_THRUST = ("大推力", "高推力", "最大推力", "起飞推力", "全推力")
_MEDIUM_THRUST = ("中等推力", "巡航推力", "中推力")
_LOW_THRUST = ("小推力", "减推力", "慢车", "低推力")

_LEAD_INS = ("", "请生成这样一段噪声：", "任务场景如下：", "现在", "当前状态为：", "场景需求：")
_SEPARATORS = ("，", "，", "。", "；")
_ALT_TEMPLATES = (
    "在{alt}英尺高度", "高度为{alt}英尺", "海拔约{alt}英尺", "当前高度{alt}ft",
)
_ALT_M_TEMPLATES = (
    "在{alt}米高度", "高度约{alt}米", "海拔约{alt}米",
)
_CAS_TEMPLATES = (
    "修正空速{cas}节", "校准空速为{cas}节", "CAS {cas}节", "空速约{cas}节",
)
_PITCH_TEMPLATES = ("俯仰角为{pitch}度", "俯仰{pitch}度", "姿态俯仰角约{pitch}度")
_ROLL_TEMPLATES = ("滚转角为{roll}度", "横滚约{roll}度", "滚转{roll}度")
_N1_TEMPLATES = ("N1转速为{n1}%", "风扇转速约{n1}%", "低压转速N1 {n1}%")
_N2_TEMPLATES = ("N2转速为{n2}%", "核心机转速约{n2}%", "高压转速N2 {n2}%")
_SAT_TEMPLATES = ("静温{sat}摄氏度", "SAT约{sat}度", "外界静温{sat}°C")
_TAT_TEMPLATES = ("总温{tat}摄氏度", "TAT约{tat}度")

VARIANT_FIELDS: Dict[str, Tuple[str, ...]] = {
    "full": ("stage", "alt", "cas", "pitch", "n1", "sat"),
    "medium": ("stage", "alt", "cas", "pitch"),
    "sparse": ("stage", "alt"),
}


@dataclass(frozen=True)
class TextSample:
    """一条 (需求文字, 记录键) 样本。"""

    text: str
    record_key: str
    variant: str
    stated_fields: Tuple[str, ...]


def template_seed(
    base_seed: int,
    record_key: str,
    variant: str,
    epoch: int = 0,
) -> int:
    """稳定播种：只依赖内容，不依赖遍历顺序。"""
    digest = hashlib.sha256(
        f"{int(base_seed)}|{record_key}|{variant}|{int(epoch)}".encode("utf-8")
    ).digest()
    return int.from_bytes(digest[:8], "little")


def _format_number(value: float, decimals: int = 0) -> str:
    if decimals <= 0:
        return str(int(round(float(value))))
    return f"{float(value):.{decimals}f}".rstrip("0").rstrip(".") or "0"


_PUNCT_TAIL = "，。；：,.;:"


def _join_clauses(clauses: Sequence[str], rng: np.random.Generator) -> str:
    """把短语连成一段需求文字，避免出现「：；」这类连续标点。"""
    clauses = [str(c).strip(_PUNCT_TAIL).strip() for c in clauses]
    clauses = [c for c in clauses if c]
    if not clauses:
        return "请生成一段驾驶舱噪声"
    out = clauses[0]
    for clause in clauses[1:]:
        out += str(rng.choice(_SEPARATORS)) + clause
    return out + "。"


class ScenarioTemplateGenerator:
    """把数据库记录改写为中文需求文字。

    Args:
        seed: 基础随机种子；与 ``epoch`` 共同决定每次采样。
        omission_fields: 额外允许省略的字段名（在变体字段基础上再随机去掉）。
        include_duration: 是否附带“时长 N 秒”等句式。
        units_mix: 高度用「米」的比例（其余用英尺）。
        synonyms: 是否使用同义短语（关闭则固定一种说法，用于消融）。
    """

    def __init__(
        self,
        seed: int = 0,
        *,
        units_mix: float = 0.3,
        include_duration: bool = False,
        include_leq: bool = False,
        synonyms: bool = True,
    ):
        self.seed = int(seed)
        self.units_mix = float(units_mix)
        self.include_duration = bool(include_duration)
        self.include_leq = bool(include_leq)
        self.synonyms = bool(synonyms)

    # ------------------------------------------------------------------ core
    @staticmethod
    def record_key(record: Dict[str, Any], index: int = 0) -> str:
        recording = record.get("recording")
        segment = record.get("segment")
        if recording is not None and segment is not None:
            return f"{recording}:{int(segment):04d}"
        if recording is not None:
            return f"{recording}:{index:04d}"
        return f"record:{index:04d}"

    def _thrust_word(self, record: Dict[str, Any], rng: np.random.Generator) -> Optional[str]:
        n1 = record.get("N1")
        stage = int(record.get("stage_idx", 2))
        words: Tuple[str, ...]
        if stage in (1,):
            words = _HIGH_THRUST
        elif stage == 0:
            words = _LOW_THRUST
        elif stage == 3:
            words = _LOW_THRUST + _MEDIUM_THRUST
        else:
            words = _MEDIUM_THRUST
        if n1 is not None:
            try:
                value = float(n1)
            except (TypeError, ValueError):
                value = None
            if value is not None:
                if value >= 88.0:
                    words = _HIGH_THRUST
                elif value <= 65.0:
                    words = _LOW_THRUST
        return str(rng.choice(words))

    def _clause_for(
        self, field: str, record: Dict[str, Any], rng: np.random.Generator
    ) -> str:
        if field == "stage":
            stage = int(record.get("stage_idx", 2)) % NUM_STAGES
            clauses = dict(_STAGE_CLAUSES)[stage]
            base = str(rng.choice(clauses))
            if stage in (0, 1, 3) and rng.random() < 0.7:
                base = f"{base}，{self._thrust_word(record, rng)}"
            elif stage == 2 and rng.random() < 0.5:
                base = f"{base}，{self._thrust_word(record, rng)}"
            return base
        if field == "alt":
            alt_ft = float(record.get("alt", record.get("hp", 0.0)) or 0.0)
            if rng.random() < self.units_mix:
                alt_m = alt_ft / FT_PER_M
                return str(rng.choice(_ALT_M_TEMPLATES)).format(
                    alt=_format_number(alt_m, 0)
                )
            return str(rng.choice(_ALT_TEMPLATES)).format(alt=_format_number(alt_ft, 0))
        if field == "cas":
            cas = float(record.get("ias", 0.0) or 0.0)
            return str(rng.choice(_CAS_TEMPLATES)).format(cas=_format_number(cas, 0))
        if field == "pitch":
            pitch = float(record.get("pitch", 0.0) or 0.0)
            return str(rng.choice(_PITCH_TEMPLATES)).format(
                pitch=_format_number(pitch, 1)
            )
        if field == "roll":
            roll = float(record.get("roll", 0.0) or 0.0)
            return str(rng.choice(_ROLL_TEMPLATES)).format(
                roll=_format_number(roll, 1)
            )
        if field == "n1":
            n1 = float(record.get("N1", 0.0) or 0.0)
            return str(rng.choice(_N1_TEMPLATES)).format(n1=_format_number(n1, 1))
        if field == "n2":
            n2 = float(record.get("N2", 0.0) or 0.0)
            return str(rng.choice(_N2_TEMPLATES)).format(n2=_format_number(n2, 1))
        if field == "sat":
            sat = float(record.get("sat", 0.0) or 0.0)
            return str(rng.choice(_SAT_TEMPLATES)).format(sat=_format_number(sat, 0))
        if field == "tat":
            tat = float(record.get("tat", 0.0) or 0.0)
            return str(rng.choice(_TAT_TEMPLATES)).format(tat=_format_number(tat, 0))
        if field == "leq" and self.include_leq:
            leq = float(record.get("leq", 0.0) or 0.0)
            return f"等效声级约{_format_number(leq, 0)}分贝"
        raise KeyError(f"未知字段: {field}")

    # ------------------------------------------------------------------ API
    def sample(
        self,
        record: Dict[str, Any],
        variant: str = "full",
        *,
        index: int = 0,
        epoch: int = 0,
    ) -> TextSample:
        if variant not in VARIANT_FIELDS:
            raise ValueError(f"未知变体 {variant}；可选 {sorted(VARIANT_FIELDS)}")
        key = self.record_key(record, index)
        rng = np.random.default_rng(template_seed(self.seed, key, variant, epoch))
        fields = list(VARIANT_FIELDS[variant])
        # 在变体基础上再随机去掉 0–1 个非阶段字段，增加省略多样性
        optional = [f for f in fields if f != "stage"]
        if optional and rng.random() < 0.35:
            fields.remove(str(rng.choice(optional)))
        rng.shuffle(fields)
        clauses = [str(rng.choice(_LEAD_INS))]
        for field in fields:
            clauses.append(self._clause_for(field, record, rng))
        if self.include_duration and rng.random() < 0.25:
            clauses.append(f"持续{int(rng.integers(3, 11))}秒")
        text = _join_clauses(clauses, rng)
        return TextSample(
            text=text,
            record_key=key,
            variant=variant,
            stated_fields=tuple(f for f in fields if f != "stage") + ("stage",),
        )

    def samples(
        self, record: Dict[str, Any], n: int = 3, *, index: int = 0, epoch: int = 0
    ) -> List[TextSample]:
        """生成 ``n`` 条变体样本（依次取 full → medium → sparse 循环）。"""
        order = ["full", "medium", "sparse"]
        out: List[TextSample] = []
        for i in range(int(n)):
            variant = order[i % len(order)]
            out.append(self.sample(record, variant, index=index, epoch=epoch + i))
        return out


__all__ = [
    "ScenarioTemplateGenerator",
    "TextSample",
    "VARIANT_FIELDS",
    "template_seed",
]

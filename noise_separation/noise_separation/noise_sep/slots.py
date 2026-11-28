"""ONNX 图内的「数值槽」解码器：把需求文字里的数字绑定到飞行参数字段。

为什么需要它
------------
纯卷积编码 + masked mean/max 池化只能给出「这句话大概是什么场景」的句向量，
无法把「18000」绑定到高度、「5」绑定到俯仰、「250」绑定到空速。同一句话里
交换两个长度相同的数（如 3 和 5）时，句向量几乎不变；而这两个数字对最终
声学条件的影响完全不同。

本模块用**确定性规则**（无可训练权重）在图内完成三件事：

1. **数字扫描**：UTF-8 字节流上的连续数字段（允许一个小数点、可选负号）。
   用固定最大长度 ``K`` 的「连续性乘积 + 前缀扫描」求整数部分、小数部分与
   位权，不需要 ``Gather`` / ``Loop`` / ``NonZero`` / 动态索引；
2. **字段绑定**：每个飞行参数有「名称词」和「单位词」两组字节关键字。
   绑定遵循两条中文需求句的通行写法，并且**不跨越子句分隔符**：

   * 名称通常在数字**左侧**（「俯仰角为 5 度」「修正空速 250 节」）；
   * 单位通常在数字**右侧**（「18000 英尺」「62.5 %」）；
   * 中文逗号 / 分号 / 句号把需求拆成若干子句，数字只与**同一子句内**的
     关键字配对——否则「俯仰角为 5 度，修正空速 250 节」里的 5 会被
     「空速」抢走。

   同一字段出现多个数字时取最靠前的一个；
3. **阶段判定**：地面 / 起飞爬升 / 巡航 / 下降进近四组关键字计分，
   取得分最高者（全零时输出均匀分布并置 ``stage_mask=0``）。

所有算子均为 opset 17 原生算子（``Equal/Cast/Mul/Add/Sub/Div/Pow/ReduceSum/
ReduceMin/ReduceMax/Expand/Where/Pad/Slice``），不含 ``Gather``、``Loop``、
``NonZero``，因此导出稳定，也适合放进 INT8 动态量化图的非量化部分。

数值单位
--------
高度同时支持英尺与米（米在图内乘 ``FT_PER_M`` 换算为英尺）；其余字段使用
数据库中记录的单位（N1/N2 为 %，姿态为度，空速为节，温度为 °C，Leq 为 dB(A)）。

与学习分支的关系
----------------
解码结果与学习分支**融合**（见
:meth:`noise_sep.text_model.TextConditionedNoiseSynthesizer.fuse`）：文字中
明确写出的字段以解码值为准，未写出的字段由文本编码器预测；解码值与 mask
同时作为特征喂给学习头，让未写字段的推断与已写数值保持一致。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from .database import FEATURE_KEYS
from .stages import NUM_STAGES

FT_PER_M = 3.280839895

# 子句分隔符：NFKC 后全角逗号/分号/冒号变成 ASCII，句号与顿号保留中日韩码位。
CLAUSE_SEPARATORS: Tuple[str, ...] = (",", ";", ":", "。", "、", "！", "？", "!", "?")

# 大常数：表示「该配对无效」。取 1e6 远大于窗口距离，且不会与距离混淆。
_FAR = 1.0e6


# --------------------------------------------------------------------------- #
#                            字段词表                                          #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class FieldSpec:
    """一个飞行参数的字节关键字规则。

    ``mode`` 决定名称词与单位词的组合方式：

    * ``"name"``：名称词命中即可；
    * ``"unit"``：单位词命中即可；
    * ``"name_and_unit"``：两者都要命中（如「高度 18000 米」）；
    * ``"unit_or_name"``：单位或名称任一命中（如「18000 英尺」「高度 18000」）。

    ``exclude_units`` 用于排除歧义：英尺高度规则必须排除「米」，否则
    「18000 米」会同时命中英尺与米两条规则。
    """

    key: str
    name_terms: Tuple[str, ...] = ()
    unit_terms: Tuple[str, ...] = ()
    mode: str = "name"
    scale: float = 1.0
    exclude_units: Tuple[str, ...] = ()


# 词表与 noise_sep.scenario 的正则显式解析、noise_sep.text_templates 的模板
# 词池保持一致：模板生成的句子一定能被本规则命中。
FIELD_SPECS: Tuple[FieldSpec, ...] = (
    FieldSpec(
        "alt",
        name_terms=("高度", "海拔", "altitude"),
        unit_terms=("英尺", "呎", "ft", "feet", "foot"),
        mode="unit_or_name",
        exclude_units=("米", "公尺"),
    ),
    FieldSpec(
        "alt_m",
        name_terms=("高度", "海拔"),
        unit_terms=("米", "公尺"),
        mode="name_and_unit",
        scale=FT_PER_M,
    ),
    FieldSpec(
        "ias",
        name_terms=("修正空速", "校准空速", "空速", "cas", "calibrated airspeed"),
        unit_terms=("节", "kt", "kts", "knots"),
        mode="unit_or_name",
    ),
    FieldSpec(
        "tas",
        name_terms=("真实空速", "真空速", "tas", "true airspeed"),
        unit_terms=("节", "kt", "kts", "knots"),
        mode="name",
    ),
    FieldSpec("mach", name_terms=("马赫", "mach"), mode="name"),
    FieldSpec(
        "pitch",
        name_terms=("俯仰", "pitch"),
        unit_terms=("度", "°", "deg"),
        mode="name",
    ),
    FieldSpec(
        "roll",
        name_terms=("滚转", "横滚", "roll"),
        unit_terms=("度", "°", "deg"),
        mode="name",
    ),
    FieldSpec(
        "N1",
        name_terms=("n1", "低压转速", "风扇转速"),
        unit_terms=("%",),
        mode="name",
    ),
    FieldSpec(
        "N2",
        name_terms=("n2", "高压转速", "核心机转速"),
        unit_terms=("%",),
        mode="name",
    ),
    FieldSpec(
        "sat",
        name_terms=("静温", "sat"),
        unit_terms=("摄氏度", "°c", "度"),
        mode="name",
    ),
    FieldSpec(
        "tat",
        name_terms=("总温", "全温", "tat"),
        unit_terms=("摄氏度", "°c", "度"),
        mode="name",
    ),
    FieldSpec("leq", name_terms=("laeq", "等效声级", "声压级", "分贝"), mode="name"),
)

# 阶段关键字。模板里「大推力」总与爬升同现，因此直接并入爬升组。
STAGE_KEYWORDS: Tuple[Tuple[str, ...], ...] = (
    ("地面", "滑行", "慢车", "停机", "跑道", "等待起飞"),
    ("起飞", "爬升", "上升", "复飞", "拉起", "大推力", "全推力", "高推力", "起飞推力"),
    ("巡航", "平飞", "航路", "稳定平飞"),
    ("下降", "进近", "着陆", "落地", "下滑", "下高", "减速"),
)

# 十二维参数在 values 里的固定顺序
SLOT_KEYS: Tuple[str, ...] = tuple(FEATURE_KEYS)


def _utf8_bytes(text: str) -> Tuple[int, ...]:
    return tuple(text.lower().encode("utf-8"))


# --------------------------------------------------------------------------- #
#                            图内辅助算子                                      #
# --------------------------------------------------------------------------- #
def _shift_left(x: torch.Tensor, k: int) -> torch.Tensor:
    """``y[..., i] = x[..., i + k]``（右侧补 0）。

    用 ``Concat(切片, 零值切片)`` 而不是 ``F.pad``：ONNX 的 ``Pad`` 会把
    pads 写成 **数据相关的输入张量**，ONNX Runtime 在加载期无法推断输出
    形状，进而让下游 ``Mul`` 报 ``Incompatible dimensions``。拼接法只用到
    ``Slice / Mul / Concat``，长度恒为 L，静态可推断且动态 batch 安全。
    """
    if k == 0:
        return x
    return torch.cat([x[..., k:], x[..., :k] * 0], dim=-1)


def _shift_right(x: torch.Tensor, k: int) -> torch.Tensor:
    """``y[..., i] = x[..., i - k]``（左侧补 0），同样避开 ``F.pad``。"""
    if k == 0:
        return x
    return torch.cat([x[..., :k] * 0, x[..., :-k]], dim=-1)


class NumericSlotDecoder(nn.Module):
    """需求文字 → 12 维物理值 + 字段 mask + 阶段概率（全部图内完成）。

    Args:
        length: 文字字节序列的固定长度（与 ``text_bytes`` 的 L 一致）。
        window: 数字与关键字的最大字节距离（±window）。
        max_digits: 单个数字段允许的最大字符数（含小数点）。
        mean / std: 12 维参数归一化统计量（来自训练集）。给出后
            :meth:`forward` 额外返回归一化结果 ``values_norm``。
        feature_keys: 输出维度顺序，默认 :data:`noise_sep.database.FEATURE_KEYS`。
    """

    def __init__(
        self,
        length: int = 192,
        *,
        window: int = 24,
        max_digits: int = 10,
        mean: Optional[Sequence[float]] = None,
        std: Optional[Sequence[float]] = None,
        feature_keys: Sequence[str] = SLOT_KEYS,
        num_stages: int = NUM_STAGES,
        direction_penalty: float = 3.0,
    ):
        super().__init__()
        self.length = int(length)
        self.window = int(window)
        self.max_digits = int(max_digits)
        self.feature_keys = list(feature_keys)
        self.num_stages = int(num_stages)
        self.direction_penalty = float(direction_penalty)

        self._specs = list(FIELD_SPECS)

        L = self.length
        # 位置索引矩阵
        rows = torch.arange(L).reshape(L, 1).float()      # i = 查询位置
        cols = torch.arange(L).reshape(1, L).float()      # j = 关键字命中位置
        dist = (rows - cols).abs()
        self.register_buffer("_dist", dist)
        self.register_buffer("_near", (dist <= float(self.window)).float())
        # 名称偏好左侧（j <= i），单位偏好右侧（j > i）
        self.register_buffer("_to_left", torch.tril(torch.ones(L, L)))
        self.register_buffer("_to_right", 1.0 - torch.tril(torch.ones(L, L)))
        self.register_buffer("_ten", torch.tensor(10.0))
        # 前缀和矩阵：``tril[i,j] = 1 (j <= i)``
        self.register_buffer("_tril", torch.tril(torch.ones(L, L)))

        for spec in self._specs:
            self.register_buffer(
                f"_kw_{spec.key}", self._encode_terms(spec.name_terms), persistent=False
            )
            self.register_buffer(
                f"_ku_{spec.key}", self._encode_terms(spec.unit_terms), persistent=False
            )
            self.register_buffer(
                f"_kx_{spec.key}",
                self._encode_terms(spec.exclude_units),
                persistent=False,
            )
        for stage in range(self.num_stages):
            self.register_buffer(
                f"_ks_{stage}",
                self._encode_terms(STAGE_KEYWORDS[stage]),
                persistent=False,
            )
        self.register_buffer(
            "_sep", self._encode_terms(CLAUSE_SEPARATORS), persistent=False
        )

        mean = [0.0] * len(self.feature_keys) if mean is None else list(mean)
        std = [1.0] * len(self.feature_keys) if std is None else list(std)
        self.register_buffer("value_mean", torch.as_tensor(mean, dtype=torch.float32))
        self.register_buffer("value_std", torch.as_tensor(std, dtype=torch.float32))

    # -------------------------------------------------------------- keyword
    def _encode_terms(self, terms: Sequence[str]) -> torch.Tensor:
        """关键字列表 → ``[T, W]`` 字节表（空表返回 ``[0,1]``）。"""
        rows: List[List[int]] = []
        for term in terms:
            payload = _utf8_bytes(term)
            if payload:
                rows.append(list(payload))
        if not rows:
            return torch.zeros((0, 1), dtype=torch.long)
        width = max(len(r) for r in rows)
        table = torch.zeros((len(rows), width), dtype=torch.long)
        for i, row in enumerate(rows):
            table[i, : len(row)] = torch.tensor(row, dtype=torch.long)
        return table

    @staticmethod
    def _match_terms(
        low: torch.Tensor, valid: torch.Tensor, table: torch.Tensor
    ) -> torch.Tensor:
        """``[B,L]`` 小写字节 → 关键字命中 ``[B,L]``（命中起点为 1）。

        ``table`` 为 ``[T,W]``：第 ``t`` 个关键字在位置 ``i`` 命中当且仅当
        ``low[i+j] == table[t,j]`` 对所有 ``j`` 成立。短关键字右侧的补 0 视为
        通配，否则会被更长关键字的补位挡住。
        """
        if table.numel() == 0:
            return torch.zeros_like(valid)
        hit = valid.unsqueeze(2)                           # [B,L,1]
        for k in range(int(table.shape[1])):
            column = table[:, k].reshape(1, 1, -1)          # [1,1,T]
            byte_k = _shift_left(low, k).unsqueeze(2)      # [B,L,1]
            equal = torch.eq(byte_k, column).to(valid.dtype)
            wildcard = torch.eq(column, 0).to(valid.dtype)
            hit = hit * torch.clamp(equal + wildcard, max=1.0)
        return hit.amax(dim=-1)

    # --------------------------------------------------------------- digits
    def _scan_numbers(
        self, byte: torch.Tensor, valid: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """返回 ``(value [B,L], is_rep [B,L])``：每个数字段起点处的数值。

        记 ``num`` 为「数字或小数点」，``digit`` 为「数字」。对数字段起点
        ``i``（``is_rep``）有：

        * ``cont``：``i..i+k`` 全为数字/小数点的乘积（判断是否仍在同一段内）；
        * ``da[p]``：从 ``p+1`` 起连续数字的个数（遇到小数点即停）；
        * ``nodot``：``i..i+k-1`` 内无小数点的指示量；
        * 位权 ``10^da``，小数部分再除以 ``10^frac_len``。

        ASCII 字母紧邻左侧的数字（如「N1」「B737」中的 1/737）不是参数值，
        直接排除，避免把型号当成转速。
        """
        digit = ((byte >= 48) & (byte <= 57)).to(torch.float32) * valid
        dot = torch.eq(byte, 46).to(torch.float32) * valid
        num = torch.clamp(digit + dot, max=1.0)
        dval = (byte - 48).clamp(0, 9).to(torch.float32) * digit

        # da[p] = 从 p+1 起连续数字的个数（小数点会截断）
        da = torch.zeros_like(num)
        run = torch.ones_like(num)
        for k in range(1, self.max_digits + 1):
            run = run * _shift_left(digit, k)
            da = da + run

        # cont[p] = 从 p 起连续「数字或小数点」覆盖到当前位置的乘积
        cont = torch.ones_like(num)
        nodot = torch.ones_like(num)
        int_value = torch.zeros_like(num)
        frac_int = torch.zeros_like(num)
        frac_len = torch.zeros_like(num)
        for k in range(0, self.max_digits + 1):
            if k > 0:
                cont = cont * _shift_left(num, k)
                nodot = nodot * _shift_left(1.0 - dot, k - 1)
            d_k = _shift_left(dval, k)
            da_k = _shift_left(da, k)
            place = torch.pow(self._ten, da_k)
            is_frac = 1.0 - nodot
            int_value = int_value + cont * d_k * nodot * place
            frac_int = frac_int + cont * d_k * is_frac * place
            frac_len = frac_len + cont * _shift_left(dot, k) * da_k

        value = int_value + frac_int / torch.pow(self._ten, frac_len)

        # 符号：数字段起点左侧（允许一个空格）的 '-' 视为负号
        left1 = _shift_right(byte, 1)
        left2 = _shift_right(byte, 2)
        negative = torch.gt(
            torch.eq(left1, 45).to(torch.float32)
            + torch.eq(left1, 32).to(torch.float32)
            * torch.eq(left2, 45).to(torch.float32),
            0.5,
        )
        sign = 1.0 - 2.0 * negative.to(torch.float32)

        # 数字段起点：向左连续 num 的个数为 0
        back = torch.ones_like(num)
        run = torch.ones_like(num)
        for k in range(1, self.max_digits + 1):
            run = run * _shift_right(num, k)
            back = back + run
        is_rep = digit * torch.eq(back, 1.0).to(torch.float32)

        # 排除紧邻 ASCII 字母左侧的数字（型号而非参数值）
        letter = (
            ((left1 >= 65) & (left1 <= 90)) | ((left1 >= 97) & (left1 <= 122))
        ).to(torch.float32)
        is_rep = is_rep * (1.0 - letter)
        return value * sign * is_rep, is_rep

    # ---------------------------------------------------------------- fields
    def _clause_mask(self, sep_hit: torch.Tensor) -> torch.Tensor:
        """``[B,L]`` 分隔符命中 → 同子句掩码 ``[B,L,L]``（``[i,j]`` 为 1）。

        用前缀计数判断：位置 ``i`` 与 ``j`` 之间没有分隔符 ⇔ 两者的分隔符
        累计数相同。
        """
        prefix = torch.cumsum(sep_hit, dim=-1)               # [B,L]
        same = torch.eq(prefix.unsqueeze(2), prefix.unsqueeze(1))
        return same.to(sep_hit.dtype)                        # [B,L,L]

    def _pair_scores(
        self,
        hit: torch.Tensor,
        same_clause: torch.Tensor,
        to_right_preferred: bool,
        name_mode: bool,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """关键字命中 ``[B,L]`` → ``(score [B,L], present [B,L])``。

        对每个查询位置 ``i``（候选数字所在字节），在所有关键字命中位置 ``j``
        中取最小「距离 + 方向惩罚」。``same_clause`` 与 ``_near`` 都为 0 的
        配对记为 ``_FAR``（无效）。

        Args:
            hit: 关键字命中（起点为 1）。
            same_clause: ``[B,L,L]`` 同子句掩码。
            to_right_preferred: 名称偏好左侧、单位偏好右侧，由调用方决定。
            name_mode: 名称词额外严格要求「不与数字重叠」（名称不会包含数字）。
        """
        del name_mode
        near = self._near.reshape(1, self.length, self.length)    # [1,L,L]
        valid = same_clause * near                                # [B,L,L]
        if to_right_preferred:
            penalty = self._to_left * self.direction_penalty      # j<=i 时惩罚
        else:
            penalty = self._to_right * self.direction_penalty     # j>i 时惩罚
        base = self._dist.reshape(1, self.length, self.length) + penalty.reshape(
            1, self.length, self.length
        ) + (1.0 - valid) * _FAR
        # 命中为 0 的位置推到 _FAR
        cand = base + (1.0 - hit).unsqueeze(1) * _FAR
        score = cand.amin(dim=-1)
        present = (valid * hit.unsqueeze(1)).amax(dim=-1)
        return score, present

    def _field_scores(
        self,
        low: torch.Tensor,
        valid: torch.Tensor,
        same_clause: torch.Tensor,
        spec: FieldSpec,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """返回该字段的 ``(score [B,L], presence [B,L])``。"""
        name_hit = self._match_terms(low, valid, getattr(self, f"_kw_{spec.key}"))
        unit_hit = self._match_terms(low, valid, getattr(self, f"_ku_{spec.key}"))
        name_score, name_pres = self._pair_scores(
            name_hit, same_clause, to_right_preferred=False, name_mode=True
        )
        unit_score, unit_pres = self._pair_scores(
            unit_hit, same_clause, to_right_preferred=True, name_mode=False
        )
        if spec.mode == "name":
            score, pres = name_score, name_pres
        elif spec.mode == "unit":
            score, pres = unit_score, unit_pres
        elif spec.mode == "name_and_unit":
            score = torch.maximum(name_score, unit_score)
            pres = name_pres * unit_pres
        else:  # unit_or_name
            score = torch.minimum(name_score, unit_score)
            pres = torch.clamp(name_pres + unit_pres, max=1.0)

        table_x = getattr(self, f"_kx_{spec.key}")
        if table_x.numel():
            # 排除词在本子句内出现即作废该字段
            excl_hit = self._match_terms(low, valid, table_x)
            _, excl_pres = self._pair_scores(
                excl_hit, same_clause, to_right_preferred=True, name_mode=False
            )
            pres = pres * (1.0 - excl_pres)
        return score, pres

    @staticmethod
    def _first_value(
        match: torch.Tensor, value: torch.Tensor, tril: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """同一字段命中多个数字时取最靠前的一个（前缀计数为 0 者）。"""
        cum = (match.unsqueeze(1) * tril).sum(dim=1)          # [B,L] 前缀计数
        prev = _shift_right(cum.unsqueeze(2), 1).squeeze(2)
        first = match * torch.eq(prev, 0.0).to(match.dtype)
        total = (first * value).sum(dim=-1)
        mask = torch.clamp(first.sum(dim=-1), max=1.0)
        return total, mask

    # ---------------------------------------------------------------- forward
    def forward(self, text_bytes: torch.Tensor) -> Dict[str, torch.Tensor]:
        byte = text_bytes.to(torch.long)
        if byte.dim() != 2:
            raise ValueError("text_bytes 需为 [B,L]")
        if byte.shape[1] != self.length:
            raise ValueError(
                f"text_bytes 长度 {byte.shape[1]} != 解码器配置 {self.length}"
            )
        valid = torch.ne(byte, 0).to(torch.float32)
        # ASCII 大写 → 小写（仅 A–Z；中文 UTF-8 高位字节不受影响）
        low = byte + 32 * ((byte >= 65) & (byte <= 90)).to(torch.long)

        sep_hit = self._match_terms(low, valid, self._sep)
        same_clause = self._clause_mask(sep_hit)

        value, rep = self._scan_numbers(byte, valid)
        active = rep * valid                                 # 候选数字位置

        # 每个数字归属「配对分数最低、且在窗口内」的字段：先算全部字段分数，
        # 再按词表顺序取第一个达到全局最小值者（``argmin`` 的 one-hot 版）。
        scores: List[torch.Tensor] = []
        presences: List[torch.Tensor] = []
        for spec in self._specs:
            score, pres = self._field_scores(low, valid, same_clause, spec)
            scores.append(score)
            presences.append(pres)
        stack = torch.stack(scores, dim=-1)                  # [B,L,K]
        present = torch.stack(presences, dim=-1)             # [B,L,K]
        # 关键字没出现的字段不参与竞争
        stack = stack + (1.0 - present) * _FAR
        global_min = stack.amin(dim=-1)                      # [B,L]
        owner = torch.eq(stack, global_min.unsqueeze(2)).to(valid.dtype)
        first_owner = owner[..., 0:1]
        for k in range(1, owner.shape[-1]):
            taken = first_owner.sum(dim=-1, keepdim=True)
            first_owner = torch.cat(
                [first_owner, owner[..., k : k + 1] * (1.0 - taken)], dim=-1
            )
        in_window = torch.le(global_min, float(self.window)).to(
            valid.dtype
        ).unsqueeze(2)                                       # [B,L,1]

        decoded: Dict[str, Tuple[torch.Tensor, torch.Tensor]] = {}
        for k, spec in enumerate(self._specs):
            match = active * first_owner[..., k] * in_window[..., 0]
            decoded[spec.key] = self._first_value(match, value, self._tril)

        alt_ft_val, alt_ft_mask = decoded["alt"]
        alt_m_val, alt_m_mask = decoded["alt_m"]
        alt_value = alt_ft_val * alt_ft_mask + alt_m_val * alt_m_mask
        alt_present = torch.clamp(alt_ft_mask + alt_m_mask, max=1.0)

        zeros = rep.new_zeros((byte.shape[0],))
        per_key: Dict[str, torch.Tensor] = {}
        per_mask: Dict[str, torch.Tensor] = {}
        for key in self.feature_keys:
            if key in ("alt", "hp"):
                per_key[key], per_mask[key] = alt_value, alt_present
            elif key in decoded:
                per_key[key], per_mask[key] = decoded[key]
            else:  # pragma: no cover - 词表已覆盖全部字段
                per_key[key], per_mask[key] = zeros, zeros

        values = torch.stack([per_key[k] for k in self.feature_keys], dim=-1)
        masks = torch.stack([per_mask[k] for k in self.feature_keys], dim=-1)
        values_norm = (values - self.value_mean) / torch.where(
            self.value_std < 1e-6, torch.ones_like(self.value_std), self.value_std
        )

        # --- 阶段计分 -------------------------------------------------------
        stage_scores = []
        for stage in range(self.num_stages):
            table = getattr(self, f"_ks_{stage}")
            hit = self._match_terms(low, valid, table)
            stage_scores.append(torch.clamp(hit.sum(dim=-1), max=1.0))
        stage_score = torch.stack(stage_scores, dim=-1)            # [B,S]
        stage_max = stage_score.amax(dim=-1, keepdim=True)
        stage_mask = torch.gt(stage_max, 0.0).to(torch.float32)    # [B,1]
        onehot = torch.eq(stage_score, stage_max).to(torch.float32)
        stage_probs = onehot / onehot.sum(dim=-1, keepdim=True).clamp(min=1.0)
        uniform = torch.full_like(stage_probs, 1.0 / float(self.num_stages))
        stage_probs = stage_probs * stage_mask + (1.0 - stage_mask) * uniform

        return {
            "values": values,
            "values_norm": values_norm,
            "mask": masks,
            "stage_probs": stage_probs,
            "stage_mask": stage_mask,
        }


__all__ = [
    "CLAUSE_SEPARATORS",
    "FIELD_SPECS",
    "FT_PER_M",
    "FieldSpec",
    "NumericSlotDecoder",
    "SLOT_KEYS",
    "STAGE_KEYWORDS",
]

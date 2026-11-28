"""中文 Markdown 关联大表解析器。

两张大表格式一致：每个录音一个 ``### recording_N　标题`` 小节，正文为
Markdown 管道表；首列是机载时钟 ``HH:MM:SS``，第二列是录音窗内相对秒。

* 主表（``…-1011v1.md``）提供声压级与大气数据：
  ``N1_L/R``、``N2_L/R``、``LAeq/LApeak_ch1/2``、``TAT``、``SAT``、``湿度``
  （全为 ``—``，无传感器）、``CAS``、``TAS``、``Mach``、``绝对高度GNSS``、
  ``气压高度``、``无线电高度``；
* 补充表（``…关联表-更新.md``）提供发动机/姿态：
  ``EGT``、``FF``、``OilT``、``OilP``、``TRA``、``高度率``、``总压``、
  ``静温``、``俯仰``、``滚转``。

两表时刻轴逐行一致，构建时以主表为准、补充表只填主表没有的列。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

_CLOCK_RE = re.compile(r"^(\d{1,2}):(\d{2}):(\d{2})$")
_HEADING_RE = re.compile(r"^###\s+(recording_\d+)\s*(.*)$")
# 所有可能表示"缺测"的记号；主表湿度列整列都是 —
_MISSING = {"", "—", "-", "–", "N/A", "n/a", "nan", "NaN", "null", "None"}


@dataclass
class TableSection:
    """关联表中的单个录音小节。

    Attributes:
        recording: 录音编号，如 ``recording_4``。
        title: 小节标题中录音编号后的阶段说明，如
            ``高速巡航(高频气动为主)（对齐窗 10:04:00~10:14:00 …）``。
        columns: 表头列名。
        rows: 每个 5 s 时刻的原始字符串单元格。
    """

    recording: str
    title: str
    columns: List[str] = field(default_factory=list)
    rows: List[List[str]] = field(default_factory=list)

    def has_column(self, column: str) -> bool:
        return column in self.columns

    def numeric(self, column: str) -> np.ndarray:
        """按列名取数值列，缺失值（如湿度 ``—``）返回 ``nan``。"""
        if column not in self.columns:
            raise KeyError(f"{self.recording} 缺少列 {column!r}")
        idx = self.columns.index(column)
        out = np.empty(len(self.rows), dtype=np.float64)
        for i, row in enumerate(self.rows):
            raw = row[idx].strip()
            out[i] = np.nan if raw in _MISSING else float(raw)
        return out

    def numeric_or_none(self, column: str) -> Optional[np.ndarray]:
        """列不存在时返回 ``None``（而不是抛异常）。"""
        return self.numeric(column) if self.has_column(column) else None

    def text(self, column: str) -> List[str]:
        idx = self.columns.index(column)
        return [row[idx].strip() for row in self.rows]

    @property
    def phase_title(self) -> str:
        """标题里录音编号之后、括号之前的阶段描述（如 ``高速巡航(高频气动为主)``）。"""
        return re.split(r"（", self.title, maxsplit=1)[0].strip()

    @property
    def align_window(self) -> Optional[tuple[str, str]]:
        """标题中的对齐时间窗 ``(起, 止)``，如 ``("10:14:00","10:04:00")``。"""
        match = re.search(r"对齐窗\s*([\d:]+)~([\d:]+)", self.title)
        if not match:
            return None
        return match.group(1), match.group(2)


def _split_row(line: str) -> List[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(cells: List[str]) -> bool:
    return bool(cells) and all(set(c) <= set("-: ") for c in cells)


def parse_markdown_tables(path: str | Path) -> Dict[str, TableSection]:
    """解析 Markdown 关联大表，返回 ``recording -> TableSection``。

    只识别以机载时钟开头的行，因此小节内混入的说明性管道表不会被误读。
    """
    path = Path(path)
    sections: Dict[str, TableSection] = {}
    current: Optional[TableSection] = None
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            match = _HEADING_RE.match(line.strip())
            if match:
                current = TableSection(
                    recording=match.group(1),
                    title=match.group(2).strip(),
                    columns=[],
                )
                sections[current.recording] = current
                continue
            if current is None or not line.lstrip().startswith("|"):
                continue
            cells = _split_row(line)
            if not cells or _is_separator(cells):
                continue
            if cells[0] == "时刻":
                current.columns = cells
                continue
            if _CLOCK_RE.match(cells[0]) and current.columns:
                if len(cells) != len(current.columns):
                    raise ValueError(
                        f"{current.recording} 行列数不一致："
                        f"{len(cells)} != {len(current.columns)}"
                    )
                current.rows.append(cells)
    if not sections:
        raise ValueError(f"{path} 中未解析到任何 recording 小节")
    return sections


def clock_to_seconds(clock: str) -> int:
    """``HH:MM:SS`` → 当日绝对秒数。"""
    match = _CLOCK_RE.match(clock)
    if not match:
        raise ValueError(f"非法时刻格式: {clock!r}")
    h, m, s = (int(part) for part in match.groups())
    return h * 3600 + m * 60 + s


def merge_sections(
    primary: TableSection, secondary: Optional[TableSection]
) -> Dict[str, List[str]]:
    """以主表为准合并两表同刻数据。

    返回 ``column -> 字符串列表``；同名主表列保留主表值，次级表只补充主表
    没有的列。两表时刻必须逐行一致，否则抛出异常（避免错位对齐）。
    """
    merged: Dict[str, List[str]] = {name: primary.text(name) for name in primary.columns}
    if secondary is None:
        return merged
    if primary.text("时刻") != secondary.text("时刻"):
        raise ValueError(f"{primary.recording} 两表时刻轴不一致，拒绝合并")
    for name in secondary.columns:
        if name in merged:
            continue
        merged[name] = secondary.text(name)
    return merged

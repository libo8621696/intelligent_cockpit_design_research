"""结构化数据库构建：把后端 SQLite / 关联大表 + wav 片段合并成 JSON。

**默认数据源**是 :mod:`noise_sep.sql_database`（``backend/cockpit.db`` +
``backend/noise_clips``）。本模块保留以下通用结构与旧版 Markdown 构建器，
供 ``--source markdown`` 与历史数据复现使用。

《噪声分离神经网络模型构建-待填充20261018v1.docx》要求 JSON 为
**对象列表（List of Objects）**，每条记录含 12 个飞行参数键与 1 个阶段索引，
键名与顺序固定、不得有空值 NaN：

``file_path, leq, N1, N2, pitch, roll, ias, tas, mach, sat, tat, hp, alt,
stage_idx``

本模块一次构建**两份**文件：

1. ``data/flight_noise_metadata.json`` —— **严格对象列表**，即文档
   ``DatasetExtractor`` 直接 ``json.load`` 的结果；每条记录只有上述 13 个键
   （``file_path`` + 12 维参数 + ``stage_idx``），不做任何额外字段，便于对照
   文档校验；``file_path`` 指向 ``wav_data/<recording>/<recording>_segNNNN.wav``
   的立体声文件（相对项目根目录，带 ``./`` 前缀）。
2. ``data/noise_database.json`` —— **富信息数据库**：``schema`` 等顶层元数据
   + ``records``，每条记录在 13 个文档键之外保留溯源字段（机载时钟、相对秒、
   左右发 / 双通道声压级、湿度来源、飞行阶段中文名、音频是否可用等）。
   训练代码读取这份，推理与审计也读这份。

字段口径（与两份关联表一致）：

====================  ===========================================  ==========
键                     来源                                          单位
====================  ===========================================  ==========
``leq``               双通道 LAeq 的能量平均                         dB(A)
``N1``                左右发 ``FADEC_*_Selected_N1_Actual`` 均值    %N1
``N2``                左右发 N2 均值                                 %N2
``pitch``             ``FCM1_Voted_IRS_Pitch``                     deg
``roll``              ``FCM1_Voted_IRS_Roll``                      deg
``ias``               ``FCM1_Voted_Calibrated_Airspeed`` (CAS)     kt
``tas``               ``FCM1_Voted_True_Airspeed``                 kt
``mach``              ``FCM1_Voted_Mach``                          —
``sat``               ``FCM1_Voted_Static_Air_Temperature``        degC
``tat``               ``FCM1_Voted_Total_Air_Temperature``         degC
``hp``                ``FCM1_Voted_Pressure_Altitude``             ft
``alt``               ``IRS1_L261_Hyb_Altitude``（GNSS/惯导混合）  ft (MSL)
``stage_idx``         4 类飞行阶段 One-Hot 索引                     —
====================  ===========================================  ==========

文档写的是“N1 与 N2 分别控制左发/右发”，但试飞数据里 N1/N2 是**同一台
发动机的低压/高压转速**；左右发各有一路。这里 ``N1``/``N2`` 取左右发均值
（保留 ``n1_left``/``n1_right`` 等分通道原值），是唯一能让两路都进入 12 维
输入、且不丢物理含义的做法。

**湿度**：190 个试飞文件均无相对湿度通道（两表湿度列全为 ``—``）。文档要求
键存在且非 NaN，故写入 ``humidity_proxy``（地面 60 %RH、按高度指数递减的
物理代理），并用 ``humidity_source="proxy_from_altitude"`` 明确标注为代理值，
绝不伪装成实测。注意 ``humidity`` **不属于** 12 维输入。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from . import __version__
from .stages import NUM_STAGES, STAGE_NAMES, stage_counts, stage_series
from .tables import TableSection, clock_to_seconds, merge_sections, parse_markdown_tables

# 文档规定的 12 维飞行参数，顺序即网络输入通道顺序，不可改动。
FEATURE_KEYS: List[str] = [
    "leq",
    "N1",
    "N2",
    "pitch",
    "roll",
    "ias",
    "tas",
    "mach",
    "sat",
    "tat",
    "hp",
    "alt",
]

# 文档要求的对象键（顺序固定）：file_path + 12 维参数 + stage_idx。
DOCUMENTED_KEYS: List[str] = ["file_path"] + FEATURE_KEYS + ["stage_idx"]

FEATURE_UNITS: Dict[str, str] = {
    "leq": "dB(A)",
    "N1": "%N1",
    "N2": "%N2",
    "pitch": "deg",
    "roll": "deg",
    "ias": "kt (CAS)",
    "tas": "kt",
    "mach": "Mach",
    "sat": "degC",
    "tat": "degC",
    "hp": "ft (barometric)",
    "alt": "ft (GNSS-inertial MSL)",
}

SAMPLE_RATE = 65_536
BIT_DEPTH = 24
NUM_CHANNELS = 2
DURATION_SEC = 5.0
NUM_SAMPLES = int(SAMPLE_RATE * DURATION_SEC)
MIC_SPACING_M = 0.5
SCHEMA = "noise-separation-database/1.1"

# 补充表（发动机/姿态）列 → 富数据库字段名。
_SECONDARY_EXTRA = {
    "egt_left": "EGT_L",
    "egt_right": "EGT_R",
    "fuel_flow_left": "FF_L",
    "fuel_flow_right": "FF_R",
    "oil_temp_left": "OilT_L",
    "oil_temp_right": "OilT_R",
    "oil_pressure_left": "OilP_L",
    "oil_pressure_right": "OilP_R",
    "tra_left": "TRA_LA",
    "tra_right": "TRA_RA",
    "vertical_speed": "高度率",
    "total_pressure": "总压",
    "static_air_temperature_secondary": "静温",
    "radio_altitude": "无线电高度",
}


@dataclass
class BuildReport:
    """数据库构建统计，写入富数据库 ``build_report`` 字段。"""

    num_records: int
    num_recordings: int
    stage_counts: Dict[str, int]
    recordings: Dict[str, int]
    missing_features: Dict[str, int]
    audio_exists: int
    audio_missing: int
    audio_missing_examples: List[str]
    excluded_records: int
    source_markdown: List[str]
    generated_at: str
    version: str
    source_type: str = "markdown"
    source_database: str = ""
    feature_sources: Dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "num_records": self.num_records,
            "num_recordings": self.num_recordings,
            "stage_counts": self.stage_counts,
            "records_per_recording": self.recordings,
            "missing_features": self.missing_features,
            "audio_exists": self.audio_exists,
            "audio_missing": self.audio_missing,
            "audio_missing_examples": self.audio_missing_examples[:20],
            "excluded_records": self.excluded_records,
            "source_type": self.source_type,
            "source_database": self.source_database,
            "source_markdown": self.source_markdown,
            "feature_sources": self.feature_sources,
            "generated_at": self.generated_at,
            "version": self.version,
        }


def _finite(value: float, fallback: float | np.ndarray) -> np.ndarray:
    fill = np.asarray(fallback, dtype=np.float64)
    arr = np.asarray(value, dtype=np.float64)
    return np.where(np.isfinite(arr), arr, fill)


def _nanmean_pair(a: np.ndarray, b: np.ndarray, fallback: float = 0.0) -> np.ndarray:
    stack = np.stack([a, b])
    with np.errstate(invalid="ignore"):
        mean = np.nanmean(np.where(np.isfinite(stack), stack, np.nan), axis=0)
    return _finite(mean, fallback)


def humidity_proxy(altitude_ft: np.ndarray, sat_c: np.ndarray) -> np.ndarray:
    """相对湿度**代理**：``RH = 60·exp(-z/9000)·(1+0.02·T_sat)``，截断 5–65 %。

    试飞无湿度传感器；该公式仅保证键存在且随高度/温度单调变化，用于让合成器
    有一个可复现的环境输入。所有记录同时写 ``humidity_source`` 标注来源。
    """
    z = np.nan_to_num(altitude_ft, nan=0.0)
    t = np.nan_to_num(sat_c, nan=15.0)
    rh = 60.0 * np.exp(-np.clip(z, 0.0, None) / 9000.0) * (1.0 + 0.02 * np.clip(t, -60.0, 40.0))
    return np.clip(rh, 5.0, 65.0)


def _round(value: float, digits: int) -> float:
    out = float(f"{float(value):.{digits}f}")
    if not math.isfinite(out):  # 防御：JSON 不允许 NaN/Infinity
        raise ValueError(f"非有限数值无法写入 JSON: {value!r}")
    return out


def _resolve_audio_root(wav_root: Path, clips_root: Optional[Path]) -> Path:
    """优先用立体声 ``wav_data``；缺失时回退原始 ``noise_clips`` 通道目录。"""
    if clips_root is not None and not wav_root.is_dir():
        return clips_root
    return wav_root


def audio_paths(
    audio_root: Path,
    recording: str,
    segment: int,
    *,
    wav_prefix: Optional[str] = None,
    absolute: bool = False,
    clips_root: Optional[Path] = None,
) -> Tuple[str, Optional[str], bool]:
    """返回 ``(主音频路径, 第二通道路径或 None, 是否存在)``。

    * ``wav_data/<rec>/<rec>_segNNNN.wav`` —— 立体声，第二通道为 ``None``；
    * 整卷立体声缺失时回退到 ``noise_clips/<rec>_ch1/…``，第二通道为 ``_ch2`` 文件。

    ``wav_prefix`` 是相对**工程根目录**的前缀（``./wav_data``）。
    """
    stereo = audio_root / recording / f"{recording}_seg{segment:04d}.wav"
    if stereo.exists():
        path = stereo.resolve() if absolute else _join_prefix(wav_prefix, stereo, audio_root)
        return path, None, True

    # 立体声数据集整卷缺失时才回退原始通道目录；否则该片段就是“无音频”
    # （例如每条 recording 的第 120 段，只有 119 个片段落盘）。
    if clips_root is not None and not (audio_root / recording).is_dir() and (clips_root / f"{recording}_ch1").is_dir():
        ch1 = clips_root / f"{recording}_ch1" / f"{recording}_ch1_seg{segment:04d}.wav"
        ch2 = clips_root / f"{recording}_ch2" / f"{recording}_ch2_seg{segment:04d}.wav"
        exists = ch1.exists() and ch2.exists()
        if absolute:
            return ch1.resolve(), ch2.resolve(), exists
        # 回退路径：原始的 noise_clips 在工程根目录下
        p1 = f"./noise_clips/{ch1.relative_to(clips_root).as_posix()}"
        p2 = f"./noise_clips/{ch2.relative_to(clips_root).as_posix()}"
        return p1, p2, exists
    return stereo.resolve() if absolute else _join_prefix(wav_prefix, stereo, audio_root), None, False


def _join_prefix(prefix: Optional[str], path: Path, root: Path) -> str:
    """把 ``root`` 下的相对路径拼成 ``<prefix>/<相对路径>``。

    ``prefix="./wav_data"``（相对工程根目录）→ ``./wav_data/recording_4/…``；
    ``prefix=None`` → 绝对路径。
    """
    if prefix is None:
        return str(path.resolve())
    internal = path.relative_to(root).as_posix()
    return f"{prefix.rstrip('/')}/{internal}"


def build_databases(
    primary_md: str | Path,
    secondary_md: str | Path,
    wav_root: str | Path,
    *,
    clips_root: str | Path | None = None,
    wav_prefix: str = "./wav_data",
    absolute: bool = False,
    check_audio: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """构建 **(严格对象列表, 富数据库字典)**。

    Args:
        primary_md: 声压级/大气数据主表。
        secondary_md: 发动机/姿态补充表。
        wav_root: 立体声片段根目录（``wav_data``，内含 ``recording_N/…wav``）。
        clips_root: 原始 ``noise_clips``（立体声缺失时回退，并补第二通道路径）。
        wav_prefix: 写入 JSON 的路径前缀。默认 ``"./wav_data"`` →
            ``./wav_data/recording_4/…``，按**工程根目录**（``noise_separation``
            的上一级）解析；``None`` 或 ``absolute=True`` → 绝对路径。
        absolute: 写绝对路径（忽略 ``wav_prefix``）。
        check_audio: 是否在构建时核对文件存在（2356 次 stat，毫秒级）。
    """
    primary = parse_markdown_tables(primary_md)
    secondary = parse_markdown_tables(secondary_md)
    wav_root = Path(wav_root)
    clips_root = Path(clips_root) if clips_root is not None else None
    prefix = None if absolute else wav_prefix

    records: List[Dict[str, Any]] = []
    strict: List[Dict[str, Any]] = []
    per_recording: Dict[str, int] = {}
    missing: Dict[str, int] = {key: 0 for key in FEATURE_KEYS}
    audio_exists = 0
    audio_missing: List[str] = []

    for recording in sorted(primary, key=lambda r: int(r.split("_")[1])):
        section: TableSection = primary[recording]
        merged = merge_sections(section, secondary.get(recording))
        n_rows = len(section.rows)
        n_segments = _count_segments(wav_root, clips_root, recording)

        def col(name: str, default: float = float("nan")) -> np.ndarray:
            if name not in merged:
                return np.full(n_rows, default, dtype=np.float64)
            return np.array(
                [float("nan") if v.strip() in _MISSING_TOKENS else float(v) for v in merged[name]],
                dtype=np.float64,
            )

        clock = merged["时刻"]
        relative = np.array([int(float(v)) for v in merged["相对s"]], dtype=np.int64)

        n1_l, n1_r = col("N1_L"), col("N1_R")
        n2_l, n2_r = col("N2_L"), col("N2_R")
        sat = _finite(col("SAT"), 15.0)
        tat = _finite(col("TAT"), 15.0)
        hp = _finite(col("气压高度"), 0.0)
        alt = _finite(col("绝对高度GNSS"), hp)
        ias = _finite(col("CAS"), 0.0)
        tas = _finite(col("TAS"), ias)
        mach = _finite(col("Mach"), 0.0)
        vs_raw = col("高度率")
        if not np.isfinite(vs_raw).any():  # 补充表缺失时用高度差分近似
            vs_raw = np.gradient(alt) / 5.0 * 60.0
        vs = _finite(vs_raw, 0.0)
        pitch = _finite(col("俯仰"), 0.0)
        roll = _finite(col("滚转"), 0.0)
        n1 = _nanmean_pair(n1_l, n1_r)
        n2 = _nanmean_pair(n2_l, n2_r)

        leq_ch1 = col("LAeq_ch1")
        leq_ch2 = col("LAeq_ch2")
        # 双通道能量平均：10·log10((10^(L1/10)+10^(L2/10))/2)
        leq = 10.0 * np.log10(
            np.maximum(0.5 * (10.0 ** (leq_ch1 / 10.0) + 10.0 ** (leq_ch2 / 10.0)), 1e-30)
        )
        leq = _finite(leq, np.nanmean(np.where(np.isfinite(leq_ch1), leq_ch1, leq_ch2)))
        humidity = humidity_proxy(alt, sat)
        stages = stage_series(alt, hp, ias, vs, n1)
        window = section.align_window

        for i in range(n_rows):
            segment = i + 1
            path, ch2_path, exists = audio_paths(
                wav_root, recording, segment,
                wav_prefix=prefix, absolute=absolute, clips_root=clips_root,
            )
            if check_audio:
                if exists:
                    audio_exists += 1
                else:
                    audio_missing.append(f"{recording}:seg{segment:04d}")
            excluded = segment > n_segments or (check_audio and not exists)

            row = {
                "leq": _round(leq[i], 2),
                "N1": _round(n1[i], 3),
                "N2": _round(n2[i], 3),
                "pitch": _round(pitch[i], 3),
                "roll": _round(roll[i], 3),
                "ias": _round(ias[i], 2),
                "tas": _round(tas[i], 2),
                "mach": _round(mach[i], 3),
                "sat": _round(sat[i], 2),
                "tat": _round(tat[i], 2),
                "hp": _round(hp[i], 1),
                "alt": _round(alt[i], 1),
                "stage_idx": int(stages[i]),
            }
            strict.append({"file_path": path, **row})
            # 逐行累计缺失计数（必须在 row 作用域内，否则只会统计最后一行）
            for key in FEATURE_KEYS:
                missing[key] += int(not np.isfinite(float(row[key])))

            rec: Dict[str, Any] = {"file_path": path, **row}
            rec.update({
                "recording": recording,
                "segment": segment,
                "clock": clock[i],
                "clock_sec": clock_to_seconds(clock[i]),
                "relative_sec": int(relative[i]),
                "duration_sec": DURATION_SEC,
                "sample_rate": SAMPLE_RATE,
                "num_channels": NUM_CHANNELS,
                "bit_depth": BIT_DEPTH,
                "num_samples": NUM_SAMPLES,
                "ch2_path": ch2_path,
                "leq_ch1": _round(_finite(leq_ch1[i], 0.0), 2),
                "leq_ch2": _round(_finite(leq_ch2[i], 0.0), 2),
                "lapeak_ch1": _round(_finite(col("LApeak_ch1")[i], 0.0), 2),
                "lapeak_ch2": _round(_finite(col("LApeak_ch2")[i], 0.0), 2),
                "n1_left": _round(_finite(n1_l[i], 0.0), 3),
                "n1_right": _round(_finite(n1_r[i], 0.0), 3),
                "n2_left": _round(_finite(n2_l[i], 0.0), 3),
                "n2_right": _round(_finite(n2_r[i], 0.0), 3),
                "humidity": _round(float(humidity[i]), 1),
                "humidity_source": "proxy_from_altitude",
                "stage_name": STAGE_NAMES[int(stages[i])],
                "phase_label": section.phase_title,
                "align_window": list(window) if window else None,
                "audio_exists": bool(exists),
                "excluded": bool(excluded),
            })
            for key, column in _SECONDARY_EXTRA.items():
                if column in merged:
                    values = col(column)
                    if np.isfinite(values[i]):
                        rec[key] = _round(float(values[i]), 2)
            records.append(rec)
        per_recording[recording] = n_rows

    report = BuildReport(
        num_records=len(records),
        num_recordings=len(primary),
        stage_counts=stage_counts(np.array([r["stage_idx"] for r in records])),
        recordings=per_recording,
        missing_features={k: v for k, v in missing.items() if v},
        audio_exists=audio_exists,
        audio_missing=len(audio_missing),
        audio_missing_examples=audio_missing,
        excluded_records=sum(1 for r in records if r["excluded"]),
        source_markdown=[Path(primary_md).name, Path(secondary_md).name],
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        version=__version__,
    )

    database: Dict[str, Any] = {
        "schema": SCHEMA,
        "description": (
            "驾驶舱双通道机械混合噪声 × 发动机转速 / 飞行参数 / 声压级结构化数据库。"
            "12 维参数 + 4 类飞行阶段 One-Hot 供 MC-MixIT 分离与条件合成器使用。"
        ),
        "sample_rate": SAMPLE_RATE,
        "bit_depth": BIT_DEPTH,
        "num_channels": NUM_CHANNELS,
        "duration_sec": DURATION_SEC,
        "num_samples_per_clip": NUM_SAMPLES,
        "microphone_spacing_m": MIC_SPACING_M,
        "feature_keys": FEATURE_KEYS,
        "feature_units": FEATURE_UNITS,
        "documented_keys": DOCUMENTED_KEYS,
        "stage_names": list(STAGE_NAMES),
        "num_stages": NUM_STAGES,
        "strict_records_file": "flight_noise_metadata.json",
        "build_report": report.as_dict(),
        "records": records,
    }
    return strict, database


_MISSING_TOKENS = {"", "—", "-", "–", "N/A", "nan", "NaN", "null", "None"}


def _count_segments(wav_root: Path, clips_root: Optional[Path], recording: str) -> int:
    stereo_dir = wav_root / recording
    if stereo_dir.is_dir():
        return len(list(stereo_dir.glob(f"{recording}_seg*.wav")))
    if clips_root is not None and (clips_root / f"{recording}_ch1").is_dir():
        return len(list((clips_root / f"{recording}_ch1").glob(f"{recording}_ch1_seg*.wav")))
    return 0


def write_json(payload: Any, path: str | Path) -> Path:
    """写出 JSON；``allow_nan=False`` 强制拦截 NaN/Infinity。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, allow_nan=False)
    return path


def load_database(path: str | Path) -> Dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_strict_records(records: Any) -> None:
    """按文档要求校验对象列表：13 个键、顺序固定、数值有限、阶段索引合法。"""
    if not isinstance(records, list) or not records:
        raise ValueError("严格记录必须是对象列表且非空")
    expected = set(DOCUMENTED_KEYS)
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"第 {idx} 条记录不是对象")
        if list(rec.keys()) != DOCUMENTED_KEYS:
            raise ValueError(
                f"第 {idx} 条记录键或顺序不符: {list(rec.keys())} != {DOCUMENTED_KEYS}"
            )
        if set(rec) != expected:  # pragma: no cover - 由上一行保证
            raise ValueError(f"第 {idx} 条记录键集合不符")
        if not isinstance(rec["file_path"], str) or not rec["file_path"]:
            raise ValueError(f"第 {idx} 条记录 file_path 非法")
        for key in FEATURE_KEYS:
            value = rec[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"第 {idx} 条记录 {key}={value!r} 不是数值")
            if not math.isfinite(float(value)):
                raise ValueError(f"第 {idx} 条记录 {key} 为 NaN/Inf")
        if not 0 <= int(rec["stage_idx"]) < NUM_STAGES:
            raise ValueError(f"第 {idx} 条记录 stage_idx 越界: {rec['stage_idx']}")


def validate_database(db: Dict[str, Any]) -> None:
    """校验富数据库的硬性字段与阶段范围。"""
    records = db.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("数据库缺少非空 records 列表")
    required = set(FEATURE_KEYS) | {"file_path", "stage_idx"}
    for idx, rec in enumerate(records):
        absent = required.difference(rec)
        if absent:
            raise ValueError(f"第 {idx} 条记录缺少字段: {sorted(absent)}")
        for key in FEATURE_KEYS:
            value = rec[key]
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"第 {idx} 条记录 {key}={value!r} 非有限数值")
        if not 0 <= int(rec["stage_idx"]) < NUM_STAGES:
            raise ValueError(f"第 {idx} 条记录 stage_idx 越界")


def default_roots(project_root: Path) -> Dict[str, Path]:
    """数据目录约定：默认指向仓库根的 ``backend/``（SQLite + noise_clips）。

    同时返回两份 Markdown 关联表的路径（仅用于补充 SQLite 未存储的 N2 列，
    以及兼容 ``--source markdown`` 的旧构建方式）。
    """
    from .config import REPO_ROOT, WORKSPACE_ROOT

    repo = Path(REPO_ROOT)
    # Markdown 可能在仓库根，也可能在旧工作区根；取真实存在的那个。
    def _first_existing(*paths: Path) -> Path:
        for path in paths:
            if path.exists():
                return path
        return paths[0]

    primary = _first_existing(
        repo / "发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md",
        WORKSPACE_ROOT / "发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md",
    )
    secondary = _first_existing(
        repo / "发动机转速时刻-飞行参数-声压级关联表-更新.md",
        WORKSPACE_ROOT / "发动机转速时刻-飞行参数-声压级关联表-更新.md",
    )
    return {
        "sqlite": repo / "backend" / "cockpit.db",
        "clips_root": repo / "backend" / "noise_clips",
        "primary_md": primary,
        "secondary_md": secondary,
        "wav_root": _first_existing(repo / "wav_data", WORKSPACE_ROOT / "wav_data"),
    }

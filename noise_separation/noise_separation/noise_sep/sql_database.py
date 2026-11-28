"""从仓库根 ``backend/`` 的 SQLite + noise_clips 构建噪声分离数据库。

数据来源（唯一权威数据源）：

* ``backend/cockpit.db`` 的 ``noise_library_row`` —— 逐 5 s 的 18 列飞行参数
  （双通道 LAeq/LApeak、N1_L/R、俯仰/滚转、CAS/TAS/Mach、SAT/TAT、气压高度、
  绝对高度 GNSS）以及 ch1/ch2 音频 URL；
* ``backend/noise_library_recording`` —— 录音所属飞行阶段与对齐时间窗；
* ``backend/noise_clips/<rec>_ch{1,2}/<rec>_ch{1,2}_segNNNN.wav`` —— 每通道
  16 bit / 44.1 kHz / 5 s 单声道片段（训练时按 0.5 m 双麦配对、重采样到
  65.536 kHz 并拼成双通道）。

输出与 :mod:`noise_sep.database` 完全相同的两份文件：

* ``data/flight_noise_metadata.json`` —— 严格对象列表（13 个键）；
* ``data/noise_database.json`` —— 富数据库（``records`` + 溯源字段）。

两点口径说明：

1. SQLite 的 18 列表**不含 N2**（只有 N1_L/N1_R）。N2 是 12 维网络输入的
   一部分，因此构建时从仓库根的两份 Markdown 关联表中按
   ``(recording, time_label)`` 补入 N2_L/N2_R 均值；每条记录写明
   ``n2_source="markdown_supplement"``。Markdown 缺失时才退化为
   ``N2=N1`` 代理并标注 ``n2_source="proxy_from_n1"``，绝不伪装成实测。
2. SQLite 也不含高度率，阶段划分所用的垂直速度由相邻行绝对高度差分
   得到（``Δalt / 5 s × 60``，ft/min），与旧版构建口径一致。
"""

from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from . import __version__
from .config import REPO_ROOT
from .database import (
    BIT_DEPTH,
    DOCUMENTED_KEYS,
    DURATION_SEC,
    FEATURE_KEYS,
    FEATURE_UNITS,
    MIC_SPACING_M,
    NUM_CHANNELS,
    NUM_SAMPLES,
    SAMPLE_RATE,
    SCHEMA,
    BuildReport,
    _round,
    humidity_proxy,
    validate_database,
    validate_strict_records,
)
from .stages import NUM_STAGES, STAGE_NAMES, stage_counts, stage_series
from .tables import clock_to_seconds, parse_markdown_tables

# 原始片段格式（backend/noise_clips）
SOURCE_SAMPLE_RATE = 44_100
SOURCE_BIT_DEPTH = 16
SOURCE_NUM_CHANNELS = 1

_MISSING = {"", "—", "-", "–", "N/A", "n/a", "nan", "NaN", "null", "None", "NULL"}


def _as_float(value: Any, default: float = float("nan")) -> float:
    """SQLite 文本列 → 有限浮点；缺测/空串/非法值返回 ``default``。"""
    if value is None:
        return default
    text = str(value).strip()
    if text in _MISSING:
        return default
    try:
        out = float(text)
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


def _finite(values: np.ndarray, fallback: float | np.ndarray) -> np.ndarray:
    fill = np.asarray(fallback, dtype=np.float64)
    return np.where(np.isfinite(values), values, fill)


def _mean_pair(left: np.ndarray, right: np.ndarray, fallback: float = 0.0) -> np.ndarray:
    import warnings

    stack = np.stack([left, right])
    with warnings.catch_warnings(), np.errstate(invalid="ignore"):
        warnings.simplefilter("ignore", category=RuntimeWarning)
        mean = np.nanmean(np.where(np.isfinite(stack), stack, np.nan), axis=0)
    return _finite(mean, fallback)


def _load_n2_supplement(markdown_path: Optional[str | Path]) -> Dict[Tuple[str, str], Dict[str, float]]:
    """从 Markdown 关联表提取 ``(recording, 时刻) → N2 均值/左右发``。"""
    if not markdown_path:
        return {}
    path = Path(markdown_path)
    if not path.is_file():
        return {}
    sections = parse_markdown_tables(path)
    out: Dict[Tuple[str, str], Dict[str, float]] = {}
    for recording, section in sections.items():
        if "N2_L" not in section.columns or "N2_R" not in section.columns:
            continue
        clocks = section.text("时刻")
        n2_l = section.numeric("N2_L")
        n2_r = section.numeric("N2_R")
        for i, clock in enumerate(clocks):
            left, right = float(n2_l[i]), float(n2_r[i])
            valid = [v for v in (left, right) if np.isfinite(v)]
            if not valid:
                continue
            mean = float(np.mean(valid))
            out[(recording, clock)] = {
                "N2": mean,
                "N2_L": left if np.isfinite(left) else mean,
                "N2_R": right if np.isfinite(right) else mean,
            }
    return out


def _read_sqlite(
    sqlite_path: str | Path,
) -> Tuple[List[Dict[str, Any]], Dict[str, List[Dict[str, Any]]]]:
    """读取录音表与数据行表（只读打开，绝不修改后端数据库）。"""
    path = Path(sqlite_path)
    if not path.is_file():
        raise FileNotFoundError(f"找不到 SQLite 数据库: {path}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing = {"noise_library_row", "noise_library_recording"} - tables
        if missing:
            raise ValueError(f"{path} 缺少数据表: {sorted(missing)}")
        recordings = [
            dict(row)
            for row in connection.execute("SELECT * FROM noise_library_recording")
        ]
        rows = [
            dict(row)
            for row in connection.execute("SELECT * FROM noise_library_row")
        ]
    finally:
        connection.close()

    by_recording: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_recording[str(row["recording_id"])].append(row)
    for rec in by_recording:
        by_recording[rec].sort(key=lambda r: int(r.get("seq_no") or 0))
    recordings.sort(key=lambda r: _recording_number(str(r["id"])))
    return recordings, by_recording


def _recording_number(name: str) -> int:
    try:
        return int(str(name).split("_")[-1])
    except ValueError:
        return 1 << 30


def _repo_relative(path: str | Path, repo_root: str | Path) -> str:
    """把溯源路径写成**仓库根相对**的 POSIX 字符串。

    历史版本直接写 ``str(sqlite_path)``，把构建机的绝对路径烤进了
    ``data/noise_database.json``；代码搬到另一台机器（开发环境 → 4×L20
    训练机 → 2×V100 训练机）后，``test_database_is_built_from_backend_sqlite``
    就会因路径不同而失败。溯源字段只用于审计，写相对路径即可。
    """
    target = Path(path).resolve()
    root = Path(repo_root).resolve()
    try:
        return target.relative_to(root).as_posix()
    except ValueError:
        return target.as_posix()


def _clip_prefix(clips_root: Path, repo_root: Path, explicit: Optional[str]) -> Optional[str]:
    """``backend/noise_clips`` 的仓库根相对前缀；无法相对化时返回 ``None``（绝对路径）。"""
    if explicit is not None:
        return explicit.rstrip("/") or None
    try:
        rel = clips_root.resolve().relative_to(repo_root.resolve())
    except ValueError:
        return None
    return f"./{rel.as_posix()}"


def _clip_paths(
    clips_root: Path,
    recording: str,
    segment: int,
    *,
    prefix: Optional[str],
    absolute: bool,
) -> Tuple[str, str, bool]:
    rel1 = f"{recording}_ch1/{recording}_ch1_seg{segment:04d}.wav"
    rel2 = f"{recording}_ch2/{recording}_ch2_seg{segment:04d}.wav"
    ch1 = clips_root / rel1
    ch2 = clips_root / rel2
    exists = ch1.is_file() and ch2.is_file()
    if absolute or prefix is None:
        return str(ch1.resolve()), str(ch2.resolve()), exists
    return f"{prefix}/{rel1}", f"{prefix}/{rel2}", exists


def build_databases_from_sql(
    sqlite_path: str | Path,
    clips_root: str | Path,
    *,
    repo_root: str | Path | None = None,
    n2_markdown: str | Path | None = None,
    wav_prefix: str | None = None,
    absolute: bool = False,
    check_audio: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """构建 **(严格对象列表, 富数据库字典)**。

    Args:
        sqlite_path: ``backend/cockpit.db``。
        clips_root: ``backend/noise_clips``。
        repo_root: 仓库根（用于生成 ``./backend/noise_clips/...`` 相对路径）。
        n2_markdown: 用于补充 N2 的 Markdown 关联表（可选）。
        wav_prefix: 显式覆盖写入 JSON 的音频前缀；``None`` 时自动取
            ``clips_root`` 相对仓库根的路径。
        absolute: 写绝对路径（忽略 ``wav_prefix``）。
        check_audio: 是否核对 ch1/ch2 文件存在（4712 次 stat）。
    """
    repo = Path(repo_root or REPO_ROOT).resolve()
    sqlite_path = Path(sqlite_path)
    clips_root = Path(clips_root)
    if not clips_root.is_absolute():
        clips_root = repo / clips_root
    prefix = None if absolute else _clip_prefix(clips_root, repo, wav_prefix)
    n2_supplement = _load_n2_supplement(n2_markdown)

    recording_rows, rows_by_recording = _read_sqlite(sqlite_path)
    if not recording_rows:
        raise ValueError(f"{sqlite_path} 的 noise_library_recording 为空")
    if not rows_by_recording:
        raise ValueError(f"{sqlite_path} 的 noise_library_row 为空")

    records: List[Dict[str, Any]] = []
    strict: List[Dict[str, Any]] = []
    per_recording: Dict[str, int] = {}
    missing: Dict[str, int] = {key: 0 for key in FEATURE_KEYS}
    audio_exists = 0
    audio_missing: List[str] = []
    n2_supplemented = 0
    n2_proxied = 0

    for rec_meta in recording_rows:
        recording = str(rec_meta["id"])
        part_rows = rows_by_recording.get(recording, [])
        if not part_rows:
            continue
        n_rows = len(part_rows)

        def column(name: str, default: float = float("nan")) -> np.ndarray:
            return np.array([_as_float(r.get(name), default) for r in part_rows], dtype=np.float64)

        laeq_ch1 = column("laeq_ch1")
        laeq_ch2 = column("laeq_ch2")
        lapeak_ch1 = column("lpeak_ch1")
        lapeak_ch2 = column("lpeak_ch2")
        n1_left = column("n1_l")
        n1_right = column("n1_r")
        pitch = _finite(column("pitch"), 0.0)
        roll = _finite(column("roll"), 0.0)
        cas = _finite(column("cas"), 0.0)
        tas = _finite(column("tas"), cas)
        mach = _finite(column("mach"), 0.0)
        sat = _finite(column("sat"), 15.0)
        tat = _finite(column("tat"), 15.0)
        hp = _finite(column("pressure_alt"), 0.0)
        alt = _finite(column("abs_alt"), hp)

        n1 = _mean_pair(n1_left, n1_right)
        # 双通道能量平均：10·log10((10^(L1/10)+10^(L2/10))/2)
        both = np.isfinite(laeq_ch1) & np.isfinite(laeq_ch2)
        single = np.where(np.isfinite(laeq_ch1), laeq_ch1, laeq_ch2)
        leq = np.where(
            both,
            10.0 * np.log10(
                np.maximum(0.5 * (10.0 ** (laeq_ch1 / 10.0) + 10.0 ** (laeq_ch2 / 10.0)), 1e-30)
            ),
            single,
        )
        leq = _finite(leq, 0.0)
        leq_ch1 = _finite(laeq_ch1, leq)
        leq_ch2 = _finite(laeq_ch2, leq)

        # SQL 无高度率：用相邻 5 s 绝对高度差分（ft/min），与旧构建一致。
        vertical_speed = (
            np.gradient(alt) / DURATION_SEC * 60.0 if n_rows >= 2 else np.zeros(n_rows)
        )
        stages = stage_series(alt, hp, cas, vertical_speed, n1)
        humidity = humidity_proxy(alt, sat)

        clocks = [str(r.get("time_label") or "") for r in part_rows]
        start_clock = str(rec_meta.get("align_window_start") or "")
        try:
            start_sec = clock_to_seconds(start_clock)
        except ValueError:
            start_sec = 0
        align_window = (
            [start_clock, str(rec_meta.get("align_window_end"))]
            if start_clock and rec_meta.get("align_window_end")
            else None
        )

        for i, row in enumerate(part_rows):
            segment = int(row.get("seq_no") or (i + 1))
            path, ch2_path, exists = _clip_paths(
                clips_root, recording, segment, prefix=prefix, absolute=absolute
            )
            if check_audio:
                if exists:
                    audio_exists += 1
                else:
                    audio_missing.append(f"{recording}:seg{segment:04d}")
            excluded = (check_audio and not exists) or bool(row.get("ch1_audio") is None)
            n2_info = n2_supplement.get((recording, clocks[i]))
            if n2_info is None:
                n2_value = n1[i]
                n2_left_value = _finite(n1_left, 0.0)[i]
                n2_right_value = _finite(n1_right, 0.0)[i]
                n2_source = "proxy_from_n1"
                n2_proxied += 1
            else:
                n2_value = n2_info["N2"]
                n2_left_value = n2_info["N2_L"]
                n2_right_value = n2_info["N2_R"]
                n2_source = "markdown_supplement"
                n2_supplemented += 1

            # 严格顺序：file_path + FEATURE_KEYS + stage_idx
            feature_values = {
                "leq": _round(leq[i], 2),
                "N1": _round(n1[i], 3),
                "N2": _round(float(n2_value), 3),
                "pitch": _round(pitch[i], 3),
                "roll": _round(roll[i], 3),
                "ias": _round(cas[i], 2),
                "tas": _round(tas[i], 2),
                "mach": _round(mach[i], 3),
                "sat": _round(sat[i], 2),
                "tat": _round(tat[i], 2),
                "hp": _round(hp[i], 1),
                "alt": _round(alt[i], 1),
            }
            strict_record = {
                "file_path": path,
                **feature_values,
                "stage_idx": int(stages[i]),
            }
            strict.append(strict_record)
            for key in FEATURE_KEYS:
                missing[key] += int(not math.isfinite(float(feature_values[key])))

            clock = clocks[i]
            try:
                clock_sec = clock_to_seconds(clock)
                relative_sec = clock_sec - start_sec
            except ValueError:
                clock_sec, relative_sec = 0, i * int(DURATION_SEC)

            rich: Dict[str, Any] = dict(strict_record)
            rich.update(
                {
                    "recording": recording,
                    "segment": segment,
                    "seq_id": int(row.get("seq_id") or (len(strict))),
                    "clock": clock,
                    "clock_sec": clock_sec,
                    "relative_sec": int(relative_sec),
                    "duration_sec": DURATION_SEC,
                    "sample_rate": SAMPLE_RATE,
                    "source_sample_rate": SOURCE_SAMPLE_RATE,
                    "source_bit_depth": SOURCE_BIT_DEPTH,
                    "source_num_channels": SOURCE_NUM_CHANNELS,
                    "num_channels": NUM_CHANNELS,
                    "bit_depth": BIT_DEPTH,
                    "num_samples": NUM_SAMPLES,
                    "ch2_path": ch2_path,
                    "leq_ch1": _round(leq_ch1[i], 2),
                    "leq_ch2": _round(leq_ch2[i], 2),
                    "lapeak_ch1": _round(_finite(lapeak_ch1, 0.0)[i], 2),
                    "lapeak_ch2": _round(_finite(lapeak_ch2, 0.0)[i], 2),
                    "n1_left": _round(_finite(n1_left, 0.0)[i], 3),
                    "n1_right": _round(_finite(n1_right, 0.0)[i], 3),
                    "n2_left": _round(float(n2_left_value), 3),
                    "n2_right": _round(float(n2_right_value), 3),
                    "n2_source": n2_source,
                    "humidity": _round(float(humidity[i]), 1),
                    "humidity_source": "proxy_from_altitude",
                    "vertical_speed": _round(float(vertical_speed[i]), 2),
                    "vertical_speed_source": "altitude_difference",
                    "stage_name": STAGE_NAMES[int(stages[i])],
                    "phase_label": str(rec_meta.get("phase") or ""),
                    "align_window": align_window,
                    "audio_exists": bool(exists),
                    "excluded": bool(excluded),
                    "source_clip_url_ch1": row.get("ch1_audio"),
                    "source_clip_url_ch2": row.get("ch2_audio"),
                    "source_database": sqlite_path.name,
                }
            )
            records.append(rich)
        per_recording[recording] = n_rows

    if not records:
        raise ValueError("SQLite 数据源没有生成任何记录")

    report = BuildReport(
        num_records=len(records),
        num_recordings=len(per_recording),
        stage_counts=stage_counts(np.array([r["stage_idx"] for r in records])),
        recordings=per_recording,
        missing_features={k: v for k, v in missing.items() if v},
        audio_exists=audio_exists,
        audio_missing=len(audio_missing),
        audio_missing_examples=audio_missing,
        excluded_records=sum(1 for r in records if r["excluded"]),
        source_markdown=[Path(n2_markdown).name] if n2_markdown and Path(n2_markdown).is_file() else [],
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        version=__version__,
        source_type="sqlite",
        source_database=_repo_relative(sqlite_path, repo),
        feature_sources={
            "leq": "energy_mean(noise_library_row.laeq_ch1, laeq_ch2)",
            "N1": "mean(noise_library_row.n1_l, n1_r)",
            "N2": (
                "markdown N2_L/N2_R supplement"
                if n2_supplemented
                else "proxy_from_n1 (markdown unavailable)"
            ),
            "pitch/roll/cas/tas/mach/sat/tat/hp/alt": "noise_library_row",
            "vertical_speed": "difference of abs_alt (5 s)",
            "stage_idx": "altitude/CAS/vertical-speed/N1 rule",
        },
    )
    database: Dict[str, Any] = {
        "schema": SCHEMA,
        "description": (
            "驾驶舱双通道机械混合噪声 × 发动机转速 / 飞行参数 / 声压级结构化数据库。"
            "由 backend/cockpit.db 与 backend/noise_clips 构建；12 维参数 + 4 类飞行"
            "阶段 One-Hot 供 MC-MixIT 分离与条件合成器使用。"
        ),
        "sample_rate": SAMPLE_RATE,
        "bit_depth": BIT_DEPTH,
        "num_channels": NUM_CHANNELS,
        "duration_sec": DURATION_SEC,
        "num_samples_per_clip": NUM_SAMPLES,
        "microphone_spacing_m": MIC_SPACING_M,
        "source_sample_rate": SOURCE_SAMPLE_RATE,
        "source_bit_depth": SOURCE_BIT_DEPTH,
        "source_num_channels": SOURCE_NUM_CHANNELS,
        "source_type": "sqlite",
        "source_sqlite": _repo_relative(sqlite_path, repo),
        "source_clips_root": _repo_relative(clips_root, repo),
        "feature_keys": FEATURE_KEYS,
        "feature_units": FEATURE_UNITS,
        "documented_keys": DOCUMENTED_KEYS,
        "stage_names": list(STAGE_NAMES),
        "num_stages": NUM_STAGES,
        "strict_records_file": "flight_noise_metadata.json",
        "n2_supplemented_records": n2_supplemented,
        "n2_proxy_records": n2_proxied,
        "build_report": report.as_dict(),
        "records": records,
    }
    return strict, database


def default_sql_roots() -> Dict[str, Path]:
    """默认数据源路径（仓库根 ``backend/`` + 可选 N2 Markdown）。"""
    from .database import default_roots

    roots = default_roots(REPO_ROOT)
    return {
        "sqlite": roots["sqlite"],
        "clips_root": roots["clips_root"],
        "n2_markdown": roots["primary_md"],
    }


__all__ = [
    "SOURCE_SAMPLE_RATE",
    "SOURCE_BIT_DEPTH",
    "SOURCE_NUM_CHANNELS",
    "build_databases_from_sql",
    "default_sql_roots",
    "validate_database",
    "validate_strict_records",
]

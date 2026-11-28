"""构建结构化 JSON 数据库（默认从仓库根 ``backend/`` 的 SQLite + noise_clips）。

默认数据源（与根文件夹数据严格一致）::

    backend/cockpit.db       # noise_library_recording / noise_library_row
    backend/noise_clips/     # <rec>_ch{1,2}/<rec>_ch{1,2}_segNNNN.wav
    <仓库根>/*.md            # 仅用于补充 SQLite 未存的 N2_L/N2_R

一次生成两份（见 :mod:`noise_sep.database` 说明）：

* ``data/flight_noise_metadata.json`` —— 文档要求的严格对象列表；
* ``data/noise_database.json`` —— 带溯源元数据的富数据库（训练用）。

用法::

    # 在 noise_separation/ 目录下（自动定位仓库根）
    python -m noise_sep.build_database

    # 自定义路径
    python -m noise_sep.build_database \
        --sqlite ../../backend/cockpit.db \
        --clips-root ../../backend/noise_clips

    # 旧版：直接从两份 Markdown + wav_data 构建（保留兼容）
    python -m noise_sep.build_database --source markdown \
        --primary ../...-1011v1.md --secondary ../...更新.md \
        --wav-root ../wav_data --clips-root ../noise_clips
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import PROJECT_ROOT, REPO_ROOT, Config, resolve_repo
from .database import (
    build_databases,
    default_roots,
    validate_database,
    validate_strict_records,
    write_json,
)
from .sql_database import build_databases_from_sql, default_sql_roots


def build_parser() -> argparse.ArgumentParser:
    roots = default_roots(PROJECT_ROOT)
    sql_roots = default_sql_roots()
    p = argparse.ArgumentParser(description="构建噪声分离结构化 JSON 数据库")
    p.add_argument("--source", choices=("sqlite", "markdown"), default="sqlite",
                   help="数据源：sqlite（默认，backend/cockpit.db）或 markdown（旧版）")
    p.add_argument("--config", default=None,
                   help="从 YAML 读取 data.sqlite / data.clips_root（相对仓库根）")
    # --- SQLite 数据源 ---
    p.add_argument("--sqlite", default=None,
                   help=f"backend/cockpit.db（noise_library_* 表；默认 {sql_roots['sqlite']}）")
    p.add_argument("--clips-root", default=None,
                   help=f"backend/noise_clips（ch1/ch2 片段根目录；默认 {sql_roots['clips_root']}）")
    p.add_argument("--n2-markdown", default=str(sql_roots["n2_markdown"]),
                   help="补充 N2 的 Markdown 关联表（SQLite 无 N2 列时使用）")
    # --- 旧版 Markdown 数据源 ---
    p.add_argument("--primary", default=str(roots["primary_md"]))
    p.add_argument("--secondary", default=str(roots["secondary_md"]))
    p.add_argument("--wav-root", default=str(roots["wav_root"]),
                   help="旧版：24 bit / 65.536 kHz 立体声片段根目录")
    # --- 输出 ---
    p.add_argument("--strict-output", default=str(PROJECT_ROOT / "data" / "flight_noise_metadata.json"))
    p.add_argument("--output", default=str(PROJECT_ROOT / "data" / "noise_database.json"))
    p.add_argument("--wav-prefix", default=None,
                   help="JSON 中 file_path 前缀；默认自动取 clips_root 相对仓库根的路径")
    p.add_argument("--absolute-wav", action="store_true", help="file_path 写绝对路径")
    p.add_argument("--no-check-audio", action="store_true", help="跳过音频存在性核对")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    sql_roots = default_sql_roots()
    sqlite_path = Path(args.sqlite) if args.sqlite else Path(sql_roots["sqlite"])
    clips_root = Path(args.clips_root) if args.clips_root else Path(sql_roots["clips_root"])
    if args.config:
        cfg = Config.from_file(args.config)
        if not args.sqlite and cfg.get("data.sqlite"):
            sqlite_path = resolve_repo(cfg["data.sqlite"])
        if not args.clips_root and cfg.get("data.clips_root"):
            clips_root = resolve_repo(cfg["data.clips_root"])
    if args.source == "sqlite":
        strict, db = build_databases_from_sql(
            sqlite_path,
            clips_root,
            repo_root=REPO_ROOT,
            n2_markdown=args.n2_markdown,
            wav_prefix=args.wav_prefix,
            absolute=args.absolute_wav,
            check_audio=not args.no_check_audio,
        )
    else:
        strict, db = build_databases(
            args.primary,
            args.secondary,
            args.wav_root,
            clips_root=clips_root,
            wav_prefix=args.wav_prefix or "./wav_data",
            absolute=args.absolute_wav,
            check_audio=not args.no_check_audio,
        )
    validate_strict_records(strict)
    validate_database(db)
    strict_path = write_json(strict, args.strict_output)
    db_path = write_json(db, args.output)

    report = db["build_report"]
    summary = {
        "source": db.get("source_type", args.source),
        "sqlite": db.get("source_sqlite"),
        "clips_root": db.get("source_clips_root"),
        "strict_records": str(strict_path),
        "database": str(db_path),
        "records": report["num_records"],
        "recordings": report["num_recordings"],
        "stages": report["stage_counts"],
        "audio_exists": report["audio_exists"],
        "audio_missing": report["audio_missing"],
        "missing_features": report["missing_features"],
        "n2_supplemented": db.get("n2_supplemented_records"),
        "n2_proxy": db.get("n2_proxy_records"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

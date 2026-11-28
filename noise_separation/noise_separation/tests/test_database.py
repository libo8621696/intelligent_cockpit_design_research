import json
import math
import sqlite3
from pathlib import Path

from noise_sep.config import REPO_ROOT, resolve_data, resolve_repo
from noise_sep.database import (
    DOCUMENTED_KEYS,
    FEATURE_KEYS,
    NUM_SAMPLES,
    SAMPLE_RATE,
    validate_database,
    validate_strict_records,
)
from noise_sep.sql_database import build_databases_from_sql
from noise_sep.stages import NUM_STAGES


def test_strict_records_match_docx(project_root):
    payload = json.loads((project_root / "data" / "flight_noise_metadata.json").read_text("utf-8"))
    assert isinstance(payload, list) and payload
    validate_strict_records(payload)
    for rec in payload:
        assert list(rec.keys()) == DOCUMENTED_KEYS
        assert 0 <= rec["stage_idx"] < NUM_STAGES
        for key in FEATURE_KEYS:
            assert math.isfinite(float(rec[key]))


def test_rich_database_is_valid(db):
    validate_database(db)
    assert db["sample_rate"] == SAMPLE_RATE == 65536
    assert db["num_samples_per_clip"] == NUM_SAMPLES == 327680
    assert db["bit_depth"] == 24 and db["num_channels"] == 2
    assert db["feature_keys"] == FEATURE_KEYS
    assert len(db["records"]) == db["build_report"]["num_records"] == 2376
    assert db["build_report"]["num_recordings"] == 20


def test_database_is_built_from_backend_sqlite(db):
    """data/*.json 必须与根文件夹 backend/ 的 SQLite + noise_clips 对齐。"""
    assert db["source_type"] == "sqlite"
    # 溯源字段写的是「仓库根相对路径」，换训练机不会失效；resolve_repo 同时
    # 兼容历史数据里的绝对路径。
    assert resolve_repo(db["source_sqlite"]).resolve() == (
        REPO_ROOT / "backend" / "cockpit.db"
    ).resolve()
    assert resolve_repo(db["source_clips_root"]).resolve() == (
        REPO_ROOT / "backend" / "noise_clips"
    ).resolve()
    assert db["build_report"]["source_type"] == "sqlite"
    assert db["source_sample_rate"] == 44_100
    assert db["source_bit_depth"] == 16
    assert db["source_num_channels"] == 1


def test_audio_files_exist_for_usable_records(usable_records):
    assert len(usable_records) == 2356
    for rec in usable_records:
        assert rec["file_path"].startswith("./backend/noise_clips/")
        assert rec["ch2_path"].startswith("./backend/noise_clips/")
        assert "_ch1/" in rec["file_path"] and "_ch2/" in rec["ch2_path"]
        assert resolve_data(rec["file_path"]).exists(), rec["file_path"]
        assert resolve_data(rec["ch2_path"]).exists(), rec["ch2_path"]


def test_stage_labels_cover_all_classes(db):
    stages = {r["stage_idx"] for r in db["records"]}
    assert stages == set(range(NUM_STAGES))
    counts = db["build_report"]["stage_counts"]
    assert counts["cruise"] > counts["descent_approach"] > counts["ground"] > 0


def test_excluded_records_are_the_missing_tail(db):
    excluded = [r for r in db["records"] if r["excluded"]]
    assert len(excluded) == 20
    for rec in excluded:
        assert rec["audio_exists"] is False
        assert rec["segment"] == (96 if rec["recording"] == "recording_23" else 120)


def test_n2_is_finite_and_provenance_is_recorded(db):
    sources = {r["n2_source"] for r in db["records"]}
    assert sources <= {"markdown_supplement", "proxy_from_n1"}
    for rec in db["records"]:
        assert math.isfinite(float(rec["N2"]))
        assert math.isfinite(float(rec["n2_left"]))
        assert math.isfinite(float(rec["n2_right"]))


def test_sqlite_source_counts_match_database(db):
    sqlite_path = REPO_ROOT / "backend" / "cockpit.db"
    connection = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        rows = connection.execute("SELECT COUNT(*) FROM noise_library_row").fetchone()[0]
        recordings = connection.execute(
            "SELECT COUNT(*) FROM noise_library_recording"
        ).fetchone()[0]
    finally:
        connection.close()
    assert rows == len(db["records"]) == 2376
    assert recordings == db["build_report"]["num_recordings"] == 20


def test_builder_reproduces_backend_data(tmp_path):
    """重新构建到临时文件，结果必须与内置 data/*.json 的规模/路径口径一致。"""
    strict, rebuilt = build_databases_from_sql(
        REPO_ROOT / "backend" / "cockpit.db",
        REPO_ROOT / "backend" / "noise_clips",
        repo_root=REPO_ROOT,
        n2_markdown=REPO_ROOT
        / "发动机转速时间历程时刻-噪声声压级-温度湿度空速绝对飞行高度-1011v1.md",
    )
    validate_strict_records(strict)
    validate_database(rebuilt)
    assert len(strict) == len(rebuilt["records"]) == 2376
    assert rebuilt["build_report"]["audio_exists"] == 2356
    assert rebuilt["records"][0]["file_path"].startswith("./backend/noise_clips/")
    assert rebuilt["records"][0]["n2_source"] == "markdown_supplement"


def test_json_schema_file_is_loadable(project_root):
    schema = json.loads((project_root / "data" / "schema.json").read_text("utf-8"))
    assert schema["type"] == "array"
    assert set(schema["items"]["required"]) == set(DOCUMENTED_KEYS)

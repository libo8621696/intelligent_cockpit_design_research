import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from noise_sep.config import resolve_data  # noqa: E402
from noise_sep.database import load_database  # noqa: E402


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def db():
    return load_database(ROOT / "data" / "noise_database.json")


@pytest.fixture(scope="session")
def usable_records(db):
    return [r for r in db["records"] if r.get("audio_exists") and not r.get("excluded")]


@pytest.fixture(scope="session")
def first_wav(usable_records):
    path = resolve_data(usable_records[0]["file_path"])
    if not path.exists():  # pragma: no cover - 数据目录被裁剪时跳过音频相关用例
        pytest.skip(f"音频数据不存在: {path}")
    return path

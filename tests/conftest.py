import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Run the whole suite against PostgreSQL:  FIC_TEST_DATABASE_URL=postgresql://... pytest
# (the database is wiped for every test - never point this at real data)
PG_URL = os.environ.get("FIC_TEST_DATABASE_URL", "").strip()
on_pg = pytest.mark.skipif(not PG_URL, reason="FIC_TEST_DATABASE_URL not set")
sqlite_only = pytest.mark.skipif(bool(PG_URL), reason="SQLite file feature")

# FIC_CI=1 (GitHub 자동 점검): 필요한 도구가 없어 테스트가 조용히 건너뛰어지는 일을 막습니다.
STRICT = os.environ.get("FIC_CI", "").strip() == "1"


def pytest_sessionstart(session):
    if STRICT and shutil.which("node") is None:
        raise pytest.UsageError("FIC_CI=1: Node.js 가 없어 HTML 계산 일치 테스트를 실행할 수 없습니다. Node.js 를 설치하세요.")


def wipe_pg(url):
    from database import pg
    pg.close_all()
    raw = pg.raw_connect(url)
    with raw:
        raw.execute("DROP SCHEMA public CASCADE")
        raw.execute("CREATE SCHEMA public")
    raw.close()


@pytest.fixture
def dbpath(tmp_path, monkeypatch):
    import config
    from database import db
    if PG_URL:
        wipe_pg(PG_URL)
        monkeypatch.setattr(config, "DATABASE_URL", PG_URL)
        monkeypatch.setenv("FIC_DATABASE_URL", PG_URL)
        db.init_db(PG_URL)
        return PG_URL
    p = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", p)
    monkeypatch.setattr(config, "DATABASE_URL", "")
    monkeypatch.delenv("FIC_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    db.init_db(p)
    return p

import os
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

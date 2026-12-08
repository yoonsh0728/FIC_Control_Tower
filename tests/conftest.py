import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def dbpath(tmp_path, monkeypatch):
    import config
    from database import db
    p = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", p)
    db.init_db(p)
    return p

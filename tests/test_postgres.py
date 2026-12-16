"""PostgreSQL backend: SQL translation, generated schema, and SQLite -> PostgreSQL migration.

Translation/schema tests always run. Migration tests need a disposable PostgreSQL database:
    FIC_TEST_DATABASE_URL=postgresql://postgres@localhost:5433/fic_test pytest tests/test_postgres.py
"""
import sqlite3

import pandas as pd
import pytest

import config
from database import db, pg, seed_data
from database.export_data import ORDER
from tests.conftest import PG_URL, on_pg, wipe_pg


# ---------------------------------------------------------------- translation (no server needed)
def test_translate_placeholders_and_returning():
    assert pg.translate("SELECT * FROM sites WHERE id=? AND name=?") == "SELECT * FROM sites WHERE id=%s AND name=%s"
    assert pg.translate("INSERT INTO sites(name) VALUES (?)").endswith("VALUES (%s) RETURNING id")
    assert "RETURNING" not in pg.translate("INSERT INTO fx_rates(currency) VALUES (?)")


def test_translate_keeps_string_literals():
    q = pg.translate("SELECT '?' AS q, name FROM sites WHERE name LIKE '%a%' AND id=?")
    assert q == "SELECT '?' AS q, name FROM sites WHERE name LIKE '%%a%%' AND id=%s"


def test_translate_insert_or_ignore_and_timestamp():
    q = pg.translate("INSERT OR IGNORE INTO industries(name) VALUES (?)")
    assert q.startswith("INSERT INTO industries") and "ON CONFLICT DO NOTHING" in q
    assert pg.NOW_SQL in pg.translate("UPDATE sites SET updated_at=CURRENT_TIMESTAMP WHERE id=?")


def test_generated_schema_has_no_sqlite_syntax():
    s = pg.schema_sql()
    assert "AUTOINCREMENT" not in s and "PRAGMA" not in s
    assert " REAL" not in s
    assert s.count("CREATE TABLE IF NOT EXISTS") == len(ORDER)


def test_backend_selection(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATABASE_URL", "")
    assert db.backend() == "sqlite"
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://u:p@h/db")
    assert db.backend() == "postgresql"
    assert db.backend(tmp_path / "x.db") == "sqlite"


# ---------------------------------------------------------------- migration (needs PostgreSQL)
def _sqlite_with_data(tmp_path):
    p = tmp_path / "src.db"
    db.init_db(p)
    seed_data.seed(p)
    db.create_site(dict(name="USER 사업장", country="Korea", city="Seoul", gfa_m2=1234.5), p)
    return p


def _snapshot(monkeypatch, sqlite_path=None, url=""):
    """Numbers the screens show, computed through the service layer on the chosen backend."""
    from services import global_metrics, lifecycle_service, pm_service
    monkeypatch.setattr(config, "DATABASE_URL", url)
    if sqlite_path:
        monkeypatch.setattr(config, "DB_PATH", sqlite_path)
    # rows compared in id order: screens sort by name, and name order follows the database collation
    # (SQLite = byte order, PostgreSQL = server locale, e.g. en_US.UTF-8 vs C.UTF-8), which is not a copy error
    by_id = lambda df: df.sort_values("id") if "id" in df.columns else df
    num = lambda df: by_id(df.select_dtypes("number")).round(6).reset_index(drop=True)
    return {
        "counts": db.table_counts(),
        "sites": by_id(db.list_sites()[["id", "name", "is_demo"]]).reset_index(drop=True),
        "pm": num(pm_service.portfolio_table()),
        "assets": num(lifecycle_service.assets(current_year=2026)),
        "country": num(global_metrics.country_table()),
    }


@on_pg
def test_migrate_copies_everything_and_numbers_match(tmp_path, monkeypatch, capsys):
    from database.migrate_to_postgres import migrate
    wipe_pg(PG_URL)
    src = _sqlite_with_data(tmp_path)
    report = migrate(src, PG_URL)
    assert sum(report.values()) > 100
    a = _snapshot(monkeypatch, sqlite_path=src)
    b = _snapshot(monkeypatch, url=PG_URL)
    assert a["counts"] == b["counts"]
    pd.testing.assert_frame_equal(a["sites"], b["sites"], check_dtype=False)
    for k in ("pm", "assets", "country"):
        pd.testing.assert_frame_equal(a[k], b[k], check_dtype=False)
    # DEMO / user separation survives the move
    monkeypatch.setattr(config, "DATABASE_URL", PG_URL)
    db.delete_demo_data()
    assert db.list_sites().name.tolist() == ["USER 사업장"]
    # new rows continue after the copied ids (sequence reset)
    new_id = db.create_site(dict(name="After migration", country="Korea"))
    assert new_id > int(b["sites"].id.max())


@on_pg
def test_migrate_refuses_to_overwrite_and_replace_works(tmp_path):
    from database.migrate_to_postgres import migrate
    wipe_pg(PG_URL)
    src = _sqlite_with_data(tmp_path)
    migrate(src, PG_URL, log=lambda *a: None)
    with pytest.raises(SystemExit, match="이미 데이터"):
        migrate(src, PG_URL, log=lambda *a: None)
    report = migrate(src, PG_URL, replace=True, log=lambda *a: None)
    assert db.table_counts(PG_URL)["sites"] == report["sites"]


@on_pg
def test_migrate_never_changes_sqlite_source(tmp_path):
    from database.migrate_to_postgres import migrate
    wipe_pg(PG_URL)
    src = _sqlite_with_data(tmp_path)
    before = src.read_bytes()
    migrate(src, PG_URL, log=lambda *a: None)
    assert src.read_bytes() == before


@on_pg
def test_migrate_older_sqlite_without_new_tables(tmp_path):
    from database.migrate_to_postgres import migrate
    wipe_pg(PG_URL)
    src = _sqlite_with_data(tmp_path)
    con = sqlite3.connect(src); con.execute("DROP TABLE fx_rates"); con.commit(); con.close()
    report = migrate(src, PG_URL, log=lambda *a: None)
    assert report["fx_rates"] == 0 and report["sites"] > 0


def test_dry_run_needs_no_server(tmp_path):
    from database.migrate_to_postgres import migrate
    src = _sqlite_with_data(tmp_path)
    report = migrate(src, "postgresql://nobody@127.0.0.1:1/none", dry_run=True, log=lambda *a: None)
    assert report["sites"] == 6
    assert migrate(src, "", dry_run=True, log=lambda *a: None) == report     # no URL needed for a dry run


def test_bad_postgres_url_shows_message_not_traceback(monkeypatch, dbpath):
    from streamlit.testing.v1 import AppTest
    from tests.test_ui import APP
    bad = "postgresql://fic:secret@127.0.0.1:1/none"
    monkeypatch.setattr(config, "DATABASE_URL", bad)
    monkeypatch.setenv("FIC_DATABASE_URL", bad)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    msg = " ".join(e.value for e in at.error)
    assert "PostgreSQL 에 연결할 수 없습니다" in msg and "secret" not in msg and "****" in msg


def test_password_masking_and_hints():
    from components.sidebar import mask_db_url, pg_error_hint
    assert mask_db_url("postgresql://u:p@ss:w@h:5432/d?sslmode=require") == "postgresql://u:****@h:5432/d?sslmode=require"
    assert mask_db_url("postgresql://u@h/d") == "postgresql://u@h/d"
    assert "비밀번호" in pg_error_hint(Exception('FATAL:  password authentication failed for user "x"'))
    assert "데이터베이스 이름" in pg_error_hint(Exception('FATAL:  database "nope" does not exist'))
    assert "포트" in pg_error_hint(Exception("connection refused"))
    assert "호스트" in pg_error_hint(Exception("could not translate host name \"x\" to address"))


def test_malformed_database_url_is_reported_not_silently_sqlite(monkeypatch, dbpath):
    from streamlit.testing.v1 import AppTest
    from tests.test_ui import APP
    bad = "postgres+psycopg://fic:secret@localhost/db"
    monkeypatch.setattr(config, "DATABASE_URL", bad)
    monkeypatch.setenv("FIC_DATABASE_URL", bad)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    msg = " ".join(e.value for e in at.error)
    assert "형식이 올바르지 않습니다" in msg and "secret" not in msg

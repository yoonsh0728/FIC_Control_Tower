"""Data persistence: backup / restore / CSV export / auto demo seed / schema upgrade."""
import io
import sqlite3
import zipfile

import pytest

from database import db, export_data, seed_data
from tests.conftest import sqlite_only


def _site(**kw):
    d = dict(name="User Plant", country="Korea", city="Ulsan")
    d.update(kw)
    return db.create_site(d)


@sqlite_only
def test_backup_restore_roundtrip(dbpath, tmp_path):
    _site()
    data = db.backup_bytes(dbpath)
    assert data.startswith(b"SQLite format 3")
    _site(name="Added after backup")
    assert len(db.list_sites()) == 2
    safety = db.restore_from_bytes(data, dbpath)
    names = db.list_sites().name.tolist()
    assert names == ["User Plant"]
    assert safety.exists() and safety.parent.name == "backups"
    # the safety copy holds the state before restore
    conn = sqlite3.connect(safety)
    assert conn.execute("SELECT COUNT(*) FROM sites").fetchone()[0] == 2
    conn.close()


@sqlite_only
def test_restore_rejects_bad_files(dbpath):
    _site()
    with pytest.raises(ValueError):
        db.restore_from_bytes(b"not a database", dbpath)
    other = dbpath.parent / "other.db"
    c = sqlite3.connect(other); c.execute("CREATE TABLE x(a)"); c.commit(); c.close()
    with pytest.raises(ValueError, match="FIC Control Tower DB"):
        db.restore_from_bytes(other.read_bytes(), dbpath)
    assert db.list_sites().name.tolist() == ["User Plant"]   # untouched


@sqlite_only
def test_restore_old_backup_gets_new_tables(dbpath):
    _site()
    with db.get_conn(dbpath) as c:
        c.execute("DROP TABLE fx_rates")          # simulate a backup from an older version
    old = db.backup_bytes(dbpath)
    db.restore_from_bytes(old, dbpath)
    assert "fx_rates" in db.table_counts(dbpath)
    assert db.list_sites().name.tolist() == ["User Plant"]


@sqlite_only
def test_demo_and_user_data_separated_after_restore(dbpath):
    seed_data.seed()
    _site()
    db.restore_from_bytes(db.backup_bytes(dbpath), dbpath)
    db.delete_demo_data()
    assert db.list_sites().name.tolist() == ["User Plant"]


def test_csv_zip_contains_every_table(dbpath):
    seed_data.seed()
    z = zipfile.ZipFile(io.BytesIO(export_data.export_zip_bytes(dbpath)))
    names = [n.split("_", 1)[1] for n in z.namelist()]
    assert names == [f"{t}.csv" for t in export_data.ORDER]
    assert z.read([n for n in z.namelist() if n.endswith("_sites.csv")][0]).decode("utf-8").startswith("id,")


def test_init_db_is_idempotent_and_keeps_data(dbpath):
    _site()
    for _ in range(3):
        db.init_db(dbpath)
    assert len(db.list_sites()) == 1

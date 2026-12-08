"""Local .env loading and database selection from environment variables."""
import os

import config
from database import db


def test_env_file_loaded_without_overriding(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# comment\n\nFIC_TEST_A=hello\nFIC_TEST_B = \"quoted value\"\nexport FIC_TEST_C='x'\nFIC_TEST_KEEP=from_file\nnot a line\n",
                 encoding="utf-8")
    for k in ("FIC_TEST_A", "FIC_TEST_B", "FIC_TEST_C"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("FIC_TEST_KEEP", "from_system")
    loaded = config.load_env_file(f)
    assert sorted(loaded) == ["FIC_TEST_A", "FIC_TEST_B", "FIC_TEST_C"]
    assert os.environ["FIC_TEST_A"] == "hello" and os.environ["FIC_TEST_B"] == "quoted value" and os.environ["FIC_TEST_C"] == "x"
    assert os.environ["FIC_TEST_KEEP"] == "from_system"          # system setting is never overridden
    for k in loaded:
        monkeypatch.delenv(k)


def test_missing_env_file_is_fine(tmp_path):
    assert config.load_env_file(tmp_path / "nope.env") == []


def test_utf8_bom_env_file(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_bytes("﻿FIC_TEST_BOM=1\n".encode("utf-8"))   # Windows Notepad may save with a BOM
    monkeypatch.delenv("FIC_TEST_BOM", raising=False)
    assert config.load_env_file(f) == ["FIC_TEST_BOM"]
    monkeypatch.delenv("FIC_TEST_BOM")


def _reload_config(monkeypatch, **env):
    import importlib
    for k in ("FIC_DATABASE_URL", "DATABASE_URL"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return importlib.reload(config)


def test_database_url_variables(monkeypatch):
    try:
        c = _reload_config(monkeypatch)
        assert c.DATABASE_URL == "" and db.backend() == "sqlite"           # nothing set -> SQLite
        c = _reload_config(monkeypatch, DATABASE_URL="postgresql://a@h/x")
        assert c.DATABASE_URL == "postgresql://a@h/x" and db.backend() == "postgresql"
        c = _reload_config(monkeypatch, DATABASE_URL="postgresql://a@h/x", FIC_DATABASE_URL="postgresql://b@h/y")
        assert c.DATABASE_URL == "postgresql://b@h/y"                      # FIC_DATABASE_URL wins
    finally:
        monkeypatch.undo()
        import importlib
        importlib.reload(config)

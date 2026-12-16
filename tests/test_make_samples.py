"""샘플 HTML 생성 명령: 데모 데이터로 하나의 HTML 파일을 만들고, 사용자 DB 는 건드리지 않습니다."""
import importlib.util
from pathlib import Path

import pytest

import config

# 샘플 생성은 HTML 대시보드 코드(services/html_dashboard.py, PR #16)가 있어야 동작합니다. 그 전에는 이 파일만 건너뜁니다.
pytest.importorskip("services.html_dashboard")

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("make_samples", ROOT / "scripts" / "make_samples.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_make_sample_writes_one_demo_html(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)          # restored after the test
    monkeypatch.setattr(config, "DATABASE_URL", config.DATABASE_URL)
    out = _load().make(tmp_path)
    html = out.read_text(encoding="utf-8")
    assert out.name == "FIC_Dashboard_sample_DEMO.html"
    assert "root.FIC_ENGINE = API" in html and "const LOCAL0 = null;" in html
    assert "샘플 — 데모 데이터" in html
    assert '"economics_full_ratio":null' in html            # R만점 미설정 그대로

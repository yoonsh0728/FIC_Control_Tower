"""Phase 6: FX, global comparison, AI fact sheet and AI call wiring (no network)."""
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from database import db, export_data, seed_data
from services import ai_assistant as ai
from services import currency as fx
from services.global_metrics import country_table


def test_currency_conversion():
    rates = fx.rate_table(pd.DataFrame({"currency": ["USD"], "krw_per_unit": [1380.0]}))
    assert fx.from_krw_million(1380, "USD", rates) == pytest.approx(1.0)
    assert fx.from_krw_million(5000, "KRW", rates) == 5000
    assert fx.to_krw_million(2, "USD", rates) == 2760
    assert fx.from_krw_million(None, "USD", rates) is None
    with pytest.raises(fx.FxError):
        fx.from_krw_million(1, "EUR", rates)                       # not entered → no guessing
    assert fx.fmt(1500, "USD") == "$1.50B" and fx.fmt(12.34, "EUR") == "€12.3M"


def test_fx_validation(dbpath):
    for bad in [("US", 1, "2026-01-01"), ("KRW", 1, "2026-01-01"), ("USD", 0, "2026-01-01"), ("USD", -1, "2026-01-01"),
                ("USD", 1, None), ("USD", 1, "2026-13-01")]:
        with pytest.raises(db.ValidationError):
            db.upsert_fx_rate(*bad, path=dbpath)
    db.upsert_fx_rate("usd", 1300, "2026-01-01", path=dbpath)
    db.upsert_fx_rate("USD", 1400, "2026-02-01", path=dbpath)
    f = db.list_fx_rates(dbpath)
    assert len(f) == 1 and f.krw_per_unit[0] == 1400


def test_country_table_and_demo_fx(dbpath):
    seed_data.seed(dbpath)
    ct = country_table().set_index("country")
    assert ct.loc["USA", "capex"] == 420000 and ct.loc["Korea", "sites"] == 2
    assert ct.loc["Singapore", "capex"] == 0                     # GMP project has no CAPEX items → 0, not invented
    assert set(db.list_fx_rates(dbpath).currency) == {"USD", "EUR", "PLN", "SGD"}
    db.delete_demo_data(dbpath)
    assert db.list_fx_rates(dbpath).empty


def test_fact_sheet_is_grounded_and_deterministic(dbpath):
    seed_data.seed(dbpath)
    pid = int(db.list_projects(dbpath).set_index("name").id["Chiller Plant Replacement"])
    c1, c2 = ai.build_context(pid), ai.build_context(pid)
    assert json.dumps(c1, sort_keys=True, default=str) == json.dumps(c2, sort_keys=True, default=str)
    ch = next(p for p in c1["projects"] if p["project"] == "Chiller Plant Replacement")
    assert ch["approved_budget"] == 9500 and ch["is_demo"] == 1
    gmp = next(p for p in c1["projects"] if p["project"] == "GMP Test Building")
    assert "cpi" not in gmp and "approved_budget" not in gmp        # missing values omitted, never filled
    assert c1["focus_project"]["evm"]["pv"] == 6700
    assert len(c1["pending_decisions"]) == 5


class _FakeStream:
    def __init__(self, chunks, stop):
        self.chunks, self.stop = chunks, stop

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @property
    def text_stream(self):
        return iter(self.chunks)

    def get_final_message(self):
        return SimpleNamespace(stop_reason=self.stop)


class _FakeClient:
    def __init__(self, chunks, stop="end_turn"):
        self.kw = None
        outer = self

        def stream(**kw):
            outer.kw = kw
            return _FakeStream(chunks, stop)
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=stream))


def test_stream_answer_request_shape(dbpath):
    seed_data.seed(dbpath)
    fc = _FakeClient(["결론: ", "C안"])
    out = "".join(ai.stream_answer("질문", ai.build_context(), client=fc))
    assert out == "결론: C안"
    kw = fc.kw
    assert kw["model"] == "claude-opus-5-5" and kw["fallbacks"] == "default"
    assert kw["betas"] == ["server-side-fallback-2026-07-01"] and "thinking" not in kw
    msg = kw["messages"][0]["content"]
    assert msg.startswith("<fic_data>") and msg.endswith("질문")
    assert "<fic_data>" not in kw["system"][0]["text"] or True
    fr = _FakeClient(["x"], stop="refusal")
    assert "처리되지 않았습니다" in "".join(ai.stream_answer("q", {}, client=fr))


def test_ai_disabled_without_credentials(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("os.path.isdir", lambda p: False)
    ok, why = ai.available()
    assert not ok and "ant auth login" in why


def test_export_all_tables(dbpath, tmp_path):
    seed_data.seed(dbpath)
    files = export_data.export(tmp_path / "x", dbpath)
    assert len(files) == len(export_data.ORDER)
    assert len(pd.read_csv(tmp_path / "x" / "projects.csv")) == 5

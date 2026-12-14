"""Phase 8-4 (tests written before implementation; scope doc 2026-12-14): predicted vs actual (backtest).
No company cases exist: public industry case studies (source URL, only the figures the source states) and clearly
labelled virtual cases exercise the structure; real cases go into the same table later. Kinds are never mixed.
The FIC prediction is computed with the EXISTING engine (analyst.generate_alternatives + economics) from the
pre-investment inputs and frozen as a snapshot; missing inputs → no prediction (never estimated).
All comparisons are '보정 전 단순 비교' (no M&V). New table backtest_cases only."""
import pytest

from database import db, seed_data
from services import economic_basis as eb
from services.ai import analyst as an
from services.validation import backtest as bt
from services.validation import backtest_service as bs


# ------------------------------------------------------------------ pure: prediction from existing engine
B0 = eb._from_row(None)          # config defaults (no saved basis version)

def test_predict_uses_existing_engine_and_matches_analyst():
    inputs = dict(annual_energy_cost=200.0, annual_om=20.0, replacement_cost=600.0, design_life_years=20,
                  efficiency_gain=0.10)
    p = bt.predict(inputs, B0['assumptions'], B0['scenarios'])
    alts, _, _ = an.generate_alternatives(dict(id=0, name="x", annual_energy_cost=200.0, annual_om=20.0,
                                               replacement_cost=600.0, capex_estimate=None, design_life_years=20),
                                          {"gain": 0.10, "source": "입력", "detail": ""})
    e = an.economics(alts, B0['assumptions'], B0['scenarios'])
    assert p["status"] == bt.PREDICTED
    assert p["best"] == e["best"] and p["npv"] == e["results"][e["best"]]["npv"]
    assert p["capex"] == 600.0 and abs(p["energy_saving_y1"] - 20.0) < 1e-9
    assert p["engine"] == an.ENGINE_VERSION


def test_predict_refuses_missing_inputs():
    p = bt.predict(dict(annual_energy_cost=None, replacement_cost=600.0), B0['assumptions'], B0['scenarios'])
    assert p["status"] == bt.NOT_PREDICTED and "연간 에너지비" in p["reason"]
    p = bt.predict(dict(annual_energy_cost=100.0, replacement_cost=None), B0['assumptions'], B0['scenarios'])
    assert p["status"] == bt.NOT_PREDICTED and "투자비" in p["reason"]


# ------------------------------------------------------------------ pure: error metrics (hand-checked)
def test_case_errors():
    e = bt.case_errors(dict(capex=100.0, energy_saving_y1=50.0, keep_failure_annual=10.0),
                       dict(actual_capex=120.0, actual_energy_saving=40.0, actual_failure_after=4.0))
    assert e["capex_error_pct"] == 20.0 and e["saving_achievement_pct"] == 80.0 and e["failure_reduction_pct"] == 60.0
    e = bt.case_errors(dict(capex=100.0, energy_saving_y1=0.0, keep_failure_annual=None),
                       dict(actual_capex=None, actual_energy_saving=5.0, actual_failure_after=1.0))
    assert e["capex_error_pct"] is None and e["saving_achievement_pct"] is None and e["failure_reduction_pct"] is None


def test_summary_bias_mape_and_value_ratio():
    rows = [dict(capex_error_pct=20.0, saving_achievement_pct=80.0, failure_reduction_pct=None,
                 recommended=True, actual_value=bt.VALUE_YES),
            dict(capex_error_pct=-10.0, saving_achievement_pct=110.0, failure_reduction_pct=50.0,
                 recommended=True, actual_value=bt.VALUE_NO),
            dict(capex_error_pct=None, saving_achievement_pct=None, failure_reduction_pct=None,
                 recommended=False, actual_value=bt.VALUE_YES)]
    s = bt.summary(rows)
    assert s["n"] == 3 and s["capex"]["n"] == 2
    assert s["capex"]["bias"] == 5.0 and s["capex"]["mape"] == 15.0
    assert s["saving"]["mean"] == 95.0 and s["failure"]["mean"] == 50.0
    assert s["value"]["n"] == 2 and s["value"]["pct"] == 50.0
    assert s["small_sample"]
    assert bt.summary([])["capex"]["bias"] is None


# ------------------------------------------------------------------ DB
@pytest.fixture
def base(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def C(**kw):
    d = dict(case_name="사례", data_kind="실제", baseline_date="2023-01-01", currency="백만원",
             inputs=dict(annual_energy_cost=200.0, annual_om=20.0, replacement_cost=600.0, design_life_years=20))
    d.update(kw)
    return d


def test_create_case_freezes_prediction(base):
    cid = bs.create_case(C(), path=base)
    row = bs.get_case(cid, path=base)
    assert row["prediction"]["status"] == bt.PREDICTED and row["basis_applied"] == bs.BASIS_CURRENT
    assert row["prediction"]["basis"]["discount_rate"] is not None
    db.update_backtest_actuals(cid, dict(actual_capex=650.0, actual_energy_saving=15.0, actual_value=bt.VALUE_YES),
                               path=base)
    row2 = bs.get_case(cid, path=base)
    assert row2["prediction"] == row["prediction"]                   # snapshot never recomputed
    assert row2["actual_capex"] == 650.0


def test_case_validation(base):
    for bad in (dict(data_kind="추정"), dict(case_name=" "), dict(baseline_date="2023-13-01"),
                dict(data_kind="공개 사례", source_url=None)):
        with pytest.raises(db.ValidationError):
            bs.create_case(C(**bad), path=base)
    cid = bs.create_case(C(), path=base)
    with pytest.raises(db.ValidationError):
        db.update_backtest_actuals(cid, dict(actual_value="모름"), path=base)


def test_public_cases_keep_only_stated_figures(base):
    n = bs.load_public_cases(path=base)
    assert n == len(bs.PUBLIC_CASES) >= 2
    df = db.list_backtest_cases(data_kind="공개 사례", path=base)
    assert (df.source_url.str.startswith("https://")).all() and df.checked_on.notna().all()
    for r in bs.cases(data_kind="공개 사례", path=base):
        assert r["prediction"]["status"] == bt.NOT_PREDICTED           # sources give no pre-investment baseline
        assert r["actual_capex"] is not None and r["currency"] == "USD"
    with pytest.raises(db.ValidationError):
        bs.load_public_cases(path=base)                                 # once


def test_virtual_cases_are_deterministic_and_separate(base):
    real = bs.create_case(C(case_name="실제 사례"), path=base)
    n = bs.generate_virtual(seed=11, path=base)
    assert n > 0
    v1 = [(r["case_name"], r["actual_capex"]) for r in bs.cases(data_kind="가상", path=base)]
    db.delete_virtual_backtests(path=base)
    assert bs.cases(data_kind="가상", path=base) == []
    bs.generate_virtual(seed=11, path=base)
    assert [(r["case_name"], r["actual_capex"]) for r in bs.cases(data_kind="가상", path=base)] == v1
    assert [r["id"] for r in bs.cases(data_kind="실제", path=base)] == [real]
    r = bs.evaluate(data_kind="가상", path=base)
    assert r["virtual"] and r["summary"]["n"] == n and r["summary"]["capex"]["n"] > 0
    assert bs.evaluate(data_kind="실제", path=base)["summary"]["capex"]["n"] == 0   # real case has no actuals yet


def test_approved_tracking_empty_and_linked(base):
    t = bs.approved_tracking(path=base)
    assert t.empty
    eid = int(db.list_equipment(path=base).id.iloc[0])
    run = db.record_ai_run(an.ENGINE, an.ENGINE_VERSION, inputs={}, path=base)
    rid = db.add_ai_recommendation(dict(run_id=run, target_type="equipment", equipment_id=eid, kind="투자 우선순위",
                                        title="t", evidence={"values": {"capex": 500.0, "npv": 30.0,
                                                                        "energy_saving_y1": 12.0,
                                                                        "best_alternative": an.HIGH_EFF},
                                                  "sources": ["test"]}), path=base)
    db.set_recommendation_status(rid, "승인", decided_by="x", path=base)
    t = bs.approved_tracking(path=base)
    assert len(t) == 1 and t.iloc[0].expected_capex == 500.0 and t.iloc[0].expected_saving_y1 == 12.0
    assert t.iloc[0].project_link in (bs.NO_PROJECT,) or isinstance(t.iloc[0].project_link, str)

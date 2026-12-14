"""Phase 7-5b (tests written before implementation, D5 approved 2026-12-14):
failure / downtime cost is added to the KEEP alternative ONLY from measured ('실측') failure events with at least
`failure_cost_min_years` (= 3) history years. Otherwise it is NOT reflected (never 0-assumed, never estimated) and the
reason is shown."""
import pandas as pd
import pytest

import config
from database import db, seed_data
from services import lcc_calculator as L
from services.ai import analyst as an
from services.ai import analyst_service as svc


def ev(rows):
    return pd.DataFrame(rows, columns=["event_type", "cost", "production_loss", "data_origin"])


F = lambda **k: {"event_type": "고장", "cost": None, "production_loss": None, "data_origin": "실측", **k}


def test_min_years_policy_value():
    assert config.POLICY_DEFAULTS["assumptions"]["failure_cost_min_years"] == 3


def test_measured_failures_over_min_years_are_annualised():
    e = ev([F(cost=42), F(cost=65, production_loss=10), F(cost=88)])
    f = an.failure_cost(e, history_years=3, min_years=3)
    assert f["applied"] and f["annual"] == pytest.approx((42 + 65 + 10 + 88) / 3)
    assert f["count"] == 3 and f["years"] == 3


def test_only_failure_type_and_measured_origin_count():
    e = ev([F(cost=40), F(cost=999, data_origin="추정"), {"event_type": "수선", "cost": 500, "production_loss": None,
                                                       "data_origin": "실측"}, F(cost=999, data_origin="제조사 자료")])
    f = an.failure_cost(e, history_years=4, min_years=3)
    assert f["applied"] and f["annual"] == pytest.approx(40 / 4) and f["count"] == 1


def test_not_applied_below_min_years():
    f = an.failure_cost(ev([F(cost=100)]), history_years=2, min_years=3)
    assert not f["applied"] and f["annual"] is None and "2" in f["reason"] and "3" in f["reason"]


def test_not_applied_without_measured_failures():
    f = an.failure_cost(ev([F(cost=100, data_origin="추정")]), history_years=5, min_years=3)
    assert not f["applied"] and f["annual"] is None and "실측" in f["reason"]
    f = an.failure_cost(ev([]), history_years=5, min_years=3)
    assert not f["applied"] and f["annual"] is None


def test_failure_without_any_amount_is_not_zero_costed():
    """A measured failure with neither cost nor production loss has no amount: not reflected (not 0)."""
    f = an.failure_cost(ev([F(), F()]), history_years=3, min_years=3)
    assert not f["applied"] and f["annual"] is None and "금액" in f["reason"]


def test_keep_alternative_carries_failure_cost_only():
    asset = dict(id=1, name="x", annual_energy_cost=500.0, annual_om=60.0, replacement_cost=1800.0, capex_estimate=None,
                 design_life_years=20)
    g = {"gain": 0.1, "source": "정책 기본값", "detail": ""}
    f = {"applied": True, "annual": 65.0, "reason": "", "count": 3, "years": 3}
    alts, notes, _ = an.generate_alternatives(asset, g, f)
    keep, same, high = alts
    assert keep.annual_maintenance == pytest.approx(125.0)          # 60 O&M + 65 failure
    assert same.annual_maintenance == high.annual_maintenance == 60.0
    assert any("고장·정지 비용" in n for n in notes)
    alts0, notes0, _ = an.generate_alternatives(asset, g, {"applied": False, "annual": None, "reason": "실측 고장 이력 없음"})
    assert alts0[0].annual_maintenance == 60.0 and any("미반영" in n for n in notes0)
    alts1, _, _ = an.generate_alternatives(asset, g)                 # 7-4 call without failure info: unchanged
    assert alts1[0].annual_maintenance == 60.0


def test_failure_cost_raises_replacement_npv_via_lcc_engine():
    asset = dict(id=1, name="x", annual_energy_cost=500.0, annual_om=60.0, replacement_cost=1800.0, capex_estimate=None,
                 design_life_years=20)
    g = {"gain": 0.1, "source": "정책 기본값", "detail": ""}
    a = L.Assumptions(15, 0.05, 0.02, 0.02, 0.025)
    sc = {"비관": 0.01, "기준": 0.02, "낙관": 0.03}
    base = an.economics(an.generate_alternatives(asset, g)[0], a, sc)
    withf = an.economics(an.generate_alternatives(asset, g, {"applied": True, "annual": 65.0, "reason": "", "count": 3,
                                                             "years": 3})[0], a, sc)
    alts = an.generate_alternatives(asset, g, {"applied": True, "annual": 65.0, "reason": "", "count": 3, "years": 3})[0]
    direct = {r.label: r for r in L.compare(alts, a, an.KEEP)}
    assert withf["results"][an.HIGH_EFF]["npv"] == pytest.approx(direct[an.HIGH_EFF].npv)
    assert withf["results"][an.HIGH_EFF]["npv"] > base["results"][an.HIGH_EFF]["npv"]


# ------------------------------------------------------------------ service on DEMO
@pytest.fixture
def demo(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def test_demo_only_chiller_reflected(demo):
    rows = svc.run(path=demo, current_year=2026)["rows"]
    applied = [r for r in rows if r["failure"]["applied"]]
    assert [r["name"] for r in applied] == ["터보냉동기 #1~#3"]
    assert applied[0]["failure"]["annual"] == pytest.approx((42 + 65 + 88) / 3)
    for r in rows:
        if not r["failure"]["applied"]:
            assert r["failure"]["annual"] is None and r["failure"]["reason"]


def test_assets_without_failure_data_unchanged_from_7_5a(demo):
    """Only the reflected asset's NPV changes; every other asset's economics are exactly as before."""
    import dataclasses  # noqa: F401
    rows = svc.run(path=demo, current_year=2026)["rows"]
    pol = svc.ip.current(demo)
    pol0 = dict(pol, assumptions=dict(pol["assumptions"], failure_cost_min_years=10 ** 6))   # effectively off
    rows0 = svc.run(path=demo, current_year=2026, policy=pol0)["rows"]
    m0 = {r["id"]: r for r in rows0}
    for r in rows:
        if r["failure"]["applied"]:
            assert r["npv"] > m0[r["id"]]["npv"]
        else:
            assert r["npv"] == m0[r["id"]]["npv"]


def test_failure_in_saved_evidence(demo):
    from services import investment_policy as ip
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 effective_from="2027-01-01"), demo)
    svc.run(path=demo, current_year=2026, save=True)
    import json
    for r in db.list_ai_recommendations(path=demo).itertuples():
        assert "failure_cost" in json.loads(r.evidence_json)["values"]

"""Phase 7-4 (tests written before implementation): AI Investment Analyst v0.
Pure engine: services/ai/analyst.py (no DB, no policy constants inside). Service: services/ai/analyst_service.py."""
import json

import pandas as pd
import pytest

import config
from database import db, seed_data
from services import lcc_calculator as L
from services.ai import analyst as an
from services.ai import analyst_service as svc

A15 = L.Assumptions(15, 0.05, 0.02, 0.02, 0.025)


# ------------------------------------------------------------------ efficiency gain resolution
def test_gain_default_when_no_data():
    g = an.efficiency_gain(None, None, 0.10)
    assert g["gain"] == 0.10 and g["source"] == "정책 기본값"


def test_gain_from_spec_higher_is_better():
    g = an.efficiency_gain(dict(current_efficiency=4.5, new_efficiency=6.0, unit="COP", higher_is_better=1), None, 0.10)
    assert g["gain"] == pytest.approx(0.25) and g["source"] == "설비 효율 데이터"     # 1 − 4.5/6.0


def test_gain_from_spec_lower_is_better():
    g = an.efficiency_gain(dict(current_efficiency=0.80, new_efficiency=0.60, unit="kW/RT", higher_is_better=0), None, 0.10)
    assert g["gain"] == pytest.approx(0.25)                                              # 1 − 0.60/0.80


def test_gain_current_from_latest_reading_same_unit():
    spec = dict(current_efficiency=None, new_efficiency=6.0, unit="COP", higher_is_better=1)
    assert an.efficiency_gain(spec, (4.8, "COP"), 0.10)["gain"] == pytest.approx(0.2)
    g = an.efficiency_gain(spec, (0.7, "kW/RT"), 0.10)                                   # unit mismatch → default
    assert g["gain"] == 0.10 and g["source"] == "정책 기본값" and "단위" in g["detail"]


def test_gain_negative_is_reported_not_hidden():
    g = an.efficiency_gain(dict(current_efficiency=6.0, new_efficiency=5.0, unit="COP", higher_is_better=1), None, 0.10)
    assert g["gain"] < 0 and g["source"] == "설비 효율 데이터"


# ------------------------------------------------------------------ alternative generation
ASSET = dict(id=7, name="Chiller", annual_energy_cost=500.0, annual_om=60.0, replacement_cost=1800.0, capex_estimate=None,
             design_life_years=20)


def test_generate_three_alternatives():
    alts, notes, skipped = an.generate_alternatives(ASSET, {"gain": 0.10, "source": "정책 기본값", "detail": ""})
    assert [a.label for a in alts] == [an.KEEP, an.SAME, an.HIGH_EFF]
    keep, same, high = alts
    assert keep.initial_capex == 0 and same.initial_capex == 1800 and high.initial_capex == 1800
    assert keep.annual_energy_cost == pytest.approx(500) and same.annual_energy_cost == pytest.approx(500)
    assert high.annual_energy_cost == pytest.approx(450)
    assert keep.annual_maintenance == same.annual_maintenance == high.annual_maintenance == 60
    assert skipped == [] and any("고효율 교체 투자비" in n for n in notes)


def test_no_capex_no_replacement_alternatives():
    alts, notes, skipped = an.generate_alternatives(dict(ASSET, replacement_cost=None, capex_estimate=None),
                                                    {"gain": 0.1, "source": "정책 기본값", "detail": ""})
    assert [a.label for a in alts] == [an.KEEP] and len(skipped) == 2


def test_capex_estimate_used_when_no_replacement_cost():
    alts, _, _ = an.generate_alternatives(dict(ASSET, replacement_cost=None, capex_estimate=1500),
                                          {"gain": 0.1, "source": "정책 기본값", "detail": ""})
    assert alts[1].initial_capex == 1500


def test_no_energy_cost_no_high_efficiency():
    alts, notes, skipped = an.generate_alternatives(dict(ASSET, annual_energy_cost=None),
                                                    {"gain": 0.1, "source": "정책 기본값", "detail": ""})
    assert an.HIGH_EFF not in [a.label for a in alts] and any("에너지" in s for s in skipped)


def test_missing_om_flagged_not_invented():
    alts, notes, _ = an.generate_alternatives(dict(ASSET, annual_om=None), {"gain": 0.1, "source": "정책 기본값", "detail": ""})
    assert all(a.annual_maintenance == 0 for a in alts) and any("유지관리비 미입력" in n for n in notes)


# ------------------------------------------------------------------ economics = LCC engine
def test_economics_come_from_lcc_engine():
    alts, _, _ = an.generate_alternatives(ASSET, {"gain": 0.10, "source": "정책 기본값", "detail": ""})
    ev = an.economics(alts, A15, {"비관": 0.01, "기준": 0.02, "낙관": 0.03})
    direct = {r.label: r for r in L.compare(alts, A15, an.KEEP)}
    assert ev["best"] == max([an.SAME, an.HIGH_EFF], key=lambda k: direct[k].npv)
    assert ev["results"][an.HIGH_EFF]["npv"] == pytest.approx(direct[an.HIGH_EFF].npv)
    assert ev["results"][an.HIGH_EFF]["irr_pct"] == pytest.approx(direct[an.HIGH_EFF].irr_pct)
    s = ev["scenarios"]
    assert list(s) == ["비관", "기준", "낙관"] and s["비관"] < s["기준"] < s["낙관"]
    assert s["기준"] == pytest.approx(direct[ev["best"]].npv)
    assert ev["energy_saving_y1"] == pytest.approx(50)                    # 500 × 10 %


# ------------------------------------------------------------------ sub-scores (rules)
def test_stability_score():
    assert an.stability_score(1, None, 2) == 0 and an.stability_score(5, None, 2) == 100
    assert an.stability_score(2, 1.0, 2) == 50                 # 1 failure/yr vs full score at 2/yr → 50 > 25
    assert an.stability_score(None, None, 2) is None


def test_urgency_score():
    assert an.urgency_score(21, 20) == 100                     # 초과
    assert an.urgency_score(17, 20) == 70                      # 임박 (잔존 3 ≤ 4)
    assert an.urgency_score(10, 20) == 25                      # 정상: 경과율 50 % × 50
    assert an.urgency_score(None, 20) is None


def test_rank_weights_and_missing_subscores():
    w = config.POLICY_DEFAULTS["weights"]
    # Phase 7-5: economics is an absolute 0~100 score (an.economics_score), no longer min-max of NPV
    cands = [dict(id=1, economics=100.0, energy=50.0, stability=50, urgency=100),
             dict(id=2, economics=0.0, energy=0.0, stability=100, urgency=None)]
    r = {x["id"]: x for x in an.rank(cands, w)}
    # id1: econ 100 ×40 + energy 100 ×25 + stab 50 ×20 + urg 100 ×15 = 90
    assert r[1]["total"] == pytest.approx(90.0) and r[1]["rank"] == 1
    # id2: econ 0, energy 0, stab 100 ×20, urgency missing → weights renormalised over 85
    assert r[2]["total"] == pytest.approx(20 * 100 / 85) and r[2]["excluded"] == ["urgency"]


def test_rank_single_candidate():
    r = an.rank([dict(id=1, economics=5.0, energy=1.0, stability=0, urgency=0)], config.POLICY_DEFAULTS["weights"])
    # Phase 7-5: economics 5 used as given (absolute); energy min-max with one value → 100: (5×40 + 100×25) / 100
    assert r[0]["total"] == pytest.approx(27.0)


# ------------------------------------------------------------------ service on DEMO data
@pytest.fixture
def demo(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def _snapshot(path):
    keep = {"ai_runs", "ai_recommendations", "audit_log"}
    return {t: db.query_df(f"SELECT * FROM {t}", path=path).to_json(orient="records", force_ascii=False)
            for t in db.list_tables(path) if t not in keep}                 # JSON: NaN == NaN


def test_analyst_run_reads_only(demo):
    before = _snapshot(demo)
    res = svc.run(path=demo, current_year=2026)
    assert _snapshot(demo) == before                                       # no data changed
    assert len(res["rows"]) == len(db.list_equipment(path=demo))
    for r in res["rows"]:
        assert r["sufficiency"] in ("낮음", "보통", "높음")
        if r["sufficiency"] == "낮음":
            assert r["total"] is None and r["needs"]


def test_analyst_life_states_match_lifecycle_screen(demo):
    from services import lifecycle_service as ls
    A = ls.assets(current_year=2026).set_index("id")
    for r in svc.run(path=demo, current_year=2026)["rows"]:
        assert r["life_state"] == A.life_state[r["id"]]


def test_analyst_uses_common_basis_and_policy(demo):
    res = svc.run(path=demo, current_year=2026)
    assert res["basis"]["assumptions"].analysis_years == 15 and res["policy"]["weights"]["economics"] == 40
    db.add_economic_basis(dict(analysis_years=20, discount_rate=0.06, inflation_rate=0.02, energy_escalation=0.03,
                               maintenance_escalation=0.025, effective_from="2027-01-01"), demo)
    res2 = svc.run(path=demo, current_year=2026)
    assert res2["basis"]["version"] is not None
    a = next(r for r in res["rows"] if r.get("best"))
    b = next(r for r in res2["rows"] if r["id"] == a["id"])
    assert a["npv"] != b["npv"]                                            # recalculated with the new basis


def test_efficiency_spec_takes_priority(demo):
    res = svc.run(path=demo, current_year=2026)
    r0 = next(r for r in res["rows"] if r["gain_source"] == "정책 기본값" and r.get("alternatives"))
    db.upsert_efficiency_spec(dict(equipment_id=r0["id"], current_efficiency=4.0, new_efficiency=5.0, unit="COP",
                                   higher_is_better=1, source="test"), demo)
    r1 = next(r for r in svc.run(path=demo, current_year=2026)["rows"] if r["id"] == r0["id"])
    assert r1["gain"] == pytest.approx(0.2) and r1["gain_source"] == "설비 효율 데이터"


def test_save_creates_run_and_recommendations_with_evidence(demo):
    from services import investment_policy as ip          # Phase 7-5: ranking needs the economics full-score ratio
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 effective_from="2027-01-01"), demo)
    res = svc.run(path=demo, current_year=2026, save=True)
    runs = db.list_ai_runs("E03", path=demo)
    assert len(runs) == 1 and runs.iloc[0].economic_basis_id is None or pd.isna(runs.iloc[0].economic_basis_id)
    recos = db.list_ai_recommendations(path=demo)
    ranked = [r for r in res["rows"] if r["total"] is not None]
    assert len(recos) == len(ranked) and (recos.status == "제안").all()
    ev = json.loads(recos.iloc[0].evidence_json)
    assert ev["sources"] and ev["values"]["economic_basis"] and ev["values"]["policy"]
    assert recos.narrative.isna().all()                    # no LLM text in 7-4
    # saving again supersedes the previous open proposals
    svc.run(path=demo, current_year=2026, save=True)
    recos = db.list_ai_recommendations(path=demo)
    assert (recos.status == "대체됨").sum() == len(ranked) and (recos.status == "제안").sum() == len(ranked)


def test_compare_basis_versions_for_analyst(demo):
    v = db.add_economic_basis(dict(analysis_years=20, discount_rate=0.06, inflation_rate=0.02, energy_escalation=0.03,
                                   maintenance_escalation=0.025, effective_from="2027-01-01"), demo)
    t = svc.compare_versions(None, v, path=demo, current_year=2026)
    assert {"설비", "NPV (변경 전)", "NPV (변경 후)", "순위 (변경 전)", "순위 (변경 후)"} <= set(t.columns)

"""Phase 8-2 (tests written before implementation; design approved 2026-12-14): data quality & sufficiency.
Adds checks next to the existing sufficiency rule (낮음/보통/높음, unchanged): completeness per asset / field / site /
equipment type, measured share, history years (3-year rule, failure-cost readiness), anomalies (listed only, never
fixed), year-over-year changes, and the share of assets the analyst can rank. Thresholds that are not yet decided
(year-over-year '급변', validation start) stay unset (None) and are shown as '기준 미설정'. Real data only
(is_demo = 0) unless DEMO is explicitly included. No new table, no change to existing data."""
import pandas as pd
import pytest

import config
from database import db, seed_data
from services.ai import analyst as an
from services.validation import quality as q
from services.validation import quality_service as qs


# ------------------------------------------------------------------ pure: completeness
def A(i, **kw):
    a = dict(id=i, name=f"설비{i}", site_name="A공장", type_name="냉동기", install_year=2005, design_life_years=20,
             condition_score=3, annual_energy_cost=100.0, annual_om=10.0, replacement_cost=500.0, capex_estimate=None,
             criticality=3)
    a.update(kw)
    return a


def test_completeness_counts_each_required_field():
    df = q.completeness([A(1), A(2, install_year=None, criticality=None), A(3, replacement_cost=None, capex_estimate=800.0)])
    r = df.set_index("id")
    n = len(q.FIELDS)
    assert r.loc[1, "filled"] == n and r.loc[1, "pct"] == 100.0 and r.loc[1, "missing"] == []
    assert r.loc[2, "filled"] == n - 2 and set(r.loc[2, "missing"]) == {"설치연도", "중요도 (교체계획)"}
    assert r.loc[3, "pct"] == 100.0                       # 투자비 추정 counts for 교체비 또는 투자비


def test_completeness_treats_nan_as_missing():
    df = q.completeness([A(1, annual_energy_cost=float("nan"), annual_om=pd.NA)])
    assert set(df.iloc[0]["missing"]) == {"연간 에너지비", "유지관리비 (실적 또는 연간값)"}


def test_field_rates_and_group_summary():
    per = q.completeness([A(1), A(2, site_name="B공장", condition_score=None), A(3, site_name="B공장")])
    f = q.field_rates(per).set_index("field")
    assert f.loc["상태 점수", "filled"] == 2 and f.loc["상태 점수", "total"] == 3
    assert round(f.loc["상태 점수", "pct"], 1) == 66.7 and f.loc["설치연도", "pct"] == 100.0
    g = q.completeness_by(per, "site_name").set_index("site_name")
    assert g.loc["A공장", "assets"] == 1 and g.loc["A공장", "complete"] == 1
    assert g.loc["B공장", "assets"] == 2 and g.loc["B공장", "complete"] == 1 and g.loc["B공장", "complete_pct"] == 50.0


def test_completeness_empty():
    per = q.completeness([])
    assert per.empty and q.field_rates(per).empty and q.completeness_by(per, "site_name").empty


# ------------------------------------------------------------------ pure: measured share & history
def EV(eid, d, t="고장", origin="실측", cost=5.0):
    return dict(equipment_id=eid, event_date=d, event_type=t, cost=cost, production_loss=None, data_origin=origin)


def RD(eid, a, b, origin="실측", use=100.0, unit="kWh", eff=None, eunit=None):
    return dict(equipment_id=eid, period_start=a, period_end=b, energy_use=use, energy_unit=unit,
                efficiency=eff, efficiency_unit=eunit, data_origin=origin)


def test_measured_share_flags():
    ev = pd.DataFrame([EV(1, "2023-01-01"), EV(1, "2024-01-01", origin="추정"), EV(2, "2024-02-01", origin="추정")])
    rd = pd.DataFrame([RD(1, "2024-01-01", "2024-12-31")])
    m = q.measured_share(ev, rd, [1, 2, 3]).set_index("id")
    assert m.loc[1, "rows"] == 3 and m.loc[1, "measured"] == 2 and round(m.loc[1, "pct"], 1) == 66.7
    assert m.loc[1, "flag"] == q.HAS_ESTIMATE
    assert m.loc[2, "pct"] == 0.0 and m.loc[2, "flag"] == q.NO_MEASURED
    assert m.loc[3, "rows"] == 0 and m.loc[3, "pct"] is None and m.loc[3, "flag"] == q.NO_HISTORY


def test_measured_share_all_measured():
    m = q.measured_share(pd.DataFrame([EV(1, "2024-01-01")]), pd.DataFrame(columns=list(RD(1, "a", "b"))), [1])
    assert m.iloc[0]["flag"] == q.ALL_MEASURED and m.iloc[0]["pct"] == 100.0


def test_history_uses_existing_year_rule_and_failure_cost_rule():
    ev = pd.DataFrame([EV(1, "2021-03-01"), EV(1, "2022-03-01"), EV(1, "2023-03-01"), EV(2, "2024-01-01")])
    rd = pd.DataFrame(columns=list(RD(1, "a", "b")))
    h = q.history(ev, rd, [1, 2, 3], min_years=3).set_index("id")
    assert h.loc[1, "years"] == 3 and bool(h.loc[1, "meets"]) and bool(h.loc[1, "failure_applied"])
    assert h.loc[2, "years"] == 1 and not h.loc[2, "meets"] and not h.loc[2, "failure_applied"]
    assert "기준 3개 연도" in h.loc[2, "failure_reason"]
    assert h.loc[3, "years"] == 0 and h.loc[3, "failure_reason"] == "실측 고장 이력 없음"


# ------------------------------------------------------------------ pure: anomalies
EMPTY = pd.DataFrame()


def test_anomalies_rules():
    eq = pd.DataFrame([dict(id=1, name="냉동기1", site_name="A", install_year=2030, annual_energy_cost=-1.0),
                       dict(id=2, name="냉동기2", site_name="A", install_year=2000, annual_energy_cost=10.0)])
    ev = pd.DataFrame([dict(id=7, equipment_id=2, event_date="2027-01-05", cost=1.0)])
    rd = pd.DataFrame([RD(2, "2024-06-30", "2024-01-01"), RD(2, "2024-07-01", "2024-12-31", unit="MWh"),
                       RD(1, "2024-01-01", "2024-12-31", eff=5.0, eunit="COP")])
    eff = pd.DataFrame([dict(equipment_id=1, unit="kW/RT")])
    a = q.anomalies(eq, ev, rd, EMPTY, EMPTY, eff, current_year=2026, today="2026-12-14")
    rules = list(a.rule)
    assert rules.count(q.R_FUTURE_INSTALL) == 1
    assert rules.count(q.R_NEGATIVE) == 1
    assert rules.count(q.R_FUTURE_DATE) == 1
    assert rules.count(q.R_PERIOD) == 1
    assert rules.count(q.R_ENERGY_UNIT) == 1
    assert rules.count(q.R_EFF_UNIT) == 1
    assert set(a.columns) >= {"target", "site_name", "equipment", "field", "value", "rule"}


def test_anomalies_none_for_clean_data():
    eq = pd.DataFrame([dict(id=1, name="x", site_name="A", install_year=2000, annual_energy_cost=10.0)])
    a = q.anomalies(eq, EMPTY, EMPTY, EMPTY, EMPTY, EMPTY, current_year=2026, today="2026-12-14")
    assert a.empty


# ------------------------------------------------------------------ pure: year-over-year
def test_yoy_changes_om_energy_readings():
    om = pd.DataFrame([dict(site_name="A", equipment_id=1, equipment_name="냉동기1", year=2023, amount=10.0),
                       dict(site_name="A", equipment_id=1, equipment_name="냉동기1", year=2024, amount=6.0),
                       dict(site_name="A", equipment_id=1, equipment_name="냉동기1", year=2024, amount=9.0),
                       dict(site_name="A", equipment_id=None, equipment_name=None, year=2024, amount=0.0),
                       dict(site_name="A", equipment_id=None, equipment_name=None, year=2025, amount=3.0)])
    en = pd.DataFrame([dict(site_name="A", year=2023, electricity_mwh=100.0, lng_mwh=None, water_m3=50.0),
                       dict(site_name="A", year=2024, electricity_mwh=40.0, lng_mwh=None, water_m3=50.0)])
    rd = pd.DataFrame([dict(RD(1, "2023-01-01", "2023-12-31", use=200.0), equipment_name="냉동기1", site_name="A"),
                       dict(RD(1, "2024-01-01", "2024-12-31", use=300.0), equipment_name="냉동기1", site_name="A")])
    y = q.yoy_changes(om, en, rd)
    om1 = y[(y.target == "유지관리비") & (y.equipment == "냉동기1")].iloc[0]
    assert om1.prev == 10.0 and om1.cur == 15.0 and om1.pct == 50.0 and om1.year == 2024
    site_om = y[(y.target == "유지관리비") & (y.equipment.isna())].iloc[0]
    assert site_om.pct is None                         # 전년 0 → 변화율 계산 불가 (값만 표시)
    el = y[y.field == "전력 (MWh)"].iloc[0]
    assert el.pct == -60.0
    assert y[y.field == "용수 (m3)"].iloc[0].pct == 0.0
    assert y[y.field == "LNG (MWh)"].empty
    r = y[y.target == "운영 측정"].iloc[0]
    assert r.pct == 50.0 and r.field == "에너지 사용량 (kWh)"
    assert list(y.pct.dropna().abs()) == sorted(y.pct.dropna().abs(), reverse=True)


def test_flag_yoy_needs_threshold():
    y = pd.DataFrame([dict(pct=60.0), dict(pct=-20.0), dict(pct=None)])
    assert q.flag_yoy(y, None) is None                  # 기준 미설정 → 판정하지 않음
    assert list(q.flag_yoy(y, 50).pct) == [60.0]
    assert list(q.flag_yoy(y, 20).pct) == [60.0, -20.0]


# ------------------------------------------------------------------ pure: readiness
def test_readiness_separates_policy_gap_from_data_gap():
    R = q.R_FULL_GAP
    st = [dict(status=an.READY, missing=[]),
          dict(status=an.WAITING, missing=[R]),
          dict(status=an.WAITING, missing=["상태 점수", R]),
          dict(status=an.NEED_CAPEX, missing=["교체비 또는 투자비 추정", R])]
    assert R in an.evaluation_status(A(9), None)["missing"]     # same wording as the analyst's status rule
    r = q.readiness(st)
    assert r["total"] == 4 and r["ready"] == 1 and r["data_ready"] == 2
    assert r["need_capex"] == 1 and r["waiting"] == 2
    assert r["pct_ready"] == 25.0 and r["pct_data_ready"] == 50.0


def test_readiness_empty_and_start_rule():
    assert q.readiness([])["pct_ready"] is None
    r = q.readiness([dict(status=an.READY, missing=[])] * 3 + [dict(status=an.WAITING, missing=["설치연도"])])
    assert q.validation_start(r, None)["status"] == q.UNSET
    assert q.validation_start(r, 70)["status"] == q.START_OK
    assert q.validation_start(r, 80)["status"] == q.START_SHORT


def test_thresholds_unset_by_default():
    assert config.VALIDATION_DEFAULTS["yoy_change_pct"] is None
    assert config.VALIDATION_DEFAULTS["min_ready_pct"] is None


# ------------------------------------------------------------------ service
@pytest.fixture
def seeded(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def _real(path, name, **kw):
    s = db.list_sites(path=path).iloc[0]
    t = db.list_lookup("equipment_types", path).iloc[0]
    d = dict(site_id=int(s.id), type_id=int(t.id), name=name, capacity_unit="RT", install_year=2005,
             design_life_years=20, condition_score=3, annual_energy_cost=100.0, annual_maintenance_cost=10.0,
             replacement_cost=500.0)
    d.update(kw)
    return db.upsert_equipment(d, path=path)


def test_service_real_only_by_default(seeded):
    r = qs.run(path=seeded, current_year=2026)
    assert r["scope"] == qs.SCOPE_REAL and r["n_assets"] == 0
    d = qs.run(path=seeded, current_year=2026, include_demo=True)
    assert d["scope"] == qs.SCOPE_DEMO and d["n_assets"] == len(db.list_equipment(path=seeded)) > 0


def test_service_on_real_assets(seeded):
    e1 = _real(seeded, "실제 냉동기 1")
    e2 = _real(seeded, "실제 냉동기 2", condition_score=None, replacement_cost=None)
    db.upsert_replacement_plan(dict(equipment_id=e1, strategy="교체", planned_year=2028, criticality=4), path=seeded)
    for y in (2022, 2023, 2024):
        db.upsert_asset_event(dict(equipment_id=e1, event_date=f"{y}-05-01", event_type="고장", cost=3.0,
                                   data_origin="실측"), path=seeded)
    db.upsert_asset_event(dict(equipment_id=e2, event_date="2024-05-01", event_type="고장", cost=3.0,
                               data_origin="추정"), path=seeded)
    before = {t: len(db.query_df(f"SELECT * FROM {t}", path=seeded)) for t in
              ["equipment_systems", "asset_events", "replacement_plans", "audit_log"]}
    r = qs.run(path=seeded, current_year=2026)
    after = {t: len(db.query_df(f"SELECT * FROM {t}", path=seeded)) for t in before}
    assert before == after                                         # read-only
    assert r["n_assets"] == 2
    c = r["completeness"].set_index("id")
    assert c.loc[e1, "pct"] == 100.0
    assert set(c.loc[e2, "missing"]) >= {"상태 점수", "교체비 또는 투자비 추정", "중요도 (교체계획)"}
    m = r["measured"].set_index("id")
    assert m.loc[e1, "flag"] == q.ALL_MEASURED and m.loc[e2, "flag"] == q.NO_MEASURED
    h = r["history"].set_index("id")
    assert bool(h.loc[e1, "failure_applied"]) and not h.loc[e2, "failure_applied"]
    rd = r["readiness"]
    assert rd["total"] == 2 and rd["ready"] == 0 and rd["data_ready"] == 1 and rd["need_capex"] == 1
    assert r["start"]["status"] == q.UNSET and r["yoy_flagged"] is None
    assert r["sufficiency"].set_index("id").loc[e1, "level"] == "높음"


def test_service_site_filter_and_thresholds(seeded):
    _real(seeded, "실제 냉동기 1")
    sid = int(db.list_sites(path=seeded).iloc[0].id)
    other = [int(x) for x in db.list_sites(path=seeded).id if int(x) != sid]
    assert qs.run(path=seeded, current_year=2026, site_ids=other)["n_assets"] == 0
    r = qs.run(path=seeded, current_year=2026, thresholds={"yoy_change_pct": 50, "min_ready_pct": 50})
    assert r["yoy_flagged"] is not None and r["start"]["status"] in (q.START_OK, q.START_SHORT)

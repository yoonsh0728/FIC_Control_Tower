"""Phase 5: lifecycle calculations, registers and screen."""
import pandas as pd
import pytest

from database import db, seed_data
from services import lifecycle_calculator as lc
from services import lifecycle_service as ls


def test_asset_lifecycle_rules():
    a = lc.asset_lifecycle(2004, 20, 4, 2026, criticality=5)
    assert (a["age"], a["remaining_life"], a["due_year"]) == (22, -2, 2024)
    assert a["plan_year"] == 2026 and a["year_source"] == "내용연수"          # overdue → current year
    assert a["risk"] == 20 and a["risk_level"] == "Critical" and a["life_state"] == "내용연수 초과"
    assert a["cost"] is None and a["cost_source"] == "미입력"                 # no invented cost
    b = lc.asset_lifecycle(2014, 15, 3, 2026, plan_year=2028, plan_cost=800, replacement_cost=700)
    assert b["remaining_life"] == 3 and b["life_state"] == "내용연수 임박"
    assert (b["plan_year"], b["cost"], b["cost_source"]) == (2028, 800, "계획")
    assert b["risk"] == 9                                                    # default criticality 3
    c = lc.asset_lifecycle(None, None, None, 2026, replacement_cost=100)
    assert c["life_state"] == "판단불가" and c["plan_year"] is None and c["risk"] is None and c["cost"] == 100
    assert lc.asset_lifecycle(2000, 20, 2, 2026, plan_year=2027, strategy="유지")["plan_year"] is None
    with pytest.raises(ValueError):
        lc.asset_lifecycle(2030, 20, 2, 2026)
    with pytest.raises(ValueError):
        lc.asset_lifecycle(2000, 0, 2, 2026)


def test_replacement_schedule():
    a = pd.DataFrame({"plan_year": [2024, 2026, 2028, 2028, None, 2040], "cost": [100, 200, None, 50, 999, 7]})
    s = lc.replacement_schedule(a, 2026, 5)
    assert s.year.tolist() == [2026, 2027, 2028, 2029, 2030]
    assert s.set_index("year").cost.to_dict() == {2026: 300, 2027: 0, 2028: 50, 2029: 0, 2030: 0}
    assert s.set_index("year").unpriced[2028] == 1 and s.cum_cost.iloc[-1] == 350


def test_energy_metrics():
    assert lc.eui(37000, 14000, 68000) == pytest.approx(750)
    assert lc.eui(100, None, 0) is None and lc.eui(None, None, 1000) is None
    assert lc.unit_cost_won_per_kwh(5200, 37142.857) == pytest.approx(140, abs=1e-3)
    assert lc.unit_cost_won_per_kwh(10, 0) is None
    assert lc.yoy(110, 100) == pytest.approx(10) and lc.yoy(1, 0) is None
    assert lc.om_ratio(155, 1400) == pytest.approx(11.0714, abs=1e-3) and lc.om_ratio(1, None) is None


def test_lifecycle_validation(dbpath):
    seed_data.seed(dbpath)
    s = db.list_sites(dbpath)
    eq = db.list_equipment(path=dbpath)
    other_site = int(s[s.id != eq.site_id.iloc[0]].id.iloc[0])
    with pytest.raises(db.ValidationError):
        db.upsert_om_cost(dict(site_id=other_site, equipment_id=int(eq.id.iloc[0]), year=2025, category="예방정비", amount=1), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_om_cost(dict(site_id=other_site, year=2025, category="예방정비", amount=-1), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_om_cost(dict(site_id=other_site, year=1800, category="예방정비", amount=1), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_energy_usage(dict(site_id=other_site, year=2025), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_replacement_plan(dict(equipment_id=int(eq.id.iloc[0]), strategy="교체", planned_year=None), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_replacement_plan(dict(equipment_id=int(eq.id.iloc[0]), strategy="교체", planned_year=2027,
                                        status="투자사업 전환"), path=dbpath)
    db.upsert_energy_usage(dict(site_id=other_site, year=2030, electricity_mwh=10), path=dbpath)
    db.upsert_energy_usage(dict(site_id=other_site, year=2030, electricity_mwh=20), path=dbpath)
    u = db.list_energy_usage(other_site, dbpath)
    assert (u.year == 2030).sum() == 1 and u.set_index("year").electricity_mwh[2030] == 20


def test_demo_assets_and_energy(dbpath):
    seed_data.seed(dbpath)
    a = ls.assets(current_year=2026).set_index("name")
    ch = a.loc["터보냉동기 #1~#3"]
    assert ch.plan_year == 2026 and ch.cost == 9500 and ch.risk == 20 and ch.plan_status == "투자사업 전환"
    assert a.loc["22.9kV 수변전"].cost_source == "미입력"
    assert a.loc["공기압축기 #1~#4"].annual_om == 155 and a.loc["공기압축기 #1~#4"].om_ratio == pytest.approx(155 / 1400 * 100)
    e = ls.energy().set_index(["name", "year"])
    u = e.loc[("[DEMO] Ulsan Component Plant", 2025)]
    assert u.elec_unit == pytest.approx(140, abs=0.2)                       # 5,200백만원 / 37,143 MWh
    assert u.eui == pytest.approx((u.electricity_mwh + u.lng_mwh) * 1000 / 68000)
    assert pd.isna(e.loc[("[DEMO] Ulsan Component Plant", 2023)].elec_yoy)


def test_demo_delete_lifecycle(dbpath):
    seed_data.seed(dbpath)
    db.delete_demo_data(dbpath)
    for t in ("om_costs", "energy_usage", "replacement_plans"):
        assert db.query_df(f"SELECT COUNT(*) n FROM {t}", path=dbpath).n[0] == 0

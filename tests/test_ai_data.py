"""Phase 7-3: AI-ready tables, validation, audit log, recommendation workflow, data sufficiency."""
import json

import pandas as pd
import pytest

from database import db, seed_data
from services.ai import sufficiency as suf


@pytest.fixture
def eq(dbpath):
    sid = db.create_site(dict(name="Test Plant", country="Korea"), dbpath)
    tid = int(db.list_lookup("equipment_types", dbpath).id.iloc[0])
    return db.upsert_equipment(dict(site_id=sid, type_id=tid, name="Chiller #1", capacity_unit="RT", install_year=2010,
                                    design_life_years=20, condition_score=3), path=dbpath)


def test_event_validation(dbpath, eq):
    ok = db.upsert_asset_event(dict(equipment_id=eq, event_date="2025-03-01", event_type="고장", downtime_hours=12, cost=30), path=dbpath)
    assert ok and db.list_asset_events(eq, path=dbpath).iloc[0].data_origin == "실측"
    for bad in [dict(event_date="2999-01-01"), dict(event_type="폭발"), dict(downtime_hours=-1), dict(event_date="")]:
        with pytest.raises(db.ValidationError):
            db.upsert_asset_event(dict(equipment_id=eq, event_date="2025-03-01", event_type="고장") | bad, path=dbpath)


def test_reading_validation(dbpath, eq):
    base = dict(equipment_id=eq, period_start="2025-01-01", period_end="2025-01-31")
    db.upsert_asset_reading(base | dict(energy_use=1000, energy_unit="kWh", operating_hours=744), path=dbpath)
    with pytest.raises(db.ValidationError):                 # 745 h > 31 days
        db.upsert_asset_reading(base | dict(period_start="2025-02-01", period_end="2025-02-28", operating_hours=700), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_asset_reading(base | dict(period_start="2025-03-01", period_end="2025-03-31", energy_use=5), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_asset_reading(base | dict(period_end="2024-12-31"), path=dbpath)
    with pytest.raises(db.ValidationError):                 # same equipment + period
        db.upsert_asset_reading(base, path=dbpath)


def test_audit_log_records_before_and_after(dbpath):
    sid = db.create_site(dict(name="Audit Plant", country="Korea", city="Busan"), dbpath)
    db.update_site(sid, dict(name="Audit Plant", country="Korea", city="Ulsan"), dbpath)
    db.delete_site(sid, dbpath)
    log = db.list_audit_log("sites", sid, path=dbpath).sort_values("id")
    assert log.action.tolist() == ["INSERT", "UPDATE", "DELETE"]
    upd = log.iloc[1]
    assert json.loads(upd.before_json)["city"] == "Busan" and json.loads(upd.after_json)["city"] == "Ulsan"
    assert json.loads(log.iloc[2].before_json)["city"] == "Ulsan" and pd.isna(log.iloc[2].after_json)


def test_audit_upsert_records_params_and_demo_not_logged(dbpath):
    seed_data.seed(dbpath)
    assert db.list_audit_log(path=dbpath).empty                  # DEMO load not audited
    sid = int(db.list_sites(dbpath).id.iloc[0])
    db.upsert_energy_cost(sid, 2026, 1, 2, 3, dbpath)
    r = db.list_audit_log("energy_costs", path=dbpath).iloc[0]
    assert r.action == "UPSERT" and json.loads(r.params_json)[:2] == [sid, 2026]


def _run(dbpath):
    return db.record_ai_run("E01", "test-1", {"x": 1}, {"y": 2}, [{"table": "equipment_systems", "id": 1}], path=dbpath)


def test_recommendation_needs_evidence_and_human_approval(dbpath, eq):
    run = _run(dbpath)
    with pytest.raises(db.ValidationError):
        db.add_ai_recommendation(dict(run_id=run, target_type="equipment", equipment_id=eq, kind="투자 필요성", title="t",
                                      evidence={"values": {"score": 80}}), dbpath)       # no sources
    rid = db.add_ai_recommendation(dict(run_id=run, target_type="equipment", equipment_id=eq, kind="투자 필요성",
                                        title="Chiller #1 교체 검토", score=80, confidence="보통",
                                        evidence={"values": {"score": 80}, "sources": [{"table": "equipment_systems", "id": eq}]}),
                                   dbpath)
    with pytest.raises(db.ValidationError):
        db.set_recommendation_status(rid, "승인", None, path=dbpath)                 # approver required
    db.set_recommendation_status(rid, "검토중", path=dbpath)
    db.set_recommendation_status(rid, "승인", "홍길동", "예산 반영", path=dbpath)
    with pytest.raises(db.ValidationError):
        db.set_recommendation_status(rid, "반려", "홍길동", path=dbpath)             # no way back from 승인
    r = db.list_ai_recommendations(path=dbpath).iloc[0]
    assert r.status == "승인" and r.decided_by == "홍길동" and r.decided_at
    with pytest.raises(db.ValidationError):
        db.add_ai_recommendation(dict(run_id=None, target_type="equipment", kind="k", title="t",
                                      evidence={"sources": [1]}), dbpath)


def test_policy_versions_and_json(dbpath):
    v1 = db.add_investment_policy(dict(name="2027 기준", annual_budget=12000, effective_from="2027-01-01",
                                       weights_json={"economics": 30, "energy": 30, "stability": 25, "urgency": 15}), dbpath)
    with pytest.raises(db.ValidationError):
        db.add_investment_policy(dict(name="bad", effective_from="2027-01-01", weights_json="{not json"), dbpath)
    p = db.list_investment_policies(dbpath).iloc[0]
    assert p.id == v1 and json.loads(p.weights_json)["economics"] == 30
    with pytest.raises(db.ValidationError):            # Phase 7-4: weights must be the 4 policy keys summing to 100
        db.add_investment_policy(dict(name="bad", effective_from="2027-01-01", weights_json={"safety": 30, "economics": 25}), dbpath)


def test_outcome_expected_vs_actual(dbpath):
    from services import outcomes
    seed_data.seed(dbpath)
    pid = int(db.list_projects(dbpath).id.iloc[0])
    base = dict(project_id=pid, metric="에너지 사용량", unit="MWh", period_start="2025-01-01", period_end="2025-12-31",
                baseline_value=10_000, expected_value=8_500, actual_value=8_800, expected_source="LCC 대안 C안")
    db.upsert_investment_outcome(base, path=dbpath)
    o = db.list_investment_outcomes(pid, dbpath).iloc[0]
    assert o.verification_status == "검증 기준 미확정" and pd.isna(o.adjusted_value)
    c = outcomes.compare(db.list_investment_outcomes(pid, dbpath)).iloc[0]
    assert c.expected_change == -1500 and c.actual_change == -1200 and c.achievement_pct == pytest.approx(80)
    assert c.gap_vs_expected == 300 and c.basis.startswith("보정 전")
    for bad in [dict(adjusted_value=8_600), dict(verification_status="검증 완료"), dict(metric="매출"), dict(unit=""),
                dict(period_end="2024-12-31")]:
        with pytest.raises(db.ValidationError):
            db.upsert_investment_outcome(base | dict(metric="생산량") | bad, path=dbpath)
    db.upsert_investment_outcome(base | dict(metric="유지관리비", unit="백만원", adjustment_method="승인된 방법 X",
                                             adjusted_value=1.0, verification_status="검증 완료"), path=dbpath)
    assert outcomes.compare_row(None, 5, 4)["achievement_pct"] is None


def test_demo_history_removed_with_demo(dbpath):
    seed_data.seed(dbpath)
    assert len(db.list_asset_events(path=dbpath)) and len(db.list_asset_readings(path=dbpath))
    db.delete_demo_data(dbpath)
    assert db.list_asset_events(path=dbpath).empty and db.list_asset_readings(path=dbpath).empty


EMPTY = pd.DataFrame(columns=["equipment_id", "event_date", "data_origin"])
EMPTY_R = pd.DataFrame(columns=["equipment_id", "period_start", "period_end", "data_origin"])


def test_sufficiency_levels():
    full = dict(install_year=2010, design_life_years=20, condition_score=3)
    low = suf.assess(dict(full, condition_score=None), 4, EMPTY, EMPTY_R)
    assert low["level"] == suf.LOW and low["missing_core"] == ["상태 점수"]
    mid = suf.assess(full, None, EMPTY, EMPTY_R)
    assert mid["level"] == suf.MID and "중요도 (교체계획)" in mid["needs"]
    ev = pd.DataFrame({"equipment_id": [1, 1], "event_date": ["2023-05-01", "2025-02-01"], "data_origin": ["실측", "추정"]})
    rd = pd.DataFrame({"equipment_id": [1], "period_start": ["2024-01-01"], "period_end": ["2024-12-31"], "data_origin": ["실측"]})
    high = suf.assess(full, 4, ev, rd)
    assert high["level"] == suf.HIGH and high["history_years"] == 3 and high["measured_pct"] == pytest.approx(200 / 3)
    two = suf.assess(full, 4, ev.iloc[:1], rd)
    assert two["level"] == suf.MID and two["history_years"] == 2


def test_demo_sufficiency_has_high_and_mid(dbpath):
    seed_data.seed(dbpath)
    t = suf.table(db.list_equipment(path=dbpath), db.list_replacement_plans(dbpath), db.list_asset_events(path=dbpath),
                  db.list_asset_readings(path=dbpath))
    assert set(t.level) >= {suf.HIGH, suf.MID}

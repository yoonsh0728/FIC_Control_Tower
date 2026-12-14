"""Phase 7-5d (tests written before implementation, design approved 2026-12-14): approval inbox.
제안 → 검토중 → 승인 / 반려 / 보류. Every decision is kept (investment_decisions, append-only) and the
recommendation's own status history stays in audit_log. An approved proposal is linked to the existing replacement
plan (replacement_plans): strategy 교체, planned_year = budget year, estimated_cost = CAPEX of the proposal, status
'예산 반영'. An existing plan is changed only after the user confirms the shown differences; criticality and the linked
project are kept; plans in '투자사업 전환' or '완료' are never changed."""
import json

import pytest

import config
from database import db, seed_data
from services import investment_policy as ip
from services.ai import analyst_service as svc
from services.ai import decisions as dc


@pytest.fixture
def recos(dbpath):
    seed_data.seed(dbpath)
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 effective_from="2027-01-01"), dbpath)
    svc.run(path=dbpath, current_year=2026, save=True)
    r = db.list_ai_recommendations(path=dbpath)
    assert len(r) > 0
    return dbpath, r


def _reco(path, rid):
    r = db.list_ai_recommendations(path=path).set_index("id").loc[rid]
    return r, json.loads(r.evidence_json)["values"]


def _plan(path, eid):
    p = db.list_replacement_plans(path=path)
    p = p[p.equipment_id == eid]
    return None if p.empty else p.iloc[0].to_dict()


def test_new_table_exists_and_is_exported(dbpath):
    from database import export_data
    assert "investment_decisions" in db.list_tables(dbpath)
    assert "investment_decisions" in export_data.ORDER


def test_review_hold_reject_record_history_without_plan_change(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    eid = int(r.set_index("id").equipment_id[rid])
    before = _plan(path, eid)
    dc.decide(rid, "검토중", "kim", path=path)
    dc.decide(rid, "보류", "kim", note="예산 확정 후", path=path)
    dc.decide(rid, "반려", "lee", note="중복", path=path)
    h = dc.history(reco_id=rid, path=path)
    assert list(h.sort_values("id").to_status) == ["검토중", "보류", "반려"]
    assert list(h.sort_values("id").from_status) == ["제안", "검토중", "보류"]
    assert set(h.plan_action) == {dc.NO_PLAN}
    assert _plan(path, eid) == before
    assert db.list_ai_recommendations(path=path).set_index("id").status[rid] == "반려"


def test_invalid_transition_and_missing_decider_change_nothing(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    with pytest.raises(db.ValidationError):
        dc.decide(rid, "승인", "", budget_year=2027, path=path)             # 결정자 필요
    dc.decide(rid, "반려", "lee", path=path)
    with pytest.raises(db.ValidationError):
        dc.decide(rid, "승인", "lee", budget_year=2027, path=path)          # 반려 → 승인 불가
    assert len(dc.history(reco_id=rid, path=path)) == 1


def test_approve_requires_budget_year_when_linking(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    with pytest.raises(db.ValidationError):
        dc.decide(rid, "승인", "kim", path=path)
    assert db.list_ai_recommendations(path=path).set_index("id").status[rid] == "제안"
    assert dc.history(reco_id=rid, path=path).empty


def test_proposal_preview_lists_differences_against_existing_plan(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    reco, ev = _reco(path, rid)
    p = dc.plan_proposal(rid, 2027, path=path)
    assert p["proposed"]["strategy"] == "교체" and p["proposed"]["planned_year"] == 2027
    assert p["proposed"]["estimated_cost"] == pytest.approx(ev["capex"]) and p["proposed"]["status"] == "예산 반영"
    cur = _plan(path, int(reco.equipment_id))
    if cur is not None:
        assert p["proposed"]["criticality"] == cur["criticality"]
        fields = {c["field"] for c in p["changes"]}
        for f in ("strategy", "planned_year", "estimated_cost", "status"):
            if cur[f] != p["proposed"][f]:
                assert f in fields


def test_approve_with_existing_plan_needs_confirmation(recos):
    path, r = recos
    for rid in r.id:
        rid = int(rid)
        p = dc.plan_proposal(rid, 2027, path=path)
        if p["current"] is not None and p["changes"] and not p["protected"]:
            break
    else:
        pytest.skip("DEMO has no existing changeable plan")
    eid = p["equipment_id"]
    before = _plan(path, eid)
    with pytest.raises(db.ValidationError, match="확인"):
        dc.decide(rid, "승인", "kim", budget_year=2027, path=path)
    assert _plan(path, eid) == before and dc.history(reco_id=rid, path=path).empty
    out = dc.decide(rid, "승인", "kim", budget_year=2027, confirm_overwrite=True, path=path)
    after = _plan(path, eid)
    assert out["plan_action"] == dc.PLAN_UPDATED
    assert after["strategy"] == "교체" and after["planned_year"] == 2027 and after["status"] == "예산 반영"
    assert after["criticality"] == before["criticality"] and (after["project_id"] == before["project_id"] or
                                                               (after["project_id"] != after["project_id"]))  # NaN==NaN
    assert f"#{rid}" in after["rationale"]
    h = dc.history(reco_id=rid, path=path).iloc[0]
    assert json.loads(h.plan_before_json)["planned_year"] == before["planned_year"]
    assert json.loads(h.plan_after_json)["planned_year"] == 2027
    assert len(db.list_audit_log("replacement_plans", path=path)) > 0           # plan change itself is audited


def test_approve_without_plan_creates_one(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    eid = int(r.set_index("id").equipment_id[rid])
    db.delete_replacement_plan(eid, path=path)
    out = dc.decide(rid, "승인", "kim", budget_year=2028, path=path)
    assert out["plan_action"] == dc.PLAN_CREATED
    pl = _plan(path, eid)
    assert pl["planned_year"] == 2028 and pl["criticality"] == 3 and pl["status"] == "예산 반영"


@pytest.mark.parametrize("st", ["투자사업 전환", "완료"])
def test_protected_plans_are_never_changed(recos, st):
    path, r = recos
    rid = int(r.id.iloc[0])
    eid = int(r.set_index("id").equipment_id[rid])
    pid = int(db.list_projects(path=path).id.iloc[0])
    db.upsert_replacement_plan(dict(equipment_id=eid, strategy="교체", planned_year=2030, estimated_cost=1.0,
                                    criticality=5, status=st, project_id=pid, rationale="기존"), path=path)
    before = _plan(path, eid)
    p = dc.plan_proposal(rid, 2027, path=path)
    assert p["protected"] and st in p["reason"]
    out = dc.decide(rid, "승인", "kim", budget_year=2027, confirm_overwrite=True, path=path)
    assert out["plan_action"] == dc.PLAN_PROTECTED and _plan(path, eid) == before
    assert db.list_ai_recommendations(path=path).set_index("id").status[rid] == "승인"


def test_approve_without_link_keeps_plans(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    snap = db.list_replacement_plans(path=path).to_json()
    out = dc.decide(rid, "승인", "kim", link_plan=False, path=path)
    assert out["plan_action"] == dc.NO_PLAN and db.list_replacement_plans(path=path).to_json() == snap


def test_unchanged_plan_is_not_rewritten(recos):
    path, r = recos
    rid = int(r.id.iloc[0])
    eid = int(r.set_index("id").equipment_id[rid])
    p = dc.plan_proposal(rid, 2027, path=path)
    db.upsert_replacement_plan({**p["proposed"], "equipment_id": eid}, path=path)
    n = len(db.list_audit_log("replacement_plans", path=path))
    out = dc.decide(rid, "승인", "kim", budget_year=2027, path=path)
    assert out["plan_action"] == dc.PLAN_SAME and len(db.list_audit_log("replacement_plans", path=path)) == n


def test_decisions_are_append_only():
    assert not hasattr(db, "delete_investment_decision") and not hasattr(db, "update_investment_decision")

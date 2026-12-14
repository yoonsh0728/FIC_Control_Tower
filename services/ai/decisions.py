"""Approval inbox (Phase 7-5d). Human decisions on AI proposals (E03) and their link to replacement plans.

제안 → 검토중 → 승인 / 반려 / 보류 (allowed transitions: database.db.RECO_TRANSITIONS; 승인·반려 need a decider).
Every decision adds one row to investment_decisions (append-only) holding the plan before/after; the plan write itself
is also in audit_log. On 승인 with link_plan=True the equipment's replacement plan becomes
  strategy 교체 · planned_year = budget year · estimated_cost = proposal CAPEX (E03 evidence) · status 예산 반영,
keeping criticality and the linked project. An existing plan with differences is changed only with
confirm_overwrite=True (the UI shows the differences first). Plans in '투자사업 전환' or '완료' are never changed.
No numbers are created here: CAPEX comes from the saved proposal evidence."""
from __future__ import annotations

import json

import pandas as pd

from database import db

PROTECTED = ("투자사업 전환", "완료")
NO_PLAN, PLAN_CREATED, PLAN_UPDATED, PLAN_SAME, PLAN_PROTECTED = "연결 안 함", "신규 생성", "변경", "변경 없음", "보호(미변경)"
FIELDS = [("strategy", "대응 전략"), ("planned_year", "계획 연도"), ("estimated_cost", "예상 비용"), ("status", "계획 상태"),
          ("criticality", "중요도"), ("project_id", "연결 투자사업"), ("rationale", "근거")]


def _na(v):
    return v is None or (isinstance(v, float) and v != v) or v is pd.NA


def _plain(v):
    if _na(v):
        return None
    if hasattr(v, "item"):
        return v.item()
    return v


def _reco(reco_id: int, path) -> dict:
    r = db.query_df("SELECT * FROM ai_recommendations WHERE id=?", (int(reco_id),), path)
    if r.empty:
        raise db.ValidationError("제안을 찾을 수 없습니다.")
    d = {k: _plain(v) for k, v in r.iloc[0].to_dict().items()}
    d["values"] = (json.loads(d["evidence_json"]) or {}).get("values", {}) if d.get("evidence_json") else {}
    return d


def _current_plan(eid, path) -> dict | None:
    if eid is None:
        return None
    p = db.query_df("SELECT * FROM replacement_plans WHERE equipment_id=?", (int(eid),), path)
    if p.empty:
        return None
    d = {k: _plain(v) for k, v in p.iloc[0].to_dict().items()}
    d.pop("id", None)
    return d


def _same(a, b) -> bool:
    if _na(a) and _na(b):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) < 1e-6
    return a == b


def plan_proposal(reco_id: int, budget_year: int | None, path=None) -> dict:
    """What approving would write to replacement_plans, and how it differs from the current plan."""
    r = _reco(reco_id, path)
    eid = r.get("equipment_id")
    cur = _current_plan(eid, path)
    capex = r["values"].get("capex")
    best = r["values"].get("best_alternative") or "교체"
    out = {"recommendation_id": int(reco_id), "equipment_id": None if eid is None else int(eid), "current": cur,
           "proposed": None, "changes": [], "protected": False, "reason": ""}
    if eid is None:
        out["reason"] = "설비 대상 제안이 아님"
        return out
    if _na(capex):
        out["reason"] = "제안 근거에 투자비 없음"
        return out
    out["proposed"] = {"equipment_id": int(eid), "strategy": "교체", "planned_year": None if budget_year is None else int(budget_year),
                       "estimated_cost": float(capex), "status": "예산 반영",
                       "criticality": int(cur["criticality"]) if cur and not _na(cur.get("criticality")) else 3,
                       "project_id": cur.get("project_id") if cur else None,
                       "rationale": f"AI 제안 #{int(reco_id)} 승인 ({best})"}
    if cur and cur.get("status") in PROTECTED:
        out.update(protected=True, reason=f"기존 계획 상태 '{cur['status']}' — 변경하지 않음")
    base = cur or {}
    out["changes"] = [{"field": f, "label": lab, "current": base.get(f), "proposed": out["proposed"][f]}
                      for f, lab in FIELDS if not _same(base.get(f), out["proposed"][f])]
    return out


def decide(reco_id: int, status: str, decided_by: str | None, note: str | None = None, budget_year: int | None = None,
           link_plan: bool = True, confirm_overwrite: bool = False, path=None) -> dict:
    r = _reco(reco_id, path)
    old = r["status"]
    # validate everything before writing anything
    if status not in db.RECO_TRANSITIONS.get(old, set()) or status == "대체됨":
        raise db.ValidationError(f"'{old}' → '{status}' 로 바꿀 수 없습니다.")
    if status in ("승인", "반려") and not (decided_by or "").strip():
        raise db.ValidationError("승인·반려에는 결정자 이름이 필요합니다.")
    action, before, after = NO_PLAN, None, None
    p = None
    if status == "승인" and link_plan:
        if budget_year is None or not (1950 <= int(budget_year) <= 2100):
            raise db.ValidationError("교체계획에 연결하려면 예산 연도가 필요합니다.")
        p = plan_proposal(reco_id, int(budget_year), path)
        if p["proposed"] is None:
            raise db.ValidationError(f"교체계획에 연결할 수 없습니다: {p['reason']}")
        before = p["current"]
        if p["protected"]:
            action, after = PLAN_PROTECTED, before
        elif not p["changes"]:
            action, after = PLAN_SAME, before
        elif before is not None and not confirm_overwrite:
            raise db.ValidationError("기존 교체계획과 다른 항목이 있습니다. 변경 내용을 확인한 뒤 '기존 계획 변경 확인'을 선택하세요: "
                                     + ", ".join(c["label"] for c in p["changes"]))
        else:
            action = PLAN_CREATED if before is None else PLAN_UPDATED
    if action in (PLAN_CREATED, PLAN_UPDATED):
        db.upsert_replacement_plan(p["proposed"], path=path)
        after = _current_plan(p["equipment_id"], path)
    db.set_recommendation_status(int(reco_id), status, decided_by, note, path=path)
    did = db.add_investment_decision(dict(
        recommendation_id=int(reco_id), equipment_id=r.get("equipment_id"), from_status=old, to_status=status,
        decided_by=(decided_by or "").strip() or None, note=note, budget_year=None if budget_year is None else int(budget_year),
        plan_action=action, plan_before_json=None if before is None else json.dumps(before, ensure_ascii=False, default=str),
        plan_after_json=None if after is None else json.dumps(after, ensure_ascii=False, default=str)), path)
    return {"decision_id": did, "plan_action": action, "from": old, "to": status}


def history(reco_id=None, equipment_id=None, path=None) -> pd.DataFrame:
    return db.list_investment_decisions(reco_id, equipment_id, path)

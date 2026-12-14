"""Phase 8-3 service: staff (or virtual) assessments vs the AI judgement. Read-only except the explicit actions
generate_virtual / save_review. Metrics are computed per data_kind and never mixed; '가상' results are structure checks,
not accuracy. AI side reads existing rules only (see services/validation/agreement.py for the mapping)."""
from __future__ import annotations

from datetime import date

import pandas as pd

from database import db
from services import investment_policy as ip
from services import lifecycle_service as ls
from services.ai import analyst_service as svc
from services.ai import sufficiency as suf
from services.validation import agreement as ag
from services.validation import synthetic as syn

T_NEED, T_PRIORITY, T_ALT = "교체 필요 여부", "우선순위 등급", "추천 대안"
RANK_UNSET = "산정 불가 — 경제성 만점 기준값 미설정"
RANK_OK, RANK_NONE = "산정", "AI 순위가 있는 설비 없음"
SOURCES = ["expert_assessments (평가)", "judgment_reviews (불일치 사유)", "asset_rules.life_state (수명 상태)",
           "Lifecycle Risk = 상태 × 중요도", "AI Investment Analyst E03 (최선 대안·NPV·순위)"]


def _scope(A: pd.DataFrame, kind: str) -> pd.DataFrame:
    if A is None or A.empty:
        return pd.DataFrame(columns=["id"])
    return A[A.is_demo == (1 if kind == "가상" else 0)]


def ai_table(path=None, current_year: int | None = None, data_kind: str = "실제", policy: dict | None = None) -> pd.DataFrame:
    cy = current_year or date.today().year
    A = _scope(ls.assets(current_year=cy, path=path), data_kind)
    cols = ["id", "name", "site_name", "life_state", "need", "risk", "priority", "best", "npv", "alternative", "rank",
            "status"]
    if A.empty:
        return pd.DataFrame(columns=cols)
    rows = {r["id"]: r for r in svc.run(path=path, current_year=cy, policy=policy)["rows"]}
    out = []
    for r in A.to_dict("records"):
        x = rows.get(r["id"], {})
        risk = None if pd.isna(r.get("risk")) else float(r["risk"])
        out.append(dict(id=int(r["id"]), name=r["name"], site_name=r.get("site_name"), life_state=r["life_state"],
                        need=ag.ai_need(r["life_state"]), risk=risk, priority=ag.ai_priority(risk), best=x.get("best"),
                        npv=x.get("npv"), alternative=ag.ai_alternative(x.get("best"), x.get("npv")),
                        rank=x.get("rank"), status=x.get("status")))
    return pd.DataFrame(out, columns=cols)


def latest(df: pd.DataFrame) -> pd.DataFrame:
    """Latest assessment per (asset, assessor): a revision is a new row, the highest id wins."""
    if df.empty:
        return df
    return df.sort_values("id").groupby(["equipment_id", "assessor"], as_index=False).tail(1).sort_values("id")


def _v(x):
    return None if x is None or (isinstance(x, float) and x != x) else x


def compare(path=None, data_kind: str = "실제", current_year: int | None = None, policy: dict | None = None) -> dict:
    policy = policy or ip.current(path)
    r_unset = policy.get("economics_full_ratio") is None
    asm = latest(db.list_expert_assessments(data_kind=data_kind, path=path))
    ai = ai_table(path, current_year, data_kind, policy).set_index("id") if len(asm) else pd.DataFrame()
    reviews = db.list_judgment_reviews(data_kind=data_kind, path=path)
    done = set(zip(reviews.assessment_id.astype(int), reviews.topic)) if len(reviews) else set()
    per, dis = [], []
    for who, g in (asm.groupby("assessor", sort=True) if len(asm) else []):
        g = g[g.equipment_id.isin(ai.index)]
        a = ai.loc[g.equipment_id]
        need = ag.agreement(list(a.need), list(g.need))
        pri = ag.agreement(list(a.priority), list(g.priority))
        score = [ag.PRIORITY_SCORE.get(p) for p in g.priority]
        rk = {"status": RANK_UNSET, "rho": None, "n": 0}
        if not r_unset:
            ranks = [None if _v(x) is None else -float(x) for x in a["rank"]]
            n = sum(1 for x, y in zip(ranks, score) if x is not None and y is not None)
            rk = {"status": RANK_OK if n else RANK_NONE, "rho": ag.spearman(ranks, score), "n": n}
        risk = {int(i): float(v) for i, v in zip(g.equipment_id, a.risk) if _v(v) is not None}
        per.append({"assessor": who, "n": len(g), "need": need, "need_kappa": ag.cohen_kappa(list(a.need), list(g.need)),
                    "priority": pri, "priority_kappa": ag.cohen_kappa(list(a.priority), list(g.priority)),
                    "priority_spearman_risk": ag.spearman(list(a.risk), score), "priority_rank": rk,
                    "top_n": ag.top_n_overlap(risk, {int(i) for i, p in zip(g.equipment_id, g.priority)
                                                     if p == ag.PRIORITY_OPTIONS[0]}),
                    "alternative": ag.agreement(list(a.alternative), list(g.alternative)),
                    "small_sample": ag.small_sample(need["n"])})
        for s, x in zip(g.to_dict("records"), a.reset_index().to_dict("records")):
            snap = {k: _v(x.get(k)) for k in ("life_state", "need", "risk", "priority", "best", "npv", "alternative",
                                               "rank", "status")}
            for topic, av, sv in ((T_NEED, x["need"], s["need"]), (T_PRIORITY, x["priority"], s["priority"]),
                                  (T_ALT, x["alternative"], s["alternative"])):
                if _v(av) is None or _v(sv) is None or av == sv:
                    continue
                dis.append(dict(assessment_id=int(s["id"]), equipment_id=int(s["equipment_id"]),
                                equipment_name=s["equipment_name"], site_name=s["site_name"], assessor=who, topic=topic,
                                ai_value=av, assessor_value=sv, data_kind=data_kind,
                                reviewed=(int(s["id"]), topic) in done, ai_snapshot=snap))
    items_need, items_pri = [], []
    if len(asm):
        for _, g in asm.groupby("equipment_id"):
            items_need.append(list(g.need))
            items_pri.append(list(g.priority))
    reasons = pd.DataFrame({"reason": db.REVIEW_REASONS,
                            "count": [int((reviews.reason == r).sum()) if len(reviews) else 0 for r in db.REVIEW_REASONS]})
    return {"data_kind": data_kind, "virtual": data_kind == "가상", "n_assessments": len(asm),
            "assessors": sorted(asm.assessor.unique()) if len(asm) else [], "per_assessor": per,
            "between": {"fleiss_need": ag.fleiss_kappa(items_need) if len(asm.assessor.unique() if len(asm) else []) > 1 else None,
                        "fleiss_priority": ag.fleiss_kappa(items_pri) if len(asm.assessor.unique() if len(asm) else []) > 1 else None,
                        "n_items": len(items_need)},
            "disagreements": pd.DataFrame(dis, columns=["assessment_id", "equipment_id", "equipment_name", "site_name",
                                                        "assessor", "topic", "ai_value", "assessor_value", "data_kind",
                                                        "reviewed", "ai_snapshot"]),
            "reasons": reasons, "rank_status": RANK_UNSET if r_unset else RANK_OK, "sources": SOURCES}


def save_review(row: dict, reason: str, memo: str, reviewer: str, path=None) -> int:
    return db.add_judgment_review(dict(assessment_id=int(row["assessment_id"]), equipment_id=int(row["equipment_id"]),
                                       data_kind=row["data_kind"], topic=row["topic"], ai_value=row["ai_value"],
                                       assessor_value=row["assessor_value"], reason=reason, memo=memo,
                                       ai_snapshot_json=row["ai_snapshot"], reviewer=reviewer), path=path)


def virtual_inputs(path=None, current_year: int | None = None) -> list[dict]:
    cy = current_year or date.today().year
    A = _scope(ls.assets(current_year=cy, path=path), "가상")
    ev = db.list_asset_events(path=path)
    rd = db.list_asset_readings(path=path)
    out = []
    for r in A.to_dict("records"):
        e = ev[ev.equipment_id == r["id"]] if len(ev) else ev
        d = rd[rd.equipment_id == r["id"]] if len(rd) else rd
        ys = len(suf._years(e if len(e) else None, d if len(d) else None))
        fpy = float((e.event_type == "고장").sum()) / ys if ys and len(e) else None
        out.append(dict(id=int(r["id"]), age=_v(r.get("age")), design_life=_v(r.get("design_life_years")),
                        condition=_v(r.get("condition_score")), failures_per_year=fpy,
                        annual_energy_cost=_v(r.get("annual_energy_cost")), annual_om=_v(r.get("annual_om")),
                        replacement_cost=_v(r.get("replacement_cost")) if _v(r.get("replacement_cost")) is not None
                        else _v(r.get("capex_estimate"))))
    return out


def generate_virtual(path=None, seed: int = 20261214, assessed_on: str | None = None,
                     current_year: int | None = None) -> int:
    if len(db.list_expert_assessments(data_kind="가상", path=path)):
        raise db.ValidationError("가상 평가가 이미 있습니다. 다시 만들려면 먼저 '가상 평가 삭제'를 실행하세요.")
    rows = syn.generate(virtual_inputs(path, current_year), seed, assessed_on or date.today().isoformat())
    for r in rows:
        db.add_expert_assessment(r, path=path)
    return len(rows)

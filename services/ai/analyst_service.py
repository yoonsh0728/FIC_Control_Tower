"""AI Investment Analyst service (Phase 7-4): loads data, applies the common economic basis and the investment
policy, runs services/ai/analyst.py. Read-only unless save=True (then: one ai_runs row + ai_recommendations,
status '제안', each with evidence; earlier open E03 proposals become '대체됨'). No LLM text is produced."""
from __future__ import annotations

from datetime import date

import pandas as pd

from database import db
from services import asset_rules as ar
from services import economic_basis as eb
from services import investment_policy as ip
from services import lifecycle_service as ls
from services.ai import analyst as an
from services.ai import sufficiency as suf

SOURCES = ["equipment_systems (설비 대장)", "om_costs (유지관리비 실적)", "replacement_plans (중요도)",
           "asset_events (고장 이력 · 실측 고장 비용)", "asset_readings (운영 측정값)", "equipment_efficiency (효율 데이터)",
           "economic_basis (공통 경제성 기준)", "investment_policies (투자 정책)"]


def _na(v):
    return v is None or (isinstance(v, float) and v != v) or v is pd.NA


def _latest_efficiency(rd: pd.DataFrame):
    if rd is None or rd.empty or "efficiency" not in rd:
        return None
    r = rd[rd.efficiency.notna()].sort_values("period_end")
    if r.empty:
        return None
    x = r.iloc[-1]
    return (float(x.efficiency), x.efficiency_unit)


def _failures_per_year(ev: pd.DataFrame, history_years: int):
    if ev is None or ev.empty or not history_years:
        return None
    return float((ev.event_type == "고장").sum()) / history_years


def _verdict(row) -> str:
    """Rule-based one-liner (no LLM)."""
    if row["status"] != an.READY:
        return f"{row['status']} — " + ", ".join(row["missing"])
    best, npv = row.get("best"), row.get("npv")
    if best is None:
        return "교체 대안 산정 불가 — 교체비 미입력"
    if npv is not None and npv > 0:
        return f"{best} 경제성 있음 (현행 유지 대비 NPV +{npv:,.0f}백만원)"
    if row["life_state"] in (ar.OVERDUE, ar.NEAR):
        return f"경제성 부족하나 {row['life_state']} — 교체 시기 검토 ({best} 기준)"
    return "현행 유지 — 교체 경제성 부족"


def run(path=None, current_year: int | None = None, save: bool = False, basis: dict | None = None,
        policy: dict | None = None) -> dict:
    cy = current_year or date.today().year
    basis = basis or eb.current(path)
    policy = policy or ip.current(path)
    A = ls.assets(current_year=cy, path=path)
    if A is None or A.empty:
        return {"rows": [], "basis": basis, "policy": policy, "run_id": None}
    plans = db.list_replacement_plans(path)
    crit = plans.set_index("equipment_id").criticality if len(plans) else pd.Series(dtype=float)
    events, readings = db.list_asset_events(path=path), db.list_asset_readings(path=path)
    specs = db.list_efficiency_specs(path)
    specs = {int(r["equipment_id"]): r for r in specs.to_dict("records")} if len(specs) else {}
    full_at = policy["assumptions"].get("failure_per_year_full_score", 2)
    rows, cands = [], []
    for r in A.to_dict("records"):
        eid = int(r["id"])
        bad_year = bool(r.get("install_year_error"))
        if bad_year:                       # install year after this year (stored before the input rule): treated as unusable
            r = dict(r, install_year=None)
        ev = events[events.equipment_id == eid] if len(events) else events
        rd = readings[readings.equipment_id == eid] if len(readings) else readings
        s = suf.assess(r, crit.get(eid), ev, rd)
        g = an.efficiency_gain(specs.get(eid), _latest_efficiency(rd), policy["efficiency_gain"])
        fail = an.failure_cost(ev, s["history_years"], policy["assumptions"].get("failure_cost_min_years", 3))
        alts, notes, skipped = an.generate_alternatives(
            dict(id=eid, name=r["name"], annual_energy_cost=r.get("annual_energy_cost"), annual_om=r.get("annual_om"),
                 replacement_cost=r.get("replacement_cost"), capex_estimate=r.get("capex_estimate"),
                 design_life_years=r.get("design_life_years")), g, fail)
        e = an.economics(alts, basis["assumptions"], basis["scenarios"])
        best = e["best"]
        fpy = _failures_per_year(ev, s["history_years"])
        stab = an.stability_score(None if _na(r.get("condition_score")) else r["condition_score"], fpy, full_at)
        urg = an.urgency_score(None if _na(r.get("age")) else r["age"],
                               None if _na(r.get("design_life_years")) else r["design_life_years"])
        row = dict(id=eid, name=r["name"], site_name=r.get("site_name"), type_name=r.get("type_name"),
                   sufficiency=s["level"], needs=s["needs"], history_years=s["history_years"],
                   life_state=r["life_state"], age=r.get("age"), design_life=r.get("design_life_years"),
                   condition=r.get("condition_score"), failures_per_year=fpy,
                   gain=g["gain"], gain_source=g["source"], gain_detail=g["detail"],
                   alternatives=e["results"], notes=notes, skipped=skipped, best=best,
                   npv=None if best is None else e["results"][best]["npv"],
                   irr_pct=None if best is None else e["results"][best]["irr_pct"],
                   simple_payback=None if best is None else e["results"][best]["simple_payback"],
                   capex=None if best is None else next(x.initial_capex for x in alts if x.label == best),
                   scenarios=e["scenarios"], energy_saving_y1=e["energy_saving_y1"],
                   stability=stab, urgency=urg, total=None, rank=None, scores=None, excluded=None, failure=fail)
        st = an.evaluation_status(r, policy.get("economics_full_ratio"))
        if bad_year:
            st["missing"] = [ar.INSTALL_YEAR_ISSUE if m == "설치연도" else m for m in st["missing"]]
        row.update(status=st["status"], missing=st["missing"], install_year_error=bad_year,
                   economics_score=an.economics_score(row["npv"], row["capex"], policy.get("economics_full_ratio")))
        rows.append(row)
        if st["status"] == an.READY:          # Phase 7-5: only fully evaluable assets are ranked
            cands.append(dict(id=eid, economics=row["economics_score"], energy=row["energy_saving_y1"], stability=stab,
                              urgency=urg))
    ranked = {c["id"]: c for c in an.rank(cands, policy["weights"])}
    for row in rows:
        c = ranked.get(row["id"])
        if c:
            row.update(total=c["total"], rank=c["rank"], scores=c["scores"], excluded=c["excluded"])
        row["verdict"] = _verdict(row)
    rows.sort(key=lambda x: (x["rank"] is None, x["rank"] or 0))
    budget, cum = policy.get("annual_budget"), 0.0
    for row in rows:                       # reference only: cumulative CAPEX in rank order vs the annual budget
        row["cum_capex"] = row["within_budget"] = None
        if row["rank"] is not None and row["capex"] is not None:
            cum += row["capex"]
            row["cum_capex"] = cum
            row["within_budget"] = None if budget is None else cum <= budget
    out = {"rows": rows, "basis": basis, "policy": policy, "run_id": None}
    if save:
        out["run_id"] = _save(out, cy, path)
    return out


def _save(res: dict, cy: int, path) -> int:
    basis, policy = res["basis"], res["policy"]
    bdict = {**eb.as_dict(basis["assumptions"]), "version": basis["version"], "scenarios": basis["scenarios"]}
    pdict = {"version": policy["version"], "weights": policy["weights"], "efficiency_gain": policy["efficiency_gain"],
             "annual_budget": policy["annual_budget"], "economics_full_ratio": policy.get("economics_full_ratio")}
    ranked = [r for r in res["rows"] if r["total"] is not None]
    run_id = db.record_ai_run(an.ENGINE, an.ENGINE_VERSION, inputs={"current_year": cy, "economic_basis": bdict,
                                                                    "policy": pdict},
                              outputs=[{"equipment_id": r["id"], "rank": r["rank"], "total": r["total"]} for r in ranked],
                              sources=SOURCES, economic_basis_id=basis["version"], policy_id=policy["version"], path=path)
    old = db.query_df("""SELECT r.id FROM ai_recommendations r JOIN ai_runs u ON u.id=r.run_id
                         WHERE u.engine=? AND r.status='제안' AND r.run_id<>?""", (an.ENGINE, run_id), path)
    for rid in old.id:
        db.set_recommendation_status(int(rid), "대체됨", note=f"E03 재실행 (run {run_id})", path=path)
    for r in ranked:
        db.add_ai_recommendation(dict(
            run_id=run_id, target_type="equipment", equipment_id=r["id"], kind="투자 우선순위",
            title=f"#{r['rank']} {r['name']} — {r['verdict']}", score=round(r["total"], 2),
            evidence={"sources": SOURCES,
                      "values": {"economic_basis": bdict, "policy": pdict, "best_alternative": r["best"], "npv": r["npv"],
                                 "irr_pct": r["irr_pct"], "scenarios": r["scenarios"], "energy_saving_y1": r["energy_saving_y1"],
                                 "efficiency_gain": r["gain"], "efficiency_gain_source": r["gain_source"],
                                 "life_state": r["life_state"], "sub_scores": r["scores"], "excluded": r["excluded"],
                                 "sufficiency": r["sufficiency"], "notes": r["notes"], "status": r["status"],
                                 "economics_score_rule": "100 × min((NPV/투자비) / 경제성 만점 기준값, 1), NPV ≤ 0 → 0",
                                 "capex": r["capex"], "failure_cost": r["failure"]}},
            narrative=None, confidence=r["sufficiency"]), path)
    return run_id


def compare(before: dict, after: dict, path=None, current_year: int | None = None) -> pd.DataFrame:
    """before/after: {'basis': eb dict, 'policy': ip dict}. Same data, recomputed twice: NPV, score, rank before/after."""
    a = run(path, current_year, basis=before["basis"], policy=before["policy"])
    b = run(path, current_year, basis=after["basis"], policy=after["policy"])
    bm = {r["id"]: r for r in b["rows"]}
    rows = []
    for r in a["rows"]:
        n = bm[r["id"]]
        rows.append({"설비": r["name"], "사업장": r["site_name"], "최적 대안 (변경 전)": r["best"], "최적 대안 (변경 후)": n["best"],
                     "NPV (변경 전)": r["npv"], "NPV (변경 후)": n["npv"],
                     "NPV 차이": None if r["npv"] is None or n["npv"] is None else n["npv"] - r["npv"],
                     "총점 (변경 전)": r["total"], "총점 (변경 후)": n["total"],
                     "순위 (변경 전)": r["rank"], "순위 (변경 후)": n["rank"]})
    return pd.DataFrame(rows)


def compare_versions(old_version_id, new_version_id, path=None, current_year: int | None = None,
                     policy: dict | None = None) -> pd.DataFrame:
    """Same data and policy, two economic-basis versions (None = config defaults)."""
    pol = policy or ip.current(path)
    return compare({"basis": eb.get_version(old_version_id, path), "policy": pol},
                   {"basis": eb.get_version(new_version_id, path), "policy": pol}, path, current_year)

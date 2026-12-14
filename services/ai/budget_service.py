"""Budget optimisation service (Phase 7-5c). Runs the AI Investment Analyst (E03, read-only) and compares the two
budget methods of services/ai/budget.py on its '투자 우선순위 평가 가능' assets. Every number comes from E03 / the
LCC engine; nothing is estimated here. save=True records one ai_runs row (engine E04) with inputs and results;
no plan or asset data is changed."""
from __future__ import annotations

from database import db
from services.ai import analyst as an
from services.ai import analyst_service as asvc
from services.ai import budget as bg


def items_from(rows: list[dict]) -> list[dict]:
    return [dict(id=r["id"], name=r["name"], site_name=r.get("site_name"), rank=r["rank"], best=r.get("best"),
                 capex=r["capex"], npv=r["npv"], npv_pess=(r.get("scenarios") or {}).get("비관"),
                 npv_opt=(r.get("scenarios") or {}).get("낙관"), saving_y1=r.get("energy_saving_y1"), total=r["total"])
            for r in rows if r["status"] == an.READY and r["rank"] is not None]


def run(path=None, current_year: int | None = None, mandatory=None, save: bool = False, basis=None, policy=None) -> dict:
    res = asvc.run(path=path, current_year=current_year, basis=basis, policy=policy)
    budget = res["policy"].get("annual_budget")
    out = {"analysis": res, "comparison": None, "reason": "", "run_id": None}
    if budget is None:
        out["reason"] = "연간 예산 미설정 — Settings (공통 설정) › Investment Policy 에서 설정"
        return out
    c = bg.compare(items_from(res["rows"]), budget, mandatory)
    out["comparison"] = c
    if save:
        pol, bas = res["policy"], res["basis"]
        out["run_id"] = db.record_ai_run(
            bg.ENGINE, bg.ENGINE_VERSION,
            inputs={"budget": budget, "mandatory": c["mandatory"], "policy_version": pol["version"],
                    "economic_basis_version": bas["version"], "economics_full_ratio": pol.get("economics_full_ratio"),
                    "items": c["items"], "excluded": c["excluded"], "constraints": c["constraints"]},
            outputs={k: c[k] for k in ("priority", "optimal", "added", "removed")},
            sources=["E03 AI Investment Analyst (LCC 엔진 결과)", "investment_policies (연간 예산)"],
            economic_basis_id=bas["version"], policy_id=pol["version"], path=path)
    return out

"""Assemble Project Management views from DB + calculation services (no new formulas here)."""
from __future__ import annotations

import pandas as pd

from database import db
from services import project_calculator as pc
from services import project_control as pcx
from services.portfolio_metrics import project_controls


def project_bundle(project_id: int) -> dict:
    P = db.list_projects()
    prow = P[P.id == project_id]
    if prow.empty:
        raise ValueError("프로젝트를 찾을 수 없습니다.")
    p = project_controls(prow).iloc[0]
    plans = db.list_monthly_plans(project_id)
    act = db.list_monthly_expenditures()
    act = act[act.project_id == project_id]
    cos = db.list_change_orders(project_id)
    con = db.list_contracts(project_id)
    ms = db.list_milestones(project_id)
    if len(ms):
        st = [pcx.milestone_status(r.planned_date, r.forecast_date or None, r.actual_date or None) for r in ms.itertuples()]
        ms = ms.assign(status=[s for s, _ in st], delay_days=[d for _, d in st])
    rk = db.list_risks()
    rk = rk[rk.project_id == project_id].copy()
    if len(rk):
        rk["score"] = [pc.risk_score(int(a), int(b)) for a, b in zip(rk.likelihood, rk.impact)]
        rk["level"] = rk.score.map(pc.risk_level)
    dec = db.list_decisions(project_id)
    ev, ev_err = None, None
    try:
        ev = pcx.evm(p.approved_budget if pd.notna(p.approved_budget) else None,
                     p.actual_progress if pd.notna(p.actual_progress) else None, plans, act)
    except ValueError as e:
        ev_err = str(e)
    chg = pcx.change_summary(cos)
    checks = []
    signed = con[con.status.isin(["계약 체결", "이행중", "준공·정산"])]
    con_sum = float(signed.contract_amount.sum()) if len(signed) else None
    if con_sum is not None and (pd.isna(p.contract_amount) or abs(con_sum - p.contract_amount) > 0.5):
        checks.append(("contract", con_sum, f"계약 대장 합계 {con_sum:,.0f} ≠ 프로젝트 계약금액 "
                       f"{'미입력' if pd.isna(p.contract_amount) else f'{p.contract_amount:,.0f}'}"))
    if len(cos) and abs(chg["approved"] - (0 if pd.isna(p.change_amount) else p.change_amount)) > 0.5:
        checks.append(("change", chg["approved"], f"승인 변경 합계 {chg['approved']:+,.0f} ≠ 프로젝트 계약변경 증감액 "
                       f"{0 if pd.isna(p.change_amount) else p.change_amount:+,.0f}"))
    if len(act) and pd.notna(p.actual_expenditure) and abs(act.amount.sum() - p.actual_expenditure) > 0.5:
        checks.append(("actual", float(act.amount.sum()), f"월별 집행 실적 합계 {act.amount.sum():,.0f} ≠ 프로젝트 집행액 {p.actual_expenditure:,.0f}"))
    expo = None
    if pd.notna(p.forecast_final_cost):
        expo = pcx.exposure(p.forecast_final_cost, chg["pending"])
    return dict(project=p, plans=plans, actuals=act, scurve=pcx.scurve(plans, act), changes=cos, contracts=con,
                milestones=ms, risks=rk, decisions=dec, evm=ev, evm_error=ev_err, change_summary=chg,
                checks=checks, exposure=expo)


def portfolio_table(project_ids=None) -> pd.DataFrame:
    """One row per project with budget, EVM and schedule indicators (None where inputs are missing)."""
    P = db.list_projects()
    if project_ids is not None:
        P = P[P.id.isin(project_ids)]
    if P.empty:
        return P
    P = project_controls(P)
    plans, act, cos, ms = db.list_monthly_plans(), db.list_monthly_expenditures(), db.list_change_orders(), db.list_milestones()
    rows = []
    for r in P.itertuples():
        e = None
        try:
            e = pcx.evm(r.approved_budget if pd.notna(r.approved_budget) else None,
                        r.actual_progress if pd.notna(r.actual_progress) else None,
                        plans[plans.project_id == r.id], act[act.project_id == r.id])
        except ValueError:
            pass
        cs = pcx.change_summary(cos[cos.project_id == r.id])
        m = ms[ms.project_id == r.id]
        late = 0
        for x in m.itertuples():
            s, _ = pcx.milestone_status(x.planned_date, x.forecast_date or None, x.actual_date or None)
            late += s in ("지연 예상", "기한 경과", "완료(지연)")
        rows.append(dict(id=r.id, CPI=e.cpi if e else None, SPI=e.spi if e else None, EAC=e.eac if e else None,
                         approved_changes=cs["approved"], pending_changes=cs["pending"], pending_co=cs["pending_count"],
                         milestones=len(m), late_milestones=late))
    return P.merge(pd.DataFrame(rows), on="id", how="left")

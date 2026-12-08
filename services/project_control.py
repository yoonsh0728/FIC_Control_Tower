"""Owner-side project control calculations (Phase 4). Pure functions, no DB access.

Money in 백만원. Earned Value terms (ANSI/EIA-748 convention):
  BAC  Budget at Completion      = 승인예산
  PV   Planned Value             = Σ 월별 계획 집행액 (기준월까지)
  EV   Earned Value              = 실적 공정률 × BAC
  AC   Actual Cost               = Σ 월별 집행 실적 (기준월까지)
  CV = EV − AC,  SV = EV − PV,  CPI = EV / AC,  SPI = EV / PV
  EAC (CPI 기반) = BAC / CPI,  VAC = BAC − EAC,  TCPI = (BAC − EV) / (BAC − AC)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd


def _chk(v, name, allow_negative=False):
    if v is None or (isinstance(v, float) and v != v):
        raise ValueError(f"{name}: 값이 누락되었습니다.")
    v = float(v)
    if not allow_negative and v < 0:
        raise ValueError(f"{name}: 음수는 허용되지 않습니다.")
    return v


def _div(a, b):
    return None if b == 0 else a / b


@dataclass
class EVM:
    as_of: str
    bac: float
    pv: float
    ev: float
    ac: float
    cv: float
    sv: float
    cpi: float | None
    spi: float | None
    eac: float | None
    vac: float | None
    tcpi: float | None
    notes: list[str] = field(default_factory=list)


def evm(bac, actual_progress_pct, plans: pd.DataFrame, actuals: pd.DataFrame, as_of: str | None = None) -> EVM:
    """plans: month, planned_amount · actuals: month, amount. as_of = 'YYYY-MM' (default: last actual month)."""
    bac = _chk(bac, "BAC(승인예산)")
    prog = _chk(actual_progress_pct, "실적 공정률")
    if prog > 100:
        raise ValueError("실적 공정률은 100%를 넘을 수 없습니다.")
    if plans is None or plans.empty:
        raise ValueError("월별 집행 계획(PV) 데이터가 없습니다.")
    if as_of is None:
        as_of = actuals.month.max() if actuals is not None and len(actuals) else date.today().strftime("%Y-%m")
    pv = float(plans.loc[plans.month <= as_of, "planned_amount"].sum())
    ac = float(actuals.loc[actuals.month <= as_of, "amount"].sum()) if actuals is not None and len(actuals) else 0.0
    ev = prog / 100 * bac
    notes = []
    plan_total = float(plans.planned_amount.sum())
    if abs(plan_total - bac) > 0.005 * max(bac, 1):
        notes.append(f"월별 계획 합계 {plan_total:,.0f} ≠ BAC {bac:,.0f}: 계획 집행 곡선이 승인예산과 일치하지 않습니다.")
    cpi, spi = _div(ev, ac), _div(ev, pv)
    if ac == 0:
        notes.append("AC = 0: CPI·EAC 계산 불가")
    if pv == 0:
        notes.append("PV = 0 (기준월 이전 계획 없음): SPI 계산 불가")
    eac = None if not cpi else bac / cpi
    tcpi = _div(bac - ev, bac - ac)
    return EVM(as_of, bac, pv, ev, ac, ev - ac, ev - pv, cpi, spi, eac, None if eac is None else bac - eac, tcpi, notes)


def scurve(plans: pd.DataFrame, actuals: pd.DataFrame) -> pd.DataFrame:
    """Monthly and cumulative plan vs actual on a shared month axis. Missing months = 0 (not estimated)."""
    p = plans[["month", "planned_amount"]] if plans is not None and len(plans) else pd.DataFrame(columns=["month", "planned_amount"])
    a = actuals[["month", "amount"]] if actuals is not None and len(actuals) else pd.DataFrame(columns=["month", "amount"])
    df = p.merge(a, on="month", how="outer").sort_values("month").reset_index(drop=True)
    df["planned_amount"] = df.planned_amount.fillna(0).astype(float)
    last_actual = a.month.max() if len(a) else None
    df["amount"] = df.amount.astype(float)
    df["cum_plan"] = df.planned_amount.cumsum()
    df["cum_actual"] = df.amount.fillna(0).cumsum().where(df.month <= last_actual) if last_actual else float("nan")
    return df


def cpi_status(v):
    if v is None:
        return "N/A"
    return "Good" if v >= 1.0 else "Watch" if v >= 0.95 else "Poor"


def milestone_status(planned: str, forecast: str | None, actual: str | None, today: date | None = None) -> tuple[str, int | None]:
    """Returns (status, delay_days). Delay = (actual or forecast or today-if-overdue) − planned."""
    today = today or date.today()
    forecast = forecast if isinstance(forecast, str) and forecast else None
    actual = actual if isinstance(actual, str) and actual else None
    p = date.fromisoformat(planned)
    if actual:
        d = (date.fromisoformat(actual) - p).days
        return ("완료(지연)" if d > 0 else "완료", d)
    if forecast:
        d = (date.fromisoformat(forecast) - p).days
        if d > 0:
            return ("지연 예상", d)
    if today > p:
        return ("기한 경과", (today - p).days)
    return ("예정", 0 if forecast else None)


def change_summary(cos: pd.DataFrame) -> dict:
    """Approved / pending / rejected totals for change orders (signed amounts)."""
    if cos is None or cos.empty:
        return dict(approved=0.0, pending=0.0, rejected=0.0, approved_days=0, pending_days=0, count=0, pending_count=0)
    ap = cos[cos.status == "승인"]
    pe = cos[cos.status.isin(["요청", "검토중"])]
    rj = cos[cos.status == "반려"]
    return dict(approved=float(ap.amount.sum()), pending=float(pe.amount.sum()), rejected=float(rj.amount.sum()),
                approved_days=int(ap.schedule_days.sum()), pending_days=int(pe.schedule_days.sum()),
                count=len(cos), pending_count=len(pe))


def award_ratio(contract_amount, estimated_price) -> float | None:
    """낙찰률 = 계약금액 / 예정가격 × 100"""
    if contract_amount is None or estimated_price is None or pd.isna(contract_amount) or pd.isna(estimated_price):
        return None
    c, e = _chk(contract_amount, "계약금액"), _chk(estimated_price, "예정가격")
    return _div(c, e) * 100 if e else None


def exposure(forecast_final_cost, pending_changes) -> float:
    """잠재 준공금액 = 예상 준공금액 + 미결 변경 요청액 (승인 전 노출 금액)"""
    return _chk(forecast_final_cost, "예상 준공금액") + _chk(pending_changes, "미결 변경액", allow_negative=True)

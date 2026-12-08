"""Facility lifecycle calculations (Phase 5). Pure functions; money in 백만원.

Replacement timing
  기본 교체 시기 = 설치연도 + 내용연수 (경과 시 '기한 초과', 계획 연도는 사용자 계획 우선)
Priority
  Lifecycle Risk = 설비 상태(1 양호~5 불량) × 중요도(1~5) → 1~25, 15 이상 Critical
Energy
  EUI (kWh/m²·yr) = (전력 MWh + LNG MWh) × 1,000 / 연면적
  전력 단가 (원/kWh) = 전력 비용(백만원) × 10⁶ / (전력 MWh × 1,000)
O&M
  유지관리비 비율 (%) = 연간 유지관리비 / 교체비 × 100  (높을수록 교체 검토 필요)
"""
from __future__ import annotations

import pandas as pd

from services import project_calculator as pc


def _isna(v):
    return v is None or (isinstance(v, float) and v != v) or v is pd.NA


def asset_lifecycle(install_year, design_life, condition, current_year: int, criticality=None,
                    plan_year=None, plan_cost=None, replacement_cost=None, strategy=None) -> dict:
    age = None if _isna(install_year) else current_year - int(install_year)
    if age is not None and age < 0:
        raise ValueError("설치연도가 기준 연도보다 미래입니다.")
    life = None if _isna(design_life) else int(design_life)
    if life is not None and life <= 0:
        raise ValueError("내용연수는 0보다 커야 합니다.")
    remaining = None if age is None or life is None else life - age
    due = None if age is None or life is None else int(install_year) + life
    if not _isna(plan_year):
        year, year_src = int(plan_year), "계획"
    elif due is not None:
        year, year_src = max(due, current_year), "내용연수"
    else:
        year, year_src = None, "미정"
    if not _isna(plan_cost):
        cost, cost_src = float(plan_cost), "계획"
    elif not _isna(replacement_cost):
        cost, cost_src = float(replacement_cost), "설비 대장"
    else:
        cost, cost_src = None, "미입력"
    crit = 3 if _isna(criticality) else int(criticality)
    risk = None if _isna(condition) else pc.risk_score(int(condition), crit)
    if remaining is None:
        life_state = "판단불가"
    elif remaining < 0:
        life_state = "내용연수 초과"
    elif remaining <= max(1, round(0.2 * life)):
        life_state = "내용연수 임박"
    else:
        life_state = "정상"
    if strategy == "유지":
        year = None
    return dict(age=age, remaining_life=remaining, due_year=due, plan_year=year, year_source=year_src,
                cost=cost, cost_source=cost_src, criticality=crit, risk=risk,
                risk_level=None if risk is None else pc.risk_level(risk), life_state=life_state,
                overdue=due is not None and due < current_year)


def replacement_schedule(assets: pd.DataFrame, start_year: int, horizon: int = 10) -> pd.DataFrame:
    """assets: plan_year, cost. Returns year, count, cost, unpriced (cost missing). Overdue items fall in start_year."""
    years = list(range(start_year, start_year + horizon))
    a = assets.dropna(subset=["plan_year"]).copy()
    a["y"] = a.plan_year.astype(int).clip(lower=start_year)
    a = a[a.y.isin(years)]
    out = pd.DataFrame({"year": years})
    g = a.groupby("y").agg(count=("y", "size"), cost=("cost", lambda s: s.sum(min_count=1)),
                           unpriced=("cost", lambda s: int(s.isna().sum())))
    out = out.merge(g, left_on="year", right_index=True, how="left")
    out["count"] = out["count"].fillna(0).astype(int)
    out["unpriced"] = out["unpriced"].fillna(0).astype(int)
    out["cost"] = out["cost"].fillna(0.0)
    out["cum_cost"] = out.cost.cumsum()
    return out


def eui(electricity_mwh, lng_mwh, gfa_m2):
    if _isna(gfa_m2) or not gfa_m2:
        return None
    if _isna(electricity_mwh) and _isna(lng_mwh):
        return None
    return ((0 if _isna(electricity_mwh) else electricity_mwh) + (0 if _isna(lng_mwh) else lng_mwh)) * 1000 / float(gfa_m2)


def unit_cost_won_per_kwh(cost_million, mwh):
    if _isna(cost_million) or _isna(mwh) or not mwh:
        return None
    return float(cost_million) * 1e6 / (float(mwh) * 1000)


def yoy(cur, prev):
    if _isna(cur) or _isna(prev) or not prev:
        return None
    return (float(cur) - float(prev)) / float(prev) * 100


def om_ratio(annual_om, replacement_cost):
    if _isna(annual_om) or _isna(replacement_cost) or not replacement_cost:
        return None
    return float(annual_om) / float(replacement_cost) * 100

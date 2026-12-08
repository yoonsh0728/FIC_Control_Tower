"""Owner-side project control calculations (budget, schedule, risk)."""
from __future__ import annotations


def _num(v, name, allow_negative=False):
    if v is None:
        raise ValueError(f"{name}: 값이 누락되었습니다.")
    v = float(v)
    if not allow_negative and v < 0:
        raise ValueError(f"{name}: 음수는 허용되지 않습니다.")
    return v


def forecast_final_cost(contract_amount, change_amount=0.0, expected_additional=0.0) -> float:
    """예상 준공금액 = 계약금액 + 계약변경 증감액 + 예상 추가비용"""
    c = _num(contract_amount, "계약금액")
    ch = _num(change_amount or 0.0, "계약변경 증감액", allow_negative=True)
    ad = _num(expected_additional or 0.0, "예상 추가비용")
    result = c + ch + ad
    if result < 0:
        raise ValueError("예상 준공금액이 음수입니다. 감액 변경 금액을 확인하세요.")
    return result


def budget_variance(forecast, approved_budget) -> float:
    """예산 편차 = 예상 준공금액 - 승인예산  (+ 초과 / - 절감)"""
    return _num(forecast, "예상 준공금액") - _num(approved_budget, "승인예산")


def budget_variance_pct(forecast, approved_budget) -> float | None:
    """예산 편차율 = 예산 편차 / 승인예산 × 100. 승인예산이 0이면 None (계산 불가)."""
    b = _num(approved_budget, "승인예산")
    if b == 0:
        return None
    return budget_variance(forecast, b) / b * 100


def schedule_variance(actual_progress, planned_progress) -> float:
    """공정 편차 = 실적 공정률 - 계획 공정률 (%p)"""
    a, p = _num(actual_progress, "실적 공정률"), _num(planned_progress, "계획 공정률")
    if a > 100 or p > 100:
        raise ValueError("공정률은 100%를 넘을 수 없습니다.")
    return a - p


def execution_rate(actual_expenditure, approved_budget) -> float | None:
    """투자 집행률 = 집행액 / 승인예산 × 100"""
    b = _num(approved_budget, "승인예산")
    return None if b == 0 else _num(actual_expenditure, "집행액") / b * 100


def capex_per_area(total_capex, gfa_m2) -> float | None:
    """연면적당 투자비 = 총 CAPEX / 연면적"""
    g = _num(gfa_m2, "연면적")
    return None if g == 0 else _num(total_capex, "총 CAPEX") / g


def risk_score(likelihood: int, impact: int) -> int:
    """Risk Score = 발생 가능성(1~5) × 영향도(1~5)"""
    for v, n in [(likelihood, "발생 가능성"), (impact, "영향도")]:
        if not isinstance(v, (int, float)) or not 1 <= v <= 5:
            raise ValueError(f"{n}: 1~5 범위여야 합니다.")
    return int(likelihood) * int(impact)


def risk_level(score: int) -> str:
    return "Critical" if score >= 15 else "High" if score >= 10 else "Medium" if score >= 5 else "Low"

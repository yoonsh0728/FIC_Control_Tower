"""Investment alternative comparison (Phase 1: constant annual cash-flow model).

Phase 3 (lcc_calculator) will replace the constant cash-flow assumption with
escalation, replacement cycles and residual value.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AltInput:
    label: str
    initial_capex: float
    annual_energy_cost: float
    annual_maintenance_cost: float
    annual_other_opex: float
    annual_benefit: float          # 연간 기대효과 (매출증대/비용절감 등, 백만원/년)
    production_impact: int         # 1(작음) ~ 5(큼)  → 낮을수록 좋음
    operational_stability: int     # 1 ~ 5           → 높을수록 좋음
    expandability: int             # 1 ~ 5           → 높을수록 좋음
    duration_months: int | None = None


DEFAULT_WEIGHTS = {"NPV": 30, "초기 투자비": 15, "투자회수기간": 10,
                   "운영 안정성": 20, "생산중단 영향": 15, "확장성": 10}


def annuity_factor(rate: float, years: int) -> float:
    """PV of 1/yr for `years` years (end-of-year). rate in decimal."""
    if years <= 0:
        raise ValueError("분석기간은 1년 이상이어야 합니다.")
    if rate < 0:
        raise ValueError("할인율은 음수일 수 없습니다.")
    if rate == 0:
        return float(years)
    return (1 - (1 + rate) ** -years) / rate


def evaluate(alt: AltInput, years: int, discount_rate: float) -> dict:
    for f in ("initial_capex", "annual_energy_cost", "annual_maintenance_cost", "annual_other_opex", "annual_benefit"):
        if getattr(alt, f) < 0:
            raise ValueError(f"{alt.label}: {f} 음수 불가")
    opex = alt.annual_energy_cost + alt.annual_maintenance_cost + alt.annual_other_opex
    net = alt.annual_benefit - opex
    af = annuity_factor(discount_rate, years)
    npv = net * af - alt.initial_capex
    payback = alt.initial_capex / net if net > 0 else None   # 순편익 ≤ 0 → 회수 불가
    if payback is not None and payback > years:
        payback_note = f"분석기간({years}년) 내 회수 불가"
    elif payback is None:
        payback_note = "연간 순편익 ≤ 0 → 회수 불가"
    else:
        payback_note = ""
    roi = (net * years - alt.initial_capex) / alt.initial_capex * 100 if alt.initial_capex else None
    pv_cost = alt.initial_capex + opex * af   # 단순 생애비용 현재가치 (Phase 3에서 LCC 고도화)
    return {"대안": alt.label, "초기 투자비": alt.initial_capex, "연간 운영비": opex,
            "연간 에너지비": alt.annual_energy_cost, "연간 유지관리비": alt.annual_maintenance_cost,
            "연간 기대효과": alt.annual_benefit, "연간 순편익": net, "NPV": npv,
            "단순 투자회수기간(년)": payback, "회수 비고": payback_note, "ROI(%)": roi,
            "생애비용 PV": pv_cost, "사업기간(월)": alt.duration_months,
            "생산중단 영향": alt.production_impact, "운영 안정성": alt.operational_stability,
            "확장성": alt.expandability}


def _norm(values: list[float | None], higher_better: bool) -> list[float]:
    vals = [v for v in values if v is not None]
    if not vals:
        return [0.0] * len(values)
    lo, hi = min(vals), max(vals)
    out = []
    for v in values:
        if v is None:
            out.append(0.0)       # 회수 불가 등 → 최저점
        elif hi == lo:
            out.append(1.0)
        else:
            s = (v - lo) / (hi - lo)
            out.append(s if higher_better else 1 - s)
    return out


def incremental(alt: AltInput, base: AltInput, years: int, discount_rate: float) -> dict:
    """Incremental economics of `alt` versus a baseline (e.g. A안: 기존 설비 유지).

    Δ초기투자 = CAPEX_alt − CAPEX_base
    Δ연간순편익 = (운영비_base − 운영비_alt) + (기대효과_alt − 기대효과_base)
    증분 NPV = Δ연간순편익 × 연금현가계수 − Δ초기투자
    증분 회수기간 = Δ초기투자 / Δ연간순편익  (Δ순편익 ≤ 0 → 회수 불가, Δ초기투자 ≤ 0 → 즉시)
    """
    opex = lambda a: a.annual_energy_cost + a.annual_maintenance_cost + a.annual_other_opex
    d_capex = alt.initial_capex - base.initial_capex
    d_net = (opex(base) - opex(alt)) + (alt.annual_benefit - base.annual_benefit)
    npv = d_net * annuity_factor(discount_rate, years) - d_capex
    if alt is base or alt.label == base.label:
        payback = None
    elif d_net <= 0:
        payback = None
    else:
        payback = max(d_capex, 0.0) / d_net
    return {"Δ초기 투자비(기준대비)": d_capex, "Δ연간 순편익(기준대비)": d_net,
            "증분 NPV(기준대비)": npv, "증분 회수기간(년)": payback}


def compare(alts: list[AltInput], years: int = 15, discount_rate: float = 0.05,
            weights: dict[str, float] | None = None, baseline_label: str | None = None) -> list[dict]:
    """Return evaluated alternatives with a weighted multi-criteria score (0~100).

    The lowest-CAPEX option is NOT automatically recommended: financial (NPV, CAPEX,
    payback) and technical/operational criteria are combined with explicit weights.
    """
    if not alts:
        return []
    w = dict(DEFAULT_WEIGHTS, **(weights or {}))
    if any(v < 0 for v in w.values()):
        raise ValueError("가중치는 음수일 수 없습니다.")
    wsum = sum(w.values())
    if wsum == 0:
        raise ValueError("가중치 합계가 0입니다.")
    rows = [evaluate(a, years, discount_rate) for a in alts]
    base = next((a for a in alts if a.label == baseline_label), None)
    if baseline_label and base is None:
        raise ValueError(f"기준 대안 '{baseline_label}' 을(를) 찾을 수 없습니다.")
    if base:
        for r, a in zip(rows, alts):
            r.update(incremental(a, base, years, discount_rate))
    crit = {
        "NPV": _norm([r["NPV"] for r in rows], True),
        "초기 투자비": _norm([r["초기 투자비"] for r in rows], False),
        # 기준 대안(추가 투자 없음)은 회수기간이 '해당 없음' → None → 최저점 (Phase 7-1: 이전에는 0년으로 보아 만점)
        "투자회수기간": _norm([r.get("증분 회수기간(년)") if not (base and a is base)
                          else None for r, a in zip(rows, alts)], False) if base else
                     _norm([r["단순 투자회수기간(년)"] for r in rows], False),
        "운영 안정성": _norm([r["운영 안정성"] for r in rows], True),
        "생산중단 영향": _norm([r["생산중단 영향"] for r in rows], False),
        "확장성": _norm([r["확장성"] for r in rows], True),
    }
    for i, r in enumerate(rows):
        r["종합점수"] = round(sum(crit[k][i] * w[k] for k in crit) / wsum * 100, 1)
    ranked = sorted(rows, key=lambda r: r["종합점수"], reverse=True)
    for rank, r in enumerate(ranked, 1):
        r["순위"] = rank
    return rows

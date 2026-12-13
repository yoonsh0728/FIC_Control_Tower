"""Utility demand vs. supply capacity — owner-level preliminary (개략) review.

These formulas are for conceptual screening only. Detailed design must reflect load
definitions, manufacturer data, peak loads, system losses and operating conditions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from services import asset_rules as ar

# ------------------------------------------------------------------ units
# Each dimension maps unit -> factor to the dimension's base unit.
UNIT_DIMENSIONS: dict[str, dict[str, float]] = {
    "power": {"kW": 1.0, "MW": 1000.0},
    "apparent_power": {"kVA": 1.0, "MVA": 1000.0},
    "thermal": {"kW(th)": 1.0, "RT": 3.51685, "Mcal/h": 1.163, "kcal/h": 0.001163, "MW(th)": 1000.0},
    "air_flow": {"Nm³/min": 1.0, "Nm³/h": 1 / 60},
    "water": {"m³/day": 1.0, "m³/h": 24.0, "ton/day": 1.0},
    "gas": {"Nm³/h(LNG)": 1.0},
    "air_volume": {"CMH": 1.0, "CMM": 60.0},
    "steam": {"ton/h": 1.0, "kg/h": 0.001},
}
UNIT_TO_DIM = {u: d for d, us in UNIT_DIMENSIONS.items() for u in us}

USRT_KW = 3.51685   # 1 USRT = 3.51685 kW (냉동톤, 미국 냉동톤 기준)

UTILITIES = {
    # utility: (allowed units, default diversity, default margin %, description of formula)
    "전력": (["kW", "MW"], 0.7, 10, "필요 전력 = Σ(수량×설비부하) × 동시사용률 × (1+설계 여유율)"),
    "냉각 및 냉동": (["RT", "kW(th)"], 0.85, 10, "필요 냉동부하 = Σ 공정별 냉동부하 × 동시사용률 × (1+설계 여유율)"),
    "압축공기": (["Nm³/min", "Nm³/h"], 0.7, 15, "필요 압축공기량 = Σ 설비별 소비량 × 동시사용률 × (1+여유율, 누설 포함)"),
    "용수": (["m³/day", "m³/h", "ton/day"], 1.0, 10, "필요 용수량 = 공정용수 + 생활용수 + 기타 (× (1+여유율))"),
    "LNG 및 열원": (["kW(th)", "Mcal/h", "MW(th)", "Nm³/h(LNG)", "ton/h"], 0.9, 10, "필요 열량 = 공정 열부하 + 난방·급탕 부하 (× 동시사용률 × (1+여유율))"),
    "공조 및 항온항습": (["RT", "kW(th)", "CMH"], 0.9, 10, "필요 공조용량 = Σ 실별 부하 × 동시사용률 × (1+여유율)"),
    "배기 및 환경설비": (["CMH", "CMM"], 1.0, 10, "필요 배기량 = Σ 배기 포인트 풍량 × (1+여유율)"),
    "소방": (["m³/h", "m³/day"], 1.0, 0, "소방 수원·펌프 용량 — 법정 기준 검토 필요 (본 계산은 참고용)"),
    "특수 유틸리티": (sorted(UNIT_TO_DIM), 1.0, 10, "Σ 소비량 × 동시사용률 × (1+여유율)"),
}


def convert(value: float, from_unit: str, to_unit: str) -> float:
    """Convert between compatible units. Raises ValueError on dimension mismatch."""
    if from_unit == to_unit:
        return float(value)
    d1, d2 = UNIT_TO_DIM.get(from_unit), UNIT_TO_DIM.get(to_unit)
    if d1 is None or d2 is None:
        raise ValueError(f"알 수 없는 단위: {from_unit if d1 is None else to_unit}")
    if d1 != d2:
        raise ValueError(f"단위 불일치: {from_unit}({d1}) → {to_unit}({d2}) 변환 불가")
    return float(value) * UNIT_DIMENSIONS[d1][from_unit] / UNIT_DIMENSIONS[d2][to_unit]


def kw_to_kva(kw: float, power_factor: float) -> float:
    """피상전력 kVA = 유효전력 kW / 역률"""
    if not 0 < power_factor <= 1:
        raise ValueError("역률은 0 초과 1 이하여야 합니다.")
    if kw < 0:
        raise ValueError("전력은 음수일 수 없습니다.")
    return kw / power_factor


# ------------------------------------------------------------------ demand
@dataclass
class Load:
    name: str
    quantity: float
    unit_load: float
    group: str = ""


@dataclass
class CapacityResult:
    unit: str
    connected_load: float          # Σ 수량 × 단위부하
    by_group: dict[str, float]
    diversity_factor: float
    design_margin_pct: float
    new_demand: float              # 신규 수요 = connected × DF × (1+margin)
    existing_load: float           # 기존 사용량(피크)
    total_demand: float            # 기존 + 신규
    existing_capacity: float | None
    surplus: float | None          # 공급능력 − 총수요 (음수 = 부족)
    reserve_pct: float | None      # (공급능력 − 총수요)/총수요 × 100
    reserve_target_pct: float
    required_capacity: float       # 총수요 × (1+목표 예비율)
    expansion_needed: float | None # max(0, 필요용량 − 공급능력)
    status: str                    # 부족 / 예비율 미달 / 적정 / 판단불가
    kva: float | None = None       # 전력 only
    power_factor: float | None = None
    steps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _nn(v, name):
    if v is None:
        raise ValueError(f"{name}: 값이 누락되었습니다.")
    v = float(v)
    if v != v or v < 0:
        raise ValueError(f"{name}: 음수 또는 유효하지 않은 값입니다.")
    return v


def evaluate_capacity(loads: list[Load], unit: str, existing_capacity: float | None,
                      existing_load: float = 0.0, diversity_factor: float = 1.0,
                      design_margin_pct: float = 0.0, reserve_target_pct: float = 10.0,
                      power_factor: float | None = None) -> CapacityResult:
    if unit not in UNIT_TO_DIM:
        raise ValueError(f"알 수 없는 단위: {unit}")
    if not 0 < diversity_factor <= 1:
        raise ValueError("동시사용률은 0 초과 1 이하여야 합니다.")
    for v, n in [(design_margin_pct, "설계 여유율"), (reserve_target_pct, "목표 예비율")]:
        if not 0 <= v <= 100:
            raise ValueError(f"{n}은 0~100% 범위여야 합니다.")
    existing_load = _nn(existing_load or 0.0, "기존 사용량")
    cap = None if existing_capacity is None else _nn(existing_capacity, "기존 공급능력")

    by_group: dict[str, float] = {}
    connected = 0.0
    for ld in loads:
        q, u = _nn(ld.quantity, f"{ld.name} 수량"), _nn(ld.unit_load, f"{ld.name} 단위부하")
        connected += q * u
        by_group[ld.group or "기타"] = by_group.get(ld.group or "기타", 0.0) + q * u
    new_demand = connected * diversity_factor * (1 + design_margin_pct / 100)
    total = existing_load + new_demand
    required = total * (1 + reserve_target_pct / 100)
    warnings, steps = [], [
        f"연결부하 = Σ(수량×단위부하) = {connected:,.2f} {unit}",
        f"신규 수요 = {connected:,.2f} × {diversity_factor:.2f}(동시사용률) × (1+{design_margin_pct:.1f}%) = {new_demand:,.2f} {unit}",
        f"총 수요 = 기존 사용량 {existing_load:,.2f} + 신규 {new_demand:,.2f} = {total:,.2f} {unit}",
        f"필요 공급용량 = 총 수요 × (1+목표 예비율 {reserve_target_pct:.1f}%) = {required:,.2f} {unit}",
    ]
    if not loads:
        warnings.append("신규 부하가 입력되지 않았습니다.")
    if cap is None:
        surplus = reserve = expansion = None
        status = "판단불가"
        warnings.append("기존 공급능력이 입력되지 않아 부족 여부를 판단하지 않았습니다.")
    else:
        surplus = cap - total
        reserve = surplus / total * 100 if total > 0 else None
        expansion = max(0.0, required - cap)
        status = "부족" if surplus < 0 else ("예비율 미달" if expansion > 0 else "적정")
        steps.append(f"여유(부족) = 공급능력 {cap:,.2f} − 총 수요 {total:,.2f} = {surplus:,.2f} {unit}")
        steps.append(f"증설 필요량 = max(0, {required:,.2f} − {cap:,.2f}) = {expansion:,.2f} {unit}")
    kva = None
    if power_factor is not None:
        if UNIT_TO_DIM[unit] != "power":
            raise ValueError("역률은 전력(kW/MW) 검토에만 적용됩니다.")
        kva = kw_to_kva(convert(required, unit, "kW"), power_factor)
        steps.append(f"필요 수전용량(kVA) = {convert(required, unit, 'kW'):,.1f} kW / 역률 {power_factor:.2f} = {kva:,.1f} kVA")
    return CapacityResult(unit, connected, by_group, diversity_factor, design_margin_pct, new_demand,
                          existing_load, total, cap, surplus, reserve, reserve_target_pct, required,
                          expansion, status, kva, power_factor, steps, warnings)


# ------------------------------------------------------------------ equipment
def equipment_assessment(existing_capacity, required_capacity, install_year, design_life_years,
                         condition_score, capex, expected_savings, current_year: int) -> dict:
    """Owner-level replacement screening for a single equipment system."""
    gap = None
    if existing_capacity is not None and required_capacity is not None:
        gap = float(required_capacity) - float(existing_capacity)
    age = None if install_year is None else current_year - int(install_year)
    if age is not None and age < 0:
        raise ValueError("설치연도가 현재 연도보다 미래입니다.")
    life_ratio = (age / design_life_years) if (age is not None and design_life_years) else None
    reasons = []
    if gap is not None and gap > 0:
        reasons.append(f"용량 부족 {gap:,.1f}")
    state = ar.life_state(age, design_life_years if design_life_years else None)   # 전 화면 공통 규칙
    if state == ar.OVERDUE:
        reasons.append(f"내용연수 초과 ({age}/{design_life_years}년)")
    elif state == ar.NEAR:
        reasons.append(f"내용연수 임박 ({age}/{design_life_years}년)")
    if condition_score is not None and condition_score >= 4:
        reasons.append(f"상태 불량 ({condition_score}/5)")
    payback = None
    if capex is not None and expected_savings is not None:
        payback = float(capex) / float(expected_savings) if expected_savings > 0 else None
    if any(r.startswith(("용량 부족", "내용연수 초과", "상태 불량")) for r in reasons):
        need = "교체·증설 필요"
    elif reasons:
        need = "교체 계획 수립"
    elif gap is None and age is None and condition_score is None:
        need = "판단불가"
    else:
        need = "유지"
    return {"capacity_gap": gap, "age": age, "life_ratio": life_ratio, "simple_payback": payback,
            "need": need, "reasons": reasons}


# ------------------------------------------------------------------ design options
DESIGN_CRITERIA = {
    "s_capacity": ("설계 용량 적정성", 20), "s_configuration": ("설비 구성 적정성", 10),
    "s_efficiency": ("에너지 효율", 15), "s_maintainability": ("유지관리 편의성", 10),
    "s_supply_stability": ("설비 공급 안정성", 15), "s_expandability": ("증설 용이성", 10),
    "s_operational_risk": ("운영 리스크(5=낮음)", 20),
}


def design_option_score(scores: dict[str, int], weights: dict[str, float] | None = None) -> float:
    """Weighted technical score, 0–100 (1→0, 5→100)."""
    w = {k: (weights or {}).get(k, v[1]) for k, v in DESIGN_CRITERIA.items()}
    if any(x < 0 for x in w.values()) or sum(w.values()) == 0:
        raise ValueError("가중치가 올바르지 않습니다.")
    tot = 0.0
    for k, wk in w.items():
        s = scores.get(k)
        if s is None or not 1 <= s <= 5:
            raise ValueError(f"{DESIGN_CRITERIA[k][0]}: 1~5 점수가 필요합니다.")
        tot += (s - 1) / 4 * wk
    return round(tot / sum(w.values()) * 100, 1)


def simple_pv_cost(capex: float, annual_cost: float, years: int, rate: float) -> float:
    """개략 생애비용 PV = CAPEX + 연간비용 × 연금현가계수 (상세 LCC는 Phase 3)."""
    from services.investment_analyzer import annuity_factor
    return _nn(capex, "CAPEX") + _nn(annual_cost, "연간비용") * annuity_factor(rate, years)

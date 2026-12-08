"""CAPEX calculations (pure functions, no DB/UI dependency)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CapexResult:
    total: float
    by_category: dict[str, float]
    share_pct: dict[str, float]
    contingency_ratio_pct: float | None
    per_gfa: float | None          # 백만원 / m²
    per_gfa_krw: float | None      # 원 / m²
    formula: str = "총 CAPEX = Σ 공종별 투자비 (건축+기계+전기+소방+토목+생산설비+설계+감리+인허가+기타+예비비)"
    warnings: list[str] = field(default_factory=list)


def _check_amount(name: str, v) -> float:
    if v is None:
        raise ValueError(f"{name}: 금액이 누락되었습니다.")
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{name}: 숫자가 아닙니다 ({v!r}).")
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError(f"{name}: 유효하지 않은 숫자입니다.")
    if v < 0:
        raise ValueError(f"{name}: 음수 금액은 허용되지 않습니다.")
    return v


def calculate_capex(items: list[tuple[str, float]] | dict[str, float],
                    gfa_m2: float | None = None,
                    contingency_category: str = "예비비") -> CapexResult:
    """items: [(category, amount), ...]  amounts in 백만원. Same category is summed."""
    pairs = items.items() if isinstance(items, dict) else items
    by_cat: dict[str, float] = {}
    for cat, amt in pairs:
        by_cat[cat] = by_cat.get(cat, 0.0) + _check_amount(cat, amt)
    total = sum(by_cat.values())
    share = {k: (v / total * 100 if total else 0.0) for k, v in by_cat.items()}
    warnings = []
    if not by_cat:
        warnings.append("등록된 투자비 항목이 없습니다.")
    cont = None
    if total:
        base = total - by_cat.get(contingency_category, 0.0)
        cont = by_cat.get(contingency_category, 0.0) / base * 100 if base else None
        if contingency_category not in by_cat:
            warnings.append("예비비 항목이 없습니다. 투자 리스크 대비 예비비 반영 여부를 확인하세요.")
    per = per_krw = None
    if gfa_m2 is None or gfa_m2 == 0:
        warnings.append("연면적 정보가 없어 연면적당 투자비를 계산하지 않았습니다.")
    else:
        if gfa_m2 < 0:
            raise ValueError("연면적은 음수일 수 없습니다.")
        per = total / gfa_m2
        per_krw = per * 1_000_000
    return CapexResult(round(total, 6), by_cat, share, cont, per, per_krw, warnings=warnings)

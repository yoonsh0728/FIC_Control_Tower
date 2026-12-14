"""Investment outcomes: expected vs actual (Phase 7-3). Comparison only — no normalisation.

What is computed (simple arithmetic on stored values, labelled "보정 전"):
  예상 변화량 = expected − baseline · 실적 변화량 = actual − baseline · 달성률(%) = 실적 변화량 / 예상 변화량 × 100
  예상 대비 차이 = actual − expected
What is NOT computed in Phase 7 (status '미완성'):
  생산량 보정 (production normalisation), M&V 절감량 산정 (IPMVP 옵션 등), ESCO 성과 보증 정산.
  These need an approved verification standard first; until then adjusted values come only from a stated method.
"""
from __future__ import annotations

import pandas as pd

NOT_IMPLEMENTED = ["생산량 보정", "M&V 절감량 산정", "ESCO 성과 보증 정산"]


def _f(v):
    return None if v is None or (isinstance(v, float) and v != v) else float(v)


def compare_row(baseline, expected, actual) -> dict:
    b, e, a = _f(baseline), _f(expected), _f(actual)
    exp_chg = None if b is None or e is None else e - b
    act_chg = None if b is None or a is None else a - b
    rate = None if exp_chg in (None, 0) or act_chg is None else act_chg / exp_chg * 100
    return {"expected_change": exp_chg, "actual_change": act_chg, "achievement_pct": rate,
            "gap_vs_expected": None if a is None or e is None else a - e, "basis": "보정 전 (단순 비교)"}


def compare(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    rows = [dict(r) | compare_row(r["baseline_value"], r["expected_value"], r["actual_value"]) for r in df.to_dict("records")]
    return pd.DataFrame(rows)

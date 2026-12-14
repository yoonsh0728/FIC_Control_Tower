"""Common economic basis (Phase 7-2): one set of assumptions for every economics screen and for the AI engines.

* The basis is versioned and insert-only (database.economic_basis). `current()` returns the newest version,
  or the LCC engine defaults when none has been saved (labelled "기본값 (미설정)").
* Existing calculations are NOT changed. Each screen shows which basis it used, and `differences()` lists where a
  saved LCC study departs from the common basis.
* `cross_check()` re-runs the constant-cash-flow alternative comparison (investment_analyzer) through the LCC
  engine, so the two engines can be compared on the same inputs:
    - same years/rate, all escalation 0  → must equal investment_analyzer NPV (tested; proves the engines agree)
    - common basis (escalation, inflation) → the NPV the AI engines will use
  Mapping: energy cost → energy (escalates at energy rate), maintenance + other O&M → maintenance (maintenance
  rate), annual benefit → other benefit (inflation). This mapping is an assumption and is shown on screen.
"""
from __future__ import annotations

from dataclasses import asdict

import pandas as pd

from database import db
from services import investment_analyzer as ia
from services import lcc_calculator as L

FIELDS = ["analysis_years", "discount_rate", "inflation_rate", "energy_escalation", "maintenance_escalation", "basis"]
LABELS = {"analysis_years": "분석기간(년)", "discount_rate": "할인율", "inflation_rate": "물가상승률",
          "energy_escalation": "에너지 단가 상승률", "maintenance_escalation": "유지관리비 상승률", "basis": "금액 기준"}


def current(path=None) -> dict:
    """{'version': id | None, 'source': '설정' | '기본값 (미설정)', 'assumptions': L.Assumptions, 'row': dict | None}"""
    df = db.list_economic_basis(path)
    if df.empty:
        return {"version": None, "source": "기본값 (미설정)", "assumptions": L.Assumptions(), "row": None}
    r = df.iloc[0].to_dict()
    a = L.Assumptions(int(r["analysis_years"]), float(r["discount_rate"]), float(r["inflation_rate"]),
                      float(r["energy_escalation"]), float(r["maintenance_escalation"]), r["basis"])
    return {"version": int(r["id"]), "source": "설정", "assumptions": a, "row": r}


def label(cur: dict) -> str:
    a = cur["assumptions"]
    v = f"v{cur['version']}" if cur["version"] else "기본값(미설정)"
    return (f"공통 경제성 기준 {v} · {a.analysis_years}년 · 할인율 {a.discount_rate*100:.1f}% · 물가 {a.inflation_rate*100:.1f}% · "
            f"에너지 +{a.energy_escalation*100:.1f}% · 유지관리 +{a.maintenance_escalation*100:.1f}% · "
            f"{'명목' if a.basis == 'nominal' else '실질'}")


def differences(a: L.Assumptions, cur: dict) -> list[str]:
    """Human-readable list of where assumptions `a` differ from the common basis."""
    b = cur["assumptions"]
    out = []
    for f in FIELDS:
        x, y = getattr(a, f), getattr(b, f)
        if isinstance(x, float) or isinstance(y, float):
            if abs(float(x) - float(y)) > 1e-9:
                out.append(f"{LABELS[f]} {float(x)*100:.1f}% (공통 {float(y)*100:.1f}%)")
        elif x != y:
            out.append(f"{LABELS[f]} {x} (공통 {y})")
    return out


def to_lcc(alt: ia.AltInput) -> L.Alternative:
    return L.Alternative(alt.label, float(alt.initial_capex), energy_use=float(alt.annual_energy_cost) * L.WON_PER_MILLION,
                         energy_price=1.0, annual_maintenance=float(alt.annual_maintenance_cost) + float(alt.annual_other_opex),
                         energy_unit="원", annual_other_benefit=float(alt.annual_benefit))


def cross_check(alts: list[ia.AltInput], years: int, rate: float, baseline_label: str | None, cur: dict) -> pd.DataFrame:
    """Per alternative: screen NPV (constant flows), LCC engine NPV on the same terms, LCC engine NPV on the common basis."""
    if not alts:
        return pd.DataFrame()
    la = [to_lcc(x) for x in alts]
    same = L.compare(la, L.Assumptions(int(years), float(rate), 0.0, 0.0, 0.0, "nominal"), baseline_label)
    common = L.compare(la, cur["assumptions"], baseline_label)
    screen = {r["대안"]: (r.get("증분 NPV(기준대비)") if baseline_label else r["NPV"])
              for r in ia.compare(alts, int(years), float(rate), None, baseline_label)}
    rows = []
    for s, c in zip(same, common):
        if baseline_label and s.label == baseline_label:
            continue
        rows.append({"대안": s.label, "화면 NPV (일정 현금흐름)": screen[s.label], "LCC 엔진 NPV (같은 조건)": s.npv,
                     "일치": "일치" if abs(screen[s.label] - s.npv) < 0.01 else "불일치",
                     "공통 기준 NPV": c.npv, "공통 기준 IRR(%)": c.irr_pct,
                     "차이 (공통 − 화면)": c.npv - screen[s.label]})
    return pd.DataFrame(rows)


def as_dict(a: L.Assumptions) -> dict:
    return asdict(a)

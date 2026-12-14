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

import config
from database import db
from services import investment_analyzer as ia
from services import lcc_calculator as L

FIELDS = ["analysis_years", "discount_rate", "inflation_rate", "energy_escalation", "maintenance_escalation", "basis"]
LABELS = {"analysis_years": "분석기간(년)", "discount_rate": "할인율", "inflation_rate": "물가상승률",
          "energy_escalation": "에너지 단가 상승률", "maintenance_escalation": "유지관리비 상승률", "basis": "금액 기준"}


SCENARIOS = ["비관", "기준", "낙관"]


def defaults() -> L.Assumptions:
    """Policy defaults from config (decided 2026-12-14). Policy values are not hard-coded in this module."""
    d = config.ECON_DEFAULTS
    return L.Assumptions(int(d["analysis_years"]), float(d["discount_rate"]), float(d["inflation_rate"]),
                         float(d["energy_escalation"]), float(d["maintenance_escalation"]), d["basis"])


def _scenarios(base: float, low, high) -> dict:
    def ok(v):
        return v is not None and not (isinstance(v, float) and v != v)
    return {"비관": float(low) if ok(low) else base, "기준": base, "낙관": float(high) if ok(high) else base}


def _from_row(r: dict | None) -> dict:
    if r is None:
        a = defaults()
        d = config.ECON_DEFAULTS
        return {"version": None, "source": "기본값 (미설정)", "assumptions": a, "row": None,
                "scenarios": _scenarios(a.energy_escalation, d["energy_escalation_low"], d["energy_escalation_high"])}
    a = L.Assumptions(int(r["analysis_years"]), float(r["discount_rate"]), float(r["inflation_rate"]),
                      float(r["energy_escalation"]), float(r["maintenance_escalation"]), r["basis"])
    return {"version": int(r["id"]), "source": "설정", "assumptions": a, "row": r,
            "scenarios": _scenarios(a.energy_escalation, r.get("energy_escalation_low"), r.get("energy_escalation_high"))}


def current(path=None) -> dict:
    """{'version': id | None, 'source', 'assumptions': L.Assumptions, 'row', 'scenarios': {비관, 기준, 낙관}}.
    No saved version → config.ECON_DEFAULTS."""
    df = db.list_economic_basis(path)
    return _from_row(None if df.empty else df.iloc[0].to_dict())


def get_version(version_id, path=None) -> dict:
    """A specific saved version; None → config defaults."""
    if version_id is None:
        return _from_row(None)
    df = db.list_economic_basis(path)
    m = df[df["id"] == int(version_id)]
    if m.empty:
        raise KeyError(f"경제성 기준 v{version_id} 없음")
    return _from_row(m.iloc[0].to_dict())


def version_choices(path=None) -> list[tuple]:
    """[(None, '기본값'), (id, label) ...] oldest saved version first."""
    df = db.list_economic_basis(path).sort_values("id")
    out = [(None, "기본값 (config, 2026-12-14 결정)")]
    for r in df.itertuples():
        out.append((int(r.id), f"v{int(r.id)} · {r.effective_from} · {int(r.analysis_years)}년 · {float(r.discount_rate)*100:.1f}%"))
    return out


def scenario_assumptions(cur: dict) -> dict:
    """{'비관': Assumptions, '기준': ..., '낙관': ...}: only energy escalation changes."""
    from dataclasses import replace
    return {k: replace(cur["assumptions"], energy_escalation=cur["scenarios"][k]) for k in SCENARIOS}


def compare_versions(alts: list[L.Alternative], baseline_label: str | None, a_old: L.Assumptions,
                     a_new: L.Assumptions) -> pd.DataFrame:
    """Same alternatives under two bases: every metric is recomputed by the LCC engine (nothing scaled)."""
    if not alts:
        return pd.DataFrame()
    old = {r.label: r for r in L.compare(alts, a_old, baseline_label)}
    new = {r.label: r for r in L.compare(alts, a_new, baseline_label)}
    rows = []
    for lab in [x.label for x in alts]:
        if baseline_label and lab == baseline_label:
            continue
        o, n = old[lab], new[lab]
        rows.append({"대안": lab, "NPV (변경 전)": o.npv, "NPV (변경 후)": n.npv, "NPV 차이": n.npv - o.npv,
                     "IRR% (변경 전)": o.irr_pct, "IRR% (변경 후)": n.irr_pct,
                     "LCC (변경 전)": o.lcc, "LCC (변경 후)": n.lcc,
                     "단순 회수 (변경 전)": o.simple_payback, "단순 회수 (변경 후)": n.simple_payback,
                     "할인 회수 (변경 전)": o.discounted_payback, "할인 회수 (변경 후)": n.discounted_payback})
    return pd.DataFrame(rows)


def label(cur: dict) -> str:
    a = cur["assumptions"]
    v = f"v{cur['version']}" if cur["version"] else "기본값"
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


def scenario_table(alts: list[L.Alternative], baseline_label: str | None, cur: dict) -> pd.DataFrame:
    """NPV of each alternative under 비관 / 기준 / 낙관 energy escalation (everything else = common basis)."""
    if not alts:
        return pd.DataFrame()
    sc = scenario_assumptions(cur)
    res = {k: {r.label: r for r in L.compare(alts, a, baseline_label)} for k, a in sc.items()}
    rows = []
    for lab in [x.label for x in alts]:
        if baseline_label and lab == baseline_label:
            continue
        rows.append({"대안": lab, **{f"NPV {k} (에너지 +{cur['scenarios'][k]*100:.1f}%)": res[k][lab].npv for k in SCENARIOS},
                     **{f"IRR% {k}": res[k][lab].irr_pct for k in SCENARIOS}})
    return pd.DataFrame(rows)

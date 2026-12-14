"""Glue between DB rows and the LCC engine (no calculation logic here)."""
from __future__ import annotations

import pandas as pd

from database import db
from services import lcc_calculator as L

NONFIN = {"s_supply_stability": "공급 안정성", "s_production_risk": "생산중단 위험(5=낮음)", "s_maintainability": "유지관리 편의성",
          "s_availability": "설비 가용성", "s_expandability": "증설 용이성", "s_operational_risk": "운영 리스크(5=낮음)"}


def _f(v, d=0.0):
    return d if v is None or (isinstance(v, float) and v != v) else v


def assumptions_of(study: dict) -> L.Assumptions:
    return L.Assumptions(int(study["analysis_years"]), float(study["discount_rate"]), float(study["inflation_rate"]),
                         float(study["energy_escalation"]), float(study["maintenance_escalation"]), study["basis"])


def alternatives_of(rows: pd.DataFrame) -> list[L.Alternative]:
    return [L.Alternative(r.label, float(r.initial_capex), float(r.energy_use), float(r.energy_price), float(r.annual_maintenance),
                          r.energy_unit, float(_f(r.replacement_cost)),
                          None if pd.isna(r.replacement_interval) else int(r.replacement_interval),
                          float(_f(r.residual_value)), float(_f(r.annual_other_benefit))) for r in rows.itertuples()]


def analyze(study_id: int, assumptions: L.Assumptions | None = None) -> dict:
    """assumptions=None → the study's saved conditions; otherwise e.g. the common economic basis (Phase 7-4)."""
    study = db.list_lcc_studies().set_index("id").loc[study_id].to_dict()
    study["id"] = study_id
    rows = db.list_lcc_alternatives(study_id)
    a = assumptions if assumptions is not None else assumptions_of(study)
    alts = alternatives_of(rows)
    base = study.get("baseline_label") if study.get("baseline_label") in rows.label.tolist() else None
    results = L.compare(alts, a, base) if alts else []
    summary = pd.DataFrame([{
        "대안": r.label, "초기 투자비": r.pv_breakdown["초기 투자비"], "연간 에너지비(1년차 기준가)": r.annual_energy_cost,
        "연간 유지관리비": r.annual_maintenance, "분석기간 총비용(명목)": r.total_nominal_cost,
        "에너지비 PV": r.pv_breakdown["에너지비 PV"], "유지관리비 PV": r.pv_breakdown["유지관리비 PV"],
        "교체비 PV": r.pv_breakdown["교체비 PV"], "잔존가치 PV": r.pv_breakdown["잔존가치 PV"], "LCC": r.lcc,
        "NPV": r.npv, "IRR(%)": r.irr_pct, "ROI(%)": r.roi_pct, "단순 회수(년)": r.simple_payback, "할인 회수(년)": r.discounted_payback,
        "비고": " · ".join(r.notes)} for r in results])
    nonfin = rows.set_index("label")[list(NONFIN)].rename(columns=NONFIN) if len(rows) else pd.DataFrame()
    return dict(study=study, assumptions=a, rows=rows, alts=alts, results=results, summary=summary, baseline=base, nonfin=nonfin)

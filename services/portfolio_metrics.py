"""Portfolio-level KPI aggregation used by the Executive Dashboard."""
from __future__ import annotations

import pandas as pd

from services import project_calculator as pc


def project_controls(projects: pd.DataFrame) -> pd.DataFrame:
    """Add forecast / variance columns. Forecast only where a contract exists (no guessing)."""
    df = projects.copy()

    def fc(r):
        if pd.isna(r.contract_amount):
            return None
        return pc.forecast_final_cost(r.contract_amount, 0 if pd.isna(r.change_amount) else r.change_amount,
                                      0 if pd.isna(r.expected_additional) else r.expected_additional)
    df["forecast_final_cost"] = df.apply(fc, axis=1) if len(df) else []
    df["budget_variance"] = [None if (pd.isna(f) or pd.isna(b)) else pc.budget_variance(f, b)
                             for f, b in zip(df.forecast_final_cost, df.approved_budget)]
    df["budget_variance_pct"] = [None if (pd.isna(f) or pd.isna(b)) else pc.budget_variance_pct(f, b)
                                 for f, b in zip(df.forecast_final_cost, df.approved_budget)]
    df["schedule_variance"] = [None if (pd.isna(a) or pd.isna(p)) else pc.schedule_variance(a, p)
                               for a, p in zip(df.actual_progress, df.planned_progress)]
    return df


def summarize(projects: pd.DataFrame, risks: pd.DataFrame, energy: pd.DataFrame) -> dict:
    df = project_controls(projects)
    active = df[df.review_status == "집행중"]
    pipeline = df[df.review_status.isin(["구상", "검토중", "투자심의 대기"])]
    rs = [pc.risk_score(int(l), int(i)) for l, i in zip(risks.likelihood, risks.impact)] if len(risks) else []
    latest = energy[energy.year == energy.year.max()] if len(energy) else energy
    with_fc = df.dropna(subset=["forecast_final_cost", "approved_budget"])
    return {
        "total_capex": float(df.capex_total.sum()),
        "approved_budget": float(df.approved_budget.sum(skipna=True)),
        "actual_expenditure": float(df.actual_expenditure.sum(skipna=True)),
        "forecast_final_cost": float(df.forecast_final_cost.sum(skipna=True)) if len(df) else 0.0,
        "forecast_count": int(df.forecast_final_cost.notna().sum()) if len(df) else 0,
        "budget_variance": float(with_fc.forecast_final_cost.sum() - with_fc.approved_budget.sum()),
        "active_projects": len(active),
        "avg_progress": float(active.actual_progress.mean()) if active.actual_progress.notna().any() else None,
        "critical_risks": sum(1 for s in rs if s >= 15),
        "annual_energy_cost": float((latest.electricity_cost + latest.lng_cost + latest.water_cost).sum()) if len(latest) else 0.0,
        "energy_year": int(latest.year.max()) if len(latest) else None,
        "pipeline_capex": float(pipeline.capex_total.sum()),
        "pipeline_count": len(pipeline),
    }

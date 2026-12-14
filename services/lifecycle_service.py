"""Assemble Facility Lifecycle views (asset register = equipment_systems)."""
from __future__ import annotations

from datetime import date

import pandas as pd

from database import db
from services import asset_rules as ar
from services import lifecycle_calculator as lc


def assets(site_ids=None, current_year: int | None = None, path=None) -> pd.DataFrame:
    cy = current_year or date.today().year
    eq = db.list_equipment(path=path)
    if site_ids is not None:
        eq = eq[eq.site_id.isin(site_ids)]
    if eq.empty:
        return eq
    plans = db.list_replacement_plans(path).set_index("equipment_id")
    om = db.list_om_costs(path=path)
    om = om[om.equipment_id.notna()]
    last_om = om[om.year == om.year.max()].groupby("equipment_id").amount.sum() if len(om) else pd.Series(dtype=float)
    rows = []
    for r in eq.itertuples():
        p = plans.loc[r.id] if r.id in plans.index else None
        bad_year = ar.future_install(r.install_year, cy)      # stored before the input rule: flagged, not used for age
        a = lc.asset_lifecycle(None if bad_year else r.install_year, r.design_life_years, r.condition_score, cy,
                               criticality=None if p is None else p.criticality,
                               plan_year=None if p is None else p.planned_year,
                               plan_cost=None if p is None else p.estimated_cost,
                               replacement_cost=r.replacement_cost, strategy=None if p is None else p.strategy)
        om_amt = last_om.get(r.id)
        if om_amt is None and pd.notna(r.annual_maintenance_cost):
            om_amt = r.annual_maintenance_cost
        a.update(id=r.id, strategy=None if p is None else p.strategy, plan_status=None if p is None else p.status,
                 project_name=None if p is None else p.project_name, rationale=None if p is None else p.rationale,
                 annual_om=om_amt, om_ratio=lc.om_ratio(om_amt, a["cost"]), install_year_error=bad_year)
        rows.append(a)
    return eq.merge(pd.DataFrame(rows), on="id")


def energy(site_ids=None) -> pd.DataFrame:
    """Usage + cost per site-year with EUI, unit cost and YoY (values missing → None)."""
    u, c, s = db.list_energy_usage(), db.list_energy_costs(), db.list_sites()
    df = u.merge(c[["site_id", "year", "electricity_cost", "lng_cost", "water_cost"]], on=["site_id", "year"], how="outer")
    df = df.drop(columns=["site_name"], errors="ignore").merge(s[["id", "name", "gfa_m2"]], left_on="site_id", right_on="id", suffixes=("", "_s"))
    if site_ids is not None:
        df = df[df.site_id.isin(site_ids)]
    if df.empty:
        return df
    df = df.sort_values(["site_id", "year"]).reset_index(drop=True)
    df["total_cost"] = df[["electricity_cost", "lng_cost", "water_cost"]].sum(axis=1, min_count=1)
    df["eui"] = [lc.eui(a, b, g) for a, b, g in zip(df.electricity_mwh, df.lng_mwh, df.gfa_m2)]
    df["elec_unit"] = [lc.unit_cost_won_per_kwh(c_, m) for c_, m in zip(df.electricity_cost, df.electricity_mwh)]
    prev = df.groupby("site_id").shift(1)
    df["elec_yoy"] = [lc.yoy(a, b) if py == y - 1 else None for a, b, y, py in zip(df.electricity_mwh, prev.electricity_mwh, df.year, prev.year)]
    df["cost_yoy"] = [lc.yoy(a, b) if py == y - 1 else None for a, b, y, py in zip(df.total_cost, prev.total_cost, df.year, prev.year)]
    return df

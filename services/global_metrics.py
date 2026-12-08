"""Country / region comparison built only from stored data (no benchmarks or estimates)."""
from __future__ import annotations

import pandas as pd

import config
from database import db
from services import lifecycle_service as ls
from services.portfolio_metrics import project_controls


def country_table() -> pd.DataFrame:
    s = db.list_sites()
    if s.empty:
        return pd.DataFrame()
    P = db.list_projects()
    P = project_controls(P) if len(P) else P
    e = ls.energy()
    om = db.list_om_costs()
    ly_e = e[e.year == e.year.max()] if len(e) else e
    ly_om = om[om.year == om.year.max()] if len(om) else om
    rows = []
    for c, g in s.groupby("country"):
        ids = set(g.id)
        pp = P[P.site_id.isin(ids)] if len(P) else P
        ee = ly_e[ly_e.site_id.isin(ids)] if len(ly_e) else ly_e
        oo = ly_om[ly_om.site_id.isin(ids)] if len(ly_om) else ly_om
        gfa = g.gfa_m2.sum(min_count=1)
        capex = float(pp.capex_total.sum()) if len(pp) else 0.0
        en_cost = ee.total_cost.sum(min_count=1) if len(ee) else None
        rows.append(dict(
            country=c, region=config.REGION_MAP.get(c, "Others"), currency=config.COUNTRY_CURRENCY.get(c, "—"),
            sites=len(g), projects=len(pp), gfa_m2=gfa, capex=capex,
            approved=pp.approved_budget.sum(min_count=1) if len(pp) else None,
            forecast=pp.forecast_final_cost.sum(min_count=1) if len(pp) else None,
            energy_cost=en_cost, om_cost=oo.amount.sum(min_count=1) if len(oo) else None,
            energy_per_m2=None if pd.isna(en_cost) or en_cost is None or pd.isna(gfa) or not gfa else en_cost * 1e6 / gfa,
            avg_aging=g.aging_score.mean() if "aging_score" in g else None))
    return pd.DataFrame(rows).sort_values("capex", ascending=False)

"""Executive Dashboard data preparation (presentation-level aggregation only).

Uses existing calculation services; adds display classifications whose rules are
documented here and shown in the UI:

Project status
  - 준공                          → Completed
  - 구상 / 검토중 / 투자심의 대기 → Planning
  - 보류 / 반려                    → On Hold
  - 승인 / 집행중:
      공정 편차 ≤ -10%p                         → Delayed
      예산 편차 > 0  또는  공정 편차 < -5%p      → At Risk
      otherwise                                  → On Track
"""
from __future__ import annotations

import pandas as pd

import config
from database import db
from services import project_calculator as pc
from services.portfolio_metrics import project_controls

STATUS_ORDER = ["On Track", "At Risk", "Delayed", "On Hold", "Planning", "Completed"]
STATUS_COLORS = {"On Track": "#12805C", "At Risk": "#D08A2C", "Delayed": "#B42318", "On Hold": "#98A2B3",
                 "Planning": "#5B8DEF", "Completed": "#0E2547"}
STATUS_PILL = {"On Track": "ok", "At Risk": "risk", "Delayed": "late", "On Hold": "hold", "Planning": "plan", "Completed": "done"}


def classify(row) -> str:
    s = row.review_status
    if s == "준공":
        return "Completed"
    if s in ("구상", "검토중", "투자심의 대기"):
        return "Planning"
    if s in ("보류", "반려"):
        return "On Hold"
    sv, bv = row.schedule_variance, row.budget_variance
    if pd.notna(sv) and sv <= -10:
        return "Delayed"
    if (pd.notna(bv) and bv > 0) or (pd.notna(sv) and sv < -5):
        return "At Risk"
    return "On Track"


def load(country: str = "All", site_id: int | None = None) -> dict:
    sites, projects = db.list_sites(), db.list_projects()
    if country != "All":
        sites = sites[sites.country == country]
    if site_id:
        sites = sites[sites.id == site_id]
    projects = projects[projects.site_id.isin(sites.id)]
    ids = set(projects.id)
    ctl = project_controls(projects) if len(projects) else projects.assign(
        forecast_final_cost=[], budget_variance=[], budget_variance_pct=[], schedule_variance=[])
    ctl["status"] = [classify(r) for r in ctl.itertuples()] if len(ctl) else []
    sites = sites.assign(region=sites.country.map(config.REGION_MAP).fillna("Others"))
    risks = db.list_risks()
    risks = risks[risks.project_id.isin(ids)].copy()
    if len(risks):
        risks["score"] = [pc.risk_score(int(a), int(b)) for a, b in zip(risks.likelihood, risks.impact)]
        risks["level"] = risks.score.map(pc.risk_level)
    spend = db.list_monthly_expenditures()
    spend = spend[spend.project_id.isin(ids)]
    capex = db.list_capex_items()
    capex = capex[capex.project_id.isin(ids)]
    energy = db.list_energy_costs()
    energy = energy[energy.site_id.isin(sites.id)]
    plans = db.list_monthly_plans()
    plans = plans[plans.project_id.isin(ids)]
    decisions = db.list_decisions()
    decisions = decisions[decisions.project_id.isin(ids)]
    return dict(sites=sites, projects=ctl, risks=risks, spend=spend, capex=capex, energy=energy, plans=plans, decisions=decisions)


def recent_updates(limit: int = 8) -> pd.DataFrame:
    return db.query_df(f"""
        SELECT * FROM (
          SELECT updated_at AS ts, 'Site' AS kind, name AS item, CASE WHEN created_at=updated_at THEN '등록' ELSE '수정' END AS action, is_demo FROM sites
          UNION ALL
          SELECT p.updated_at, 'Project', p.name, CASE WHEN p.created_at=p.updated_at THEN '등록' ELSE '수정' END, p.is_demo FROM projects p
          UNION ALL
          SELECT c.created_at, 'CAPEX', p.name || ' · ' || k.name, '항목 추가', p.is_demo
            FROM capex_items c JOIN projects p ON p.id=c.project_id JOIN cost_categories k ON k.id=c.category_id
        ) ORDER BY ts DESC LIMIT {int(limit)}""")


def search(q: str) -> pd.DataFrame:
    q = (q or "").strip()
    if not q:
        return pd.DataFrame()
    like = f"%{q}%"
    return db.query_df("""
        SELECT 'Site' AS kind, id, name, country || ' · ' || COALESCE(city,'') AS detail FROM sites
         WHERE name LIKE ? OR country LIKE ? OR city LIKE ?
        UNION ALL
        SELECT 'Project', p.id, p.name, s.name || ' · ' || p.investment_type FROM projects p JOIN sites s ON s.id=p.site_id
         WHERE p.name LIKE ? OR p.investment_type LIKE ? OR s.name LIKE ?
        LIMIT 12""", [like] * 6)

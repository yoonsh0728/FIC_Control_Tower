"""Phase 8-2 data quality service: loads the stored data (read-only) and runs services/validation/quality.py.
Real data only (is_demo = 0) unless include_demo. Nothing is written."""
from __future__ import annotations

from datetime import date

import pandas as pd

import config
from database import db
from services import investment_policy as ip
from services.ai import analyst as an
from services.ai import sufficiency as suf
from services.validation import quality as q

SCOPE_REAL, SCOPE_DEMO = "실제 데이터 (is_demo = 0)", "DEMO 포함 (검증 지표 아님)"
SOURCES = ["equipment_systems (설비 대장)", "replacement_plans (중요도)", "om_costs (유지관리비)",
           "energy_usage (사업장 에너지 사용량)", "asset_events (고장·정지 이력)", "asset_readings (운영 측정)",
           "equipment_efficiency (효율 데이터)", "investment_policies (평가 상태 판정)"]


def _empty(df):
    return df.iloc[0:0]


def _assets(path) -> pd.DataFrame:
    """Equipment rows + annual_om, by the same rule as lifecycle_service.assets (latest O&M year in om_costs, else the
    register's annual maintenance cost). Lifecycle state is not needed here, and lifecycle_service.assets stops on an
    install year after the current year — a value this check must list, not fail on."""
    eq = db.list_equipment(path=path)
    if eq.empty:
        return eq
    om = db.list_om_costs(path=path)
    om = om[om.equipment_id.notna()]
    last = om[om.year == om.year.max()].groupby("equipment_id").amount.sum() if len(om) else pd.Series(dtype=float)
    eq = eq.copy()
    eq["annual_om"] = [last.get(i) if i in last.index else (None if pd.isna(m) else m)
                       for i, m in zip(eq.id, eq.annual_maintenance_cost)]
    return eq


def run(path=None, current_year: int | None = None, include_demo: bool = False, site_ids=None,
        thresholds: dict | None = None, today: str | None = None) -> dict:
    cy = current_year or date.today().year
    th = {**config.VALIDATION_DEFAULTS, **(thresholds or {})}
    policy = ip.current(path)
    min_years = policy["assumptions"].get("failure_cost_min_years", 3)
    A = _assets(path)
    if len(A):
        if not include_demo:
            A = A[A.is_demo == 0]
        if site_ids is not None:
            A = A[A.site_id.isin(site_ids)]
    if A is None or A.empty:
        A = pd.DataFrame(columns=["id", "site_id", "site_name", "type_name", "name"])
    ids = [int(x) for x in A.id]
    plans = db.list_replacement_plans(path)
    crit = plans.set_index("equipment_id").criticality.to_dict() if len(plans) else {}
    ev, rd = db.list_asset_events(path=path), db.list_asset_readings(path=path)
    ev = ev[ev.equipment_id.isin(ids)] if len(ev) else ev
    rd = rd[rd.equipment_id.isin(ids)] if len(rd) else rd
    eff = db.list_efficiency_specs(path)
    eff = eff[eff.equipment_id.isin(ids)] if len(eff) else eff
    om, en = db.list_om_costs(path=path), db.list_energy_usage(path=path)
    if not include_demo:
        om = om[om.is_demo == 0] if len(om) else om
        en = en[en.is_demo == 0] if len(en) else en
    if site_ids is not None:
        om = om[om.site_id.isin(site_ids)] if len(om) else om
        en = en[en.site_id.isin(site_ids)] if len(en) else en
    if len(om):                       # equipment-level rows only for assets in scope; site-level rows kept
        om = om[om.equipment_id.isna() | om.equipment_id.isin(ids)]

    recs = []
    for r in A.to_dict("records"):
        recs.append(dict(r, criticality=crit.get(r["id"])))
    per = q.completeness(recs)
    measured = q.measured_share(ev, rd, ids)
    hist = q.history(ev, rd, ids, min_years)
    sufr, stats = [], []
    for r in recs:
        e_, r_ = (ev[ev.equipment_id == r["id"]], rd[rd.equipment_id == r["id"]])
        s = suf.assess(r, r.get("criticality"), e_ if len(e_) else None, r_ if len(r_) else None)
        sufr.append(dict(id=r["id"], level=s["level"], needs=s["needs"]))
        st = an.evaluation_status(r, policy.get("economics_full_ratio"))
        stats.append(dict(id=r["id"], **st))
    sufdf = pd.DataFrame(sufr, columns=["id", "level", "needs"])
    statdf = pd.DataFrame(stats, columns=["id", "status", "missing"])
    rd_ = q.readiness(stats)
    yoy = q.yoy_changes(om, en, rd)
    overview = per[["id", "site_name", "type_name", "name", "pct"]].rename(columns={"pct": "completeness"})
    if len(overview):
        overview = (overview.merge(sufdf[["id", "level"]], on="id")
                    .merge(measured[["id", "pct", "flag"]].rename(columns={"pct": "measured_pct"}), on="id")
                    .merge(hist[["id", "years", "failure_applied"]], on="id")
                    .merge(statdf, on="id"))
        overview["measured_pct"] = q._none_nan(overview["measured_pct"])
    anom = q.anomalies(A, ev, rd, om, en, eff, cy, today or date.today().isoformat())
    return {
        "scope": SCOPE_DEMO if include_demo else SCOPE_REAL, "current_year": cy, "n_assets": len(ids),
        "thresholds": th, "min_years": min_years, "overview": overview,
        "completeness": per, "fields": q.field_rates(per), "by_site": q.completeness_by(per, "site_name"),
        "by_type": q.completeness_by(per, "type_name"), "measured": measured, "history": hist,
        "sufficiency": sufdf, "status": statdf,
        "anomalies": anom, "install_year_errors": int((anom.rule == q.R_FUTURE_INSTALL).sum()),
        "yoy": yoy, "yoy_flagged": q.flag_yoy(yoy, th.get("yoy_change_pct")),
        "readiness": rd_, "start": q.validation_start(rd_, th.get("min_ready_pct")),
        "r_full": policy.get("economics_full_ratio"), "sources": SOURCES, "engine_version": q.ENGINE_VERSION,
    }

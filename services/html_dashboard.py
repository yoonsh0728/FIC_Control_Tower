"""Single-file HTML dashboard export.

Collects results that FIC already calculates (portfolio summary, AI Investment Analyst E03, asset lifecycle,
budget comparison E04, approval inbox) into one JSON snapshot and writes it into a self-contained HTML file
(static/dashboard_template.html). The file opens by double-click, in Teams/SharePoint or any browser, with no
Streamlit, Python or internet connection.

Nothing is calculated here beyond what the existing services return, nothing is estimated, and nothing is written to
the database (E03/E04 run with save=False). The file also carries static/fic_engine.js, a JavaScript port of the
same engines (checked against Python by tests/test_html_engine.py), so a user can register assets inside the HTML
and see them calculated and ranked with the FIC results; those entries stay in the browser / saved file only.

    python -m services.html_dashboard                       # -> generated_reports/FIC_Dashboard_YYYYMMDD_HHMM.html
    python -m services.html_dashboard out.html --demo       # load DEMO data first if the DB is empty
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

import config
from database import db
from services import dashboard_data as dd
from services import economic_basis as eb
from services import investment_policy as ip
from services import lifecycle_service as ls
from services import portfolio_metrics as pm
from services import project_calculator as pc
from services.ai import analyst as an
from services.ai import budget_service as bsvc
from services.validation import backtest_service as btsvc
from services.validation import judgment_service as jsvc
from services.validation import quality_service as qsvc

TEMPLATE = config.BASE_DIR / "static" / "dashboard_template.html"
DATA_MARK = "/*__FIC_DATA__*/null"
ENGINE = config.BASE_DIR / "static" / "fic_engine.js"     # in-browser data entry: same formulas as the Python engines
ENGINE_MARK = "/*__FIC_ENGINE__*/"
SCHEMA_VERSION = 2


# ---------------------------------------------------------------- JSON helpers
def clean(v):
    """Make any value JSON-safe: NaN/NA → None, numpy/pandas scalars → Python, dataclasses → dict."""
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [clean(x) for x in v]
    if isinstance(v, pd.DataFrame):
        return records(v)
    if isinstance(v, (datetime, date, pd.Timestamp)):
        return v.isoformat()
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        try:
            v = v.item()
        except (ValueError, TypeError):
            pass
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else v
    if isinstance(v, (bool, int, str)):
        return v
    if hasattr(v, "__dataclass_fields__"):
        return {k: clean(getattr(v, k)) for k in v.__dataclass_fields__}
    return str(v)


def records(df: pd.DataFrame | None, cols: list[str] | None = None) -> list[dict]:
    if df is None or len(df) == 0:
        return []
    if cols:
        df = df[[c for c in cols if c in df.columns]]
    return [clean(r) for r in df.to_dict("records")]


# ---------------------------------------------------------------- sections
def _portfolio(path) -> dict:
    sites, projects = db.list_sites(path), db.list_projects(path)
    risks, energy = db.list_risks(path), db.list_energy_costs(path)
    if len(projects):
        ctl = pm.project_controls(projects)
        ctl["status"] = [dd.classify(r) for r in ctl.itertuples()]
        summary = pm.summarize(projects, risks, energy)
    else:
        ctl, summary = projects, None
    if len(risks):
        risks = risks.copy()
        risks["score"] = [pc.risk_score(int(a), int(b)) for a, b in zip(risks.likelihood, risks.impact)]
        risks["level"] = risks.score.map(pc.risk_level)
        risks = risks.sort_values("score", ascending=False)
    return {
        "summary": clean(summary),
        "sites": records(sites, ["id", "name", "country", "city", "industry", "facility_type", "status", "gfa_m2",
                                 "completion_year", "project_count"]),
        "projects": records(ctl, ["id", "name", "site_name", "investment_type", "review_status", "status", "priority",
                                  "capex_total", "approved_budget", "forecast_final_cost", "actual_expenditure",
                                  "budget_variance", "budget_variance_pct", "planned_progress", "actual_progress",
                                  "schedule_variance", "start_date", "end_date"]),
        "risks": records(risks, ["project_name", "site_name", "category", "title", "likelihood", "impact", "score",
                                 "level", "status", "owner"]),
        "energy": records(energy, ["site_name", "year", "electricity_cost", "lng_cost", "water_cost"]),
    }


def _assets(path, cy) -> list[dict]:
    a = ls.assets(current_year=cy, path=path)
    return records(a, ["id", "name", "site_name", "type_name", "install_year", "age", "design_life_years",
                       "remaining_life", "life_state", "condition_score", "criticality", "risk", "risk_level",
                       "strategy", "plan_year", "plan_status", "cost", "cost_source", "annual_energy_cost", "annual_om"])


ANALYSIS_KEYS = ["id", "name", "site_name", "type_name", "rank", "status", "missing", "sufficiency", "needs",
                 "life_state", "age", "design_life", "condition", "failures_per_year", "best", "npv", "irr_pct",
                 "simple_payback", "capex", "scenarios", "energy_saving_y1", "economics_score", "stability", "urgency",
                 "total", "scores", "alternatives", "notes", "skipped", "failure", "gain", "gain_source",
                 "gain_detail", "verdict", "cum_capex", "within_budget"]


def _basis(b: dict) -> dict:
    return {"version": b.get("version"), "source": b.get("source"), "label": eb.label(b),
            "assumptions": clean(b.get("assumptions")), "scenarios": clean(b.get("scenarios"))}


def _policy(p: dict) -> dict:
    return {"version": p.get("version"), "name": p.get("name"), "source": p.get("source"), "label": ip.label(p),
            "weights": clean(p.get("weights")), "weight_labels": dict(config.POLICY_WEIGHT_LABELS),
            "annual_budget": clean(p.get("annual_budget")), "efficiency_gain": clean(p.get("efficiency_gain")),
            "economics_full_ratio": clean(p.get("economics_full_ratio")), "assumptions": clean(p.get("assumptions"))}


def _approvals(path, names: dict) -> dict:
    recos = db.list_ai_recommendations(path=path)
    out = []
    for r in recos.to_dict("records") if len(recos) else []:
        try:
            ev = json.loads(r.get("evidence_json") or "{}")
        except (TypeError, ValueError):
            ev = {}
        ev = ev.get("values", {}) if isinstance(ev, dict) else {}
        ev = ev if isinstance(ev, dict) else {}
        eid = r.get("equipment_id")
        eid = None if eid is None or (isinstance(eid, float) and math.isnan(eid)) else int(eid)
        out.append(clean(dict(id=r["id"], title=r.get("title"), equipment_id=eid, equipment=names.get(eid),
                              status=r.get("status"), score=r.get("score"), confidence=r.get("confidence"),
                              decided_by=r.get("decided_by"), decided_at=r.get("decided_at"),
                              decision_note=r.get("decision_note"), created_at=r.get("created_at"),
                              best=ev.get("best_alternative"), npv=ev.get("npv"), capex=ev.get("capex"))))
    hist = db.list_investment_decisions(path=path)
    h = records(hist, ["id", "recommendation_id", "equipment_id", "from_status", "to_status", "decided_by", "note",
                       "budget_year", "plan_action", "created_at"])
    for x in h:
        x["equipment"] = names.get(x.get("equipment_id"))
    return {"recommendations": out, "history": h, "statuses": list(db.RECO_STATUSES)}


def _validation(path, cy, policy) -> dict:
    """Phase 8 'Validation (판단 검증)' results. Kinds are never merged: 실제 / 가상 (and 공개 사례 for backtests)."""
    q = qsvc.run(path=path, current_year=cy)                     # real data only (is_demo = 0), as on the screen
    quality = {"scope": q["scope"], "n_assets": q["n_assets"], "readiness": clean(q["readiness"]),
               "start": clean(q["start"]), "fields": records(q["fields"]), "thresholds": clean(q["thresholds"]),
               "anomalies": records(q["anomalies"]), "install_year_errors": q["install_year_errors"],
               "overview": records(q["overview"], ["name", "site_name", "completeness", "level", "measured_pct",
                                                   "years", "failure_applied", "status"])}
    judgment = []
    for kind in db.DATA_KINDS_ASSESS:
        c = jsvc.compare(path=path, data_kind=kind, current_year=cy, policy=policy)
        judgment.append(clean({"data_kind": kind, "virtual": c["virtual"], "n_assessments": c["n_assessments"],
                               "assessors": c["assessors"], "per_assessor": c["per_assessor"], "between": c["between"],
                               "rank_status": c["rank_status"], "n_disagreements": len(c["disagreements"]),
                               "reasons": records(c["reasons"])}))
    backtest = []
    for kind in db.BACKTEST_KINDS:
        e = btsvc.evaluate(kind, path=path)
        backtest.append(clean({"data_kind": kind, "virtual": e["virtual"], "rows": e["rows"], "summary": e["summary"]}))
    return {"quality": quality, "judgment": judgment, "backtest": backtest}


def build(path=None, current_year: int | None = None, basis: dict | None = None, policy: dict | None = None,
          note: str | None = None) -> dict:
    """Snapshot of current FIC results (JSON-safe dict). basis/policy override the saved ones (e.g. for a what-if
    export); the override is shown in the file."""
    cy = current_year or date.today().year
    res = bsvc.run(path=path, current_year=cy, basis=basis, policy=policy)
    ana = res["analysis"]
    rows = [{k: clean(r.get(k)) for k in ANALYSIS_KEYS} for r in ana["rows"]]
    names = {r["id"]: r["name"] for r in rows}
    comp = res["comparison"]
    budget = None
    if comp is not None:
        budget = clean({k: comp[k] for k in ("budget", "items", "excluded", "mandatory", "priority", "optimal",
                                              "added", "removed", "constraints")})
    assets = _assets(path, cy)
    for a in assets:
        names.setdefault(a["id"], a["name"])
    ready = sum(1 for r in rows if r["status"] == an.READY)
    return {
        "schema": SCHEMA_VERSION,
        "meta": {"title": config.APP_TITLE, "subtitle": config.APP_SUBTITLE, "disclaimer": config.DISCLAIMER,
                 "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "current_year": cy,
                 "money_unit": config.MONEY_UNIT, "currency": config.CURRENCY, "note": note,
                 "backend": "PostgreSQL" if (path is None and config.DATABASE_URL) or str(path or "").startswith("postgres") else "SQLite",
                 "status_labels": {"ready": an.READY}},
        "basis": _basis(ana["basis"]),
        "policy": _policy(ana["policy"]),
        "portfolio": _portfolio(path),
        "assets": assets,
        "analysis": {"rows": rows, "ready_count": ready, "total_count": len(rows)},
        "budget": {"comparison": budget, "reason": res["reason"]},
        "approvals": _approvals(path, names),
        "validation": _validation(path, cy, ana["policy"]),
    }


def render(snapshot: dict) -> str:
    html = TEMPLATE.read_text(encoding="utf-8")
    if DATA_MARK not in html:
        raise RuntimeError("dashboard template has no data mark")
    data = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    # "<" as \u003c: no text can close the <script> or open an HTML comment; stays valid JSON and JS
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    title = f"{snapshot['meta']['title']} · 결과 대시보드 ({snapshot['meta']['generated_at']})"
    html = html.replace("<title>FIC Control Tower</title>", f"<title>{_esc(title)}</title>", 1)
    engine = ENGINE.read_text(encoding="utf-8")
    if ENGINE_MARK not in html or "</script" in engine.lower() or "<!--" in engine:
        raise RuntimeError("dashboard template has no engine mark, or the engine cannot be inlined")
    html = html.replace(ENGINE_MARK, engine, 1)
    return html.replace(DATA_MARK, data, 1)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def export(out: str | Path | None = None, path=None, **kw) -> Path:
    snap = build(path=path, **kw)
    if out is None:
        config.REPORT_DIR.mkdir(parents=True, exist_ok=True)
        out = config.REPORT_DIR / f"FIC_Dashboard_{datetime.now():%Y%m%d_%H%M}.html"
    out = Path(out)
    out.write_text(render(snap), encoding="utf-8")
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    demo = "--demo" in argv
    argv = [a for a in argv if a != "--demo"]
    db.init_db()
    if demo:
        from database import seed_data
        seed_data.seed()
    p = export(argv[0] if argv else None)
    print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

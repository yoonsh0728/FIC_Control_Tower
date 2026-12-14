"""Export every table to CSV (UTF-8) for migration to PostgreSQL or another backend.

    python -m database.export_data [out_dir]

Tables are written in foreign-key order so they can be loaded with COPY in the same order.
"""
from __future__ import annotations

import sys
from pathlib import Path

from database import db

ORDER = ["industries", "facility_types", "cost_categories", "equipment_types", "sites", "projects", "capex_items",
         "investment_alternatives", "risks", "monthly_expenditures", "monthly_plans", "energy_costs", "energy_usage",
         "utility_reviews", "utility_loads", "equipment_systems", "design_reviews", "design_options", "lcc_studies",
         "lcc_alternatives", "contracts", "change_orders", "milestones", "decisions", "om_costs", "replacement_plans",
         "fx_rates", "app_settings", "economic_basis", "asset_events", "asset_readings", "investment_policies",
         "investment_outcomes", "ai_runs", "ai_recommendations", "audit_log", "equipment_efficiency",
         "investment_decisions", "data_imports", "expert_assessments", "judgment_reviews", "backtest_cases"]


def export(out_dir: Path, path=None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = set(db.list_tables(path))
    missing = existing - set(ORDER)
    if missing:
        raise RuntimeError(f"export ORDER 에 없는 테이블: {sorted(missing)}")
    files = []
    for t in ORDER:
        f = out_dir / f"{t}.csv"
        db.query_df(f"SELECT * FROM {t}", path=path).to_csv(f, index=False, encoding="utf-8")
        files.append(f)
    return files


def export_zip_bytes(path=None) -> bytes:
    """All tables as CSV files inside one ZIP (for download from the app)."""
    import io
    import tempfile
    import zipfile
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as td:
        files = export(Path(td), path)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i, f in enumerate(files, 1):
                z.write(f, f"{i:02d}_{f.name}")
    return buf.getvalue()


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "export")
    for f in export(out):
        print(f)

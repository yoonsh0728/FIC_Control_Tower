"""Excel export of owner reports (Phase 1: investment summary)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

import config


def export_investment_summary(projects: pd.DataFrame, capex: pd.DataFrame, out_dir: Path | None = None) -> Path:
    out_dir = Path(out_dir or config.REPORT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"investment_summary_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame({"항목": ["시스템", "단위", "주의"],
                      "내용": [config.APP_TITLE, config.MONEY_LABEL, config.DISCLAIMER]}).to_excel(xw, sheet_name="README", index=False)
        projects.to_excel(xw, sheet_name="Projects", index=False)
        capex.to_excel(xw, sheet_name="CAPEX_Items", index=False)
    return path

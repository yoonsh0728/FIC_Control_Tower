"""Owner report exports (Excel via openpyxl). All figures come from DB + calculation services."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import config

NAVY = PatternFill("solid", fgColor="0E2547")
LIGHT = PatternFill("solid", fgColor="EEF2F7")


def _style_sheet(ws, money_cols=(), pct_cols=(), widths=None):
    for c in ws[1]:
        c.fill, c.font = NAVY, Font(color="FFFFFF", bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    for i, col in enumerate(ws.iter_cols(min_row=1, max_row=1), 1):
        name = str(col[0].value or "")
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(name, max(12, min(40, len(name) * 2 + 4)))
        fmt = "#,##0.0" if name in money_cols else "0.0" if name in pct_cols else None
        if fmt:
            for cell in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                cell[0].number_format = fmt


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


def feasibility_text(an: dict) -> list[str]:
    """Rule-based narrative built strictly from computed results (no invented figures)."""
    st, a, s = an["study"], an["assumptions"], an["summary"]
    lines = [f"분석 대상: {st['title']} — 사업장 {st['site_name']}"
             + (f", 투자사업 {st['project_name']}" if st.get("project_name") else ""),
             f"분석 조건: {a.analysis_years}년, 할인율 {a.discount_rate*100:.1f}%, 물가상승률 {a.inflation_rate*100:.1f}%, "
             f"에너지 단가 상승률 {a.energy_escalation*100:.1f}%, 유지관리비 상승률 {a.maintenance_escalation*100:.1f}% ({'명목' if a.basis == 'nominal' else '실질'} 기준)"]
    if s.empty:
        return lines + ["등록된 대안이 없어 분석 결과가 없습니다."]
    best = s.loc[s.LCC.idxmin()]
    lines.append(f"최저 LCC 대안: {best['대안']} — LCC {best['LCC']:,.0f} {config.MONEY_UNIT}")
    if an["baseline"]:
        lines.append(f"기준 대안: {an['baseline']} (NPV·회수기간·ROI는 기준 대안 대비 증분)")
        for _, r in s[s["대안"] != an["baseline"]].iterrows():
            pb = "회수 불가" if pd.isna(r["단순 회수(년)"]) else f"{r['단순 회수(년)']:.1f}년"
            dpb = "분석기간 내 회수 불가" if pd.isna(r["할인 회수(년)"]) else f"{r['할인 회수(년)']:.1f}년"
            lines.append(f"· {r['대안']}: NPV {r['NPV']:+,.0f}, 단순 회수 {pb}, 할인 회수 {dpb}, ROI "
                         + ("—" if pd.isna(r["ROI(%)"]) else f"{r['ROI(%)']:.0f}%"))
    lines.append("본 결과는 입력된 가정에 따른 개략 경제성 분석이며, 공급 안정성·생산중단 위험 등 비재무 요소와 함께 투자심의에서 종합 판단해야 합니다.")
    return lines


def export_feasibility(an: dict, sensitivity: pd.DataFrame | None = None, out_dir: Path | None = None) -> Path:
    out_dir = Path(out_dir or config.REPORT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    st = an["study"]
    path = out_dir / f"feasibility_study_{st['id']}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    a = an["assumptions"]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame({"투자 타당성 검토서 (LCC 기반)": feasibility_text(an)
                      + ["", f"작성: {config.APP_TITLE} · {datetime.now():%Y-%m-%d %H:%M}", f"금액 단위: {config.MONEY_LABEL}",
                         "DEMO 데이터 포함" if st.get("is_demo") else "사용자 입력 데이터", config.DISCLAIMER]}
                     ).to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame({"가정": ["분석기간(년)", "할인율", "물가상승률", "에너지 단가 상승률", "유지관리비 상승률", "기준", "기준 대안"],
                      "값": [a.analysis_years, a.discount_rate, a.inflation_rate, a.energy_escalation, a.maintenance_escalation,
                            a.basis, an["baseline"] or "없음"]}).to_excel(xw, sheet_name="Assumptions", index=False)
        an["rows"].drop(columns=["id", "study_id"]).to_excel(xw, sheet_name="Inputs", index=False)
        an["summary"].to_excel(xw, sheet_name="Results", index=False)
        for r in an["results"]:
            name = ("CF_" + r.label.split(":")[0])[:28]
            r.flows.round(3).to_excel(xw, sheet_name=name, index=False)
        if len(an["nonfin"]):
            an["nonfin"].reset_index().to_excel(xw, sheet_name="Non-financial", index=False)
        if sensitivity is not None and len(sensitivity):
            sensitivity.to_excel(xw, sheet_name="Sensitivity", index=False)
        money = set(an["summary"].columns) - {"대안", "비고", "ROI(%)", "단순 회수(년)", "할인 회수(년)"}
        for ws in xw.book.worksheets:
            _style_sheet(ws, money_cols=money | {"capex", "energy", "maintenance", "replacement", "residual", "total_cost",
                                                 "pv_cost", "cum_cost", "cum_pv_cost", "net_saving", "pv_net_saving", "cum_pv_net",
                                                 "하향", "기준", "상향", "범위"},
                         pct_cols={"ROI(%)", "단순 회수(년)", "할인 회수(년)"}, widths={"투자 타당성 검토서 (LCC 기반)": 120})
    return path

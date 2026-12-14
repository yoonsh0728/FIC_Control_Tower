"""Owner report exports (Excel via openpyxl). All figures come from DB + calculation services."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

import config



def _style_sheet(ws, money_cols=(), pct_cols=(), widths=None):
    # imported here so screens without Excel export still work where openpyxl is unavailable (browser build)
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    NAVY = PatternFill("solid", fgColor="0E2547")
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
        lines.append(f"기준 대안: {an['baseline']} (NPV·IRR·회수기간·ROI는 기준 대안 대비 증분)")
        for _, r in s[s["대안"] != an["baseline"]].iterrows():
            pb = "회수 불가" if pd.isna(r["단순 회수(년)"]) else f"{r['단순 회수(년)']:.1f}년"
            dpb = "분석기간 내 회수 불가" if pd.isna(r["할인 회수(년)"]) else f"{r['할인 회수(년)']:.1f}년"
            irr = "산정 불가" if pd.isna(r.get("IRR(%)")) else f"{r['IRR(%)']:.1f}%"
            lines.append(f"· {r['대안']}: NPV {r['NPV']:+,.0f}, IRR {irr}, 단순 회수 {pb}, 할인 회수 {dpb}, ROI "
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
        money = set(an["summary"].columns) - {"대안", "비고", "IRR(%)", "ROI(%)", "단순 회수(년)", "할인 회수(년)"}
        for ws in xw.book.worksheets:
            _style_sheet(ws, money_cols=money | {"capex", "energy", "maintenance", "replacement", "residual", "total_cost",
                                                 "pv_cost", "cum_cost", "cum_pv_cost", "net_saving", "pv_net_saving", "cum_pv_net",
                                                 "하향", "기준", "상향", "범위"},
                         pct_cols={"IRR(%)", "ROI(%)", "단순 회수(년)", "할인 회수(년)"}, widths={"투자 타당성 검토서 (LCC 기반)": 120})
    return path


# ------------------------------------------------------------------ Phase 4: monthly report
def monthly_text(b: dict) -> list[str]:
    """Rule-based monthly status narrative for one project (only computed / entered values)."""
    p, e, c = b["project"], b["evm"], b["change_summary"]
    L = [f"{p['name']} ({p['site_name']}) — 상태 {p['review_status']}"]
    if pd.notna(p.get("approved_budget")):
        L.append(f"승인예산 {p['approved_budget']:,.0f}, 예상 준공금액 "
                 + ("미산정(계약 전)" if pd.isna(p.get("forecast_final_cost")) else
                    f"{p['forecast_final_cost']:,.0f} (편차 {p['budget_variance']:+,.0f}, {p['budget_variance_pct']:+.1f}%)"))
    if e:
        L.append(f"EVM 기준월 {e.as_of}: PV {e.pv:,.0f} · EV {e.ev:,.0f} · AC {e.ac:,.0f} · "
                 f"CPI {'—' if e.cpi is None else f'{e.cpi:.2f}'} · SPI {'—' if e.spi is None else f'{e.spi:.2f}'}")
        if e.spi is not None and e.spi < 0.9:
            L.append("일정: SPI 0.90 미만 — 공정 만회 대책 필요")
        if e.cpi is not None and e.cpi < 0.95:
            L.append("비용: CPI 0.95 미만 — 원가 초과 추세")
    else:
        L.append(f"EVM 산정 불가: {b['evm_error']}")
    if c["count"]:
        L.append(f"설계변경: 승인 {c['approved']:+,.0f} ({c['approved_days']:+d}일), 미결 {c['pending_count']}건 {c['pending']:+,.0f}")
    ms = b["milestones"]
    if len(ms):
        late = ms[ms.status.isin(["지연 예상", "기한 경과"])]
        for _, r in late.iterrows():
            L.append(f"마일스톤 지연: {r['name']} (계획 {r['planned_date']}, {int(r['delay_days'])}일)")
    rk = b["risks"]
    if len(rk):
        crit = rk[(rk.score >= 15) & (rk.status != "Closed")]
        L.append(f"리스크: Open {int((rk.status != 'Closed').sum())}건, Critical {len(crit)}건")
    dec = b["decisions"]
    if len(dec):
        pend = dec[dec.status == "대기"]
        for _, r in pend.iterrows():
            L.append(f"의사결정 요청: {r['title']} (기한 {r['due_date'] or '미정'})")
    for _, _, msg in b["checks"]:
        L.append(f"데이터 정합성 확인 필요: {msg}")
    return L


def export_monthly_report(bundles: list[dict], month: str, out_dir: Path | None = None) -> Path:
    out_dir = Path(out_dir or config.REPORT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"monthly_report_{month}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    summ, evm_rows, ms, co, rk, dc, txt = [], [], [], [], [], [], []
    for b in bundles:
        p, e = b["project"], b["evm"]
        tag = "DEMO" if p["is_demo"] else "USER"
        summ.append({"구분": tag, "투자사업": p["name"], "사업장": p["site_name"], "상태": p["review_status"],
                     "승인예산": p["approved_budget"], "계약금액": p["contract_amount"], "계약변경": p["change_amount"],
                     "예상추가": p["expected_additional"], "예상준공": p["forecast_final_cost"], "예산편차": p["budget_variance"],
                     "예산편차(%)": p["budget_variance_pct"], "집행액": p["actual_expenditure"],
                     "계획공정(%)": p["planned_progress"], "실적공정(%)": p["actual_progress"],
                     "미결변경": b["change_summary"]["pending"], "잠재준공": b["exposure"]})
        if e:
            evm_rows.append({"투자사업": p["name"], "기준월": e.as_of, "BAC": e.bac, "PV": e.pv, "EV": e.ev, "AC": e.ac, "CV": e.cv,
                             "SV": e.sv, "CPI": e.cpi, "SPI": e.spi, "EAC(CPI)": e.eac, "VAC": e.vac, "TCPI": e.tcpi,
                             "비고": " / ".join(e.notes)})
        for d, rows, cols in [(b["milestones"], ms, ["name", "gate", "planned_date", "forecast_date", "actual_date", "status", "delay_days"]),
                              (b["changes"], co, ["title", "reason", "amount", "schedule_days", "status", "requested_date", "decided_date", "rationale"]),
                              (b["risks"], rk, ["category", "title", "likelihood", "impact", "score", "level", "owner", "status", "mitigation"]),
                              (b["decisions"], dc, ["title", "category", "requested_by", "due_date", "status", "decided_date", "decision"])]:
            if len(d):
                rows.append(d[[c for c in cols if c in d.columns]].assign(투자사업=p["name"]))
        txt += monthly_text(b) + [""]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame({"항목": ["보고서", "기준월", "작성", "단위", "산식", "주의"],
                      "내용": [f"{config.APP_TITLE} 월간 프로젝트 보고서", month, f"{datetime.now():%Y-%m-%d %H:%M}", config.MONEY_LABEL,
                             "예상준공=계약+변경+예상추가 · EV=실적공정률×BAC · CPI=EV/AC · SPI=EV/PV · EAC=BAC/CPI · 잠재준공=예상준공+미결변경",
                             config.DISCLAIMER]}).to_excel(xw, sheet_name="Cover", index=False)
        pd.DataFrame({"월간 요약": txt}).to_excel(xw, sheet_name="Narrative", index=False)
        pd.DataFrame(summ).to_excel(xw, sheet_name="Cost", index=False)
        pd.DataFrame(evm_rows).to_excel(xw, sheet_name="EVM", index=False)
        for name, rows in [("Milestones", ms), ("Changes", co), ("Risks", rk), ("Decisions", dc)]:
            (pd.concat(rows) if rows else pd.DataFrame({"내용": ["데이터 없음"]})).to_excel(xw, sheet_name=name, index=False)
        money = {"승인예산", "계약금액", "계약변경", "예상추가", "예상준공", "예산편차", "집행액", "미결변경", "잠재준공",
                 "BAC", "PV", "EV", "AC", "CV", "SV", "EAC(CPI)", "VAC", "amount"}
        for ws in xw.book.worksheets:
            _style_sheet(ws, money_cols=money, pct_cols={"예산편차(%)", "계획공정(%)", "실적공정(%)"},
                         widths={"월간 요약": 110, "내용": 90, "투자사업": 30})
            if ws.title == "EVM":
                for row in ws.iter_rows(min_row=2):
                    for cell in row[8:10] + row[12:13]:
                        cell.number_format = "0.00"
    return path

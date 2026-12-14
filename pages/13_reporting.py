"""Reporting (보고서) — one place that lists the reports FIC already produces and where each is generated.

Display only: the Excel exports are the existing report_generator functions, unchanged.
"""
import pandas as pd
import streamlit as st

from components.sidebar import card_header, page_header, section, setup_page
from database import db
from services import report_generator
from services.portfolio_metrics import project_controls

setup_page("Reporting")
page_header("Reporting", "FIC에서 만들 수 있는 보고서와 생성 위치를 한곳에 모았습니다. 모든 보고서는 입력·계산된 값만 사용합니다", ko="보고서")

REPORTS = [
    ("투자사업 요약 (Excel)", "투자사업 목록 · CAPEX 항목", "이 화면 / Investment Management › Projects", "pages/03_investment_planning.py"),
    ("월간 사업 보고서 (Excel)", "원가·EVM·일정·변경·리스크·의사결정", "Project Management › Monthly Report", "pages/05_project_management.py"),
    ("투자 타당성 보고서 (Excel)", "LCC·NPV·IRR·민감도", "Economic Analysis › Results", "pages/10_economic_analysis.py"),
    ("AI 투자분석 근거 (화면)", "우선순위·근거 상세·예산 비교", "AI Investment › Evidence", "pages/07_ai_investment_analyst.py"),
    ("판단 검증 결과 (화면)", "데이터 품질·담당자 비교·Backtest", "Validation", "pages/09_validation.py"),
]
section("Report Catalog", "보고서 종류 · 내용 · 생성 위치")
st.dataframe(pd.DataFrame([{"보고서": r, "내용": c, "생성 위치": w} for r, c, w, _ in REPORTS]), hide_index=True, use_container_width=True)
cols = st.columns(len(REPORTS))
for col, (r, _, _, p) in zip(cols, REPORTS):
    col.page_link(p, label=r.split(" (")[0], icon=":material/arrow_forward:")

section("Quick Export", "바로 내려받기")
with st.container(key="card_rep_inv"):
    projects = db.list_projects()
    card_header("투자사업 요약 (Excel)", f"투자사업 {len(projects)}건")
    if projects.empty:
        st.markdown('<div class="empty">등록된 투자사업이 없습니다. Investment Management에서 먼저 등록하세요.</div>', unsafe_allow_html=True)
    elif st.button("Excel 만들기", key="rep_inv_make", type="primary"):
        p = report_generator.export_investment_summary(project_controls(projects), db.list_capex_items())
        st.download_button("다운로드", p.read_bytes(), file_name=p.name, key="rep_inv_dl")
st.markdown('<div class="note">HTML 결과 대시보드(단일 파일) 내보내기는 별도 작업으로 준비 중이며, 반영되면 이 화면에 추가됩니다.</div>',
            unsafe_allow_html=True)

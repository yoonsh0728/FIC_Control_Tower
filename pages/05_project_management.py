import streamlit as st

from components.tables import numfmt

from components.sidebar import page_header, setup_page
from database import db

setup_page("Project Management")
page_header("Project Management", "Phase 4 개발 예정", "MODULE 05")
st.info("이 모듈은 **Phase 4** 에서 구현됩니다: 발주·입찰·계약, 기성·지급, 설계변경 투자비 영향, 일정·마일스톤, 리스크, 월간 보고서")
st.caption("Phase 1 에서는 공통 데이터(사업장·투자사업·CAPEX)만 연결되어 있습니다. 아직 구현되지 않은 기능은 화면에 표시하지 않습니다.")
from components.sidebar import section
section("Registered Project Risks", "조회 전용 (Phase 4에서 관리 기능 구현)")
r = db.list_risks()
if len(r):
    r["Risk Score"] = r.likelihood * r.impact
    st.dataframe(r[["site_name", "project_name", "category", "title", "likelihood", "impact", "Risk Score", "owner", "status"]],
                 hide_index=True, use_container_width=True, column_config=numfmt())

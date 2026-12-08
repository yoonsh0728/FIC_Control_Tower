import streamlit as st

from components.sidebar import page_header, setup_page
from database import db

setup_page("Facility Lifecycle")
page_header("Facility Lifecycle", "Phase 5 개발 예정", "MODULE 06")
st.info("이 모듈은 **Phase 5** 에서 구현됩니다: 설비 자산관리, 운영·유지관리비, 에너지 관리, 교체계획 및 장기 투자계획")
st.caption("Phase 1 에서는 공통 데이터(사업장·투자사업·CAPEX)만 연결되어 있습니다. 아직 구현되지 않은 기능은 화면에 표시하지 않습니다.")

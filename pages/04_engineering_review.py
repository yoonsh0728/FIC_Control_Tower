import streamlit as st

from components.sidebar import page_header, setup_page
from database import db

setup_page("Engineering Review")
page_header("Engineering Review", "Phase 2 개발 예정", "MODULE 04")
st.info("이 모듈은 **Phase 2** 에서 구현됩니다: 유틸리티 수요·공급능력 비교, 설비 용량 개략 계산, 설계 대안 검토(적정/조건부 적정/보완/재검토)")
st.caption("Phase 1 에서는 공통 데이터(사업장·투자사업·CAPEX)만 연결되어 있습니다. 아직 구현되지 않은 기능은 화면에 표시하지 않습니다.")

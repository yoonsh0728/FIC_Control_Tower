"""Economic Analysis (경제성 분석) — one menu for the existing LCC / NPV / IRR screen (components/lcc_view).

Display only: the same LCC studies, calculations and inputs as Investment Management and Facility Lifecycle.
"""
import streamlit as st

from components import lcc_view
from components.sidebar import page_header, setup_page

setup_page("Economic Analysis")
page_header("Economic Analysis", "설비·투자사업별 대안의 LCC, NPV, IRR, 회수기간을 공통 경제성 기준으로 비교합니다", ko="경제성 분석")
if st.session_state.get("flash"):
    st.success(st.session_state.pop("flash"))
lcc_view.render("ea_lcc")

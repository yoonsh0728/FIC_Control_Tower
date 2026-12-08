import streamlit as st

from components import lcc_view
from components.sidebar import page_header, setup_page

setup_page("Facility Lifecycle")
page_header("Facility Lifecycle", "준공 이후 장기 운영비와 설비 교체 의사결정 · Lifecycle Investment (LCC)", "MODULE 06")
st.markdown('<div class="note">Lifecycle Investment(LCC 기반 유지·교체·고효율·시스템 개선 비교)는 Phase 3에서 제공됩니다. '
            '자산관리, 운영·유지관리비, 에너지 관리, 장기 교체계획은 Phase 5에서 구현됩니다.</div>', unsafe_allow_html=True)
lcc_view.render("fl_lcc")

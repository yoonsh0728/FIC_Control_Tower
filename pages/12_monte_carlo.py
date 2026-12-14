"""Monte Carlo (몬테카를로) — menu reserved; no simulation logic exists yet (design/function separated)."""
import streamlit as st

from components.sidebar import empty_state, page_header, section, setup_page
from services import economic_basis as eb

setup_page("Monte Carlo")
page_header("Monte Carlo", "불확실한 가정(에너지 단가, 할인율, 투자비)을 확률분포로 두고 NPV 분포를 추정하는 화면입니다", ko="몬테카를로")
empty_state("준비중 · 계산 로직 미구현",
            "FIC에는 아직 확률 시뮬레이션 계산이 없습니다. 변수별 분포(범위·형태)와 반복 횟수 같은 계산 방식을 먼저 승인받은 뒤 "
            "이 화면에 결과(NPV 분포, 손실 확률, P10·P50·P90)를 제공합니다. 그 전까지 임의의 분포나 결과를 표시하지 않습니다.")
section("지금 사용할 수 있는 불확실성 분석", "기존 계산 · 결정론적")
cur = eb.current()
st.markdown(f'<div class="note">에너지가격 시나리오: 비관 {cur["scenarios"]["비관"]*100:.1f}% · 기준 {cur["scenarios"]["기준"]*100:.1f}% · '
            f'낙관 {cur["scenarios"]["낙관"]*100:.1f}% / 년 · 변수별 민감도(Tornado)는 Scenario Analysis (시나리오 분석)에서 볼 수 있습니다.</div>',
            unsafe_allow_html=True)
st.page_link("pages/11_scenario_analysis.py", label="Scenario Analysis (시나리오 분석) 열기", icon=":material/trending_up:")

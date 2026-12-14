"""Module 08 · Settings (공통 설정) — Phase 7-4.
One place for the values every economics screen and the AI engines share: economic basis (with energy-price
scenarios), investment policy (weights, budget, high-efficiency gain), equipment efficiency data, and a
before/after comparison when any of them changes."""
import streamlit as st

from components import basis_view, import_view, policy_view
from components.sidebar import page_header, setup_page

setup_page("Settings")
page_header("Settings", "모든 경제성 분석과 AI 투자분석이 함께 쓰는 기준과 정책을 한 곳에서 관리합니다", "MODULE 08", ko="공통 설정")
_flash = st.empty()
if msg := st.session_state.pop("flash", None):
    _flash.success(msg)
t_basis, t_policy, t_eff, t_cmp, t_imp = st.tabs(["Economic Basis (공통 경제성 기준)", "Investment Policy (투자 정책)",
                                                  "Efficiency Data (설비 효율 데이터)", "Version Compare (기준 변경 전후 비교)",
                                                  "Data Import (실제 데이터 가져오기)"])
with t_basis:
    basis_view.render("st_basis")
with t_policy:
    policy_view.policy("st_policy")
with t_eff:
    policy_view.efficiency("st_eff")
with t_cmp:
    policy_view.compare("st_cmp")
with t_imp:
    import_view.render("st_imp")

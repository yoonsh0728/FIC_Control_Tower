"""Notices for stored values that the current input rules would refuse (decision 2026-12-14, A)."""
import streamlit as st

from services import asset_rules as ar


def install_year_warning(names) -> None:
    """Rows saved before the install-year rule (or restored from a backup) with a year after this year."""
    names = [str(n) for n in names]
    if not names:
        return
    shown = ", ".join(names[:5]) + (f" 외 {len(names) - 5}개" if len(names) > 5 else "")
    st.warning(f"설치연도가 현재 연도보다 늦은 설비 {len(names)}개({shown})는 사용연수·교체 시기 계산에서 제외했습니다. "
               "저장된 값은 그대로 두었으니 설비 정보에서 고쳐 주세요. 전체 목록: Validation (판단 검증) › Anomalies (이상값). "
               f"[{ar.INSTALL_YEAR_ISSUE}]")

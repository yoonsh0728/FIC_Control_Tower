"""AI Assistant panel (Phase 6). Answers come only from the FIC fact sheet; works as a no-op when AI is off."""
from __future__ import annotations

import json

import streamlit as st

from components.sidebar import card_header
from services import ai_assistant as ai

PRESETS = {"경영진 요약 보고": "executive", "리스크 우선순위": "risk", "월간 보고 코멘트 (선택 프로젝트)": "monthly"}


def render(key: str, project_id: int | None = None, title: str = "AI Assistant"):
    ok, why = ai.available()
    with st.container(key=f"card_ai_{key}"):
        card_header(title, "Claude · DB 데이터만 근거로 답변 (추정 수치 생성 금지)")
        if not ok:
            st.markdown(f'<div class="empty">AI 기능 꺼짐 — {why}</div>', unsafe_allow_html=True)
            return
        c1, c2 = st.columns([1, 2.2], vertical_alignment="bottom")
        preset = c1.selectbox("보고서 유형", ["직접 질문"] + list(PRESETS), key=f"{key}_preset")
        q = c2.text_input("질문", key=f"{key}_q", placeholder="예: 예산 초과 위험이 가장 큰 사업과 원인은?",
                          disabled=preset != "직접 질문")
        run = st.button("AI 분석 실행", key=f"{key}_run", type="primary")
        ctx = ai.build_context(project_id)
        with st.expander("AI에 전달되는 데이터 (fact sheet)"):
            st.caption(f"프로젝트 {len(ctx['projects'])} · 리스크 {len(ctx['risks'])} · 대기 안건 {len(ctx['pending_decisions'])} · "
                       f"설비 {len(ctx['assets'])} · 국가 {len(ctx['countries'])}")
            st.code(json.dumps(ctx, ensure_ascii=False, indent=1, default=str)[:6000], language="json")
        if run:
            question = ai.TASKS[PRESETS[preset]] if preset != "직접 질문" else (q or "").strip()
            if not question:
                st.warning("질문을 입력하세요.")
                return
            try:
                text = st.write_stream(ai.stream_answer(question, ctx))
                st.session_state[f"{key}_last"] = text
            except RuntimeError as e:
                st.error(str(e))
            st.caption("AI 답변은 검토용 초안입니다. 수치는 위 fact sheet 와 대조하세요.")

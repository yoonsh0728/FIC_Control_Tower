"""Economic Basis (공통 경제성 기준) screen — Phase 7-2. Versions are insert-only."""
from __future__ import annotations

from datetime import date

import streamlit as st

from components.kpi_cards import kpi_row
from components.sidebar import section
from database import db
from services import economic_basis as eb


def render(key: str):
    cur = eb.current()
    a = cur["assumptions"]
    st.markdown('<div class="note">모든 경제성 분석과 AI 투자분석이 함께 쓰는 전사 공통 기준입니다. 변경하면 <b>새 버전</b>이 추가되고 '
                '이전 버전은 그대로 남습니다. 이미 저장된 LCC 분석 건의 조건은 자동으로 바뀌지 않으며, 차이만 표시됩니다.</div>',
                unsafe_allow_html=True)
    kpi_row([
        {"label": "Current Version (현재 버전)", "value": f"v{cur['version']}" if cur["version"] else "미설정",
         "sub": f"적용 {cur['row']['effective_from']}" if cur["row"] else "LCC 엔진 기본값 사용 중", "tone": None if cur["version"] else "bad"},
        {"label": "Analysis Period (분석기간)", "value": a.analysis_years, "unit": "년"},
        {"label": "Discount Rate (할인율)", "value": f"{a.discount_rate*100:.1f}", "unit": "%", "sub": "명목" if a.basis == "nominal" else "실질"},
        {"label": "Inflation (물가상승률)", "value": f"{a.inflation_rate*100:.1f}", "unit": "%"},
        {"label": "Energy Escalation (에너지)", "value": f"{a.energy_escalation*100:.1f}", "unit": "%/년"},
        {"label": "O&M Escalation (유지관리)", "value": f"{a.maintenance_escalation*100:.1f}", "unit": "%/년"},
    ])
    section("New Version (새 버전 등록)", "저장하면 즉시 현재 기준이 됩니다")
    with st.form(f"{key}_new", clear_on_submit=False):
        c1, c2, c3 = st.columns(3)
        years = c1.number_input("분석기간 (년)", 1, 60, int(a.analysis_years))
        basis = c2.selectbox("금액 기준", ["nominal", "real"], index=0 if a.basis == "nominal" else 1,
                             format_func=lambda b: "명목 (Nominal)" if b == "nominal" else "실질 (Real)")
        eff = c3.date_input("적용 시작일", date.today())
        d1, d2, d3, d4 = st.columns(4)
        disc = d1.number_input("할인율 (%)", 0.0, 50.0, round(a.discount_rate * 100, 4), step=0.5)
        infl = d2.number_input("물가상승률 (%)", -10.0, 50.0, round(a.inflation_rate * 100, 4), step=0.5)
        ee = d3.number_input("에너지 단가 상승률 (%)", -10.0, 50.0, round(a.energy_escalation * 100, 4), step=0.5)
        me = d4.number_input("유지관리비 상승률 (%)", -10.0, 50.0, round(a.maintenance_escalation * 100, 4), step=0.5)
        e1, e2 = st.columns([1, 2])
        who = e1.text_input("승인자")
        notes = e2.text_input("근거·메모", placeholder="예: 2027 투자심의 기준 할인율 (WACC)")
        if st.form_submit_button("새 버전 저장", type="primary"):
            try:
                v = db.add_economic_basis(dict(analysis_years=years, discount_rate=disc / 100, inflation_rate=infl / 100,
                                               energy_escalation=ee / 100, maintenance_escalation=me / 100, basis=basis,
                                               effective_from=eff.isoformat(), approved_by=who, notes=notes))
                st.success(f"공통 경제성 기준 v{v} 저장 완료")
                st.rerun()
            except (db.ValidationError, TypeError, ValueError) as e:
                st.error(str(e))
    hist = db.list_economic_basis()
    section("Version History (변경 이력)", f"{len(hist)}개 버전")
    if hist.empty:
        st.info("저장된 버전이 없습니다. 지금은 LCC 엔진 기본값(20년 · 6% · 물가 2% · 에너지 3% · 유지관리 2.5% · 명목)을 사용합니다.")
    else:
        h = hist.copy()
        for c in ("discount_rate", "inflation_rate", "energy_escalation", "maintenance_escalation"):
            h[c] = (h[c] * 100).round(2)
        st.dataframe(h[["id", "effective_from", "analysis_years", "discount_rate", "inflation_rate", "energy_escalation",
                        "maintenance_escalation", "basis", "approved_by", "notes", "created_at"]].rename(columns={
            "id": "버전", "effective_from": "적용 시작일", "analysis_years": "기간(년)", "discount_rate": "할인율(%)",
            "inflation_rate": "물가(%)", "energy_escalation": "에너지(%)", "maintenance_escalation": "유지관리(%)",
            "basis": "기준", "approved_by": "승인자", "notes": "메모", "created_at": "등록 시각"}),
            hide_index=True, use_container_width=True)

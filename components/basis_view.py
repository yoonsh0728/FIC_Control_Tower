"""Economic Basis (공통 경제성 기준) — Phase 7-2, moved to Settings and extended with scenarios in Phase 7-4.
Versions are insert-only. `basis_inputs` is the one way an economics screen asks for period / discount rate."""
from __future__ import annotations

from datetime import date

import streamlit as st

import config
from components.kpi_cards import kpi_row
from components.sidebar import section
from database import db
from services import economic_basis as eb

CUSTOM = "직접 입력"


def period_options() -> list:
    """The one list of analysis-period choices used by every economics screen (Phase 7-5)."""
    return list(config.ECON_PERIOD_OPTIONS) + [CUSTOM]


def period_input(col, default: int, key: str, label: str = "분석기간 (년)", mark_default: bool = True,
                 in_form: bool = False) -> int:
    """10 / 15 / 20 / 직접 입력 select (+ number input for 직접 입력). In a form (no rerun on select) the number
    input is always shown and used only when 직접 입력 is chosen."""
    opts = period_options()
    d = int(default)
    choice = col.selectbox(label, opts, index=opts.index(d) if d in opts else len(opts) - 1, key=f"{key}_period",
                           format_func=lambda o: o if o == CUSTOM else f"{o}년" + (" (공통 기준)" if mark_default and o == d else ""))
    if choice != CUSTOM and not in_form:
        return int(choice)
    custom = col.number_input("분석기간 직접 입력 (년)" + (" — '직접 입력' 선택 시 사용" if in_form else ""), 1, 60, d,
                              key=f"{key}_years")
    return int(custom) if choice == CUSTOM else int(choice)


def basis_inputs(col_years, col_rate, cur: dict, key: str) -> tuple[int, float]:
    """Period (10/15/20/직접 입력) and discount rate, defaulting to the common basis. Returns (years, rate decimal).
    A value changed here applies to this screen's comparison only; the common basis is changed in Settings."""
    a = cur["assumptions"]
    d = int(a.analysis_years)
    years = period_input(col_years, d, key)
    rate = col_rate.number_input("할인율 (%)", 0.0, 50.0, round(a.discount_rate * 100, 4), step=0.5, key=f"{key}_rate",
                                 help="기본값 = 공통 경제성 기준. 바꾸면 이 화면의 비교에만 적용됩니다.") / 100
    changed = years != d or abs(rate - a.discount_rate) > 1e-12
    st.caption(eb.label(cur) + (" · ⚠ 이 화면에서 기간/할인율을 공통 기준과 다르게 지정함" if changed else "")
               + " · 기준 변경은 Settings (공통 설정)")
    return years, rate


def render(key: str):
    cur = eb.current()
    a = cur["assumptions"]
    sc = cur["scenarios"]
    st.markdown('<div class="note">모든 경제성 분석(투자 대안 비교, LCC, 설계 검토, AI 투자분석)이 함께 쓰는 전사 공통 기준입니다. '
                '변경하면 <b>새 버전</b>이 추가되고 이전 버전은 그대로 남습니다. 저장된 LCC 분석 건의 자체 조건은 바뀌지 않으며, '
                '화면에서는 공통 기준으로 다시 계산한 결과가 기본으로 표시됩니다. 변경 전후 결과는 <b>Version Compare</b> 탭에서 비교합니다.</div>',
                unsafe_allow_html=True)
    kpi_row([
        {"label": "Current Version (현재 버전)", "value": f"v{cur['version']}" if cur["version"] else "기본값",
         "sub": f"적용 {cur['row']['effective_from']}" if cur["row"] else "2026-12-14 결정값 (저장된 버전 없음)"},
        {"label": "Analysis Period (분석기간)", "value": a.analysis_years, "unit": "년"},
        {"label": "Discount Rate (할인율)", "value": f"{a.discount_rate*100:.1f}", "unit": "%", "sub": "명목" if a.basis == "nominal" else "실질"},
        {"label": "Energy Escalation (에너지)", "value": f"{a.energy_escalation*100:.1f}", "unit": "%/년",
         "sub": f"비관 {sc['비관']*100:.1f} · 낙관 {sc['낙관']*100:.1f}"},
        {"label": "Inflation (물가상승률)", "value": f"{a.inflation_rate*100:.1f}", "unit": "%"},
        {"label": "O&M Escalation (유지관리)", "value": f"{a.maintenance_escalation*100:.1f}", "unit": "%/년"},
    ])
    section("New Version (새 버전 등록)", "저장하면 즉시 현재 기준이 됩니다")
    with st.form(f"{key}_new", clear_on_submit=False):
        c1, c2, c3 = st.columns(3)
        opts = list(config.ECON_PERIOD_OPTIONS) + [CUSTOM]
        d = int(a.analysis_years)
        per = c1.selectbox("분석기간", opts, index=opts.index(d) if d in opts else len(opts) - 1,
                           format_func=lambda o: o if o == CUSTOM else f"{o}년")
        custom = c1.number_input("직접 입력 (년) — '직접 입력' 선택 시 사용", 1, 60, d)
        basis = c2.selectbox("금액 기준", ["nominal", "real"], index=0 if a.basis == "nominal" else 1,
                             format_func=lambda b: "명목 (Nominal)" if b == "nominal" else "실질 (Real)")
        eff = c3.date_input("적용 시작일", date.today())
        d1, d2, d3 = st.columns(3)
        disc = d1.number_input("할인율 (%)", 0.0, 50.0, round(a.discount_rate * 100, 4), step=0.5)
        infl = d2.number_input("물가상승률 (%)", -10.0, 50.0, round(a.inflation_rate * 100, 4), step=0.5)
        me = d3.number_input("유지관리비 상승률 (%)", -10.0, 50.0, round(a.maintenance_escalation * 100, 4), step=0.5)
        e1, e2, e3 = st.columns(3)
        lo = e1.number_input("에너지 가격 상승률 — 비관 (%)", -10.0, 50.0, round(sc["비관"] * 100, 4), step=0.5)
        ee = e2.number_input("에너지 가격 상승률 — 기준 (%)", -10.0, 50.0, round(a.energy_escalation * 100, 4), step=0.5)
        hi = e3.number_input("에너지 가격 상승률 — 낙관 (%)", -10.0, 50.0, round(sc["낙관"] * 100, 4), step=0.5)
        f1, f2 = st.columns([1, 2])
        who = f1.text_input("승인자")
        notes = f2.text_input("근거·메모", placeholder="예: 2027 투자심의 기준 할인율 (WACC)")
        if st.form_submit_button("새 버전 저장", type="primary"):
            try:
                years = custom if per == CUSTOM else per
                v = db.add_economic_basis(dict(analysis_years=years, discount_rate=disc / 100, inflation_rate=infl / 100,
                                               energy_escalation=ee / 100, maintenance_escalation=me / 100, basis=basis,
                                               energy_escalation_low=lo / 100, energy_escalation_high=hi / 100,
                                               effective_from=eff.isoformat(), approved_by=who, notes=notes))
                st.success(f"공통 경제성 기준 v{v} 저장 완료")
                st.rerun()
            except (db.ValidationError, TypeError, ValueError) as e:
                st.error(str(e))
    hist = db.list_economic_basis()
    section("Version History (변경 이력)", f"{len(hist)}개 버전")
    if hist.empty:
        dd = config.ECON_DEFAULTS
        st.info(f"저장된 버전이 없습니다. 지금은 2026-12-14 결정 기본값을 사용합니다: {dd['analysis_years']}년 · 할인율 "
                f"{dd['discount_rate']*100:.1f}% · 에너지 {dd['energy_escalation']*100:.1f}% (비관 {dd['energy_escalation_low']*100:.1f} / "
                f"낙관 {dd['energy_escalation_high']*100:.1f}) · 물가 {dd['inflation_rate']*100:.1f}% · 유지관리 "
                f"{dd['maintenance_escalation']*100:.1f}% · 명목.")
    else:
        h = hist.copy()
        for c in ("discount_rate", "inflation_rate", "energy_escalation", "maintenance_escalation",
                  "energy_escalation_low", "energy_escalation_high"):
            h[c] = (h[c] * 100).round(2)
        st.dataframe(h[["id", "effective_from", "analysis_years", "discount_rate", "energy_escalation_low", "energy_escalation",
                        "energy_escalation_high", "inflation_rate", "maintenance_escalation", "basis", "approved_by", "notes",
                        "created_at"]].rename(columns={
            "id": "버전", "effective_from": "적용 시작일", "analysis_years": "기간(년)", "discount_rate": "할인율(%)",
            "energy_escalation_low": "에너지 비관(%)", "energy_escalation": "에너지 기준(%)", "energy_escalation_high": "에너지 낙관(%)",
            "inflation_rate": "물가(%)", "maintenance_escalation": "유지관리(%)",
            "basis": "기준", "approved_by": "승인자", "notes": "메모", "created_at": "등록 시각"}),
            hide_index=True, use_container_width=True)

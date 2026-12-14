"""Scenario Analysis (시나리오 분석) — energy-price scenarios and one-variable sensitivity for an LCC study.

Display only: uses the existing calculations (economic_basis.scenario_table, lcc_calculator.sensitivity) on the
common economic basis, exactly as the Sensitivity tab of the LCC screen does. No new formula.
"""
import plotly.graph_objects as go
import streamlit as st

import config as C
from components.charts import style
from components.format import num
from components.kpi_cards import kpi_cards
from components.sidebar import card_header, demo_tag, empty_state, page_header, section, setup_page
from database import db
from services import economic_basis as eb
from services import lcc_calculator as L
from services import lcc_service

setup_page("Scenario Analysis")
page_header("Scenario Analysis", "에너지가격 시나리오(비관·기준·낙관)와 가정별 민감도로 투자 판단이 얼마나 흔들리는지 봅니다", ko="시나리오 분석")

studies = db.list_lcc_studies()
if studies.empty:
    empty_state("분석할 LCC 건이 없습니다", "Economic Analysis (경제성 분석)에서 LCC 분석 건과 대안을 먼저 등록하세요.")
    st.page_link("pages/10_economic_analysis.py", label="Economic Analysis (경제성 분석) 열기", icon=":material/bar_chart:")
    st.stop()

cur = eb.current()
sid = st.columns([2, 3])[0].selectbox("분석 건", studies.id.tolist(), key="sc_study", format_func=lambda i: studies.set_index("id").title[i])
an = lcc_service.analyze(int(sid), cur["assumptions"])
stdy, s = an["study"], an["summary"]
st.markdown(f'<div class="note">{stdy["title"]} {demo_tag(stdy["is_demo"])} · 사업장 {stdy["site_name"]} · 설비 {stdy["equipment_name"] or "—"}'
            f' · 분석 조건 = {eb.label(cur)}</div>', unsafe_allow_html=True)

if not an["alts"] or not an["baseline"] or s.shape[0] < 2:
    empty_state("시나리오 비교 조건이 부족합니다",
                "기준 대안이 지정되고 비교 대안이 1개 이상 있어야 합니다. Economic Analysis › Assumptions (분석 조건) 탭에서 기준 대안을 지정하세요.")
    st.stop()

sct = eb.scenario_table(an["alts"], an["baseline"], cur)
npv_cols = [c for c in sct.columns if c.startswith("NPV ")]
best = sct.set_index("대안")[npv_cols[1]].idxmax()          # 기준 시나리오에서 NPV가 가장 큰 대안 (표시용 선택)
row = sct.set_index("대안").loc[best]
tone = lambda v: "bad" if v is not None and v < 0 else ("good" if v is not None and v > 0 else None)
kpi_cards([{"label": f"NPV {k} · {best}", "value": num(row[c], 0), "unit": C.MONEY_UNIT, "tone": tone(row[c]),
            "sub": c.split("(", 1)[1].rstrip(")")} for k, c in zip(eb.SCENARIOS, npv_cols)]
          + [{"label": "NPV 부호가 바뀌는 시나리오", "value": "있음" if (sct[npv_cols].gt(0).any(axis=1) & sct[npv_cols].lt(0).any(axis=1)).any() else "없음",
              "sub": "대안 중 시나리오에 따라 NPV가 0을 넘나드는 경우"}])

c1, c2 = st.columns([1.2, 1], gap="medium")
with c1, st.container(key="card_sc_bar"):
    card_header("Scenario NPV", f"대안별 · {C.MONEY_UNIT} · 기준 대안 {an['baseline']} 대비")
    fig = go.Figure()
    for k, c, col in zip(eb.SCENARIOS, npv_cols, ["#A9B6C8", C.NAVY, C.ACCENT]):
        fig.add_bar(y=sct["대안"], x=sct[c], name=c, orientation="h", marker_color=col,
                    hovertemplate="%{y}<br>NPV %{x:,.0f}<extra>" + k + "</extra>")
    fig.add_vline(x=0, line_color=C.NEGATIVE, line_width=1)
    fig.update_layout(barmode="group")
    st.plotly_chart(style(fig, 300, ""), use_container_width=True, config={"displayModeBar": False})
with c2, st.container(key="card_sc_tbl"):
    card_header("Scenario Table", "NPV · IRR")
    st.dataframe(sct.round(1), hide_index=True, use_container_width=True,
                 column_config={c: st.column_config.NumberColumn(format="localized") for c in sct.columns if c != "대안"})

section("Sensitivity", "한 가정만 움직였을 때의 NPV 변화 (Tornado)")
others = [l for l in s["대안"] if l != an["baseline"]]
tgt = st.columns([2, 3])[0].selectbox("분석 대상 대안", others, key="sc_sens_tgt")
sens = L.sensitivity(an["alts"], an["assumptions"], an["baseline"], tgt)
with st.container(key="card_sc_tornado"):
    card_header(f"NPV Sensitivity · {tgt} vs {an['baseline']}", "요율 ±2%p · 에너지 단가 ±10%")
    fig = go.Figure()
    fig.add_bar(y=sens["변수"], x=sens["하향"] - sens["기준"], base=sens["기준"], orientation="h", name="하향 (−2%p / −10%)", marker_color="#8FB3F9")
    fig.add_bar(y=sens["변수"], x=sens["상향"] - sens["기준"], base=sens["기준"], orientation="h", name="상향 (+2%p / +10%)", marker_color=C.ACCENT)
    fig.add_vline(x=float(sens["기준"].iloc[0]), line_dash="dash", line_color=C.NAVY)
    fig.add_vline(x=0, line_color=C.NEGATIVE, line_width=1)
    fig.update_layout(barmode="overlay")
    st.plotly_chart(style(fig, 320, ""), use_container_width=True, config={"displayModeBar": False})
    st.dataframe(sens.round(1), hide_index=True, use_container_width=True,
                 column_config={c: st.column_config.NumberColumn(format="localized") for c in ["하향", "기준", "상향", "범위"]})
    flip = sens[(sens["하향"] < 0) != (sens["상향"] < 0)]
    st.markdown('<div class="note">판단 근거: ' + (
        "NPV 부호를 바꾸는 가정 — " + ", ".join(flip["변수"]) + ". 이 가정의 근거 자료를 먼저 확인하세요." if len(flip)
        else "어떤 가정을 한 단계 움직여도 NPV 부호(이익/손실)는 바뀌지 않습니다.") + '</div>', unsafe_allow_html=True)

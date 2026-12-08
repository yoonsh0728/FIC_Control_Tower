import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import config
from components.charts import donut, style
from components.kpi_cards import fmt_money, kpi_row
from components.sidebar import demo_tag, page_header, section, setup_page
from database import db
from services import project_calculator as pc
from services.portfolio_metrics import project_controls, summarize

setup_page("Executive Dashboard")
page_header("Executive Dashboard", "전사 시설투자 포트폴리오, 예산, 일정, 리스크 통합 현황", "MODULE 01")

sites, projects = db.list_sites(), db.list_projects()
risks, energy, spend, capex = db.list_risks(), db.list_energy_costs(), db.list_monthly_expenditures(), db.list_capex_items()

if sites.empty:
    st.info("등록된 사업장이 없습니다. 'Facility Portfolio' 에서 사업장을 등록하거나 사이드바에서 DEMO DATA를 로드하세요.")
    st.stop()
if sites.is_demo.any():
    st.markdown('<div class="note">DEMO 데이터가 포함되어 있습니다. 샘플 수치는 모두 가상값입니다.</div>', unsafe_allow_html=True)

k = summarize(projects, risks, energy)
section("Investment & Budget", config.MONEY_LABEL)
var = k["budget_variance"]
kpi_row([
    {"label": "Total CAPEX", "value": fmt_money(k["total_capex"]), "sub": "전체 프로젝트 공종별 합계"},
    {"label": "Approved Budget", "value": fmt_money(k["approved_budget"]), "sub": "승인 완료분 합계"},
    {"label": "Actual Expenditure", "value": fmt_money(k["actual_expenditure"]), "sub": "집행 누계"},
    {"label": "Forecast Final Cost", "value": fmt_money(k["forecast_final_cost"]), "sub": f"계약 체결 {k['forecast_count']}건 기준"},
    {"label": "Budget Variance", "value": f"{var:+,.0f}", "sub": "예상준공 − 승인예산 (+초과)", "tone": "bad" if var > 0 else "good"},
])
section("Delivery, Risk & Operations")
kpi_row([
    {"label": "Active Projects", "value": k["active_projects"], "sub": "상태 = 집행중"},
    {"label": "Avg. Progress", "value": "—" if k["avg_progress"] is None else f"{k['avg_progress']:.1f}", "unit": "%", "sub": "집행중 프로젝트 실적 공정률 평균"},
    {"label": "Critical Risks", "value": k["critical_risks"], "sub": "Risk Score ≥ 15", "tone": "bad" if k["critical_risks"] else "good"},
    {"label": "Annual Energy Cost", "value": fmt_money(k["annual_energy_cost"]), "sub": f"{k['energy_year'] or '—'}년 전력+LNG+용수"},
    {"label": "Investment Pipeline", "value": fmt_money(k["pipeline_capex"]), "sub": f"검토 단계 {k['pipeline_count']}건 CAPEX"},
])
with st.expander("KPI 산출 근거 및 기준"):
    st.markdown("""
- **Total CAPEX** = Σ 프로젝트별 공종 투자비 (Investment Planning CAPEX 항목)
- **Forecast Final Cost** = 계약금액 + 계약변경 증감액 + 예상 추가비용 *(계약 미체결 프로젝트는 임의 추정하지 않고 제외)*
- **Budget Variance** = Σ(예상 준공금액 − 승인예산), 승인예산과 계약이 모두 있는 프로젝트만 대상
- **Risk Score** = 발생 가능성(1~5) × 영향도(1~5); 15 이상 Critical
""")

ctl = project_controls(projects)
section("Portfolio Overview")
c1, c2 = st.columns([1.2, 1])
by_country = sites.groupby("country").agg(sites=("id", "count")).reset_index()
cap_country = projects.groupby("country").capex_total.sum().reset_index()
by_country = by_country.merge(cap_country, on="country", how="left").fillna({"capex_total": 0})
fig = px.scatter_geo(by_country, locations="country", locationmode="country names", size="sites",
                     hover_data={"capex_total": ":,.0f"}, color="capex_total", color_continuous_scale="Blues",
                     title="국가별 사업장 현황 (원 크기=사업장 수, 색=CAPEX)", projection="natural earth")
c1.plotly_chart(style(fig), use_container_width=True)
site_cap = projects.groupby("site_name").capex_total.sum().sort_values().reset_index()
c2.plotly_chart(style(px.bar(site_cap, x="capex_total", y="site_name", orientation="h",
                             title=f"사업장별 투자금액 ({config.MONEY_UNIT})",
                             labels={"capex_total": "CAPEX", "site_name": ""})), use_container_width=True)

section("Progress & Expenditure")
c1, c2 = st.columns(2)
prog = ctl.dropna(subset=["planned_progress"])
if len(prog):
    fig = go.Figure([go.Bar(name="계획", y=prog.name, x=prog.planned_progress, orientation="h", marker_color="#C9D3E0"),
                     go.Bar(name="실적", y=prog.name, x=prog.actual_progress, orientation="h", marker_color=config.ACCENT)])
    fig.update_layout(title="프로젝트별 진행률 (%)", barmode="group")
    c1.plotly_chart(style(fig), use_container_width=True)
if len(spend):
    c2.plotly_chart(style(px.bar(spend, x="month", y="amount", color="project_name",
                                 title=f"월별 투자 집행액 ({config.MONEY_UNIT})", labels={"amount": "", "month": ""})),
                    use_container_width=True)

section("Cost Forecast")
c1, c2 = st.columns(2)
bf = ctl.dropna(subset=["approved_budget", "forecast_final_cost"])
if len(bf):
    fig = go.Figure([go.Bar(name="승인예산", x=bf.name, y=bf.approved_budget, marker_color="#A9B7C9"),
                     go.Bar(name="예상 준공금액", x=bf.name, y=bf.forecast_final_cost, marker_color=config.NAVY)])
    fig.update_layout(title="승인예산 대비 예상 준공금액", barmode="group")
    c1.plotly_chart(style(fig), use_container_width=True)
if len(capex):
    cat = capex.groupby("category").amount.sum().reset_index()
    c2.plotly_chart(donut(cat, "category", "amount", "공종별 투자비 비중"), use_container_width=True)

section("Risk & Energy")
c1, c2 = st.columns(2)
if len(risks):
    r = risks.copy()
    r["score"] = [pc.risk_score(int(a), int(b)) for a, b in zip(r.likelihood, r.impact)]
    r["level"] = r.score.map(pc.risk_level)
    fig = px.scatter(r, x="likelihood", y="impact", size="score", color="level", hover_name="title",
                     hover_data=["project_name", "category"], title="주요 프로젝트 리스크 매트릭스",
                     color_discrete_map={"Critical": "#B42318", "High": "#D08A2C", "Medium": "#7A9CC6", "Low": "#C9D3E0"})
    fig.update_xaxes(range=[0.5, 5.5], dtick=1, title="발생 가능성")
    fig.update_yaxes(range=[0.5, 5.5], dtick=1, title="영향도")
    c1.plotly_chart(style(fig), use_container_width=True)
if len(energy):
    e = energy[energy.year == energy.year.max()].melt(id_vars="site_name", value_vars=["electricity_cost", "lng_cost", "water_cost"],
                                                      var_name="type", value_name="cost")
    e["type"] = e.type.map({"electricity_cost": "전력", "lng_cost": "LNG", "water_cost": "용수"})
    c2.plotly_chart(style(px.bar(e, x="site_name", y="cost", color="type",
                                 title=f"사업장별 에너지 비용 ({energy.year.max()}, {config.MONEY_UNIT})",
                                 labels={"cost": "", "site_name": ""})), use_container_width=True)

c1, c2 = st.columns(2)
with c1:
    section("Investment Priority")
with c2:
    section("Pending Investment Decisions", "검토중 · 투자심의 대기")
pri = ctl.sort_values(["priority", "capex_total"], ascending=[True, False])[
    ["priority", "name", "site_name", "investment_type", "review_status", "capex_total"]]
c1.dataframe(pri.rename(columns={"priority": "우선순위", "name": "투자사업", "site_name": "사업장",
                                 "investment_type": "유형", "review_status": "상태", "capex_total": "CAPEX"}),
             hide_index=True, use_container_width=True, column_config={"CAPEX": st.column_config.NumberColumn(format="localized")})
pend = ctl[ctl.review_status.isin(["투자심의 대기", "검토중"])][["name", "site_name", "review_status", "capex_total", "approved_budget"]]
c2.dataframe(pend.rename(columns={"name": "투자사업", "site_name": "사업장", "review_status": "상태",
                                  "capex_total": "CAPEX", "approved_budget": "승인예산"}),
             hide_index=True, use_container_width=True)

section("Drill-down")
c1, c2 = st.columns(2)
sid = c1.selectbox("사업장", sites.id, format_func=lambda i: sites.set_index("id").name[i], key="dash_site")
if c1.button("사업장 상세 열기"):
    st.session_state["selected_site_id"] = int(sid)
    st.switch_page("pages/02_facility_portfolio.py")
if len(projects):
    pid = c2.selectbox("프로젝트", projects.id, format_func=lambda i: projects.set_index("id").name[i], key="dash_proj")
    if c2.button("프로젝트 상세 열기"):
        st.session_state["selected_project_id"] = int(pid)
        st.switch_page("pages/03_investment_planning.py")

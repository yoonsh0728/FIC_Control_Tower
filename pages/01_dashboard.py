import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from components.charts import style
from components.format import eok, krw, num, pct
from components.icons import icon
from components.kpi_cards import kpi_cards
from components.sidebar import card_header, global_filter, page_header, setup_page
from services import dashboard_data as dd
from services.portfolio_metrics import summarize

setup_page("Executive Dashboard")
C = config

# ---------------------------------------------------------------- top bar
t1, t2 = st.columns([4, 1], vertical_alignment="bottom")
q = t1.text_input("검색", placeholder="Search projects, facilities, or locations…", label_visibility="collapsed", key="dash_q")
PERIODS = {"Last 12 Months": 12, "Last 6 Months": 6, "Last 3 Months": 3, "All Periods": None}
period = t2.selectbox("기간", list(PERIODS), label_visibility="collapsed", key="dash_period")
page_header("Dashboard", "전체 사업장의 투자비·사업 진행·설비 상태를 한눈에 봅니다", "Module 01", ko="종합 현황")

# ---------------------------------------------------------------- single-file HTML export (read-only snapshot)
with st.expander("Export HTML Dashboard (HTML 대시보드 내보내기)", icon=":material/download:"):
    st.caption("현재 결과(포트폴리오 · 투자 우선순위 · 설비 생애주기 · 예산 최적화 · 승인 현황)를 HTML 파일 하나로 저장합니다. "
               "더블클릭이나 Teams/SharePoint에서 바로 열리고, 인터넷·FIC 실행 없이 볼 수 있습니다. 계산은 FIC 엔진 결과 그대로입니다.")
    if st.button("HTML 만들기 (Generate)", key="dash_html_make"):
        from datetime import datetime as _dt
        from services import html_dashboard as _hd
        with st.spinner("결과를 모으는 중…"):
            st.session_state["_dash_html"] = _hd.render(_hd.build()).encode("utf-8")
            st.session_state["_dash_html_name"] = f"FIC_Dashboard_{_dt.now():%Y%m%d_%H%M}.html"
    if st.session_state.get("_dash_html"):
        st.download_button("HTML 다운로드 (Download)", st.session_state["_dash_html"], st.session_state["_dash_html_name"],
                           mime="text/html", key="dash_html_dl", type="primary")

if q:
    res = dd.search(q)
    with st.container(key="card_search"):
        card_header(f"Search results · “{q}”", f"{len(res)}건")
        if res.empty:
            st.markdown('<div class="empty">일치하는 사업장·프로젝트가 없습니다.</div>', unsafe_allow_html=True)
        for r in res.itertuples():
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            c1.markdown(f'<div class="list-row"><div><div class="m">{r.name}</div><div class="d">{r.kind} · {r.detail}</div></div></div>',
                        unsafe_allow_html=True)
            if c2.button("열기", key=f"sr_{r.kind}_{r.id}"):
                if r.kind == "Site":
                    st.session_state["selected_site_id"] = int(r.id)
                    st.switch_page("pages/02_facility_portfolio.py")
                st.session_state["selected_project_id"] = int(r.id)
                st.switch_page("pages/03_investment_planning.py")

gf = global_filter()
D = dd.load(gf["country"], gf["site_id"])
P, sites = D["projects"], D["sites"]
if sites.empty:
    st.info("조회 범위에 사업장이 없습니다. Facility Intelligence에서 사업장을 등록하거나 사이드바에서 Demo data를 로드하세요.")
    st.stop()
if sites.is_demo.any():
    st.markdown(f'<div class="note">DEMO 데이터 {int(sites.is_demo.sum())}개 사업장 포함 · 사용자 입력 '
                f'{int((sites.is_demo == 0).sum())}개 · 샘플 수치는 모두 가상값입니다. 금액 표기: ₩ (KRW), DB 단위 {C.MONEY_LABEL}</div>',
                unsafe_allow_html=True)

# ---------------------------------------------------------------- KPIs
k = summarize(P, D["risks"], D["energy"])
contracted = P.dropna(subset=["forecast_final_cost", "approved_budget"])
var = k["budget_variance"]
var_pct = var / contracted.approved_budget.sum() * 100 if len(contracted) and contracted.approved_budget.sum() else None
exec_rate = k["actual_expenditure"] / k["approved_budget"] * 100 if k["approved_budget"] else None
n_risk = len(D["risks"])
kpi_cards([
    {"label": "Total CAPEX", "value": krw(k["total_capex"]), "sub": f"{len(P)} projects · {eok(k['total_capex'])}", "icon": "capex", "icon_tone": "dark"},
    {"label": "Approved Budget", "value": krw(k["approved_budget"]), "sub": f"승인 {int(P.approved_budget.notna().sum())}건 · 미승인 {int(P.approved_budget.isna().sum())}건",
     "icon": "budget", "icon_tone": "green"},
    {"label": "Actual Expenditure", "value": krw(k["actual_expenditure"]), "sub": f"집행률 {pct(exec_rate)} (승인예산 대비)", "icon": "spend"},
    {"label": "Forecast Final Cost", "value": krw(k["forecast_final_cost"]),
     "sub": ("—" if var_pct is None else f"{'▲' if var > 0 else '▼'} {krw(abs(var))} ({pct(var_pct, signed=True)}) vs Budget"),
     "sub_tone": "up" if var > 0 else "down", "icon": "forecast", "icon_tone": "red" if var > 0 else ""},
    {"label": "Active Projects", "value": f"{k['active_projects']}", "unit": f"/ {len(P)}",
     "sub": f"평균 실적 공정률 {pct(k['avg_progress'])}", "icon": "projects"},
    {"label": "Critical Risks", "value": f"{k['critical_risks']}", "unit": f"/ {n_risk}", "sub": "Risk Score ≥ 15 (가능성×영향도)",
     "icon": "risk", "icon_tone": "red" if k["critical_risks"] else "", "tone": "bad" if k["critical_risks"] else None},
])

# ---------------------------------------------------------------- row A
a1, a2, a3 = st.columns([1.45, 1.15, 1], gap="medium")
with a1, st.container(key="card_trend"):
    card_header("Monthly Investment Trend", f"월별 집행액 · 누적 ({period})")
    sp, pl = D["spend"], D["plans"]
    if sp.empty and pl.empty:
        st.markdown('<div class="empty">월별 집행 데이터가 없습니다.</div>', unsafe_allow_html=True)
    else:
        last_act = sp.month.max() if len(sp) else None
        m = (sp.groupby("month").amount.sum().to_frame()
             .join(pl.groupby("month").planned_amount.sum(), how="outer").reset_index().sort_values("month"))
        m["cum"] = m.amount.fillna(0).cumsum().where(m.month <= last_act) if last_act else None
        m["cum_plan"] = m.planned_amount.fillna(0).cumsum()
        if PERIODS[period]:
            anchor = pd.Period(last_act or m.month.max(), "M")
            mp = m.month.map(lambda x: pd.Period(x, "M"))
            m = m[(mp > anchor - PERIODS[period]) & (mp <= anchor + 3)]
        fig = go.Figure()
        fig.add_bar(x=m.month, y=m.planned_amount, name="Plan (월 계획)", marker_color="#C9D6EA",
                    hovertemplate="%{x}<br>계획 ₩%{y:,.0f}M<extra></extra>")
        fig.add_bar(x=m.month, y=m.amount, name="Actual (월 집행)", marker_color=C.NAVY,
                    hovertemplate="%{x}<br>₩%{y:,.0f}M<extra></extra>")
        fig.add_scatter(x=m.month, y=m.cum, name="Cumulative Actual", yaxis="y2", mode="lines+markers",
                        line=dict(color="#5B8DEF", width=2.2), marker=dict(size=6),
                        hovertemplate="%{x}<br>누적 ₩%{y:,.0f}M<extra></extra>")
        if len(pl):
            fig.add_scatter(x=m.month, y=m.cum_plan, name="Cumulative Plan", yaxis="y2", mode="lines",
                            line=dict(color="#98A2B3", width=1.8, dash="dot"), hovertemplate="%{x}<br>누적 계획 ₩%{y:,.0f}M<extra></extra>")
        fig.update_layout(barmode="group", yaxis=dict(title="₩ Million / month"),
                          yaxis2=dict(overlaying="y", side="right", showgrid=False, title="Cumulative"),
                          legend=dict(orientation="h", y=1.14, x=0),
                          xaxis=dict(tickformat="%b %y", nticks=6, tickangle=0))
        st.plotly_chart(style(fig, 300, ""), use_container_width=True, config={"displayModeBar": False})
        inper = m[m.month <= last_act] if last_act else m.iloc[0:0]
        st.markdown(f'<div class="note">표시 기간 실적 {krw(inper.amount.sum())} · 계획 {krw(inper.planned_amount.sum())} (최종 실적월 {last_act or "—"}까지)'
                    f' · 계획은 Project Management 월별 집행 계획 기준, 누적은 전체 기간 기준</div>', unsafe_allow_html=True)

with a2, st.container(key="card_portfolio"):
    card_header("Global Facility Intelligence", f"{len(sites)} sites · {sites.country.nunique()} countries")
    reg = (sites[["id", "region"]].merge(P.groupby("site_id").capex_total.sum().rename("capex"), left_on="id", right_index=True, how="left")
           .fillna({"capex": 0}).groupby("region").agg(capex=("capex", "sum"), sites=("id", "count")).reset_index()
           .sort_values("capex", ascending=False))
    total = reg.capex.sum()
    colors = ["#0E2547", "#1E4FA3", "#5B8DEF", "#A9C3EE", "#D4E0F5"]
    fig = go.Figure(go.Pie(labels=reg.region, values=reg.capex if total else reg.sites, hole=0.68, sort=False,
                           marker=dict(colors=colors[:len(reg)], line=dict(color="white", width=2)), textinfo="none",
                           hovertemplate="%{label}<br>₩%{value:,.0f}M (%{percent})<extra></extra>"))
    fig.add_annotation(text=f"<b>{krw(total)}</b><br><span style='font-size:11px;color:#667085'>Total CAPEX</span>",
                       showarrow=False, font=dict(size=17, color=C.NAVY))
    fig = style(fig, 210, "")
    fig.update_layout(showlegend=False, margin=dict(l=0, r=0, t=4, b=4))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    rows = "".join(f'<div class="list-row"><div class="m"><span style="color:{colors[i % 5]}">■</span> {r.region}</div>'
                   f'<div class="d">{r.sites} sites</div><div class="r">{pct(r.capex / total * 100 if total else 0)}</div></div>'
                   for i, r in enumerate(reg.itertuples()))
    st.markdown(rows, unsafe_allow_html=True)

with a3, st.container(key="card_status"):
    h1, h2 = st.columns([3, 1.2], vertical_alignment="center")
    with h1:
        card_header("Project Progress Overview")
    h2.page_link("pages/03_investment_planning.py", label="View all →")
    stt = P.status.value_counts().reindex(dd.STATUS_ORDER).dropna()
    fig = go.Figure(go.Pie(labels=stt.index, values=stt.values, hole=0.68, sort=False, textinfo="none",
                           marker=dict(colors=[dd.STATUS_COLORS[s] for s in stt.index], line=dict(color="white", width=2)),
                           hovertemplate="%{label}: %{value}건<extra></extra>"))
    fig.add_annotation(text=f"<b>{len(P)}</b><br><span style='font-size:11px;color:#667085'>Projects</span>",
                       showarrow=False, font=dict(size=22, color=C.NAVY))
    fig = style(fig, 210, "")
    fig.update_layout(showlegend=False, margin=dict(l=0, r=0, t=4, b=4))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.markdown("".join(f'<div class="list-row"><div class="m"><span style="color:{dd.STATUS_COLORS[s]}">●</span> {s}</div>'
                        f'<div class="r">{int(v)} ({v / len(P) * 100:.1f}%)</div></div>' for s, v in stt.items()),
                unsafe_allow_html=True)

# ---------------------------------------------------------------- row B
b1, b2, b3 = st.columns([1.75, 1, 1], gap="medium")
with b1, st.container(key="card_top"):
    h1, h3 = st.columns([4, 1], vertical_alignment="center")
    with h1:
        card_header("Top Investment Projects", "CAPEX 기준 정렬 · 열 머리글 클릭으로 재정렬")
    h3.page_link("pages/03_investment_planning.py", label="View all →")
    fsel = st.multiselect("상태 필터", dd.STATUS_ORDER, placeholder="Filter by status", label_visibility="collapsed", key="top_status")
    tp = P if not fsel else P[P.status.isin(fsel)]
    tp = tp.sort_values("capex_total", ascending=False)
    table = pd.DataFrame({
        "Pri.": tp.priority.str.split(" ").str[0], "Project": tp.name, "Status": tp.status,
        "Investment (₩M)": tp.capex_total.where(tp.capex_total > 0), "Progress": tp.actual_progress,
        "Budget Var.": tp.budget_variance_pct, "Site": tp.site_name.str.replace("[DEMO] ", "", regex=False),
        "Data": tp.is_demo.map({1: "DEMO", 0: "USER"})})
    st.dataframe(table, hide_index=True, use_container_width=True, height=min(38 + 35 * max(len(table), 1), 300),
                 column_config={"Investment (₩M)": st.column_config.NumberColumn(format="localized"),
                                "Budget Var.": st.column_config.NumberColumn(format="%+.1f%%", help="(예상준공−승인예산)/승인예산"),
                                "Pri.": st.column_config.TextColumn(width=45), "Data": st.column_config.TextColumn(width=55),
                                "Status": st.column_config.TextColumn(width=80), "Progress": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%", width=90)})

with b2, st.container(key="card_capex"):
    card_header("CAPEX Distribution", "공종별 투자비")
    cx = D["capex"]
    if cx.empty:
        st.markdown('<div class="empty">CAPEX 항목이 없습니다.</div>', unsafe_allow_html=True)
    else:
        cat = cx.groupby("category", as_index=False).amount.sum().sort_values("amount")
        tot = cat.amount.sum()
        fig = go.Figure(go.Bar(x=cat.amount, y=cat.category, orientation="h", marker_color=[C.ACCENT] * (len(cat) - 1) + [C.NAVY],
                               text=[f"{v / tot * 100:.1f}%" for v in cat.amount], textposition="outside", cliponaxis=False,
                               hovertemplate="%{y}: ₩%{x:,.0f}M<extra></extra>"))
        fig = style(fig, 300, "")
        fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, cat.amount.max() * 1.25])
        fig.update_layout(margin=dict(l=0, r=8, t=4, b=0), bargap=0.3)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

with b3, st.container(key="card_insight"):
    card_header("Key Insights", "DB 데이터 기반 자동 요약")
    pipe = P[P.status == "Planning"]
    over = P[P.budget_variance > 0]
    en = D["energy"]
    ins = [("trend", "#EAF1FC", C.ACCENT, "Investment Pipeline",
            f"검토 단계 {len(pipe)}건 · CAPEX {krw(pipe.capex_total.sum())} 투자 의사결정 대기"),
           ("alert", "#FDECEC" if len(over) else "#E7F6EE", C.NEGATIVE if len(over) else C.POSITIVE, "Budget Variance",
            f"예산 초과 전망 {len(over)}건 · 예상 준공금액이 승인예산 대비 {pct(var_pct, signed=True)}" if var_pct is not None else "계약 체결 프로젝트 없음"),
           ("energy", "#FEF3E2", C.WARNING, "Energy Cost",
            f"{int(en.year.max()) if len(en) else '—'}년 에너지 비용 {krw(k['annual_energy_cost'])} (전력·LNG·용수)"),
           ("risk", "#FDECEC", C.NEGATIVE, "Critical Risks",
            f"Critical {k['critical_risks']}건 · " + (D['risks'].sort_values('score', ascending=False).iloc[0].title if n_risk else "등록 리스크 없음"))]
    st.markdown("".join(f'<div class="insight"><div class="ii" style="background:{bg}">{icon(i, 16, fg)}</div>'
                        f'<div><div class="it">{t}</div><div class="id">{d}</div></div></div>' for i, bg, fg, t, d in ins),
                unsafe_allow_html=True)

# ---------------------------------------------------------------- row C
c1, c2, c3, c4 = st.columns(4, gap="medium")
with c1, st.container(key="card_over"):
    card_header("Budget Overrun", "예상준공 > 승인예산")
    if over.empty:
        st.markdown('<div class="empty">예산 초과 전망 프로젝트 없음</div>', unsafe_allow_html=True)
    st.markdown("".join(f'<div class="list-row"><div style="min-width:0"><div class="m">{r.name}</div><div class="d">{r.site_name}</div></div>'
                        f'<div class="r neg">+{krw(r.budget_variance)}<br><span class="d">{pct(r.budget_variance_pct, signed=True)}</span></div></div>'
                        for r in over.sort_values("budget_variance", ascending=False).itertuples()), unsafe_allow_html=True)

with c2, st.container(key="card_risk"):
    h1, h2 = st.columns([2.4, 1.3], vertical_alignment="center")
    with h1:
        card_header("Key Risks", "Score 상위 5")
    h2.page_link("pages/05_project_management.py", label="View all →")
    rk = D["risks"]
    if rk.empty:
        st.markdown('<div class="empty">등록 리스크 없음</div>', unsafe_allow_html=True)
    else:
        lvl = {"Critical": "late", "High": "risk", "Medium": "plan", "Low": "hold"}
        st.markdown("".join(f'<div class="list-row"><div style="min-width:0"><div class="m">{r.title}</div><div class="d">{r.project_name} · {r.category}</div></div>'
                            f'<div class="r"><span class="pill {lvl[r.level]}">{r.level} {r.score}</span></div></div>'
                            for r in rk.sort_values("score", ascending=False).head(5).itertuples()), unsafe_allow_html=True)

with c3, st.container(key="card_pending"):
    h1, h2 = st.columns([2.4, 1.3], vertical_alignment="center")
    with h1:
        card_header("Pending Decisions", "의사결정 대기 안건 · 기한순")
    h2.page_link("pages/05_project_management.py", label="View all →")
    dq = D["decisions"]
    dq = dq[dq.status == "대기"].sort_values("due_date", na_position="last")
    today_s = pd.Timestamp.today().strftime("%Y-%m-%d")
    OVERDUE = '<span class="pill late">기한 경과</span> '

    rows = "".join(f'<div class="list-row"><div style="min-width:0"><div class="m">{r.title}</div><div class="d">{r.project_name} · {r.category or "—"}</div></div>'
                   f'<div class="r">{OVERDUE if isinstance(r.due_date, str) and r.due_date < today_s else ""}'
                   f'<span class="d">{r.due_date or "기한 미정"}</span></div></div>' for r in dq.head(5).itertuples())
    pend = P[P.review_status.isin(["검토중", "투자심의 대기"])]
    pend = pend[~pend.id.isin(dq.project_id)].sort_values("capex_total", ascending=False)
    rows += "".join(f'<div class="list-row"><div style="min-width:0"><div class="m">{r.name}</div><div class="d">{r.site_name} · {r.review_status}</div></div>'
                    f'<div class="r">{krw(r.capex_total) if r.capex_total > 0 else "CAPEX 미산정"}</div></div>' for r in pend.itertuples())
    st.markdown(rows or '<div class="empty">의사결정 대기 항목 없음</div>', unsafe_allow_html=True)

with c4, st.container(key="card_recent"):
    card_header("Recent Updates", "최근 등록·수정")
    ru = dd.recent_updates(6)
    st.markdown("".join(f'<div class="list-row"><div style="min-width:0"><div class="m">{r.item}</div><div class="d">{r.kind} · {r.action}'
                        f'{" · DEMO" if r.is_demo else ""}</div></div><div class="d">{str(r.ts)[:10]}</div></div>' for r in ru.itertuples())
                or '<div class="empty">변경 이력 없음</div>', unsafe_allow_html=True)

from components import ai_panel
ai_panel.render("dash_ai", title="AI Assistant · Executive Q&A")

with st.expander("산출 기준 · Definitions"):
    st.markdown(f"""
- **Total CAPEX** = Σ 프로젝트별 공종 투자비 · **Forecast Final Cost** = 계약금액 + 계약변경 증감액 + 예상 추가비용 (계약 미체결 프로젝트 제외, 임의 추정 없음)
- **Budget Var.** = (예상 준공금액 − 승인예산) / 승인예산 × 100 · 예산 초과는 빨간색으로 표시
- **Risk Score** = 발생 가능성(1~5) × 영향도(1~5), 15 이상 Critical
- **Project Status (표시용 분류)**: 준공→Completed · 구상/검토중/투자심의 대기→Planning · 보류/반려→On Hold · 승인/집행중 중 공정편차 ≤ −10%p→Delayed, 예산 초과 또는 공정편차 < −5%p→At Risk, 그 외 On Track
- **Region**: 국가→지역 매핑 (config.REGION_MAP), 미등록 국가는 Others · 금액: ₩M = 백만원, ₩B = 십억원
""")

"""Module 06 · Facility Lifecycle: asset condition & remaining life, long-term replacement plan,
O&M cost, energy management and LCC-based replacement decisions (after completion)."""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from components import lcc_view
from components.charts import PALETTE, style
from components.format import krw, num, pct
from components.forms import na_text, opt_int
from components.kpi_cards import kpi_row
from components.sidebar import card_header, global_filter, page_header, section, setup_page
from database import db
from services import lifecycle_calculator as lc
from services import lifecycle_service as ls
from components.data_issues import install_year_warning

C = config
setup_page("Facility Lifecycle")
page_header("Facility Lifecycle", "준공 후 설비 상태·유지보수비·에너지를 쌓아 두고, 언제 교체할지 판단합니다", "MODULE 06", ko="설비 수명·운영")
# fixed slot: keeps the element count above the tabs constant, so the open tab survives a save / error
_flash = st.empty()
if msg := st.session_state.pop("flash", None):
    _flash.success(msg)

MONEY = st.column_config.NumberColumn(format="localized")
CY = date.today().year


def flash(m):
    st.session_state["flash"] = m
    st.rerun()


def nv(v, d=None):
    return d if v is None or (isinstance(v, float) and v != v) else v


gf = global_filter()
sites = db.list_sites()
if gf["country"] != "All":
    sites = sites[sites.country == gf["country"]]
if gf["site_id"]:
    sites = sites[sites.id == gf["site_id"]]
if sites.empty:
    st.info("선택한 범위에 사업장이 없습니다. Facility Intelligence 에서 사업장을 등록하세요.")
    st.stop()
sids = sites.id.tolist()
A = ls.assets(sids, CY)
if len(A):
    install_year_warning(A[A.install_year_error].name)
E = ls.energy(sids)
OM = db.list_om_costs()
OM = OM[OM.site_id.isin(sids)]
horizon = 10
sched = lc.replacement_schedule(A, CY, horizon) if len(A) else None

last_e = E[E.year == E.year.max()] if len(E) else E
om_last_year = int(OM.year.max()) if len(OM) else None
kpi_row([
    {"label": "Registered Assets", "value": f"{len(A)}", "sub": "설비 대장 (Engineering Review 연동)"},
    {"label": "Beyond Design Life", "value": f"{int((A.life_state == '내용연수 초과').sum()) if len(A) else 0}",
     "unit": f"/ {len(A)}", "sub": f"내용연수 임박 {int((A.life_state == '내용연수 임박').sum()) if len(A) else 0}건",
     "tone": "bad" if len(A) and (A.life_state == "내용연수 초과").any() else None},
    {"label": f"Replacement Need ({CY}–{CY + horizon - 1})", "value": krw(sched.cost.sum()) if sched is not None else "—",
     "sub": f"비용 미산정 {int(sched.unpriced.sum())}건 별도" if sched is not None else "설비 없음"},
    {"label": f"O&M Cost {om_last_year or ''}", "value": krw(OM[OM.year == om_last_year].amount.sum()) if om_last_year else "—",
     "sub": "운영·유지관리비 (입력값 합계)"},
    {"label": f"Energy Cost {int(last_e.year.max()) if len(last_e) else ''}", "value": krw(last_e.total_cost.sum()) if len(last_e) else "—",
     "sub": "전력·LNG·용수"},
    {"label": "Critical Assets", "value": f"{int((A.risk >= 15).sum()) if len(A) else 0}", "sub": "상태 × 중요도 ≥ 15",
     "tone": "bad" if len(A) and (A.risk >= 15).any() else None},
])

tab_a, tab_om, tab_en, tab_lcc, tab_hist = st.tabs(["Assets & Replacement (설비·교체계획)", "O&M Cost (운영·유지보수비)", "Energy (에너지 관리)",
                                                  "Life Cycle Cost (생애주기 비용·교체 판단)", "Asset History (설비 이력·데이터 충분도)"])

# ================================================================ assets & replacement plan
with tab_a:
    if A.empty:
        st.info("등록된 설비가 없습니다. Engineering Review > 설비 투자 검토에서 설비를 등록하면 자산 대장으로 사용됩니다.")
    else:
        g1, g2 = st.columns([1.5, 1], gap="medium")
        with g1, st.container(key="card_sched"):
            card_header(f"Long-term Replacement Plan · {CY}–{CY + horizon - 1}", "연도별 교체·개량 소요 · 누적 (기한 경과분은 당해 연도 반영)")
            fig = go.Figure()
            fig.add_bar(x=sched.year, y=sched.cost, name="연도별 소요", marker_color=C.NAVY,
                        text=[f"{c:,.0f}" if c else "" for c in sched.cost], textposition="outside", cliponaxis=False,
                        customdata=sched[["count", "unpriced"]], hovertemplate="%{x}: ₩%{y:,.0f}M<br>%{customdata[0]}건 (비용 미산정 %{customdata[1]}건)<extra></extra>")
            fig.add_scatter(x=sched.year, y=sched.cum_cost, name="누적", yaxis="y2", line=dict(color="#5B8DEF", width=2.2))
            un = sched[sched.unpriced > 0]
            if len(un):
                fig.add_scatter(x=un.year, y=[0] * len(un), mode="markers", name="비용 미산정 포함",
                                marker=dict(symbol="triangle-up", size=12, color=C.WARNING))
            fig.update_layout(yaxis=dict(title="₩M"), yaxis2=dict(overlaying="y", side="right", showgrid=False, title="누적 ₩M", rangemode="tozero"),
                              legend=dict(orientation="h", y=1.14, x=0), xaxis=dict(dtick=1, tickformat="d", tickangle=-45))
            st.plotly_chart(style(fig, 320, ""), use_container_width=True, config={"displayModeBar": False})
        with g2, st.container(key="card_matrix"):
            card_header("Asset Risk Map", "잔존수명 × 상태·중요도 (원 크기 = 교체비)")
            d = A.dropna(subset=["remaining_life", "risk"])
            if d.empty:
                st.markdown('<div class="empty">설치연도·내용연수·상태가 입력된 설비가 없습니다.</div>', unsafe_allow_html=True)
            else:
                lvl_c = {"Critical": C.NEGATIVE, "High": "#D08A2C", "Medium": "#5B8DEF", "Low": "#98A2B3"}
                fig = go.Figure(go.Scatter(x=d.remaining_life, y=d.risk, mode="markers+text", text=d.name,
                                           textposition=["top center" if i % 2 == 0 else "bottom center" for i in range(len(d))],
                                           textfont=dict(size=10.5),
                                           marker=dict(size=[max(12, min(46, (c or 0) ** 0.5 / 2.2)) for c in d.cost.fillna(0)],
                                                       color=[lvl_c[l] for l in d.risk_level], opacity=0.85, line=dict(color="white", width=1)),
                                           hovertemplate="%{text}<br>잔존수명 %{x}년 · Risk %{y}<extra></extra>"))
                fig.add_vline(x=0, line=dict(color=C.NEGATIVE, dash="dot"))
                fig.add_hline(y=15, line=dict(color=C.NEGATIVE, dash="dot"))
                fig = style(fig, 320, "")
                fig.update_xaxes(title="잔존수명 (년, 음수 = 초과)")
                fig.update_yaxes(title="Lifecycle Risk (상태×중요도)", range=[0, 27])
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        section("Asset Register & Replacement Plan", "설비 대장 + 교체계획 (계획 미입력 시 설치연도 + 내용연수 기준)")
        t = A.sort_values(["risk", "remaining_life"], ascending=[False, True])
        st.dataframe(pd.DataFrame({
            "구분": t.is_demo.map({1: "DEMO", 0: "USER"}), "사업장": t.site_name.str.replace("[DEMO] ", "", regex=False), "설비": t.name,
            "분류": t.type_name, "설치": [na_text(opt_int(v)) for v in t.install_year], "사용연수": [na_text(opt_int(v)) for v in t.age],
            "내용연수": [na_text(opt_int(v)) for v in t.design_life_years],
            "잔존수명": [na_text(opt_int(v), "판단불가") for v in t.remaining_life],
            "수명 상태": [f"{v} (설치연도·내용연수 미입력)" if v == "판단불가" else v for v in t.life_state],
            "상태(1~5)": [na_text(opt_int(v)) for v in t.condition_score],
            "중요도": [f"{int(c)}" if nv(stg) else f"{int(c)} (가정)" for c, stg in zip(t.criticality, t.strategy)],
            "Risk": [na_text(opt_int(v), "판단불가 (상태 미입력)") for v in t.risk], "등급": [na_text(v, "판단불가") for v in t.risk_level],
            "전략": t.strategy.fillna("미수립"), "계획연도": t.plan_year, "연도 근거": t.year_source, "교체비": t.cost, "비용 근거": t.cost_source,
            "연 유지관리비": t.annual_om, "유지비/교체비(%)": t.om_ratio, "상태": t.plan_status.fillna("—"), "연결 투자사업": t.project_name.fillna("—")}),
            hide_index=True, use_container_width=True, column_config={
                "교체비": MONEY, "연 유지관리비": MONEY, "계획연도": st.column_config.NumberColumn(format="%d"),
                "유지비/교체비(%)": st.column_config.NumberColumn(format="%.1f", help="연간 유지관리비 / 교체비 × 100 — 높을수록 교체 검토")})
        overdue_plan = A[(A.plan_year.notna()) & (A.year_source == "계획") & (A.plan_year < CY) & (A.plan_status != "완료")]
        for r in overdue_plan.itertuples():
            st.warning(f"계획 연도 경과: {r.name} — 계획 {int(r.plan_year)}년, 상태 '{r.plan_status}'. 계획 갱신 또는 투자사업 전환이 필요합니다.")
        n_assumed = int(t.strategy.isna().sum())
        if n_assumed:
            st.info(f"Criticality not entered (중요도 미입력) {n_assumed}건 — 위험도(Risk) 계산에서 **보통(3)으로 가정**했습니다 "
                    "(표의 '3 (가정)'). 아래 교체계획에서 중요도를 입력하면 실제 값으로 계산됩니다.")
        n_nocond = int(t.condition_score.isna().sum())
        if n_nocond:
            st.info(f"Condition not entered (설비 상태 미입력) {n_nocond}건 — 위험도는 임의로 산정하지 않고 '판단불가'로 표시합니다. "
                    "Engineering Review 의 설비 등록·수정에서 상태를 입력하세요.")
        st.markdown('<div class="note">Lifecycle Risk = 설비 상태(1 양호~5 불량) × 중요도(1~5, 교체계획에서 입력, 미입력 시 3) · 15 이상 Critical · '
                    '교체비는 교체계획 예상 비용 → 설비 대장 교체비 순으로 사용하고, 둘 다 없으면 미산정으로 표시합니다.</div>', unsafe_allow_html=True)

        section("Edit Replacement Plan", "설비별 대응 전략 · 계획 연도 · 예상 비용 · 중요도")
        names = A.set_index("id")
        eid = st.selectbox("설비 선택", A.id.tolist(), key="lc_plan_eq",
                           format_func=lambda i: f"{names.name[i]} · {names.site_name[i].replace('[DEMO] ', '')}")
        r = names.loc[eid]
        projects = db.list_projects()
        projects = projects[projects.site_id == r.site_id]
        with st.form(f"lc_plan_{eid}"):
            f1, f2, f3, f4 = st.columns(4)
            stg = f1.selectbox("대응 전략", db.REPLACEMENT_STRATEGIES,
                               index=db.REPLACEMENT_STRATEGIES.index(r.strategy) if nv(r.strategy) else 0)
            yr = f2.number_input("계획 연도", 1950, 2100, value=int(r.plan_year) if nv(r.plan_year) else None, placeholder="미정")
            cost = f3.number_input(f"예상 비용 ({C.MONEY_UNIT})", 0.0, value=float(r.cost) if r.cost_source == "계획" else None,
                                   placeholder="미입력 시 설비 대장 교체비 사용")
            crit = f4.slider("중요도 (생산·운영 영향)", 1, 5, int(r.criticality),
                             help=None if nv(r.strategy) else "아직 입력되지 않아 보통(3)으로 표시됩니다. 확인 후 조정해 저장하세요.")
            g1, g2 = st.columns(2)
            stt = g1.selectbox("계획 상태", db.PLAN_STATUSES, index=db.PLAN_STATUSES.index(r.plan_status) if nv(r.plan_status) else 0)
            popts = [None] + projects.id.tolist()
            cur_pid = projects[projects.name == r.project_name].id.tolist()
            pid = g2.selectbox("연결 투자사업", popts, index=popts.index(cur_pid[0]) if cur_pid else 0,
                               format_func=lambda i: "없음" if i is None else projects.set_index("id").name[i])
            why = st.text_input("판단 근거", nv(r.rationale, ""))
            b1, b2 = st.columns([1, 6])
            save = b1.form_submit_button("저장", type="primary")
            dele = b2.form_submit_button("계획 삭제") if nv(r.strategy) else False
        if save:
            try:
                db.upsert_replacement_plan(dict(equipment_id=eid, strategy=stg, planned_year=yr, estimated_cost=cost, criticality=crit,
                                                status=stt, project_id=pid, rationale=why))
                flash(f"'{r['name']}' 교체계획 저장")
            except db.ValidationError as ex:
                st.error(str(ex))
        if dele:
            db.delete_replacement_plan(eid)
            flash("교체계획을 삭제했습니다 (내용연수 기준으로 표시).")

# ================================================================ O&M
with tab_om:
    if OM.empty:
        st.info("등록된 운영·유지관리비가 없습니다.")
    else:
        years = sorted(OM.year.unique())
        ly = years[-1]
        prev = OM[OM.year == ly - 1].amount.sum() if ly - 1 in years else None
        corr = OM[OM.category == "사후정비(고장)"]
        corr_share = corr[corr.year == ly].amount.sum() / OM[OM.year == ly].amount.sum() * 100 if OM[OM.year == ly].amount.sum() else None
        gfa = sites.set_index("id").gfa_m2
        om_site = OM[OM.year == ly].groupby("site_id").amount.sum()
        per_m2 = [v * 1e6 / gfa[s] for s, v in om_site.items() if nv(gfa.get(s))]
        kpi_row([{"label": f"O&M {ly}", "value": krw(OM[OM.year == ly].amount.sum()), "sub": f"전년 대비 {pct(lc.yoy(OM[OM.year == ly].amount.sum(), prev), signed=True)}"},
                 {"label": "사후정비 비중", "value": pct(corr_share), "sub": "사후정비(고장) / 전체 — 높을수록 예방정비 강화 필요",
                  "tone": "bad" if corr_share and corr_share > 20 else None},
                 {"label": "면적당 O&M", "value": num(sum(per_m2) / len(per_m2) if per_m2 else None), "unit": "원/m²",
                  "sub": "사업장 평균 (연면적 기준)"},
                 {"label": "입력 연도", "value": f"{years[0]}–{ly}", "sub": f"{len(OM)} records"}])
        o1, o2 = st.columns([1.3, 1], gap="medium")
        with o1, st.container(key="card_om_trend"):
            card_header("O&M Cost by Category", "연도별 분류 합계")
            g = OM.groupby(["year", "category"], as_index=False).amount.sum()
            fig = go.Figure()
            for i, cat in enumerate(db.OM_CATEGORIES):
                s_ = g[g.category == cat]
                if len(s_):
                    fig.add_bar(x=s_.year, y=s_.amount, name=cat, marker_color=(C.NEGATIVE if cat == "사후정비(고장)" else PALETTE[i % len(PALETTE)]))
            fig.update_layout(barmode="stack", xaxis=dict(dtick=1), yaxis=dict(title="₩M"), legend=dict(orientation="h", y=1.16, x=0))
            st.plotly_chart(style(fig, 300, ""), use_container_width=True, config={"displayModeBar": False})
        with o2, st.container(key="card_om_eq"):
            card_header("Corrective Maintenance Trend", "설비별 사후정비(고장) 추이")
            ce = corr.dropna(subset=["equipment_name"])
            if ce.empty:
                st.markdown('<div class="empty">설비별 사후정비 기록 없음</div>', unsafe_allow_html=True)
            else:
                fig = go.Figure()
                for i, (n, s_) in enumerate(ce.groupby("equipment_name")):
                    fig.add_scatter(x=s_.year, y=s_.amount, name=n, mode="lines+markers", line=dict(color=PALETTE[i % len(PALETTE)], width=2))
                fig.update_layout(xaxis=dict(dtick=1), yaxis=dict(title="₩M"), legend=dict(orientation="h", y=-0.2, x=0))
                st.plotly_chart(style(fig, 300, ""), use_container_width=True, config={"displayModeBar": False})
        piv = OM.assign(equipment_name=OM.equipment_name.fillna("(사업장 공통)")).pivot_table(
            index=["site_name", "equipment_name", "category"], columns="year", values="amount", aggfunc="sum").reset_index()
        piv.columns = [str(c) for c in piv.columns]
        st.dataframe(piv.rename(columns={"site_name": "사업장", "equipment_name": "설비", "category": "분류"}),
                     hide_index=True, use_container_width=True, column_config={str(y): MONEY for y in years})

    section("Add / Update O&M Cost", f"단위 {C.MONEY_LABEL}")
    s_names = sites.set_index("id").name
    sid = st.selectbox("사업장", sids, key="om_site", format_func=lambda i: s_names[i])
    eqs = db.list_equipment(sid)
    with st.form("om_form", clear_on_submit=True):
        f1, f2, f3, f4 = st.columns([1, 1.6, 1.3, 1])
        y = f1.number_input("연도 *", 1950, 2100, CY - 1)
        eq = f2.selectbox("설비 (선택)", [None] + eqs.id.tolist(), format_func=lambda i: "사업장 공통" if i is None else eqs.set_index("id").name[i])
        cat = f3.selectbox("분류 *", db.OM_CATEGORIES)
        amt = f4.number_input("금액 *", 0.0, value=None, placeholder="백만원")
        note = st.text_input("비고")
        if st.form_submit_button("추가", type="primary"):
            try:
                db.upsert_om_cost(dict(site_id=sid, equipment_id=eq, year=y, category=cat, amount=amt, notes=note))
                flash("운영·유지관리비를 추가했습니다.")
            except db.ValidationError as ex:
                st.error(str(ex))
    om_s = OM[OM.site_id == sid]
    if len(om_s):
        with st.expander("기록 삭제"):
            did = st.selectbox("삭제할 기록", om_s.id.tolist(), format_func=lambda i: (lambda r: f"{r.year} · {nv(r.equipment_name, '공통')} · {r.category} · {r.amount:,.0f}")(om_s.set_index("id").loc[i]))
            if st.button("삭제", key="om_del"):
                db.delete_om_cost(did)
                flash("기록을 삭제했습니다.")

# ================================================================ Energy
with tab_en:
    if E.empty:
        st.info("등록된 에너지 사용량·비용이 없습니다.")
    else:
        ly = int(E.year.max())
        cur = E[E.year == ly]
        pv = E[E.year == ly - 1]
        tot_mwh = cur.electricity_mwh.sum(min_count=1)
        kpi_row([{"label": f"전력 사용량 {ly}", "value": num(tot_mwh), "unit": "MWh",
                  "sub": f"전년 대비 {pct(lc.yoy(tot_mwh, pv.electricity_mwh.sum(min_count=1)), signed=True)}"},
                 {"label": f"에너지 비용 {ly}", "value": krw(cur.total_cost.sum()),
                  "sub": f"전년 대비 {pct(lc.yoy(cur.total_cost.sum(), pv.total_cost.sum(min_count=1)), signed=True)}"},
                 {"label": "평균 전력 단가", "value": num(lc.unit_cost_won_per_kwh(cur.electricity_cost.sum(), tot_mwh), 1), "unit": "원/kWh",
                  "sub": "Σ전력비 / Σ전력 사용량"},
                 {"label": "EUI 최고 사업장", "value": num(cur.eui.max()), "unit": "kWh/m²·yr",
                  "sub": cur.loc[cur.eui.idxmax(), "name"].replace("[DEMO] ", "") if cur.eui.notna().any() else "연면적·사용량 필요"}])
        e1, e2 = st.columns([1.2, 1], gap="medium")
        with e1, st.container(key="card_en_trend"):
            card_header("Energy Cost Trend", "사업장별 연간 에너지 비용 (전력·LNG·용수)")
            fig = go.Figure()
            for i, (n, s_) in enumerate(E.groupby("name")):
                fig.add_bar(x=s_.year, y=s_.total_cost, name=n.replace("[DEMO] ", ""), marker_color=PALETTE[i % len(PALETTE)])
            fig.update_layout(barmode="stack", xaxis=dict(dtick=1), yaxis=dict(title="₩M"), legend=dict(orientation="h", y=-0.18, x=0))
            st.plotly_chart(style(fig, 320, ""), use_container_width=True, config={"displayModeBar": False})
        with e2, st.container(key="card_eui"):
            card_header(f"Energy Use Intensity {ly}", "EUI = (전력+LNG) MWh × 1,000 / 연면적")
            d = cur.dropna(subset=["eui"]).sort_values("eui")
            if d.empty:
                st.markdown('<div class="empty">EUI 산정 불가 (사용량 또는 연면적 미입력)</div>', unsafe_allow_html=True)
            else:
                fig = go.Figure(go.Bar(x=d.eui, y=d.name.str.replace("[DEMO] ", "", regex=False), orientation="h", marker_color=C.ACCENT,
                                       text=[f"{v:,.0f}" for v in d.eui], textposition="outside", cliponaxis=False))
                fig = style(fig, 320, "")
                fig.update_xaxes(title="kWh/m²·yr", range=[0, d.eui.max() * 1.2])
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                st.markdown('<div class="note">업종·용도가 다른 사업장 간 EUI 는 직접 비교 지표가 아니며, 같은 사업장의 연도별 추이로 판단합니다.</div>',
                            unsafe_allow_html=True)
        st.dataframe(pd.DataFrame({
            "사업장": E.name.str.replace("[DEMO] ", "", regex=False), "연도": E.year, "전력(MWh)": E.electricity_mwh, "LNG(MWh)": E.lng_mwh,
            "용수(m³)": E.water_m3, "전력비": E.electricity_cost, "LNG비": E.lng_cost, "용수비": E.water_cost, "합계": E.total_cost,
            "전력 단가(원/kWh)": E.elec_unit, "EUI": E.eui, "전력 YoY(%)": E.elec_yoy, "비용 YoY(%)": E.cost_yoy}),
            hide_index=True, use_container_width=True, column_config={
                **{c: MONEY for c in ["전력(MWh)", "LNG(MWh)", "용수(m³)", "전력비", "LNG비", "용수비", "합계"]},
                "연도": st.column_config.NumberColumn(format="%d"), "전력 단가(원/kWh)": st.column_config.NumberColumn(format="%.1f"),
                "EUI": st.column_config.NumberColumn(format="%.0f"),
                "전력 YoY(%)": st.column_config.NumberColumn(format="%+.1f"), "비용 YoY(%)": st.column_config.NumberColumn(format="%+.1f")})

    section("Add / Update Energy Data", "같은 사업장·연도는 덮어씀 · 사용량과 비용은 각각 저장")
    s_names = sites.set_index("id").name
    with st.form("en_form"):
        f1, f2 = st.columns(2)
        sid = f1.selectbox("사업장", sids, format_func=lambda i: s_names[i])
        y = f2.number_input("연도", 1950, 2100, CY - 1)
        u1, u2, u3 = st.columns(3)
        em = u1.number_input("전력 사용량 (MWh)", 0.0, value=None)
        lm = u2.number_input("LNG 사용량 (MWh, 열량 환산)", 0.0, value=None)
        wm = u3.number_input("용수 사용량 (m³)", 0.0, value=None)
        c1, c2, c3 = st.columns(3)
        ec = c1.number_input(f"전력 비용 ({C.MONEY_UNIT})", 0.0, value=None)
        gc = c2.number_input(f"LNG 비용 ({C.MONEY_UNIT})", 0.0, value=None)
        wc = c3.number_input(f"용수 비용 ({C.MONEY_UNIT})", 0.0, value=None)
        if st.form_submit_button("저장", type="primary"):
            try:
                saved = []
                if any(v is not None for v in (em, lm, wm)):
                    db.upsert_energy_usage(dict(site_id=sid, year=y, electricity_mwh=em, lng_mwh=lm, water_m3=wm))
                    saved.append("사용량")
                if any(v is not None for v in (ec, gc, wc)):
                    db.upsert_energy_cost(sid, y, ec, gc, wc)
                    saved.append("비용")
                if not saved:
                    raise db.ValidationError("사용량 또는 비용을 하나 이상 입력하세요.")
                flash(f"{s_names[sid]} {y}년 {'·'.join(saved)} 저장")
            except db.ValidationError as ex:
                st.error(str(ex))

# ================================================================ LCC (Phase 3)
with tab_lcc:
    lcc_view.render("fl_lcc")

with tab_hist:
    from components import asset_history_view
    asset_history_view.render(sids)

with st.expander("산출 기준 · Definitions"):
    st.markdown(f"""
- **잔존수명** = 내용연수 − (기준연도 {CY} − 설치연도) · 잔존수명 ≤ 내용연수의 20% (최소 1년) → 내용연수 임박, 음수 → 초과
- **계획 연도** = 교체계획 입력값 우선, 없으면 설치연도 + 내용연수 (이미 지난 경우 당해 연도로 집계)
- **Lifecycle Risk** = 설비 상태(1 양호~5 불량) × 중요도(1~5), 15 이상 Critical
- **유지비/교체비(%)** = 최근 연도 설비별 유지관리비 (없으면 설비 대장 연간 유지관리비) / 교체비 × 100
- **EUI** = (전력 MWh + LNG MWh) × 1,000 / 연면적 · **전력 단가** = 전력비(백만원) × 10⁶ / (MWh × 1,000)
- 비용이 입력되지 않은 항목은 0 으로 추정하지 않고 '미산정'으로 별도 표시합니다 · 단위 {C.MONEY_LABEL}
""")

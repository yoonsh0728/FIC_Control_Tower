import pandas as pd
import streamlit as st

from components.tables import numfmt

import config
from components.forms import na_text, next_steps, opt_int, site_form
from components.kpi_cards import fmt_money, kpi_row
from components.sidebar import demo_tag, page_header, section, setup_page
from database import db
from services.capex_calculator import calculate_capex
from services.portfolio_metrics import project_controls

setup_page("Facility Intelligence")
page_header("Facility Intelligence", "사업장(현장)을 등록하고 기본 정보를 관리합니다 — 모든 분석의 출발점", "MODULE 02", ko="설비 인텔리전스")

# fixed slot: keeps the element count above the tabs constant, so the open tab survives a save / error
_flash = st.empty()
if msg := st.session_state.pop("flash", None):
    _flash.success(msg)
_next = st.empty()
if st.session_state.pop("next_steps", None) == "site":
    next_steps(_next, "방금 등록한 사업장으로 이어서 작업하세요", [
        ("pages/03_investment_planning.py", "Add Investment Project (투자사업 추가)",
         "New (신규 등록) 탭에서 이 사업장이 미리 선택되어 있습니다"),
        ("pages/04_engineering_review.py", "Register Equipment (설비 등록)",
         "Equipment Review (설비 투자 검토) 탭에서 설비를 등록합니다"),
        ("pages/06_facility_lifecycle.py", "Enter O&M · Energy (유지보수비·에너지 입력)",
         "준공 후 운영 데이터를 쌓아 교체 시점을 분석합니다")])

sites = db.list_sites()
tab_list, tab_global, tab_new, tab_edit, tab_types = st.tabs(["Overview (사업장 현황)", "Global Compare (국가별 비교·환율)", "New (신규 등록)", "Edit (수정·삭제)", "Categories (분류 관리)"])

with tab_list:
    if sites.empty:
        st.info("등록된 사업장이 없습니다.")
    else:
        f1, f2, f3 = st.columns(3)
        fc = f1.multiselect("국가", sorted(sites.country.unique()))
        fi = f2.multiselect("산업", sorted(sites.industry.dropna().unique()))
        ft = f3.multiselect("시설 유형", sorted(sites.facility_type.dropna().unique()))
        mask = pd.Series(True, index=sites.index)
        for col, chosen in [("country", fc), ("industry", fi), ("facility_type", ft)]:
            if chosen:
                mask &= sites[col].isin(chosen)
        view = sites[mask]
        view = view.assign(구분=view.is_demo.map({1: "DEMO", 0: "사용자"}),
                           completion_year=[na_text(opt_int(v)) for v in view.completion_year],
                           aging_score=[na_text(opt_int(v)) for v in view.aging_score])
        st.dataframe(view[["구분", "name", "country", "city", "industry", "facility_type", "gfa_m2", "completion_year",
                           "status", "aging_score", "project_count"]].rename(columns={
            "name": "사업장명", "country": "국가", "city": "도시", "industry": "산업", "facility_type": "시설유형",
            "gfa_m2": "연면적(m²)", "completion_year": "준공연도", "status": "운영상태", "aging_score": "노후도",
            "project_count": "프로젝트"}), hide_index=True, use_container_width=True, column_config=numfmt())
        chk = sites[(sites.completion_year == 2000) & (sites.aging_score == 3)]
        if len(chk):
            with st.expander(f"Needs Review (확인 필요) — {len(chk)}건: 준공연도 2000 · 노후도 3"):
                st.caption("이전 버전 입력 화면의 기본값(준공연도 2000, 노후도 3)과 같은 조합입니다. 실제 값인지 확인해 주세요. "
                           "자동으로 수정하지 않습니다 — 모르는 값이면 아래 Edit Site 에서 Unknown (모름) 으로 바꿔 저장하세요.")
                st.dataframe(chk[["name", "country", "completion_year", "aging_score"]].rename(columns={
                    "name": "사업장명", "country": "국가", "completion_year": "준공연도", "aging_score": "노후도"}),
                    hide_index=True, use_container_width=True)

        section("Site Detail")
        ids = sites.id.tolist()
        sel = st.session_state.get("selected_site_id")
        if sel in ids and st.session_state.get("detail_site") != sel:
            st.session_state["detail_site"] = sel      # follow navigation / new registration
        sid = st.selectbox("사업장 상세", ids, format_func=lambda i: sites.set_index("id").name[i], key="detail_site")
        st.session_state["selected_site_id"] = int(sid)
        s = db.get_site(int(sid))
        projs = project_controls(db.list_projects(site_id=int(sid)))
        cap_items = db.list_capex_items()
        cap_items = cap_items[cap_items.project_id.isin(projs.id)]
        cap = calculate_capex(list(zip(cap_items.category, cap_items.amount)), s["gfa_m2"])
        st.markdown(f"#### {s['name']} {demo_tag(s['is_demo'])}", unsafe_allow_html=True)
        kpi_row([
            {"label": "위치", "value": f"{s['country']}", "sub": s["city"] or ""},
            {"label": "산업 / 시설", "value": s["facility_type"] or "—", "sub": s["industry"] or ""},
            {"label": "연면적", "value": fmt_money(s["gfa_m2"]), "unit": "m²", "sub": f"대지 {fmt_money(s['site_area_m2'])} m²"},
            {"label": "준공 / 노후도", "value": f"{na_text(s['completion_year'])}",
             "sub": f"노후도 {na_text(s['aging_score']) if na_text(s['aging_score']) == '미입력' else str(s['aging_score']) + '/5'} · {s['status']}"},
            {"label": "관련 투자 CAPEX", "value": fmt_money(cap.total), "unit": config.MONEY_UNIT, "sub": f"{len(projs)}개 프로젝트"},
        ])
        c1, c2, c3 = st.columns(3)
        for col, lab, key in [(c1, "기존 주요 설비", "existing_equipment"), (c2, "기존 유틸리티 공급능력", "utility_capacity"),
                              (c3, "증축 및 투자계획", "expansion_plan")]:
            col.markdown(f'<div class="field-l">{lab}</div><div class="field-v">{s[key] or "—"}</div>', unsafe_allow_html=True)
        section("Related Investment Projects")
        if projs.empty:
            st.caption("연결된 프로젝트 없음")
        else:
            st.dataframe(projs[["name", "investment_type", "review_status", "capex_total", "approved_budget",
                                "forecast_final_cost", "budget_variance", "actual_progress"]].rename(columns={
                "name": "투자사업", "investment_type": "유형", "review_status": "상태", "capex_total": "CAPEX",
                "approved_budget": "승인예산", "forecast_final_cost": "예상준공", "budget_variance": "예산편차",
                "actual_progress": "실적공정(%)"}), hide_index=True, use_container_width=True, column_config=numfmt())
            pid = st.selectbox("프로젝트 열기", projs.id, format_func=lambda i: projs.set_index("id").name[i])
            if st.button("Investment Management에서 열기"):
                st.session_state["selected_project_id"] = int(pid)
                st.switch_page("pages/03_investment_planning.py")
        en = db.list_energy_costs()
        en = en[en.site_id == sid]
        if len(en):
            section("Energy Cost", config.MONEY_LABEL)
            st.dataframe(en[["year", "electricity_cost", "lng_cost", "water_cost"]].rename(columns={
                "year": "연도", "electricity_cost": "전력", "lng_cost": "LNG", "water_cost": "용수"}), hide_index=True,
                         column_config=numfmt({"연도": st.column_config.NumberColumn(format="%d")}))
        section("Engineering Summary", "Engineering Review 연동")
        from services import asset_rules as ar
        from services import utility_calculator as uc
        ur, eq = db.list_utility_reviews(int(sid)), db.list_equipment(int(sid))
        stat = []
        for r in ur.itertuples():
            loads = db.list_utility_loads(int(r.id))
            try:
                c = uc.evaluate_capacity([uc.Load(x.name, x.quantity, x.unit_load, x.load_group or "") for x in loads.itertuples()],
                                         r.unit, None if pd.isna(r.existing_capacity) else r.existing_capacity,
                                         0 if pd.isna(r.existing_load) else r.existing_load, r.diversity_factor,
                                         r.design_margin_pct, r.reserve_target_pct,
                                         None if pd.isna(r.power_factor) else r.power_factor)
                stat.append((r.utility, r.unit, c.status, c.expansion_needed))
            except ValueError:
                stat.append((r.utility, r.unit, "오류", None))
        pill = {"부족": "late", "예비율 미달": "risk", "적정": "ok", "판단불가": "hold", "오류": "hold"}
        g1, g2 = st.columns(2)
        with g1, st.container(key="card_site_util"):
            st.markdown('<div class="card-h"><span class="t">Utility Capacity</span><span class="s">공급능력 vs 수요</span></div>'
                        + ("".join(f'<div class="list-row"><div class="m">{u} <span class="d">({un})</span></div>'
                                   f'<div class="r"><span class="pill {pill[stt]}">{stt}</span> '
                                   f'<span class="d">{"" if ex is None else f"증설 {ex:,.0f} {un}"}</span></div></div>' for u, un, stt, ex in stat)
                           or '<div class="empty">유틸리티 검토 없음</div>'), unsafe_allow_html=True)
        with g2, st.container(key="card_site_eq"):
            yr = pd.Timestamp.today().year
            rows = []
            for x in eq.itertuples():
                nn = lambda v: None if v is None or (isinstance(v, float) and v != v) else v
                bad_year = ar.future_install(nn(x.install_year), yr)     # stored before the input rule: not used
                a = uc.equipment_assessment(nn(x.existing_capacity), nn(x.required_capacity),
                                            None if bad_year else nn(x.install_year),
                                            nn(x.design_life_years), nn(x.condition_score), None, None, yr)
                if bad_year:
                    a["need"] = ar.INSTALL_YEAR_ISSUE
                tone = "late" if a["need"] == "교체·증설 필요" else "risk" if a["need"] == "교체 계획 수립" else "ok" if a["need"] == "유지" else "hold"
                rows.append(f'<div class="list-row"><div class="m">{x.name} <span class="d">· {x.type_name}</span></div>'
                            f'<div class="r"><span class="pill {tone}">{a["need"]}</span></div></div>')
            st.markdown('<div class="card-h"><span class="t">Major Equipment</span><span class="s">교체·증설 판정</span></div>'
                        + ("".join(rows) or '<div class="empty">등록 설비 없음</div>'), unsafe_allow_html=True)
        st.page_link("pages/04_engineering_review.py", label="Engineering Review에서 상세 보기 →")

with tab_new:
    data = site_form("new_site")
    if data:
        try:
            new_id = db.create_site(data)
            st.session_state["selected_site_id"] = new_id
            st.session_state["flash"] = f"사업장 '{data['name']}' 이(가) 등록되었습니다. (ID {new_id})"
            st.session_state["next_steps"] = "site"
            st.rerun()
        except db.ValidationError as e:
            st.error(str(e))

with tab_edit:
    if sites.empty:
        st.info("수정할 사업장이 없습니다.")
    else:
        eid = st.selectbox("수정할 사업장", sites.id, format_func=lambda i: sites.set_index("id").name[i], key="edit_site")
        s = db.get_site(int(eid))
        data = site_form(f"edit_site_{eid}", s)
        if data:
            try:
                db.update_site(int(eid), data)
                st.session_state["flash"] = f"사업장 '{data['name']}' 이(가) 수정되었습니다."
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))
        section("Delete Site", "연결된 프로젝트가 있으면 삭제할 수 없습니다")
        confirm = st.checkbox(f"'{s['name']}' 삭제를 확인합니다", key=f"confirm_del_{eid}")
        if st.button("삭제", disabled=not confirm, key=f"del_site_{eid}"):
            try:
                db.delete_site(int(eid))
                st.session_state.pop("selected_site_id", None)
                st.session_state["flash"] = f"사업장 '{s['name']}' 이(가) 삭제되었습니다."
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))

with tab_types:
    c1, c2 = st.columns(2)
    for col, table, label in [(c1, "industries", "산업 분류"), (c2, "facility_types", "시설 유형")]:
        with col:
            section(label)
            st.dataframe(db.list_lookup(table)[["name"]], hide_index=True, use_container_width=True, height=260)
            with st.form(f"add_{table}", clear_on_submit=True):
                nm = st.text_input(f"새 {label}")
                if st.form_submit_button("추가"):
                    try:
                        db.add_lookup(table, nm)
                        st.session_state["flash"] = f"{label} '{nm}' 추가됨"
                        st.rerun()
                    except db.ValidationError as e:
                        st.error(str(e))


# ================================================================ Phase 6: global comparison & currency
with tab_global:
    import plotly.graph_objects as go
    from components.charts import style
    from services import currency as fxs
    from services.global_metrics import country_table

    fx = db.list_fx_rates()
    rates = fxs.rate_table(fx)
    section("Country Comparison", "저장된 데이터만 집계 · 업종·용도가 다른 사업장 간 비교는 참고용")
    ct = country_table()
    if ct.empty:
        st.info("등록된 사업장이 없습니다.")
    else:
        cur = st.selectbox("표시 통화", list(rates), key="gl_cur", help="환율은 아래에서 사용자가 입력한 값만 사용합니다.")
        conv = lambda v: None if v is None or pd.isna(v) else fxs.from_krw_million(v, cur, rates)
        unit = f"{cur} million"
        show = pd.DataFrame({
            "국가": ct.country, "지역": ct.region, "현지 통화": ct.currency, "사업장": ct.sites, "투자사업": ct.projects,
            "연면적(m²)": ct.gfa_m2, f"CAPEX ({unit})": ct.capex.map(conv), f"승인예산 ({unit})": ct.approved.map(conv),
            f"예상준공 ({unit})": ct.forecast.map(conv), f"에너지비 최근연도 ({unit})": ct.energy_cost.map(conv),
            f"O&M 최근연도 ({unit})": ct.om_cost.map(conv), "면적당 에너지비 (원/m²)": ct.energy_per_m2, "평균 노후도": ct.avg_aging})
        fmt2 = st.column_config.NumberColumn(format="%,.1f")
        st.dataframe(show, hide_index=True, use_container_width=True,
                     column_config={c: fmt2 for c in show.columns if unit in c} | {
                         "연면적(m²)": st.column_config.NumberColumn(format="localized"),
                         "면적당 에너지비 (원/m²)": st.column_config.NumberColumn(format="%,.0f"),
                         "평균 노후도": st.column_config.NumberColumn(format="%.1f")})
        g1, g2 = st.columns(2, gap="medium")
        with g1, st.container(key="card_gl_capex"):
            d = ct.sort_values("capex")
            fig = go.Figure(go.Bar(x=d.capex.map(conv), y=d.country, orientation="h", marker_color=config.NAVY,
                                   text=[fxs.fmt(conv(v), cur) for v in d.capex], textposition="outside", cliponaxis=False))
            fig = style(fig, 280, f"국가별 CAPEX ({cur})")
            fig.update_xaxes(showticklabels=False, showgrid=False, range=[0, (d.capex.map(conv).max() or 1) * 1.3])
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        with g2, st.container(key="card_gl_energy"):
            d = ct.dropna(subset=["energy_per_m2"]).sort_values("energy_per_m2")
            if d.empty:
                st.markdown('<div class="empty">에너지 비용·연면적 데이터 부족</div>', unsafe_allow_html=True)
            else:
                fig = go.Figure(go.Bar(x=d.energy_per_m2, y=d.country, orientation="h", marker_color=config.ACCENT,
                                       text=[f"{v:,.0f}" for v in d.energy_per_m2], textposition="outside", cliponaxis=False))
                fig = style(fig, 280, "면적당 에너지비 (원/m², 최근 연도)")
                fig.update_xaxes(showticklabels=False, showgrid=False, range=[0, d.energy_per_m2.max() * 1.3])
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        missing = sorted({c for c in ct.currency if c not in rates and c != "—"})
        if missing:
            st.warning(f"현지 통화 환율 미등록: {', '.join(missing)} — 해당 통화로는 표시할 수 없습니다.")

    section("FX Rates", "1 단위당 원화 · 사용자 입력값만 사용 (자동 조회·추정 없음)")
    if len(fx):
        st.dataframe(fx.assign(구분=fx.is_demo.map({1: "DEMO", 0: "USER"}))[["구분", "currency", "krw_per_unit", "as_of", "source"]]
                     .rename(columns={"currency": "통화", "krw_per_unit": "원/단위", "as_of": "기준일", "source": "출처"}),
                     hide_index=True, use_container_width=True)
        st.caption("DEMO 환율은 화면 구성용 고정값이며 실제 시장 환율이 아닙니다.")
    with st.form("fx_form", clear_on_submit=True):
        f1, f2, f3, f4 = st.columns(4)
        c = f1.text_input("통화 코드 *", placeholder="USD")
        r = f2.number_input("원/단위 *", 0.0, value=None, format="%.4f")
        d = f3.date_input("기준일 *", value=None, format="YYYY-MM-DD")
        src = f4.text_input("출처", placeholder="예: 사내 기준환율")
        b1, b2 = st.columns([1, 6])
        if b1.form_submit_button("저장", type="primary"):
            try:
                db.upsert_fx_rate(c, r, d, src)
                st.session_state["flash"] = f"{c.upper()} 환율 저장"
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))
    if len(fx):
        dc = st.selectbox("삭제할 통화", fx.currency.tolist(), key="fx_del_sel")
        if st.button("환율 삭제", key="fx_del"):
            db.delete_fx_rate(dc)
            st.session_state["flash"] = f"{dc} 환율 삭제"
            st.rerun()

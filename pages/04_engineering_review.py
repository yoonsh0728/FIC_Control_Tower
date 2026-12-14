from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.tables import numfmt
from components.forms import UNKNOWN_HINT, na_text, opt_int, score_select
import config
from components.charts import PALETTE, style
from components.kpi_cards import fmt_money, kpi_row
from components.sidebar import demo_tag, page_header, section, setup_page
from database import db
from components.basis_view import basis_inputs
from services import economic_basis as eb
from services import asset_rules as ar
from services import utility_calculator as uc

setup_page("Engineering Review")
page_header("Engineering Review", "전력·용수 등 공급능력이 충분한지, 설비와 설계안이 적절한지 검토합니다", "MODULE 04", ko="기술 검토")
# fixed slot: keeps the element count above the tabs constant, so the open tab survives a save / error
_flash = st.empty()
if msg := st.session_state.pop("flash", None):
    _flash.success(msg)
st.markdown('<div class="note">본 검토는 개략 검토용입니다. 실제 설계는 부하 정의, 제조사 데이터, 피크부하, 시스템 손실, 운전조건을 반영해야 하며 '
            '설계 승인·법정 검토를 대체하지 않습니다.</div>', unsafe_allow_html=True)

sites = db.list_sites()
if sites.empty:
    st.warning("먼저 Facility Intelligence에서 사업장을 등록하세요.")
    st.stop()
site_name = sites.set_index("id").name
projects = db.list_projects()
THIS_YEAR = date.today().year


def flash(m):
    st.session_state["flash"] = m
    st.rerun()


def site_picker(key):
    ids = sites.id.tolist()
    sel = st.session_state.get("selected_site_id")
    if sel in ids and key not in st.session_state:
        st.session_state[key] = sel
    sid = st.selectbox("사업장", ids, format_func=lambda i: site_name[i], key=key)
    st.session_state["selected_site_id"] = int(sid)
    return int(sid)


def capacity_of(review_row) -> uc.CapacityResult:
    loads = db.list_utility_loads(int(review_row.id))
    return uc.evaluate_capacity(
        [uc.Load(r.name, r.quantity, r.unit_load, r.load_group or "") for r in loads.itertuples()],
        review_row.unit, None if pd.isna(review_row.existing_capacity) else review_row.existing_capacity,
        0 if pd.isna(review_row.existing_load) else review_row.existing_load, review_row.diversity_factor,
        review_row.design_margin_pct, review_row.reserve_target_pct,
        None if pd.isna(review_row.power_factor) else review_row.power_factor)


tab_util, tab_equip, tab_design, tab_types = st.tabs(["Utility Capacity (유틸리티 수요·용량)", "Equipment Review (설비 투자 검토)", "Design Options (설계 대안 검토)", "Equipment Types (설비 분류 관리)"])

# ===================================================================== Utility
with tab_util:
    sid = site_picker("util_site")
    reviews = db.list_utility_reviews(sid)
    rows = []
    for r in reviews.itertuples():
        try:
            c = capacity_of(r)
            rows.append({"id": r.id, "유틸리티": r.utility, "단위": r.unit, "관련 프로젝트": r.project_name or "—",
                         "기존 공급능력": c.existing_capacity, "총 수요": c.total_demand, "필요 용량": c.required_capacity,
                         "예비율(%)": c.reserve_pct, "증설 필요량": c.expansion_needed, "판정": c.status})
        except ValueError as e:
            rows.append({"id": r.id, "유틸리티": r.utility, "단위": r.unit, "판정": f"오류: {e}"})
    summ = pd.DataFrame(rows)
    section("Utility Capacity Summary", site_name[sid])
    if summ.empty:
        st.info("이 사업장에 등록된 유틸리티 검토가 없습니다. 아래에서 신규 검토를 등록하세요.")
    else:
        n_short, n_res = (summ.판정 == "부족").sum(), (summ.판정 == "예비율 미달").sum()
        kpi_row([{"label": "검토 유틸리티", "value": len(summ), "sub": "등록 건수"},
                 {"label": "공급 부족", "value": int(n_short), "sub": "총 수요 > 공급능력", "tone": "bad" if n_short else "good"},
                 {"label": "예비율 미달", "value": int(n_res), "sub": "목표 예비율 미확보", "tone": "bad" if n_res else None},
                 {"label": "적정", "value": int((summ.판정 == "적정").sum()), "sub": "증설 불필요"}])
        st.dataframe(summ.drop(columns="id"), hide_index=True, use_container_width=True,
                     column_config={c: st.column_config.NumberColumn(format="localized") for c in
                                    ["기존 공급능력", "총 수요", "필요 용량", "증설 필요량"]} |
                                   {"예비율(%)": st.column_config.NumberColumn(format="%.1f")})

        section("Review Detail")
        rid = st.selectbox("검토 대상", summ.id, format_func=lambda i: f"{summ.set_index('id').유틸리티[i]} ({summ.set_index('id').단위[i]})",
                           key="util_rid")
        r = reviews.set_index("id").loc[rid]
        r_row = reviews[reviews.id == rid].iloc[0]
        c = capacity_of(r_row)
        u = c.unit
        kpi_row([
            {"label": "기존 공급능력", "value": fmt_money(c.existing_capacity), "unit": u, "sub": f"현재 사용 {fmt_money(c.existing_load)} {u}"},
            {"label": "신규 수요", "value": fmt_money(c.new_demand), "unit": u, "sub": f"연결부하 {fmt_money(c.connected_load)} · DF {c.diversity_factor:.2f}"},
            {"label": "총 수요", "value": fmt_money(c.total_demand), "unit": u, "sub": "기존 사용 + 신규"},
            {"label": "여유 / 부족", "value": "—" if c.surplus is None else f"{c.surplus:+,.0f}", "unit": u,
             "sub": "—" if c.reserve_pct is None else f"예비율 {c.reserve_pct:.1f}% (목표 {c.reserve_target_pct:.0f}%)",
             "tone": None if c.surplus is None else ("bad" if c.status != "적정" else "good")},
            {"label": "증설 필요량", "value": fmt_money(c.expansion_needed), "unit": u, "sub": f"판정: {c.status}",
             "tone": "bad" if c.expansion_needed else "good"},
        ] + ([{"label": "필요 수전용량", "value": fmt_money(c.kva), "unit": "kVA", "sub": f"역률 {c.power_factor:.2f} 적용"}] if c.kva else []))
        if r.utility == "냉각 및 냉동":
            st.markdown(f'<div class="note">단위 환산: 필요 용량 {c.required_capacity:,.0f} {u} = '
                        f'{uc.convert(c.required_capacity, u, "kW(th)" if u == "RT" else "RT"):,.0f} {"kW(th)" if u == "RT" else "RT"} '
                        f'(1 USRT = {uc.USRT_KW} kW)</div>', unsafe_allow_html=True)
        g1, g2 = st.columns([1.3, 1])
        fig = go.Figure()
        fig.add_bar(name="기존 사용량", x=["수요"], y=[c.existing_load], marker_color="#A9B7C9")
        for i, (grp, v) in enumerate(c.by_group.items()):
            fig.add_bar(name=f"신규 · {grp}", x=["수요"], y=[v * c.diversity_factor * (1 + c.design_margin_pct / 100)],
                        marker_color=PALETTE[i % len(PALETTE)])
        if c.existing_capacity is not None:
            fig.add_bar(name="기존 공급능력", x=["공급"], y=[c.existing_capacity], marker_color="#0F1B2D")
        fig.add_hline(y=c.required_capacity, line_dash="dash", line_color=config.NEGATIVE,
                      annotation_text=f"필요 용량 {c.required_capacity:,.0f} (예비율 {c.reserve_target_pct:.0f}% 포함)",
                      annotation_position="top left", annotation_font_size=11)
        fig.update_layout(barmode="stack")
        g1.plotly_chart(style(fig, 340, f"수요 vs 공급능력 ({u})"), use_container_width=True)
        with g2:
            st.markdown('<div class="field-l">산출 과정</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="formula">{"<br>".join(c.steps)}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="note">{uc.UTILITIES.get(r.utility, ("", "", "", "Σ"))[3]}</div>', unsafe_allow_html=True)
            for w in c.warnings:
                st.markdown(f'<div class="note">{w}</div>', unsafe_allow_html=True)
            stab = "—" if pd.isna(r.supply_stability) else f"{int(r.supply_stability)}/5"
            st.markdown(f'<div class="field-l">공급 안정성 · 비고</div><div class="field-v">{stab} · {r.notes or "—"}</div>',
                        unsafe_allow_html=True)

        section("Load Schedule", f"단위부하는 검토 단위({u}) 기준 · 근거 기록 필수")
        loads = db.list_utility_loads(int(rid))
        if len(loads):
            ed = st.data_editor(loads[["id", "name", "load_group", "quantity", "unit_load", "source"]], hide_index=True,
                                disabled=["id"], use_container_width=True, key=f"loads_{rid}",
                                column_config={"name": "부하명", "load_group": "구분", "quantity": st.column_config.NumberColumn("수량", min_value=0.0),
                                               "unit_load": st.column_config.NumberColumn(f"단위부하 ({u})", min_value=0.0),
                                               "source": "근거"})
            b1, b2, b3 = st.columns([1, 1, 2])
            if b1.button("부하 변경 저장", key="save_loads"):
                try:
                    for x in ed.itertuples():
                        db.update_utility_load(int(x.id), x.name, x.quantity, x.unit_load, x.load_group or "", x.source or "")
                    flash("부하 목록이 저장되었습니다.")
                except db.ValidationError as e:
                    st.error(str(e))
            did = b2.selectbox("삭제할 부하 ID", loads.id, key="load_del", label_visibility="collapsed")
            if b3.button("선택 부하 삭제", key="del_load"):
                db.delete_utility_load(int(did))
                flash("부하가 삭제되었습니다.")
        with st.form(f"add_load_{rid}", clear_on_submit=True):
            c1, c2, c3, c4, c5 = st.columns([1.4, 0.8, 0.7, 0.9, 1.2])
            nm = c1.text_input("부하명")
            grp = c2.selectbox("구분", ["공정", "생활", "공조", "난방·급탕", "유틸리티", "IT", "기반설비", "기타"])
            q = c3.number_input("수량", min_value=0.0, value=1.0)
            ul = c4.number_input(f"단위부하 ({u})", min_value=0.0, value=None, placeholder="필수")
            src = c5.text_input("근거 (제조사·설계사 자료 등)")
            if st.form_submit_button("부하 추가", type="primary"):
                try:
                    db.add_utility_load(int(rid), nm, q, ul, grp, src)
                    flash("부하가 추가되었습니다.")
                except db.ValidationError as e:
                    st.error(str(e))

    section("Register / Edit Utility Review")
    mode_opts = [None] + summ.id.tolist() if not summ.empty else [None]
    eid = st.selectbox("대상", mode_opts, key="util_edit",
                       format_func=lambda i: "신규 검토" if i is None else f"{reviews.set_index('id').utility[i]} 수정")
    e = reviews.set_index("id").loc[eid].to_dict() if eid else {}
    utils = list(uc.UTILITIES)
    c1, c2 = st.columns(2)
    utility = c1.selectbox("유틸리티", utils, index=utils.index(e["utility"]) if e.get("utility") in utils else 0, key=f"u_util_{eid}")
    units, df_def, margin_def, formula = uc.UTILITIES[utility]
    unit = c2.selectbox("검토 단위", units, index=units.index(e["unit"]) if e.get("unit") in units else 0, key=f"u_unit_{eid}")
    st.markdown(f'<div class="note">{formula}</div>', unsafe_allow_html=True)
    sp = projects[projects.site_id == sid]
    with st.form(f"util_form_{eid}"):
        c1, c2, c3 = st.columns(3)
        pids = [None] + sp.id.tolist()
        cur = e.get("project_id")
        cur = None if cur is None or pd.isna(cur) else int(cur)
        proj = c1.selectbox("관련 투자사업 (선택)", pids, index=pids.index(cur) if cur in pids else 0,
                            format_func=lambda i: "없음 (사업장 전체)" if i is None else sp.set_index("id").name[i])
        nv = lambda v, d=None: d if v is None or (isinstance(v, float) and v != v) else float(v)
        cap = c2.number_input(f"기존 공급능력 ({unit})", min_value=0.0, value=nv(e.get("existing_capacity")), placeholder="미입력 시 판단불가")
        load = c3.number_input(f"기존 사용량·피크 ({unit})", min_value=0.0, value=nv(e.get("existing_load"), 0.0))
        dfac = c1.number_input("동시사용률 (0~1)", min_value=0.01, max_value=1.0, value=nv(e.get("diversity_factor"), df_def), step=0.05)
        mg = c2.number_input("설계 여유율 (%)", min_value=0.0, max_value=100.0, value=nv(e.get("design_margin_pct"), float(margin_def)))
        rs = c3.number_input("목표 예비율 (%)", min_value=0.0, max_value=100.0, value=nv(e.get("reserve_target_pct"), 10.0))
        pf = c1.number_input("역률 (전력 kVA 환산용)", min_value=0.0, max_value=1.0, value=nv(e.get("power_factor"), 0.9 if utility == "전력" else 0.0),
                             step=0.01, disabled=utility != "전력")
        stab = c2.slider("공급 안정성 (1 불안정 ~ 5 안정)", 1, 5, int(nv(e.get("supply_stability"), 3)))
        notes = c3.text_input("비고 (설비 구성 등)", e.get("notes") or "")
        if st.form_submit_button("검토 저장", type="primary"):
            try:
                db.upsert_utility_review(dict(site_id=sid, project_id=proj, utility=utility, unit=unit, existing_capacity=cap,
                                              existing_load=load, diversity_factor=dfac, design_margin_pct=mg,
                                              reserve_target_pct=rs, power_factor=pf if utility == "전력" else None,
                                              supply_stability=stab, notes=notes), eid)
                flash(f"{utility} 검토가 저장되었습니다.")
            except db.ValidationError as ex:
                st.error(str(ex))
    if eid and st.button("이 유틸리티 검토 삭제 (부하 포함)", key="del_util"):
        db.delete_utility_review(int(eid))
        flash("유틸리티 검토가 삭제되었습니다.")

# =================================================================== Equipment
with tab_equip:
    sid = site_picker("eq_site")
    eq = db.list_equipment(sid)
    types = db.list_lookup("equipment_types")
    section("Equipment Investment Screening", "5대 핵심 설비 상세 경제성 · 기타 설비 범용 관리")
    if eq.empty:
        st.info("등록된 설비가 없습니다.")
    else:
        rows = []
        for x in eq.itertuples():
            nn = lambda v: None if v is None or (isinstance(v, float) and v != v) else v
            bad_year = ar.future_install(nn(x.install_year), THIS_YEAR)   # stored before the input rule: not used
            a = uc.equipment_assessment(nn(x.existing_capacity), nn(x.required_capacity),
                                        None if bad_year else nn(x.install_year),
                                        nn(x.design_life_years), nn(x.condition_score), nn(x.capex_estimate),
                                        nn(x.expected_savings), THIS_YEAR)
            if bad_year:
                a["need"] = ar.INSTALL_YEAR_ISSUE
                a["reasons"] = [f"설치연도 {int(nn(x.install_year))} > 현재 연도 {THIS_YEAR}"] + a["reasons"]
            rows.append({"id": x.id, "분류": x.type_name, "핵심": "●" if x.is_core else "", "설비명": x.name,
                         "기존 용량": x.existing_capacity, "필요 용량": x.required_capacity, "단위": x.capacity_unit,
                         "용량 부족": a["capacity_gap"] if (a["capacity_gap"] or 0) > 0 else None,
                         "사용연수": na_text(a["age"]), "내용연수": na_text(nn(x.design_life_years)), "상태(1~5)": na_text(nn(x.condition_score)),
                         "초기 투자비": x.capex_estimate, "연간 에너지비": x.annual_energy_cost,
                         "연간 유지관리비": x.annual_maintenance_cost, "예상 교체비": x.replacement_cost,
                         "예상 절감액": x.expected_savings, "단순 회수(년)": a["simple_payback"],
                         "판정": a["need"], "근거": ", ".join(a["reasons"]) or
                         ("용량·설치연도·상태 미입력 — 입력 후 판정됩니다" if a["need"] == "판단불가" else "—")})
        er = pd.DataFrame(rows)
        need = (er.판정 == "교체·증설 필요").sum()
        kpi_row([{"label": "등록 설비", "value": len(er), "sub": f"핵심 설비 {int((er.핵심 == '●').sum())}건"},
                 {"label": "교체·증설 필요", "value": int(need), "sub": "용량 부족·내용연수 초과·상태 불량", "tone": "bad" if need else "good"},
                 {"label": "필요 투자비 합계", "value": fmt_money(er.loc[er.판정 == "교체·증설 필요", "초기 투자비"].sum()),
                  "unit": config.MONEY_UNIT, "sub": "교체·증설 필요 설비"},
                 {"label": "연간 에너지비", "value": fmt_money(er["연간 에너지비"].sum()), "unit": config.MONEY_UNIT, "sub": "등록 설비 합계"},
                 {"label": "예상 절감액", "value": fmt_money(er["예상 절감액"].sum()), "unit": config.MONEY_UNIT, "sub": "연간, 교체 시"}])
        money = ["기존 용량", "필요 용량", "용량 부족", "초기 투자비", "연간 에너지비", "연간 유지관리비", "예상 교체비", "예상 절감액"]
        st.dataframe(er.drop(columns="id"), hide_index=True, use_container_width=True,
                     column_config={c: st.column_config.NumberColumn(format="localized") for c in money}
                                   | {"단순 회수(년)": st.column_config.NumberColumn(format="%.1f")})
        st.caption("단순 회수(년) = 초기 투자비 ÷ 연간 예상 절감액 (할인·상승률 미반영 개략값). "
                   "공통 경제성 기준의 NPV·IRR 은 Investment Planning › Life Cycle Cost 에서 확인합니다. "
                   "내용연수 판정: 잔존수명 ≤ 내용연수의 20% → 임박, 잔존수명 < 0 → 초과 (전 화면 공통).")
        chk = eq[(eq.install_year == 2010) & (eq.design_life_years == 15) & (eq.condition_score == 3)]
        if len(chk):
            with st.expander(f"Needs Review (확인 필요) — {len(chk)}건: 설치연도 2010 · 내용연수 15 · 상태 3"):
                st.caption("이전 버전 입력 화면의 기본값(2010 · 15년 · 3)과 같은 조합입니다. 실제 값인지 확인해 주세요. "
                           "자동으로 수정하지 않습니다 — 모르는 값이면 아래 Register / Edit Equipment 에서 Unknown (모름) 으로 바꿔 저장하세요.")
                st.dataframe(chk[["name", "type_name", "install_year", "design_life_years", "condition_score"]].rename(columns={
                    "name": "설비명", "type_name": "분류", "install_year": "설치연도", "design_life_years": "내용연수",
                    "condition_score": "상태"}), hide_index=True, use_container_width=True)
        g1, g2 = st.columns(2)
        cap_df = er.dropna(subset=["기존 용량", "필요 용량"]).copy()
        if len(cap_df):
            cap_df["ratio"] = cap_df["필요 용량"] / cap_df["기존 용량"].replace(0, float("nan")) * 100
            fig = go.Figure(go.Bar(y=cap_df.설비명, x=cap_df.ratio, orientation="h",
                                   marker_color=[config.NEGATIVE if v > 100 else config.ACCENT for v in cap_df.ratio],
                                   text=[f"{v:.0f}%" for v in cap_df.ratio], textposition="outside", cliponaxis=False))
            fig.add_vline(x=100, line_dash="dash", line_color="#5F6B7A")
            g1.plotly_chart(style(fig, 300, "필요 용량 / 기존 용량 (%) — 100% 초과 시 부족"), use_container_width=True)
        pb = er.dropna(subset=["초기 투자비"])
        if len(pb):
            fig = go.Figure([go.Bar(name="초기 투자비", x=pb.설비명, y=pb["초기 투자비"], marker_color="#0F1B2D"),
                             go.Bar(name="연간 에너지비", x=pb.설비명, y=pb["연간 에너지비"], marker_color="#7A9CC6"),
                             go.Bar(name="예상 절감액(연)", x=pb.설비명, y=pb["예상 절감액"], marker_color=config.POSITIVE)])
            fig.update_layout(barmode="group")
            g2.plotly_chart(style(fig, 300, f"설비별 투자비 · 운영비 ({config.MONEY_UNIT})"), use_container_width=True)
        st.markdown('<div class="note">판정 기준: 필요 용량 > 기존 용량, 사용연수 ≥ 내용연수, 상태 점수 ≥ 4 중 하나 → 교체·증설 필요 · '
                    '사용연수 ≥ 내용연수 80% → 교체 계획 수립. 단순 회수기간 = 초기 투자비 / 예상 절감액 (절감액 ≤ 0 → 표시 안 함). '
                    'LCC·NPV 상세 분석은 Phase 3 LCC 엔진에서 제공됩니다.</div>', unsafe_allow_html=True)

    section("Register / Edit Equipment")
    eids = [None] + eq.id.tolist()
    xid = st.selectbox("대상", eids, key="eq_edit", format_func=lambda i: "신규 설비" if i is None else eq.set_index("id").name[i])
    x = eq.set_index("id").loc[xid].to_dict() if xid else {}
    tnames = types.name.tolist()
    t_sel = st.selectbox("설비 분류", tnames, index=tnames.index(x["type_name"]) if x.get("type_name") in tnames else 0, key=f"eq_type_{xid}")
    trow = types[types.name == t_sel].iloc[0]
    with st.form(f"eq_form_{xid}"):
        nv = lambda v: None if v is None or (isinstance(v, float) and v != v) else v
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("설비명 *", x.get("name", ""))
        unit = c2.text_input("용량 단위 *", x.get("capacity_unit") or trow.default_unit or "")
        status = c3.text_input("기존 설비 현황", x.get("current_status") or "")
        ec = c1.number_input("기존 설비 용량", min_value=0.0, value=nv(x.get("existing_capacity")), placeholder="—")
        rc = c2.number_input("필요 설비 용량", min_value=0.0, value=nv(x.get("required_capacity")), placeholder="—")
        cond = score_select(c3, "Condition (설비 상태: 1 양호 ~ 5 불량)", x.get("condition_score"))
        yr = c1.number_input("Install Year (설치연도)", min_value=1950, max_value=2100,
                             value=opt_int(x.get("install_year")), placeholder=UNKNOWN_HINT,
                             help=f"허용 범위 1950~{THIS_YEAR}년 (현재 연도보다 늦은 설치연도는 저장되지 않습니다). "
                                  "모르면 비워 두세요 — 잔존수명은 '판단불가'로 표시됩니다")
        life = c2.number_input("Design Life (내용연수, 년)", min_value=1, max_value=60, value=opt_int(x.get("design_life_years")),
                               placeholder=UNKNOWN_HINT, help="모르면 비워 두세요 — 잔존수명은 '판단불가'로 표시됩니다")
        st.markdown(f'<div class="field-l">투자 경제성 ({config.MONEY_LABEL}) — 미확정은 비워두세요</div>', unsafe_allow_html=True)
        d1, d2, d3, d4, d5 = st.columns(5)
        capex = d1.number_input("초기 투자비", min_value=0.0, value=nv(x.get("capex_estimate")), placeholder="—")
        en = d2.number_input("연간 에너지비", min_value=0.0, value=nv(x.get("annual_energy_cost")), placeholder="—")
        mt = d3.number_input("연간 유지관리비", min_value=0.0, value=nv(x.get("annual_maintenance_cost")), placeholder="—")
        rep = d4.number_input("예상 교체비", min_value=0.0, value=nv(x.get("replacement_cost")), placeholder="—")
        sav = d5.number_input("예상 절감액 (연)", min_value=0.0, value=nv(x.get("expected_savings")), placeholder="—")
        notes = st.text_input("비고", x.get("notes") or "")
        if st.form_submit_button("설비 저장", type="primary"):
            try:
                db.upsert_equipment(dict(site_id=sid, type_id=int(trow.id), name=name, capacity_unit=unit, current_status=status,
                                         existing_capacity=ec, required_capacity=rc, condition_score=cond, install_year=yr,
                                         design_life_years=life, capex_estimate=capex, annual_energy_cost=en,
                                         annual_maintenance_cost=mt, replacement_cost=rep, expected_savings=sav, notes=notes), xid)
                flash(f"설비 '{name}' 저장 완료")
            except db.ValidationError as ex:
                st.error(str(ex))
    if xid and st.button("선택 설비 삭제", key="del_eq"):
        db.delete_equipment(int(xid))
        flash("설비가 삭제되었습니다.")

# ================================================================ Design review
with tab_design:
    if projects.empty:
        st.info("투자사업을 먼저 등록하세요.")
    else:
        pids = projects.id.tolist()
        sel = st.session_state.get("selected_project_id")
        pid = st.selectbox("투자사업", pids, index=pids.index(sel) if sel in pids else 0,
                           format_func=lambda i: f"{projects.set_index('id').name[i]} — {projects.set_index('id').site_name[i]}", key="dr_proj")
        drs = db.list_design_reviews(int(pid))
        section("Design Reviews", "설계사·엔지니어링사 제안 대안의 발주처 검토")
        if drs.empty:
            st.info("등록된 설계 검토가 없습니다. 아래에서 검토 건을 등록하세요.")
        else:
            st.dataframe(drs[["title", "submitted_by", "reviewer", "review_date", "verdict", "selected_option"]].rename(columns={
                "title": "검토 건명", "submitted_by": "제출", "reviewer": "검토자", "review_date": "검토일", "verdict": "판정",
                "selected_option": "권고 대안"}).fillna("—"), hide_index=True, use_container_width=True)
            did = st.selectbox("검토 건", drs.id, format_func=lambda i: drs.set_index("id").title[i], key="dr_sel")
            dr = drs.set_index("id").loc[did].to_dict()
            st.markdown(f'#### {dr["title"]} {demo_tag(dr["is_demo"])} '
                        f'<span class="tag">{dr["verdict"] or "미판정"}</span>', unsafe_allow_html=True)
            opts = db.list_design_options(int(did))
            c1, c2 = st.columns(2)
            years, rate = basis_inputs(c1, c2, eb.current(), "dr")         # Phase 7-4: 공통 경제성 기준이 기본값
            if len(opts):
                res = []
                for o in opts.itertuples():
                    scores = {k: getattr(o, k) for k in db.OPTION_SCORES}
                    res.append({"대안": o.label, "설계 용량": o.design_capacity, "단위": o.capacity_unit, "초기 투자비": o.capex,
                                "연간 에너지비": o.annual_energy_cost, "연간 유지관리비": o.annual_maintenance_cost,
                                "개략 생애비용 PV": uc.simple_pv_cost(o.capex, o.annual_energy_cost + o.annual_maintenance_cost, int(years), rate),
                                **{uc.DESIGN_CRITERIA[k][0]: v for k, v in scores.items()},
                                "기술 점수": uc.design_option_score(scores)})
                rd = pd.DataFrame(res)
                low_pv = rd.loc[rd["개략 생애비용 PV"].idxmin(), "대안"]
                top_tech = rd.loc[rd["기술 점수"].idxmax(), "대안"]
                kpi_row([{"label": "비교 대안", "value": len(rd), "sub": "설계사 제안"},
                         {"label": "최저 초기 투자비", "value": rd.loc[rd["초기 투자비"].idxmin(), "대안"].split(":")[0], "sub": f"{rd['초기 투자비'].min():,.0f} {config.MONEY_UNIT}"},
                         {"label": "최저 생애비용 PV", "value": low_pv.split(":")[0], "sub": f"{rd['개략 생애비용 PV'].min():,.0f} · {years}년 · {rate*100:.1f}%"},
                         {"label": "최고 기술 점수", "value": top_tech.split(":")[0], "sub": f"{rd['기술 점수'].max():.1f} / 100"}])
                show = rd.set_index("대안").T
                fmt = lambda v: "—" if v is None or (isinstance(v, float) and v != v) else (f"{v:,.1f}" if isinstance(v, float) else str(v))
                st.dataframe(show.map(fmt), use_container_width=True)
                g1, g2 = st.columns(2)
                radar = go.Figure()
                crit = [v[0] for v in uc.DESIGN_CRITERIA.values()]
                for i, rr in rd.iterrows():
                    radar.add_trace(go.Scatterpolar(r=[rr[c] for c in crit] + [rr[crit[0]]], theta=crit + [crit[0]],
                                                    name=rr["대안"], line_color=PALETTE[i % len(PALETTE)]))
                radar.update_layout(polar=dict(radialaxis=dict(range=[0, 5], tickfont_size=9)))
                g1.plotly_chart(style(radar, 360, "기술 평가 (1~5)"), use_container_width=True)
                fig = go.Figure(go.Scatter(x=rd["개략 생애비용 PV"], y=rd["기술 점수"], mode="markers+text", text=[l.split(":")[0] for l in rd.대안],
                                           textposition="top center", marker=dict(size=14, color=config.ACCENT)))
                fig.update_xaxes(title=f"개략 생애비용 PV ({config.MONEY_UNIT}) — 낮을수록 유리")
                fig.update_yaxes(title="기술 점수 — 높을수록 유리")
                g2.plotly_chart(style(fig, 360, "경제성 vs 기술성"), use_container_width=True)
                st.markdown('<div class="note">기술 점수 = Σ((점수−1)/4 × 가중치)/Σ가중치 × 100 · 가중치: '
                            + ", ".join(f"{v[0]} {v[1]}" for v in uc.DESIGN_CRITERIA.values())
                            + ' · 개략 생애비용 PV = CAPEX + (에너지비+유지관리비) × 연금현가계수 (상승률·교체비 미반영, Phase 3 LCC에서 고도화)</div>',
                            unsafe_allow_html=True)
            else:
                st.info("등록된 설계 대안이 없습니다.")

            section("Owner Verdict", "판단 근거와 보완 요청사항 기록")
            with st.form(f"verdict_{did}"):
                c1, c2, c3 = st.columns(3)
                vopts = ["미판정"] + db.VERDICTS
                verdict = c1.selectbox("검토 결과", vopts, index=vopts.index(dr["verdict"]) if dr.get("verdict") in vopts else 0)
                olabels = ["—"] + opts.label.tolist()
                selopt = c2.selectbox("권고 대안", olabels, index=olabels.index(dr["selected_option"]) if dr.get("selected_option") in olabels else 0)
                rdate = c3.date_input("검토일", date.fromisoformat(dr["review_date"]) if dr.get("review_date") else date.today())
                rationale = st.text_area("판단 근거 *", dr.get("rationale") or "")
                requests = st.text_area("보완 요청사항 (적정 이외 판정 시 필수)", dr.get("requests") or "")
                if st.form_submit_button("판정 저장", type="primary"):
                    try:
                        db.upsert_design_review(dict(project_id=int(pid), title=dr["title"], submitted_by=dr["submitted_by"],
                                                     reviewer=dr["reviewer"], review_date=rdate, verdict=verdict,
                                                     selected_option=None if selopt == "—" else selopt,
                                                     rationale=rationale, requests=requests), int(did))
                        flash("검토 결과가 저장되었습니다.")
                    except db.ValidationError as ex:
                        st.error(str(ex))

            section("Add / Edit Design Option")
            oids = [None] + opts.id.tolist()
            oid = st.selectbox("대상", oids, key=f"opt_sel_{did}", format_func=lambda i: "신규 대안" if i is None else opts.set_index("id").label[i])
            o = opts.set_index("id").loc[oid].to_dict() if oid else {}
            with st.form(f"opt_form_{did}_{oid}"):
                nv = lambda v, d=None: d if v is None or (isinstance(v, float) and v != v) else v
                c1, c2, c3, c4 = st.columns(4)
                label = c1.text_input("대안명 *", o.get("label", ""))
                desc = c2.text_input("구성 개요", o.get("description") or "")
                dcap = c3.number_input("설계 용량", min_value=0.0, value=nv(o.get("design_capacity")), placeholder="—")
                cunit = c4.text_input("단위", o.get("capacity_unit") or "")
                capex = c1.number_input(f"초기 투자비 * ({config.MONEY_UNIT})", min_value=0.0, value=nv(o.get("capex")), placeholder="필수")
                en = c2.number_input("연간 에너지비", min_value=0.0, value=nv(o.get("annual_energy_cost"), 0.0))
                mt = c3.number_input("연간 유지관리비", min_value=0.0, value=nv(o.get("annual_maintenance_cost"), 0.0))
                st.markdown('<div class="field-l">기술 평가 (1 미흡 ~ 5 우수 · 운영 리스크는 5 = 리스크 낮음)</div>', unsafe_allow_html=True)
                cols = st.columns(len(db.OPTION_SCORES))
                sc = {k: col.slider(uc.DESIGN_CRITERIA[k][0], 1, 5, int(nv(o.get(k), 3))) for col, k in zip(cols, db.OPTION_SCORES)}
                if st.form_submit_button("대안 저장", type="primary"):
                    try:
                        db.upsert_design_option(dict(review_id=int(did), label=label, description=desc, design_capacity=dcap,
                                                     capacity_unit=cunit, capex=capex, annual_energy_cost=en,
                                                     annual_maintenance_cost=mt, **sc), oid)
                        flash(f"대안 '{label}' 저장 완료")
                    except db.ValidationError as ex:
                        st.error(str(ex))
            b1, b2 = st.columns(2)
            if oid and b1.button("선택 대안 삭제", key="del_opt"):
                db.delete_design_option(int(oid))
                flash("대안이 삭제되었습니다.")
            if b2.checkbox("이 검토 건 삭제 확인", key=f"drdel_{did}") and b2.button("검토 건 삭제", key="del_dr"):
                db.delete_design_review(int(did))
                flash("검토 건이 삭제되었습니다.")

        section("New Design Review")
        with st.form("new_dr", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            title = c1.text_input("검토 건명 *")
            sub = c2.text_input("제출 (설계사/엔지니어링사)")
            rev = c3.text_input("검토자")
            if st.form_submit_button("검토 건 등록", type="primary"):
                try:
                    db.upsert_design_review(dict(project_id=int(pid), title=title, submitted_by=sub, reviewer=rev,
                                                 review_date=date.today()))
                    flash(f"검토 건 '{title}' 등록 완료")
                except db.ValidationError as ex:
                    st.error(str(ex))

# ===================================================================== Types
with tab_types:
    section("Equipment Types", "● 핵심 5대 설비는 상세 경제성 검토 대상")
    t = db.list_lookup("equipment_types")
    st.dataframe(t.assign(핵심=t.is_core.map({1: "●", 0: ""}))[["핵심", "name", "default_unit"]]
                 .rename(columns={"name": "설비 분류", "default_unit": "기본 단위"}), hide_index=True, use_container_width=True)
    with st.form("add_type", clear_on_submit=True):
        nm = st.text_input("새 설비 분류 (예: 클린룸 FFU, 폐수처리, 질소 발생기)")
        if st.form_submit_button("추가"):
            try:
                db.add_lookup("equipment_types", nm)
                flash(f"설비 분류 '{nm}' 추가")
            except db.ValidationError as ex:
                st.error(str(ex))

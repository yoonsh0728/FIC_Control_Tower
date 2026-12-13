import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.tables import numfmt

import config
from components.charts import donut, style
from components.forms import next_steps, project_form
from components.kpi_cards import fmt_money, kpi_row
from components.sidebar import demo_tag, page_header, section, setup_page
from database import db
from services import economic_basis as eb
from services import investment_analyzer as ia
from services import report_generator
from services.capex_calculator import calculate_capex
from services.portfolio_metrics import project_controls

setup_page("Investment Planning")
page_header("Investment Planning", "투자사업을 만들고 투자비(CAPEX)를 계산하며, 여러 대안 중 가장 유리한 안을 고릅니다", "MODULE 03", ko="투자 계획")
# fixed slot: keeps the element count above the tabs constant, so the open tab survives a save / error
_flash = st.empty()
if msg := st.session_state.pop("flash", None):
    _flash.success(msg)
_next = st.empty()
if st.session_state.pop("next_steps", None) == "project":
    next_steps(_next, "방금 등록한 투자사업으로 이어서 작업하세요", [
        (None, "Enter CAPEX (투자비 입력)",
         "Project Detail (투자사업 상세) 탭 → CAPEX (투자비) 탭에서 항목을 추가합니다"),
        (None, "Compare Alternatives (대안 비교)",
         "같은 화면의 Alternatives (투자 대안 비교) 탭에서 A·B·C안을 비교합니다"),
        ("pages/05_project_management.py", "Manage Contract · Schedule (계약·일정 관리)",
         "착수 후 계약·변경·일정·집행을 관리합니다")])

sites, projects = db.list_sites(), db.list_projects()
if sites.empty:
    st.warning("먼저 Facility Intelligence 에서 사업장을 등록하세요. 투자사업은 반드시 사업장에 연결됩니다.")
    st.stop()

tab_list, tab_new, tab_detail, tab_lcc, tab_basis = st.tabs(["Projects (투자사업 목록)", "New (신규 등록)", "Project Detail (투자사업 상세)",
                                                             "Life Cycle Cost (생애주기 비용·경제성)", "Economic Basis (공통 경제성 기준)"])

with tab_list:
    if projects.empty:
        st.info("등록된 투자사업이 없습니다.")
    else:
        ctl = project_controls(projects)
        ctl["구분"] = ctl.is_demo.map({1: "DEMO", 0: "사용자"})
        st.dataframe(ctl[["구분", "priority", "name", "site_name", "investment_type", "review_status", "capex_total",
                          "approved_budget", "forecast_final_cost", "budget_variance"]].rename(columns={
            "priority": "우선순위", "name": "투자사업", "site_name": "사업장", "investment_type": "유형",
            "review_status": "상태", "capex_total": "CAPEX", "approved_budget": "승인예산",
            "forecast_final_cost": "예상준공", "budget_variance": "예산편차"}), hide_index=True, use_container_width=True, column_config=numfmt())
        if st.button("Excel 내보내기"):
            p = report_generator.export_investment_summary(ctl, db.list_capex_items())
            st.download_button("다운로드", p.read_bytes(), file_name=p.name)

with tab_new:
    data = project_form("new_project", sites)
    if data:
        try:
            pid = db.create_project(data)
            st.session_state["selected_project_id"] = pid
            st.session_state["flash"] = f"투자사업 '{data['name']}' 등록 완료 (ID {pid}). 상세 탭에서 CAPEX를 입력하세요."
            st.session_state["next_steps"] = "project"
            st.rerun()
        except db.ValidationError as e:
            st.error(str(e))

with tab_lcc:
    from components import lcc_view
    lcc_view.render("ip_lcc", st.session_state.get("selected_project_id"))

with tab_basis:
    from components import basis_view
    basis_view.render("ip_basis")

with tab_detail:
    if projects.empty:
        st.info("투자사업을 먼저 등록하세요.")
        st.stop()
    ids = projects.id.tolist()
    sel = st.session_state.get("selected_project_id")
    pid = st.selectbox("투자사업 선택", ids, index=ids.index(sel) if sel in ids else 0,
                       format_func=lambda i: f"{projects.set_index('id').name[i]} — {projects.set_index('id').site_name[i]}")
    st.session_state["selected_project_id"] = int(pid)
    p = db.get_project(int(pid))
    pc_row = project_controls(projects[projects.id == pid]).iloc[0]

    st.markdown(f"#### {p['name']} {demo_tag(p['is_demo'])}", unsafe_allow_html=True)
    st.caption(f"사업장: {p['site_name']} ({p['country']}) · 유형: {p['investment_type']} · 상태: {p['review_status']} · 우선순위: {p['priority']}")

    sub_info, sub_capex, sub_alt, sub_edit = st.tabs(["Summary (개요)", "CAPEX (투자비)", "Alternatives (투자 대안 비교)", "Edit (수정·삭제)"])

    with sub_info:
        c1, c2 = st.columns(2)
        for col, lab, key in [(c1, "투자 목적", "purpose"), (c1, "투자 필요성", "necessity"), (c1, "투자 배경", "background"),
                              (c2, "투자 범위", "scope"), (c2, "기대효과", "expected_benefit")]:
            col.markdown(f'<div class="field-l">{lab}</div><div class="field-v">{p[key] or "—"}</div>', unsafe_allow_html=True)
        c2.markdown(f'<div class="field-l">투자 일정</div><div class="field-v">{p["start_date"] or "미정"} ~ {p["end_date"] or "미정"}</div>', unsafe_allow_html=True)
        section("Budget Control", config.MONEY_LABEL)
        fc = pc_row.forecast_final_cost
        kpi_row([
            {"label": "승인예산", "value": fmt_money(p["approved_budget"]), "sub": "미승인" if pd.isna(p["approved_budget"]) else config.MONEY_UNIT},
            {"label": "CAPEX (추정)", "value": fmt_money(p["capex_total"]), "sub": "공종별 합계"},
            {"label": "예상 준공금액", "value": fmt_money(fc), "sub": "계약 전 — 산정 불가" if pd.isna(fc) else "계약+변경+추가"},
            {"label": "예산 편차", "value": "—" if pd.isna(pc_row.budget_variance) else f"{pc_row.budget_variance:+,.0f}",
             "sub": "—" if pd.isna(pc_row.budget_variance_pct) else f"{pc_row.budget_variance_pct:+.1f}%",
             "tone": None if pd.isna(pc_row.budget_variance) else ("bad" if pc_row.budget_variance > 0 else "good")},
            {"label": "공정 편차", "value": "—" if pd.isna(pc_row.schedule_variance) else f"{pc_row.schedule_variance:+.1f}%p",
             "sub": "실적 − 계획", "tone": None if pd.isna(pc_row.schedule_variance) else ("bad" if pc_row.schedule_variance < 0 else "good")},
        ])
        if not pd.isna(p["approved_budget"]) and p["capex_total"] > p["approved_budget"]:
            st.warning(f"CAPEX 추정 {p['capex_total']:,.0f} 이(가) 승인예산 {p['approved_budget']:,.0f} 을(를) 초과합니다.")

    with sub_capex:
        items = db.list_capex_items(int(pid))
        res = calculate_capex(list(zip(items.category, items.amount)), p["gfa_m2"])
        kpi_row([
            {"label": "총 CAPEX", "value": fmt_money(res.total), "unit": config.MONEY_UNIT, "sub": "공종별 합계"},
            {"label": "예비비율", "value": "—" if res.contingency_ratio_pct is None else f"{res.contingency_ratio_pct:.1f}%", "sub": "예비비 / (총액−예비비)"},
            {"label": "연면적당 투자비", "value": "—" if res.per_gfa_krw is None else f"{res.per_gfa_krw:,.0f}", "unit": "원/m²",
             "sub": f"(사업장 연면적 {fmt_money(p['gfa_m2'])} m²)"},
            {"label": "항목 수", "value": len(items), "sub": f"{len(res.by_category)}개 공종"},
        ])
        st.markdown(f'<div class="formula">{res.formula}<br>= {" + ".join(f"{v:,.0f}" for v in res.by_category.values()) or "0"} = <b>{res.total:,.0f} {config.MONEY_UNIT}</b>'
                    f'<br>연면적당 투자비 = 총 CAPEX / 연면적</div>', unsafe_allow_html=True)
        for w in res.warnings:
            st.markdown(f'<div class="note">{w}</div>', unsafe_allow_html=True)
        c1, c2 = st.columns([1, 1])
        if res.by_category:
            share = pd.DataFrame({"공종": list(res.by_category), "금액": list(res.by_category.values()),
                                  "비중(%)": [round(v, 1) for v in res.share_pct.values()]})
            c1.dataframe(share, hide_index=True, use_container_width=True,
                         column_config={"금액": st.column_config.NumberColumn(format="localized"),
                                        "비중(%)": st.column_config.NumberColumn(format="%.1f")})
            c2.plotly_chart(donut(share, "공종", "금액", "공종별 투자비 구성"), use_container_width=True)

        section("CAPEX Line Items", "금액 · 내역 · 산출 근거 편집 가능")
        if len(items):
            ed = st.data_editor(items[["id", "category", "description", "amount", "basis"]], hide_index=True,
                                disabled=["id", "category"], key=f"capex_editor_{pid}", use_container_width=True,
                                column_config={"amount": st.column_config.NumberColumn(f"금액 ({config.MONEY_UNIT})", min_value=0.0, format="localized"),
                                               "category": "공종", "description": "내역", "basis": "산출 근거"})
            b1, b2 = st.columns(2)
            if b1.button("변경 저장", key="save_capex"):
                try:
                    for r in ed.itertuples():
                        db.update_capex_item(int(r.id), r.amount, r.description or "", r.basis or "")
                    st.session_state["flash"] = "CAPEX 항목이 저장되었습니다."
                    st.rerun()
                except db.ValidationError as e:
                    st.error(str(e))
            del_id = b2.selectbox("삭제할 항목 ID", items.id, key="capex_del_id")
            if b2.button("항목 삭제", key="del_capex"):
                db.delete_capex_item(int(del_id))
                st.rerun()
        cats = db.list_lookup("cost_categories")
        with st.form("add_capex", clear_on_submit=True):
            st.markdown('<div class="field-l">투자비 항목 추가</div>', unsafe_allow_html=True)
            c1, c2, c3, c4 = st.columns([1, 1, 1.2, 1.2])
            cat = c1.selectbox("공종/항목", cats.id, format_func=lambda i: cats.set_index("id").name[i])
            amt = c2.number_input(f"금액 ({config.MONEY_UNIT})", min_value=0.0, value=None, placeholder="필수")
            desc = c3.text_input("내역")
            basis = c4.text_input("산출 근거 (예: 단가×수량, 견적)")
            if st.form_submit_button("추가", type="primary"):
                try:
                    db.add_capex_item(int(pid), int(cat), amt, desc, basis)
                    st.session_state["flash"] = "투자비 항목이 추가되었습니다."
                    st.rerun()
                except db.ValidationError as e:
                    st.error(str(e))
        with st.expander("공종/투자 항목 추가 (사용자 정의)"):
            with st.form("add_cat", clear_on_submit=True):
                nm = st.text_input("새 공종/항목명 (예: 클린룸, 폐수처리)")
                if st.form_submit_button("추가"):
                    try:
                        db.add_lookup("cost_categories", nm)
                        st.rerun()
                    except db.ValidationError as e:
                        st.error(str(e))

    with sub_alt:
        alts = db.list_alternatives(int(pid))
        st.markdown('<div class="note">개략 비교(연간 금액 일정 가정)입니다. 상승률·교체비·잔존가치를 반영한 상세 분석은 상단 <b>LCC · 경제성 분석</b> 탭을 사용하세요.</div>', unsafe_allow_html=True)
        st.markdown('<div class="note">최저 투자비 안을 자동 추천하지 않습니다. 재무(NPV, CAPEX, 회수기간)와 기술·운영(안정성, 생산영향, 확장성) 기준을 가중 평가합니다.</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        cur_basis = eb.current()
        # 공통 기준을 저장한 경우에만 그 값을 기본값으로 사용 (미설정이면 기존 기본값 15년 · 5% 유지)
        d_years = cur_basis["assumptions"].analysis_years if cur_basis["version"] else 15
        d_rate = cur_basis["assumptions"].discount_rate * 100 if cur_basis["version"] else 5.0
        years = c1.number_input("분석기간 (년)", 1, 50, min(int(d_years), 50))
        rate = c2.number_input("할인율 (%)", 0.0, 30.0, float(min(d_rate, 30.0)), step=0.5) / 100
        labels = alts.label.tolist()
        base_default = next((i + 1 for i, l in enumerate(labels) if "기존" in l), 0)
        baseline = c3.selectbox("기준 대안 (증분 분석)", [None] + labels, index=base_default,
                                format_func=lambda x: "없음 (절대값 비교)" if x is None else x,
                                help="교체·개선 투자는 '기존 설비 유지' 대비 증분 NPV·회수기간으로 판단합니다.")
        with st.expander("평가 가중치 (합계 기준 정규화)"):
            wcols = st.columns(len(ia.DEFAULT_WEIGHTS))
            weights = {k: wc.number_input(k, 0, 100, v, key=f"w_{k}") for wc, (k, v) in zip(wcols, ia.DEFAULT_WEIGHTS.items())}
        if len(alts):
            inputs = [ia.AltInput(r.label, r.initial_capex, r.annual_energy_cost, r.annual_maintenance_cost,
                                  r.annual_other_opex, r.annual_benefit, r.production_impact,
                                  r.operational_stability, r.expandability, r.duration_months) for r in alts.itertuples()]
            try:
                result = pd.DataFrame(ia.compare(inputs, int(years), rate, weights, baseline))
                best = result.sort_values("순위").iloc[0]
                if baseline:
                    pb = best["증분 회수기간(년)"]
                    fin = (f"기준({baseline}) 대비 증분 NPV {best['증분 NPV(기준대비)']:+,.0f}, "
                           f"증분 회수기간 {'회수 불가/해당없음' if pd.isna(pb) else f'{pb:.1f}년'}")
                else:
                    fin = f"NPV {best['NPV']:,.0f}"
                st.success(f"종합평가 1순위: **{best['대안']}** (종합점수 {best['종합점수']}) — {fin}, "
                           f"초기 투자비 {best['초기 투자비']:,.0f} {config.MONEY_UNIT}. 최종 의사결정은 투자심의에서 확정합니다.")
                show = result.set_index("대안").T
                fmt = lambda v: "—" if v is None or (isinstance(v, float) and v != v) else (f"{v:,.1f}" if isinstance(v, float) else str(v))
                st.dataframe(show.map(fmt), use_container_width=True)
                g1, g2 = st.columns(2)
                npv_col = "증분 NPV(기준대비)" if baseline else "NPV"
                fig = go.Figure([go.Bar(name="초기 투자비", x=result["대안"], y=result["초기 투자비"], marker_color=config.NAVY),
                                 go.Bar(name="생애비용 PV", x=result["대안"], y=result["생애비용 PV"], marker_color="#A9B7C9"),
                                 go.Bar(name=npv_col, x=result["대안"], y=result[npv_col], marker_color=config.ACCENT)])
                fig.update_layout(title=f"재무 비교 ({config.MONEY_UNIT}, {years}년, 할인율 {rate*100:.1f}%)", barmode="group")
                g1.plotly_chart(style(fig), use_container_width=True)
                radar = go.Figure()
                for _, r in result.iterrows():
                    radar.add_trace(go.Scatterpolar(r=[r["운영 안정성"], 6 - r["생산중단 영향"], r["확장성"]],
                                                    theta=["운영 안정성", "생산중단 리스크 낮음", "확장성"], fill="toself", name=r["대안"]))
                radar.update_layout(title="기술·운영 평가 (1~5)", polar=dict(radialaxis=dict(range=[0, 5])))
                g2.plotly_chart(style(radar), use_container_width=True)
                # cumulative cost line
                cum = []
                for a in inputs:
                    op = a.annual_energy_cost + a.annual_maintenance_cost + a.annual_other_opex
                    for y in range(0, int(years) + 1):
                        cum.append({"대안": a.label, "연차": y, "누적 순비용": a.initial_capex + (op - a.annual_benefit) * y})
                st.plotly_chart(style(px.line(pd.DataFrame(cum), x="연차", y="누적 순비용", color="대안",
                                              title="누적 순비용 (초기투자 + 운영비 − 기대효과, 비할인 명목)")), use_container_width=True)
                with st.expander("Engine Cross-check (공통 기준 교차 확인)"):
                    st.caption(eb.label(cur_basis))
                    st.caption("같은 대안을 LCC 엔진으로 다시 계산합니다. ① 같은 분석기간·할인율, 상승률 0 → 이 화면 NPV 와 같아야 합니다. "
                               "② 공통 경제성 기준(상승률·물가 반영) → AI 분석이 사용할 NPV 입니다. "
                               "가정: 에너지비는 에너지 단가 상승률, 유지관리비+기타 운영비는 유지관리비 상승률, 기대효과는 물가상승률로 증가. "
                               "이 표는 참고용이며 위 종합평가·순위는 바뀌지 않습니다.")
                    xc = eb.cross_check(inputs, int(years), rate, baseline, cur_basis)
                    st.dataframe(xc, hide_index=True, use_container_width=True,
                                 column_config={c: st.column_config.NumberColumn(format="%.1f") for c in xc.columns if c not in ("대안", "일치")})
                with st.expander("산출식 · 가정"):
                    st.markdown(f"""
- 연간 운영비 = 에너지비 + 유지관리비 + 기타 운영비
- 연간 순편익 = 연간 기대효과 − 연간 운영비 *(기대효과: 매출증대·비용절감 등 대안 도입으로 얻는 연간 효과)*
- NPV = 연간 순편익 × 연금현가계수 − 초기 투자비, 연금현가계수 = (1 − (1+r)^−n)/r = **{ia.annuity_factor(rate, int(years)):.4f}** (r={rate:.3f}, n={years})
- 단순 투자회수기간 = 초기 투자비 / 연간 순편익 — **순편익 ≤ 0 이면 '회수 불가'** (임의 양수 표기 금지)
- ROI = (연간 순편익 × n − 초기 투자비) / 초기 투자비 × 100
- 생애비용 PV = 초기 투자비 + 연간 운영비 × 연금현가계수
- **증분 분석(기준 대안 대비):** Δ초기투자 = CAPEX − CAPEX기준, Δ연간순편익 = (운영비기준 − 운영비) + (기대효과 − 기대효과기준),
  증분 NPV = Δ연간순편익 × 연금현가계수 − Δ초기투자, 증분 회수기간 = Δ초기투자 / Δ연간순편익 (Δ순편익 ≤ 0 → 회수 불가)
- 종합점수 = Σ(기준별 min-max 정규화 점수 × 가중치)/Σ가중치 × 100
- **가정:** 연간 금액 일정(물가·에너지단가 상승률 0), 잔존가치·교체비 미반영 → Phase 3 LCC 엔진에서 고도화
""")
            except ValueError as e:
                st.error(str(e))
        else:
            st.info("등록된 투자 대안이 없습니다. 아래에서 A안/B안/C안을 등록하세요.")

        section("Register / Edit Alternative")
        opts = [None] + alts.id.tolist()
        aid = st.selectbox("대상", opts, format_func=lambda i: "신규 대안" if i is None else alts.set_index("id").label[i], key="alt_sel")
        a = alts.set_index("id").loc[aid].to_dict() if aid else {}
        with st.form(f"alt_form_{aid}", clear_on_submit=aid is None):
            c1, c2, c3 = st.columns(3)
            label = c1.text_input("대안명 *", a.get("label", ""))
            capex_v = c2.number_input("초기 투자비 *", min_value=0.0, value=a.get("initial_capex"), placeholder="필수")
            dur = c3.number_input("사업기간 (월)", min_value=0, value=int(a.get("duration_months") or 0))
            energy_v = c1.number_input("연간 에너지비 *", min_value=0.0, value=a.get("annual_energy_cost"), placeholder="필수(없으면 0)")
            maint = c2.number_input("연간 유지관리비 *", min_value=0.0, value=a.get("annual_maintenance_cost"), placeholder="필수(없으면 0)")
            other = c3.number_input("기타 연간 운영비", min_value=0.0, value=float(a.get("annual_other_opex", 0.0)))
            benefit = c1.number_input("연간 기대효과 (절감·매출증대) *", min_value=0.0, value=a.get("annual_benefit"), placeholder="필수(없으면 0)")
            prod = c2.slider("생산중단 영향 (1 작음 ~ 5 큼)", 1, 5, int(a.get("production_impact") or 3))
            stab = c3.slider("운영 안정성 (1 낮음 ~ 5 높음)", 1, 5, int(a.get("operational_stability") or 3))
            exp = c1.slider("향후 확장성 (1 ~ 5)", 1, 5, int(a.get("expandability") or 3))
            notes = c2.text_input("판단 근거 / 비고", a.get("notes") or "")
            if st.form_submit_button("대안 저장", type="primary"):
                try:
                    db.upsert_alternative(dict(project_id=int(pid), label=label, initial_capex=capex_v, duration_months=dur,
                                               annual_energy_cost=energy_v, annual_maintenance_cost=maint, annual_other_opex=other,
                                               annual_benefit=benefit, production_impact=prod, operational_stability=stab,
                                               expandability=exp, notes=notes), aid)
                    st.session_state["flash"] = f"대안 '{label}' 저장 완료"
                    st.rerun()
                except db.ValidationError as e:
                    st.error(str(e))
        if aid and st.button("선택 대안 삭제"):
            db.delete_alternative(int(aid))
            st.rerun()

    with sub_edit:
        data = project_form(f"edit_project_{pid}", sites, p)
        if data:
            try:
                db.update_project(int(pid), data)
                st.session_state["flash"] = "투자사업이 수정되었습니다."
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))
        section("Delete Project")
        conf = st.checkbox("이 투자사업과 하위 CAPEX·대안·리스크 데이터 삭제를 확인합니다", key=f"pdel_{pid}")
        if st.button("투자사업 삭제", disabled=not conf):
            db.delete_project(int(pid))
            st.session_state.pop("selected_project_id", None)
            st.session_state["flash"] = "투자사업이 삭제되었습니다."
            st.rerun()

"""Module 05 · Project Management (owner level): cost control, EVM, procurement & contracts,
change orders, milestones, risks, decisions and monthly reporting.
Contractor field-execution items (shop drawings, quantities, daily logs, inspections) are out of scope."""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from components.charts import style
from components.format import krw, num, pct
from components.kpi_cards import kpi_row
from components.sidebar import card_header, demo_tag, global_filter, page_header, section, setup_page
from database import db
from services import pm_service, report_generator
from services import project_control as pcx

C = config
setup_page("Project Management")
page_header("Project Management", "계약·변경·일정·비용 집행·리스크를 관리하고 월간 보고서를 만듭니다", "MODULE 05", ko="사업 관리")
# fixed slot: keeps the element count above the tabs constant, so the open tab survives a save / error
_flash = st.empty()
if msg := st.session_state.pop("flash", None):
    _flash.success(msg)

MONEY = st.column_config.NumberColumn(format="localized")


def flash(m):
    st.session_state["flash"] = m
    st.rerun()


def nv(v, d=None):
    return d if v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v) else v


def dt(v):
    v = nv(v)
    return date.fromisoformat(str(v)[:10]) if v else None


def ratio(v):
    return "—" if v is None or v != v else f"{v:.2f}"


# ------------------------------------------------------------------ portfolio scope
gf = global_filter()
sites = db.list_sites()
if gf["country"] != "All":
    sites = sites[sites.country == gf["country"]]
if gf["site_id"]:
    sites = sites[sites.id == gf["site_id"]]
allp = db.list_projects()
scope_ids = allp[allp.site_id.isin(sites.id)].id.tolist()
if not scope_ids:
    st.info("선택한 범위에 등록된 투자사업이 없습니다. Investment Management 에서 투자사업을 먼저 등록하세요.")
    st.stop()

T = pm_service.portfolio_table(scope_ids)
ctrl = T[T.review_status.isin(["승인", "집행중", "준공"])]
ev_ok = ctrl.dropna(subset=["CPI"])
bundles_cache = {}


def bundle(pid):
    if pid not in bundles_cache:
        bundles_cache[pid] = pm_service.project_bundle(pid)
    return bundles_cache[pid]


sum_ev = sum(bundle(i)["evm"].ev for i in ev_ok.id)
sum_ac = sum(bundle(i)["evm"].ac for i in ev_ok.id)
sum_pv = sum(bundle(i)["evm"].pv for i in ev_ok.id)
pend_dec = db.list_decisions()
pend_dec = pend_dec[pend_dec.project_id.isin(scope_ids) & (pend_dec.status == "대기")]
p_cpi = sum_ev / sum_ac if sum_ac else None
p_spi = sum_ev / sum_pv if sum_pv else None
kpi_row([
    {"label": "Controlled Projects", "value": f"{len(ctrl)}", "unit": f"/ {len(T)}", "sub": "승인·집행중·준공"},
    {"label": "Portfolio CPI", "value": ratio(p_cpi), "sub": f"ΣEV / ΣAC · EVM 산정 {len(ev_ok)}건",
     "tone": "bad" if p_cpi is not None and p_cpi < 0.95 else None},
    {"label": "Portfolio SPI", "value": ratio(p_spi), "sub": "ΣEV / ΣPV", "tone": "bad" if p_spi is not None and p_spi < 0.9 else None},
    {"label": "Pending Changes", "value": krw(T.pending_changes.sum()), "sub": f"미결 설계변경 {int(T.pending_co.sum())}건 (승인 전 노출)"},
    {"label": "Late Milestones", "value": f"{int(T.late_milestones.sum())}", "unit": f"/ {int(T.milestones.sum())}",
     "sub": "지연 예상·기한 경과·지연 완료", "tone": "bad" if T.late_milestones.sum() else None},
    {"label": "Pending Decisions", "value": f"{len(pend_dec)}", "sub": "의사결정 대기 안건"},
])

with st.container(key="card_pm_table"):
    card_header("Project Control Summary", "예산·원가(EVM)·일정 통합 현황 · 값이 없는 항목은 입력 데이터 부족 (추정하지 않음)")
    tbl = pd.DataFrame({
        "구분": T.is_demo.map({1: "DEMO", 0: "USER"}), "투자사업": T.name, "사업장": T.site_name, "상태": T.review_status,
        "승인예산": T.approved_budget, "예상준공": T.forecast_final_cost, "예산편차(%)": T.budget_variance_pct,
        "CPI": T.CPI, "SPI": T.SPI, "EAC(CPI)": T.EAC, "미결변경": T.pending_changes,
        "지연 마일스톤": T.late_milestones.astype(int), "실적공정": T.actual_progress})
    for c_ in ["승인예산", "예상준공", "예산편차(%)", "CPI", "SPI", "EAC(CPI)", "미결변경", "실적공정"]:
        tbl[c_] = pd.to_numeric(tbl[c_], errors="coerce")
    tbl["EAC(CPI)"] = tbl["EAC(CPI)"].round(0)
    st.dataframe(tbl, hide_index=True, use_container_width=True, column_config={
        "승인예산": MONEY, "예상준공": MONEY, "EAC(CPI)": MONEY, "미결변경": MONEY,
        "예산편차(%)": st.column_config.NumberColumn(format="%+.1f%%"),
        "CPI": st.column_config.NumberColumn(format="%.2f", help="Cost Performance Index = EV/AC (≥1 양호)"),
        "SPI": st.column_config.NumberColumn(format="%.2f", help="Schedule Performance Index = EV/PV (≥1 양호)"),
        "실적공정": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%")})

# ------------------------------------------------------------------ project selection
section("Project Detail", "프로젝트별 관리 대장")
names = T.set_index("id").name
default = st.session_state.get("selected_project_id")
if st.session_state.get("pm_project") not in scope_ids:
    st.session_state["pm_project"] = default if default in scope_ids else int(ctrl.id.iloc[0] if len(ctrl) else T.id.iloc[0])
pid = st.selectbox("투자사업 선택", scope_ids, key="pm_project", format_func=lambda i: names[i])
st.session_state["selected_project_id"] = pid
B = bundle(pid)
P = B["project"]
st.markdown(f'{demo_tag(P["is_demo"])} &nbsp;<b>{P["name"]}</b> · {P["site_name"]} · {P["investment_type"]} · 상태 <b>{P["review_status"]}</b>'
            f' · 기간 {nv(P["start_date"], "—")} ~ {nv(P["end_date"], "—")}', unsafe_allow_html=True)
for kind, val, m in B["checks"]:
    c1, c2 = st.columns([5, 1], vertical_alignment="center")
    c1.warning(f"데이터 정합성: {m}")
    if kind in ("contract", "change") and c2.button("프로젝트에 반영", key=f"sync_{kind}_{pid}", help="대장 합계를 프로젝트 관리값으로 저장"):
        db.sync_project_controls(pid, contract_amount=val if kind == "contract" else None, change_amount=val if kind == "change" else None)
        flash("대장 합계를 프로젝트 관리값에 반영했습니다.")

tabs = st.tabs(["Cost & EVM (원가·성과 관리)", "Contracts (발주·계약)", "Change Orders (설계변경)", "Schedule (일정·마일스톤)", "Spending (집행 계획·실적)", "Risks (리스크)", "Decisions (의사결정)", "Monthly Report (월간 보고서)"])

# ================================================================ 1. Cost & EVM
with tabs[0]:
    e, chg = B["evm"], B["change_summary"]
    kpi_row([
        {"label": "승인예산 (BAC)", "value": krw(P["approved_budget"])},
        {"label": "예상 준공금액", "value": krw(P["forecast_final_cost"]),
         "sub": "계약 미체결" if pd.isna(P["forecast_final_cost"]) else f"편차 {krw(P['budget_variance'])} ({pct(P['budget_variance_pct'], signed=True)})",
         "tone": "bad" if nv(P["budget_variance"], 0) > 0 else None},
        {"label": "잠재 준공금액", "value": krw(B["exposure"]), "sub": f"+ 미결 변경 {krw(chg['pending'])}"},
        {"label": "CPI", "value": ratio(e.cpi) if e else "—", "sub": pcx.cpi_status(e.cpi) if e else "산정 불가",
         "tone": "bad" if e and e.cpi is not None and e.cpi < 0.95 else None},
        {"label": "SPI", "value": ratio(e.spi) if e else "—", "sub": pcx.cpi_status(e.spi) if e else "산정 불가",
         "tone": "bad" if e and e.spi is not None and e.spi < 0.9 else None},
        {"label": "EAC (CPI 기반)", "value": krw(e.eac) if e else "—", "sub": f"VAC {krw(e.vac)}" if e and e.vac is not None else ""},
    ])
    g1, g2 = st.columns([1.6, 1], gap="medium")
    with g1, st.container(key="card_scurve"):
        card_header("S-Curve · 계획 대비 실적", "월별 집행 계획(PV) · 집행 실적(AC) · 누적")
        sc = B["scurve"]
        if sc.empty:
            st.markdown('<div class="empty">월별 계획·실적이 없습니다. \'집행 계획·실적\' 탭에서 입력하세요.</div>', unsafe_allow_html=True)
        else:
            fig = go.Figure()
            fig.add_bar(x=sc.month, y=sc.planned_amount, name="월 계획", marker_color="#C9D6EA")
            fig.add_bar(x=sc.month, y=sc.amount, name="월 실적", marker_color=C.NAVY)
            fig.add_scatter(x=sc.month, y=sc.cum_plan, name="누적 계획 (PV)", yaxis="y2", line=dict(color="#5B8DEF", width=2, dash="dot"))
            fig.add_scatter(x=sc.month, y=sc.cum_actual, name="누적 실적 (AC)", yaxis="y2", mode="lines+markers",
                            line=dict(color=C.ACCENT, width=2.4))
            if e:
                fig.add_scatter(x=[e.as_of], y=[e.ev], name="EV (기준월)", yaxis="y2", mode="markers",
                                marker=dict(symbol="diamond", size=12, color=C.POSITIVE))
            fig.update_layout(barmode="group", yaxis=dict(title="월 ₩M"), legend=dict(orientation="h", y=1.14, x=0),
                              yaxis2=dict(overlaying="y", side="right", showgrid=False, title="누적 ₩M"))
            st.plotly_chart(style(fig, 330, ""), use_container_width=True, config={"displayModeBar": False})
    with g2, st.container(key="card_evm"):
        card_header("Earned Value", f"기준월 {e.as_of}" if e else "")
        if not e:
            st.markdown(f'<div class="empty">EVM 산정 불가 — {B["evm_error"]}</div>', unsafe_allow_html=True)
        else:
            ev_tbl = pd.DataFrame([
                ("BAC", "승인예산", e.bac), ("PV", "Σ 계획 집행 (기준월까지)", e.pv),
                ("EV", f"실적공정 {num(P['actual_progress'])}% × BAC", e.ev), ("AC", "Σ 집행 실적 (기준월까지)", e.ac),
                ("CV", "EV − AC", e.cv), ("SV", "EV − PV", e.sv), ("EAC", "BAC / CPI", e.eac), ("VAC", "BAC − EAC", e.vac),
                ("TCPI", "(BAC − EV) / (BAC − AC)", e.tcpi)], columns=["지표", "산식", "값"])
            st.dataframe(ev_tbl, hide_index=True, use_container_width=True, column_config={"값": st.column_config.NumberColumn(format="%,.2f")})
            for n in e.notes:
                st.markdown(f'<div class="note">{n}</div>', unsafe_allow_html=True)
            st.markdown('<div class="note">EAC(CPI)는 현 원가 효율 지속 가정의 통계적 추정이며, 예상 준공금액(계약+변경+예상추가)과 별도로 표시합니다.</div>',
                        unsafe_allow_html=True)
    with st.expander("공정률 · 예상 추가비용 업데이트 (월말 마감)"):
        with st.form(f"prog_{pid}"):
            a1, a2, a3 = st.columns(3)
            pp = a1.number_input("계획 공정률 (%)", 0.0, 100.0, float(nv(P["planned_progress"], 0.0)))
            ap = a2.number_input("실적 공정률 (%)", 0.0, 100.0, float(nv(P["actual_progress"], 0.0)))
            ea = a3.number_input(f"예상 추가비용 ({C.MONEY_UNIT})", 0.0, value=float(nv(P["expected_additional"], 0.0)))
            if st.form_submit_button("저장", type="primary"):
                try:
                    db.update_project_progress(pid, pp, ap, ea)
                    flash("공정률·예상 추가비용을 저장했습니다.")
                except db.ValidationError as ex:
                    st.error(str(ex))

# ================================================================ 2. Contracts
with tabs[1]:
    con = B["contracts"]
    if con.empty:
        st.info("등록된 계약이 없습니다.")
    else:
        con = con.assign(award_ratio=[pcx.award_ratio(a, b) for a, b in zip(con.contract_amount, con.estimated_price)])
        signed = con[con.status.isin(["계약 체결", "이행중", "준공·정산"])]
        kpi_row([{"label": "계약 건수", "value": f"{len(signed)}", "unit": f"/ {len(con)}", "sub": "체결 / 전체 발주 패키지"},
                 {"label": "계약금액 합계", "value": krw(signed.contract_amount.sum()), "sub": f"프로젝트 계약금액 {krw(P['contract_amount'])}"},
                 {"label": "평균 낙찰률", "value": pct(signed.award_ratio.mean()), "sub": "계약금액 / 예정가격"},
                 {"label": "평균 입찰 참여", "value": num(signed.bidder_count.mean(), 1), "unit": "개사", "sub": "경쟁성 지표"}])
        st.dataframe(con[["title", "package", "contractor", "procurement_method", "bidder_count", "estimated_price", "contract_amount",
                          "award_ratio", "award_date", "start_date", "end_date", "status"]].rename(columns={
            "title": "계약명", "package": "패키지", "contractor": "계약상대자", "procurement_method": "발주방식", "bidder_count": "입찰참여",
            "estimated_price": "예정가격", "contract_amount": "계약금액", "award_ratio": "낙찰률(%)", "award_date": "계약일",
            "start_date": "착수", "end_date": "완료", "status": "상태"}), hide_index=True, use_container_width=True,
            column_config={"예정가격": MONEY, "계약금액": MONEY, "낙찰률(%)": st.column_config.NumberColumn(format="%.1f")})
    opts = [None] + con.id.tolist()
    cid = st.selectbox("편집할 계약", opts, key=f"con_sel_{pid}", format_func=lambda i: "＋ 신규 계약 등록" if i is None else con.set_index("id").title[i])
    r = con.set_index("id").loc[cid] if cid else {}
    with st.form(f"con_form_{pid}_{cid}"):
        f1, f2, f3, f4 = st.columns(4)
        title = f1.text_input("계약명 *", nv(r.get("title"), ""))
        pkg = f2.text_input("발주 패키지", nv(r.get("package"), ""), placeholder="설계 / 시공 / 설비구매 / 감리·CM")
        ctr = f3.text_input("계약상대자", nv(r.get("contractor"), ""))
        meth = f4.selectbox("발주 방식", db.PROCUREMENT_METHODS, index=db.PROCUREMENT_METHODS.index(r["procurement_method"]) if nv(r.get("procurement_method")) else 0)
        g1, g2, g3, g4 = st.columns(4)
        bc = g1.number_input("입찰 참여사 수", 0, 100, int(nv(r.get("bidder_count"), 0)))
        est = g2.number_input(f"예정가격 ({C.MONEY_UNIT})", 0.0, value=nv(r.get("estimated_price")), placeholder="미정")
        amt = g3.number_input(f"계약금액 ({C.MONEY_UNIT})", 0.0, value=nv(r.get("contract_amount")), placeholder="미체결")
        stt = g4.selectbox("상태", db.CONTRACT_STATUSES, index=db.CONTRACT_STATUSES.index(r["status"]) if cid else 0)
        h1, h2, h3 = st.columns(3)
        aw = h1.date_input("계약일", dt(r.get("award_date")), format="YYYY-MM-DD")
        sd = h2.date_input("착수일", dt(r.get("start_date")), format="YYYY-MM-DD")
        ed = h3.date_input("완료일", dt(r.get("end_date")), format="YYYY-MM-DD")
        notes = st.text_input("비고", nv(r.get("notes"), ""))
        b1, b2 = st.columns([1, 6])
        save = b1.form_submit_button("저장", type="primary")
        dele = b2.form_submit_button("삭제") if cid else False
    if save:
        try:
            db.upsert_contract(dict(project_id=pid, title=title, package=pkg, contractor=ctr, procurement_method=meth, bidder_count=bc,
                                    estimated_price=est, contract_amount=amt, award_date=aw, start_date=sd, end_date=ed, status=stt, notes=notes), cid)
            flash(f"계약 '{title}' 저장 완료")
        except db.ValidationError as ex:
            st.error(str(ex))
    if dele:
        db.delete_contract(cid)
        flash("계약을 삭제했습니다. (연결된 설계변경은 계약 미지정으로 유지)")

# ================================================================ 3. Change orders
with tabs[2]:
    cos, cs = B["changes"], B["change_summary"]
    kpi_row([{"label": "승인 변경액", "value": krw(cs["approved"]) if cs["approved"] >= 0 else "-" + krw(-cs["approved"]),
              "sub": f"공기 영향 {cs['approved_days']:+d}일"},
             {"label": "미결 변경 요청", "value": krw(cs["pending"]), "sub": f"{cs['pending_count']}건 · 공기 영향 {cs['pending_days']:+d}일",
              "tone": "bad" if cs["pending"] > 0 else None},
             {"label": "반려", "value": krw(cs["rejected"])},
             {"label": "변경률", "value": pct(cs["approved"] / P["contract_amount"] * 100 if nv(P["contract_amount"]) else None, signed=True),
              "sub": "승인 변경액 / 계약금액"}])
    if cos.empty:
        st.info("등록된 설계변경·계약변경이 없습니다.")
    else:
        w1, w2 = st.columns([1.3, 1], gap="medium")
        with w1:
            st.dataframe(cos[["title", "contract_title", "reason", "amount", "schedule_days", "status", "requested_date", "decided_date", "rationale"]]
                         .rename(columns={"title": "변경 건명", "contract_title": "계약", "reason": "사유", "amount": "증감액", "schedule_days": "공기(일)",
                                          "status": "상태", "requested_date": "요청일", "decided_date": "결정일", "rationale": "결정 근거"}).fillna("—"),
                         hide_index=True, use_container_width=True, column_config={"증감액": st.column_config.NumberColumn(format="%+,.0f")})
        with w2, st.container(key="card_cobridge"):
            card_header("Budget Bridge", "계약금액 → 잠재 준공금액")
            if nv(P["contract_amount"]) is None:
                st.markdown('<div class="empty">계약금액 미입력</div>', unsafe_allow_html=True)
            else:
                steps = [("계약금액", P["contract_amount"], "absolute"), ("승인 변경", cs["approved"], "relative"),
                         ("예상 추가", nv(P["expected_additional"], 0.0), "relative"), ("미결 변경", cs["pending"], "relative"),
                         ("잠재 준공", None, "total")]
                fig = go.Figure(go.Waterfall(x=[s[0] for s in steps], y=[s[1] or 0 for s in steps], measure=[s[2] for s in steps],
                                             connector=dict(line=dict(color=C.RULE)), increasing=dict(marker_color="#D08A2C"),
                                             decreasing=dict(marker_color=C.POSITIVE), totals=dict(marker_color=C.NAVY),
                                             text=[f"{v:,.0f}" for v in [P["contract_amount"], cs["approved"], nv(P["expected_additional"], 0.0), cs["pending"], B["exposure"]]],
                                             textposition="outside"))
                if nv(P["approved_budget"]):
                    fig.add_hline(y=P["approved_budget"], line=dict(color=C.NEGATIVE, dash="dash"), annotation_text="승인예산")
                fig = style(fig, 280, "")
                fig.update_yaxes(range=[min(P["contract_amount"], nv(P["approved_budget"], 1e18)) * 0.85,
                                        max(nv(B["exposure"], 0), nv(P["approved_budget"], 0)) * 1.08])
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    con = B["contracts"]
    opts = [None] + cos.id.tolist()
    oid = st.selectbox("편집할 변경 건", opts, key=f"co_sel_{pid}", format_func=lambda i: "＋ 신규 변경 요청 등록" if i is None else cos.set_index("id").title[i])
    r = cos.set_index("id").loc[oid] if oid else {}
    with st.form(f"co_form_{pid}_{oid}"):
        f1, f2, f3 = st.columns([2, 1.4, 1])
        title = f1.text_input("변경 건명 *", nv(r.get("title"), ""))
        copts = [None] + con.id.tolist()
        cc = f2.selectbox("관련 계약", copts, index=copts.index(int(r["contract_id"])) if oid and nv(r.get("contract_id")) else 0,
                          format_func=lambda i: "미지정" if i is None else con.set_index("id").title[i])
        reason = f3.selectbox("변경 사유 *", db.CO_REASONS, index=db.CO_REASONS.index(r["reason"]) if oid else 0)
        g1, g2, g3, g4, g5 = st.columns(5)
        amt = g1.number_input(f"증감액 * ({C.MONEY_UNIT}, 감액 −)", value=float(nv(r.get("amount"), 0.0)))
        days = g2.number_input("공기 영향 (일)", -365, 730, int(nv(r.get("schedule_days"), 0)))
        stt = g3.selectbox("상태", db.CO_STATUSES, index=db.CO_STATUSES.index(r["status"]) if oid else 0)
        rq = g4.date_input("요청일", dt(r.get("requested_date")) or (None if oid else date.today()), format="YYYY-MM-DD")
        dd = g5.date_input("결정일", dt(r.get("decided_date")), format="YYYY-MM-DD")
        rat = st.text_area("결정 근거 (승인·반려 시 필수)", nv(r.get("rationale"), ""), height=70)
        b1, b2 = st.columns([1, 6])
        save = b1.form_submit_button("저장", type="primary")
        dele = b2.form_submit_button("삭제") if oid else False
    st.caption("승인된 변경 합계는 프로젝트의 '계약변경 증감액'과 비교되며, 차이가 있으면 상단에서 명시적으로 반영할 수 있습니다 (자동 덮어쓰기 없음).")
    if save:
        try:
            db.upsert_change_order(dict(project_id=pid, contract_id=cc, title=title, reason=reason, amount=amt, schedule_days=days,
                                        status=stt, requested_date=rq, decided_date=dd, rationale=rat), oid)
            flash(f"변경 건 '{title}' 저장 완료")
        except db.ValidationError as ex:
            st.error(str(ex))
    if dele:
        db.delete_change_order(oid)
        flash("변경 건을 삭제했습니다.")

# ================================================================ 4. Milestones
with tabs[3]:
    ms = B["milestones"]
    if ms.empty:
        st.info("등록된 마일스톤이 없습니다.")
    else:
        STC = {"완료": C.POSITIVE, "완료(지연)": "#D08A2C", "지연 예상": C.NEGATIVE, "기한 경과": C.NEGATIVE, "예정": "#5B8DEF"}
        with st.container(key="card_gantt"):
            card_header("Milestone Timeline", f"오늘 {date.today():%Y-%m-%d} · ◇ 계획 · ● 실적/예상")
            fig = go.Figure()
            for _, m in ms.iloc[::-1].iterrows():
                end = nv(m.actual_date) or nv(m.forecast_date)
                if end and end != m.planned_date:
                    fig.add_scatter(x=[m.planned_date, end], y=[m["name"]] * 2, mode="lines", showlegend=False,
                                    line=dict(color=STC[m.status], width=3), hoverinfo="skip")
            fig.add_scatter(x=ms.planned_date, y=ms.name, mode="markers", name="계획일",
                            marker=dict(symbol="diamond-open", size=11, color=C.NAVY, line=dict(width=2)))
            act = ms.assign(x=ms.actual_date.where(ms.actual_date.notna(), ms.forecast_date)).dropna(subset=["x"])
            fig.add_scatter(x=act.x, y=act.name, mode="markers", name="실적 / 예상일",
                            marker=dict(size=11, color=[STC[s] for s in act.status]),
                            text=act.status, hovertemplate="%{y}<br>%{x}<br>%{text}<extra></extra>")
            fig.add_vline(x=str(date.today()), line=dict(color="#98A2B3", dash="dot"))
            fig = style(fig, max(220, 36 * len(ms) + 90), "")
            fig.update_layout(legend=dict(orientation="h", y=1.12, x=0))
            fig.update_yaxes(categoryorder="array", categoryarray=ms.name.tolist()[::-1])
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        st.dataframe(ms[["gate", "name", "planned_date", "forecast_date", "actual_date", "status", "delay_days"]].rename(columns={
            "gate": "Stage Gate", "name": "마일스톤", "planned_date": "계획일", "forecast_date": "예상일", "actual_date": "실적일",
            "status": "상태", "delay_days": "지연(일)"}).fillna({"예상일": "—", "실적일": "—"}), hide_index=True, use_container_width=True)
        st.markdown('<div class="note">지연(일) = (실적일 또는 예상일, 미입력·기한 경과 시 오늘) − 계획일 · 음수는 조기 달성</div>', unsafe_allow_html=True)
    GATES = ["Gate 0 · 구상", "Gate 1 · 타당성", "Gate 2 · 기본설계", "Gate 3 · 투자 승인", "Gate 4 · 실행", "Gate 5 · 준공·인계", "기타"]
    opts = [None] + ms.id.tolist()
    mid = st.selectbox("편집할 마일스톤", opts, key=f"ms_sel_{pid}", format_func=lambda i: "＋ 신규 마일스톤 등록" if i is None else ms.set_index("id").name[i])
    r = ms.set_index("id").loc[mid] if mid else {}
    with st.form(f"ms_form_{pid}_{mid}"):
        f1, f2 = st.columns([2, 1])
        name = f1.text_input("마일스톤명 *", nv(r.get("name"), ""))
        gate = f2.selectbox("Stage Gate", GATES, index=GATES.index(r["gate"]) if mid and r.get("gate") in GATES else 4)
        g1, g2, g3 = st.columns(3)
        pl = g1.date_input("계획일 *", dt(r.get("planned_date")) or date.today(), format="YYYY-MM-DD")
        fc = g2.date_input("예상일 (변경 시)", dt(r.get("forecast_date")), format="YYYY-MM-DD")
        ac = g3.date_input("실적일 (달성 시)", dt(r.get("actual_date")), format="YYYY-MM-DD")
        b1, b2 = st.columns([1, 6])
        save = b1.form_submit_button("저장", type="primary")
        dele = b2.form_submit_button("삭제") if mid else False
    if save:
        try:
            db.upsert_milestone(dict(project_id=pid, name=name, gate=gate, planned_date=pl, forecast_date=fc, actual_date=ac), mid)
            flash(f"마일스톤 '{name}' 저장 완료")
        except db.ValidationError as ex:
            st.error(str(ex))
    if dele:
        db.delete_milestone(mid)
        flash("마일스톤을 삭제했습니다.")

# ================================================================ 5. Plan / actual
with tabs[4]:
    sc = B["scurve"]
    plan_sum = float(B["plans"].planned_amount.sum()) if len(B["plans"]) else 0.0
    act_sum = float(B["actuals"].amount.sum()) if len(B["actuals"]) else 0.0
    kpi_row([{"label": "계획 합계", "value": krw(plan_sum), "sub": f"승인예산 {krw(P['approved_budget'])}",
              "tone": "bad" if nv(P["approved_budget"]) and abs(plan_sum - P["approved_budget"]) > 0.5 else None},
             {"label": "집행 실적 합계", "value": krw(act_sum), "sub": f"프로젝트 집행액 {krw(P['actual_expenditure'])}"},
             {"label": "집행률", "value": pct(act_sum / P["approved_budget"] * 100 if nv(P["approved_budget"]) else None), "sub": "실적 / 승인예산"}])
    if not sc.empty:
        st.dataframe(sc.rename(columns={"month": "월", "planned_amount": "계획", "amount": "실적", "cum_plan": "누적 계획", "cum_actual": "누적 실적"}),
                     hide_index=True, use_container_width=True, height=min(420, 38 + 35 * len(sc)),
                     column_config={c: MONEY for c in ["계획", "실적", "누적 계획", "누적 실적"]})
    st.markdown('<div class="note">집행 실적은 발주자 기성 지급(월 합계) 기준입니다. 입력되지 않은 월은 0으로 보지 않고 공란으로 표시합니다.</div>',
                unsafe_allow_html=True)
    with st.form(f"pa_form_{pid}"):
        f1, f2, f3, f4 = st.columns(4)
        kind = f1.radio("구분", ["계획", "실적"], horizontal=True)
        mon = f2.text_input("월 (YYYY-MM) *", date.today().strftime("%Y-%m"))
        amt = f3.number_input(f"금액 ({C.MONEY_UNIT})", 0.0, step=10.0)
        delete = f4.checkbox("해당 월 삭제")
        if st.form_submit_button("저장", type="primary"):
            try:
                if delete:
                    (db.delete_monthly_plan if kind == "계획" else db.delete_monthly_actual)(pid, mon)
                    flash(f"{mon} {kind} 삭제")
                (db.set_monthly_plan if kind == "계획" else db.set_monthly_actual)(pid, mon, amt)
                flash(f"{mon} {kind} {amt:,.0f} 저장 (같은 월은 덮어씀)")
            except db.ValidationError as ex:
                st.error(str(ex))

# ================================================================ 6. Risks
with tabs[5]:
    rk = B["risks"]
    if rk.empty:
        st.info("등록된 리스크가 없습니다.")
    else:
        h1, h2 = st.columns([1, 1.5], gap="medium")
        with h1, st.container(key="card_heat"):
            card_header("Risk Matrix", "발생 가능성 × 영향도 (Open·Monitoring)")
            op = rk[rk.status != "Closed"]
            z = [[0] * 5 for _ in range(5)]
            for a, b in zip(op.likelihood, op.impact):
                z[int(a) - 1][int(b) - 1] += 1
            score = [[(i + 1) * (j + 1) for j in range(5)] for i in range(5)]
            fig = go.Figure(go.Heatmap(z=score, x=[1, 2, 3, 4, 5], y=[1, 2, 3, 4, 5], showscale=False, hoverinfo="skip",
                                       colorscale=[[0, "#E7F6EE"], [0.2, "#FEF3E2"], [0.45, "#FCD9B6"], [0.6, "#F7B4AE"], [1, "#E0605A"]],
                                       text=[[str(v) if v else "" for v in row] for row in z], texttemplate="<b>%{text}</b>",
                                       textfont=dict(size=15, color=C.INK), xgap=3, ygap=3))
            fig = style(fig, 260, "")
            fig.update_xaxes(title="영향도", dtick=1, showgrid=False)
            fig.update_yaxes(title="발생 가능성", dtick=1, showgrid=False)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        with h2:
            st.dataframe(rk.sort_values("score", ascending=False)[["category", "title", "likelihood", "impact", "score", "level", "owner", "status", "mitigation"]]
                         .rename(columns={"category": "분류", "title": "리스크", "likelihood": "가능성", "impact": "영향", "score": "Score",
                                          "level": "등급", "owner": "담당", "status": "상태", "mitigation": "대응 방안"}),
                         hide_index=True, use_container_width=True)
    opts = [None] + rk.id.tolist()
    rid = st.selectbox("편집할 리스크", opts, key=f"rk_sel_{pid}", format_func=lambda i: "＋ 신규 리스크 등록" if i is None else rk.set_index("id").title[i])
    r = rk.set_index("id").loc[rid] if rid else {}
    with st.form(f"rk_form_{pid}_{rid}"):
        f1, f2 = st.columns([1, 3])
        cats = C.RISK_CATEGORIES
        cat = f1.selectbox("분류 *", cats, index=cats.index(r["category"]) if rid and r.get("category") in cats else 0)
        title = f2.text_input("리스크 내용 *", nv(r.get("title"), ""))
        g1, g2, g3, g4 = st.columns(4)
        lk = g1.slider("발생 가능성", 1, 5, int(nv(r.get("likelihood"), 3)))
        im = g2.slider("영향도", 1, 5, int(nv(r.get("impact"), 3)))
        owner = g3.text_input("담당", nv(r.get("owner"), ""))
        stt = g4.selectbox("상태", db.RISK_STATUSES, index=db.RISK_STATUSES.index(r["status"]) if rid else 0)
        mit = st.text_input("대응 방안", nv(r.get("mitigation"), ""))
        b1, b2 = st.columns([1, 6])
        save = b1.form_submit_button("저장", type="primary")
        dele = b2.form_submit_button("삭제") if rid else False
    if save:
        try:
            db.upsert_risk(dict(project_id=pid, category=cat, title=title, likelihood=lk, impact=im, owner=owner, status=stt, mitigation=mit), rid)
            flash(f"리스크 '{title}' 저장 완료 (Score {lk * im})")
        except db.ValidationError as ex:
            st.error(str(ex))
    if dele:
        db.delete_risk(rid)
        flash("리스크를 삭제했습니다.")

# ================================================================ 7. Decisions
with tabs[6]:
    dec = B["decisions"]
    if dec.empty:
        st.info("등록된 의사결정 안건이 없습니다.")
    else:
        today = date.today().isoformat()
        dec = dec.assign(overdue=[(s == "대기" and isinstance(d, str) and d < today) for s, d in zip(dec.status, dec.due_date)])
        st.dataframe(dec[["title", "category", "requested_by", "due_date", "status", "overdue", "decided_date", "decision"]].rename(columns={
            "title": "안건", "category": "분류", "requested_by": "요청", "due_date": "기한", "status": "상태", "overdue": "기한 경과",
            "decided_date": "결정일", "decision": "결정 내용"}), hide_index=True, use_container_width=True)
    opts = [None] + dec.id.tolist()
    did = st.selectbox("편집할 안건", opts, key=f"dc_sel_{pid}", format_func=lambda i: "＋ 신규 안건 등록" if i is None else dec.set_index("id").title[i])
    r = dec.set_index("id").loc[did] if did else {}
    with st.form(f"dc_form_{pid}_{did}"):
        f1, f2, f3 = st.columns([2.2, 1, 1])
        title = f1.text_input("안건 *", nv(r.get("title"), ""))
        cat = f2.selectbox("분류", db.DECISION_CATEGORIES, index=db.DECISION_CATEGORIES.index(r["category"]) if did and r.get("category") in db.DECISION_CATEGORIES else 0)
        rb = f3.text_input("요청 부서", nv(r.get("requested_by"), ""))
        g1, g2, g3 = st.columns(3)
        due = g1.date_input("결정 기한", dt(r.get("due_date")), format="YYYY-MM-DD")
        stt = g2.selectbox("상태", db.DECISION_STATUSES, index=db.DECISION_STATUSES.index(r["status"]) if did else 0)
        dd = g3.date_input("결정일", dt(r.get("decided_date")), format="YYYY-MM-DD")
        dcs = st.text_area("결정 내용 (결정 완료 시 필수)", nv(r.get("decision"), ""), height=70)
        b1, b2 = st.columns([1, 6])
        save = b1.form_submit_button("저장", type="primary")
        dele = b2.form_submit_button("삭제") if did else False
    if save:
        try:
            db.upsert_decision(dict(project_id=pid, title=title, category=cat, requested_by=rb, due_date=due, status=stt,
                                    decided_date=dd, decision=dcs), did)
            flash(f"안건 '{title}' 저장 완료")
        except db.ValidationError as ex:
            st.error(str(ex))
    if dele:
        db.delete_decision(did)
        flash("안건을 삭제했습니다.")

# ================================================================ 8. Monthly report
with tabs[7]:
    section("Monthly Project Report", "입력·계산된 값만 사용하는 규칙 기반 요약 (임의 수치 생성 없음)")
    with st.container(key="card_mtext"):
        card_header(f"{P['name']} · 월간 요약", "EVM 기준월 = 최종 집행 실적 월")
        st.markdown("\n".join(f"- {t}" for t in report_generator.monthly_text(B)))
    r1, r2 = st.columns([1, 2], vertical_alignment="bottom")
    rng = r1.radio("보고 범위", ["선택 프로젝트", f"현재 범위 전체 ({len(scope_ids)}건)"], horizontal=False)
    month = r2.text_input("보고 기준월 (표지 표기용)", date.today().strftime("%Y-%m"))
    if st.button("Excel 월간 보고서 생성", type="primary"):
        ids = [pid] if rng == "선택 프로젝트" else scope_ids
        path = report_generator.export_monthly_report([bundle(i) for i in ids], month)
        st.download_button("다운로드", path.read_bytes(), file_name=path.name, key="dl_monthly")
        st.caption(f"시트: Cover · Narrative · Cost · EVM · Milestones · Changes · Risks · Decisions — {path.name}")
    from components import ai_panel
    ai_panel.render("pm_ai", pid, title="AI 월간 보고 코멘트")

with st.expander("산출 기준 · Definitions"):
    st.markdown(f"""
- **예상 준공금액** = 계약금액 + 계약변경 증감액 + 예상 추가비용 · **잠재 준공금액** = 예상 준공금액 + 미결(요청·검토중) 변경 증감액
- **EVM** — BAC = 승인예산 · PV = Σ월별 계획(기준월까지) · EV = 실적 공정률 × BAC · AC = Σ월별 집행 실적(기준월까지)
  · CPI = EV/AC · SPI = EV/PV · EAC = BAC/CPI · VAC = BAC − EAC · TCPI = (BAC − EV)/(BAC − AC)
- **낙찰률** = 계약금액 / 예정가격 × 100 · **변경률** = 승인 변경액 / 계약금액 × 100
- **마일스톤 지연** = (실적일 또는 예상일, 미달성·기한 경과 시 오늘) − 계획일
- **Risk Score** = 발생 가능성 × 영향도 (15 이상 Critical) · 단위 {C.MONEY_LABEL}
- 범위: 발주자 관점의 사업관리. 시공사 현장 관리(시공도·물량·작업일보·자재 반입·검측)는 포함하지 않습니다.
""")

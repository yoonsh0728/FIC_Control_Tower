"""LCC & investment economics screen (shared by Investment Planning and Facility Lifecycle)."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from components.charts import PALETTE, style
from components.format import krw, num
from components.kpi_cards import kpi_row
from components.sidebar import demo_tag, section
from database import db
from components.basis_view import period_input
from services import economic_basis as eb
from services import lcc_calculator as L
from services import lcc_service, report_generator

C = config
ALT_COLORS = ["#98A2B3", "#5B8DEF", "#0E2547", "#12805C", "#D08A2C", "#7A5AF8"]


def _flash(m):
    st.session_state["flash"] = m
    st.rerun()


def _nv(v, d=None):
    return d if v is None or (isinstance(v, float) and v != v) else v


def render(key: str = "lcc", project_id: int | None = None):
    sites, projects = db.list_sites(), db.list_projects()
    studies = db.list_lcc_studies()
    section("LCC Studies", "초기 투자비 · 에너지비 · 유지관리비 · 교체비 · 잔존가치 기반 생애주기 비용 분석")
    if studies.empty:
        st.info("등록된 LCC 분석이 없습니다. 아래 '신규 LCC 분석'에서 등록하세요.")
    else:
        st.dataframe(studies[["title", "site_name", "project_name", "equipment_name", "analysis_years", "alt_count", "is_demo"]]
                     .assign(is_demo=studies.is_demo.map({1: "DEMO", 0: "USER"}))
                     .rename(columns={"title": "분석 건명", "site_name": "사업장", "project_name": "투자사업", "equipment_name": "설비",
                                      "analysis_years": "기간(년)", "alt_count": "대안 수", "is_demo": "구분"}).fillna("—"),
                     hide_index=True, use_container_width=True)
        ids = studies.id.tolist()
        default = studies[studies.project_id == project_id].id.tolist() if project_id else []
        sel_key = f"{key}_study"
        if sel_key not in st.session_state and default:
            st.session_state[sel_key] = default[0]
        sid = st.selectbox("분석 건 선택", ids, key=sel_key, format_func=lambda i: studies.set_index("id").title[i])
        _study_detail(int(sid), key, sites, projects)

    section("New LCC Study")
    with st.form(f"{key}_new", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        title = c1.text_input("분석 건명 *")
        site = c2.selectbox("사업장 *", sites.id, format_func=lambda i: sites.set_index("id").name[i]) if len(sites) else None
        cb = eb.current()["assumptions"]          # 기본값 = 공통 경제성 기준 (Settings)
        years = period_input(c3, int(cb.analysis_years), f"{key}_new", in_form=True)   # Phase 7-5: 10/15/20/직접 입력
        d1, d2, d3, d4, d5 = st.columns(5)
        disc = d1.number_input("할인율 (%)", 0.0, 50.0, round(cb.discount_rate * 100, 4), step=0.5)
        infl = d2.number_input("물가상승률 (%)", -10.0, 50.0, round(cb.inflation_rate * 100, 4), step=0.5)
        ee = d3.number_input("에너지 단가 상승률 (%)", -10.0, 50.0, round(cb.energy_escalation * 100, 4), step=0.5)
        me = d4.number_input("유지관리비 상승률 (%)", -10.0, 50.0, round(cb.maintenance_escalation * 100, 4), step=0.5)
        basis = d5.selectbox("금액 기준", ["nominal", "real"], index=0 if cb.basis == "nominal" else 1,
                             format_func=lambda b: "명목 (Nominal)" if b == "nominal" else "실질 (Real)")
        if st.form_submit_button("분석 건 등록", type="primary"):
            try:
                new = db.upsert_lcc_study(dict(title=title, site_id=site, project_id=project_id, analysis_years=years,
                                               discount_rate=disc / 100, inflation_rate=infl / 100, energy_escalation=ee / 100,
                                               maintenance_escalation=me / 100, basis=basis))
                st.session_state[f"{key}_study"] = new
                _flash(f"LCC 분석 '{title}' 등록 완료 — 대안 A/B/C를 추가하세요.")
            except (db.ValidationError, TypeError) as e:
                st.error(str(e))


def _study_detail(sid: int, key: str, sites, projects):
    cur = eb.current()
    saved = lcc_service.assumptions_of(db.list_lcc_studies().set_index("id").loc[sid].to_dict())
    diff = eb.differences(saved, cur)
    # Phase 7-4: results are shown on the common economic basis by default; the study's own saved conditions on request.
    use_common = st.radio("적용 기준", ["공통 경제성 기준", "이 분석 건의 저장 조건"], horizontal=True, key=f"{key}_basis_{sid}",
                          help="공통 기준은 Settings (공통 설정) 화면에서 관리합니다.") == "공통 경제성 기준"
    an = lcc_service.analyze(sid, cur["assumptions"] if use_common else None)
    stdy, a, s, rows = an["study"], an["assumptions"], an["summary"], an["rows"]
    st.markdown(f'#### {stdy["title"]} {demo_tag(stdy["is_demo"])}', unsafe_allow_html=True)
    st.caption(f"사업장 {stdy['site_name']} · 투자사업 {stdy['project_name'] or '—'} · 설비 {stdy['equipment_name'] or '—'}")
    if use_common:
        st.caption("분석 조건 = " + eb.label(cur) + (" · 이 분석 건의 저장 조건과 다른 항목: " + ", ".join(diff) if diff else ""))
    elif diff:
        st.markdown('<div class="note">이 분석 건의 저장 조건으로 계산 중입니다. 공통 경제성 기준'
                    f'{" v" + str(cur["version"]) if cur["version"] else "(기본값)"}과 다른 항목: ' + ", ".join(diff) + '</div>',
                    unsafe_allow_html=True)
    else:
        st.caption("분석 조건 = " + eb.label(cur))

    t_res, t_cf, t_sens, t_in, t_set = st.tabs(["Results (결과 요약)", "Cash Flow (연도별 현금흐름)", "Sensitivity (민감도)", "Alternatives (대안 입력)", "Assumptions (분석 조건)"])

    # ------------------------------------------------------------------ assumptions
    with t_set:
        with st.form(f"{key}_set_{sid}"):
            c1, c2, c3 = st.columns(3)
            title = c1.text_input("분석 건명", stdy["title"])
            years = c2.number_input("분석기간 (년)", 1, 60, int(stdy["analysis_years"]))
            basis = c3.selectbox("금액 기준", ["nominal", "real"], index=0 if stdy["basis"] == "nominal" else 1,
                                 format_func=lambda b: "명목 (Nominal)" if b == "nominal" else "실질 (Real, Fisher 환산)")
            d1, d2, d3, d4 = st.columns(4)
            disc = d1.number_input("할인율 (%)", 0.0, 50.0, float(stdy["discount_rate"]) * 100, step=0.5)
            infl = d2.number_input("물가상승률 (%)", -10.0, 50.0, float(stdy["inflation_rate"]) * 100, step=0.5)
            ee = d3.number_input("에너지 단가 상승률 (%)", -10.0, 50.0, float(stdy["energy_escalation"]) * 100, step=0.5)
            me = d4.number_input("유지관리비 상승률 (%)", -10.0, 50.0, float(stdy["maintenance_escalation"]) * 100, step=0.5)
            labels = ["(없음)"] + rows.label.tolist()
            base = st.selectbox("기준 대안 (NPV·회수기간·ROI 산정 기준)", labels,
                                index=labels.index(stdy["baseline_label"]) if stdy.get("baseline_label") in labels else 0)
            sp = projects[projects.site_id == stdy["site_id"]]
            eq = db.list_equipment(int(stdy["site_id"]))
            e1, e2 = st.columns(2)
            pids = [None] + sp.id.tolist()
            cur_p = None if pd.isna(stdy.get("project_id")) else int(stdy["project_id"])
            proj = e1.selectbox("연결 투자사업", pids, index=pids.index(cur_p) if cur_p in pids else 0,
                                format_func=lambda i: "—" if i is None else sp.set_index("id").name[i])
            eids = [None] + eq.id.tolist()
            cur_e = None if pd.isna(stdy.get("equipment_id")) else int(stdy["equipment_id"])
            equip = e2.selectbox("연결 설비", eids, index=eids.index(cur_e) if cur_e in eids else 0,
                                 format_func=lambda i: "—" if i is None else eq.set_index("id").name[i])
            notes = st.text_input("가정·근거 메모", stdy.get("notes") or "")
            if st.form_submit_button("조건 저장", type="primary"):
                try:
                    db.upsert_lcc_study(dict(title=title, site_id=int(stdy["site_id"]), project_id=proj, equipment_id=equip,
                                             analysis_years=years, discount_rate=disc / 100, inflation_rate=infl / 100,
                                             energy_escalation=ee / 100, maintenance_escalation=me / 100, basis=basis,
                                             baseline_label=None if base == "(없음)" else base, notes=notes), sid)
                    _flash("분석 조건이 저장되었습니다.")
                except db.ValidationError as e:
                    st.error(str(e))
        if st.checkbox("이 LCC 분석 삭제 확인", key=f"{key}_delchk_{sid}") and st.button("분석 삭제", key=f"{key}_del_{sid}"):
            db.delete_lcc_study(sid)
            st.session_state.pop(f"{key}_study", None)
            _flash("LCC 분석이 삭제되었습니다.")
        st.markdown('<div class="formula">' + L.__doc__.split("Conventions (shown in the UI)")[1]
                    .replace("-----------------------------", "").replace("\n", "<br>") + "</div>", unsafe_allow_html=True)

    # ------------------------------------------------------------------ inputs
    with t_in:
        if len(rows):
            show = rows.drop(columns=["study_id"]).copy()
            show["연간 에너지비(백만원)"] = show.energy_use * show.energy_price / L.WON_PER_MILLION
            st.dataframe(show.rename(columns={"label": "대안", "kind": "유형", "initial_capex": "초기 투자비", "energy_use": "에너지 사용량",
                                              "energy_unit": "단위", "energy_price": "단가(원)", "annual_maintenance": "유지관리비/년",
                                              "replacement_cost": "교체비", "replacement_interval": "교체주기(년)",
                                              "residual_value": "잔존가치", "annual_other_benefit": "기타 편익/년"}),
                         hide_index=True, use_container_width=True,
                         column_config={c: st.column_config.NumberColumn(format="localized") for c in
                                        ["초기 투자비", "에너지 사용량", "유지관리비/년", "교체비", "잔존가치", "기타 편익/년", "연간 에너지비(백만원)"]})
        aids = [None] + rows.id.tolist()
        aid = st.selectbox("대안 등록 / 수정", aids, key=f"{key}_alt_{sid}",
                           format_func=lambda i: "신규 대안" if i is None else rows.set_index("id").label[i])
        x = rows.set_index("id").loc[aid].to_dict() if aid else {}
        with st.form(f"{key}_altf_{sid}_{aid}"):
            c1, c2, c3 = st.columns(3)
            label = c1.text_input("대안명 * (예: A안: 기존 설비 유지)", x.get("label", ""))
            kinds = db.LCC_KINDS
            kind = c2.selectbox("유형", kinds, index=kinds.index(x["kind"]) if x.get("kind") in kinds else 0)
            capex = c3.number_input(f"초기 투자비 * ({C.MONEY_UNIT})", min_value=0.0, value=_nv(x.get("initial_capex")), placeholder="필수")
            d1, d2, d3, d4 = st.columns(4)
            use = d1.number_input("연간 에너지 사용량 *", min_value=0.0, value=_nv(x.get("energy_use")), placeholder="필수", step=1000.0)
            unit = d2.text_input("에너지 단위", x.get("energy_unit") or "kWh")
            price = d3.number_input("에너지 단가 (원/단위) *", min_value=0.0, value=_nv(x.get("energy_price")), placeholder="필수")
            maint = d4.number_input(f"연간 유지관리비 * ({C.MONEY_UNIT})", min_value=0.0, value=_nv(x.get("annual_maintenance")), placeholder="필수")
            e1, e2, e3, e4 = st.columns(4)
            rc = e1.number_input("정기 교체비 (현재가)", min_value=0.0, value=float(_nv(x.get("replacement_cost"), 0.0)))
            ri = e2.number_input("교체 주기 (년, 0=없음)", min_value=0, max_value=60, value=int(_nv(x.get("replacement_interval"), 0)))
            rv = e3.number_input("잔존가치 (분석 종료 시, 현재가)", min_value=0.0, value=float(_nv(x.get("residual_value"), 0.0)))
            ob = e4.number_input("기타 연간 편익 (생산증대 등)", min_value=0.0, value=float(_nv(x.get("annual_other_benefit"), 0.0)))
            st.markdown('<div class="field-l">비재무 평가 (1 미흡 ~ 5 우수 · 위험 항목은 5 = 위험 낮음)</div>', unsafe_allow_html=True)
            cols = st.columns(6)
            sc = {k: col.slider(lab, 1, 5, int(_nv(x.get(k), 3)), key=f"{key}_{k}_{sid}_{aid}")
                  for col, (k, lab) in zip(cols, lcc_service.NONFIN.items())}
            if st.form_submit_button("대안 저장", type="primary"):
                try:
                    db.upsert_lcc_alternative(dict(study_id=sid, label=label, kind=kind, initial_capex=capex, energy_use=use,
                                                   energy_unit=unit, energy_price=price, annual_maintenance=maint, replacement_cost=rc,
                                                   replacement_interval=ri or None, residual_value=rv, annual_other_benefit=ob, **sc), aid)
                    _flash(f"대안 '{label}' 저장 완료")
                except db.ValidationError as e:
                    st.error(str(e))
        if aid and st.button("선택 대안 삭제", key=f"{key}_altdel_{sid}"):
            db.delete_lcc_alternative(int(aid))
            _flash("대안이 삭제되었습니다.")

    if s.empty:
        with t_res:
            st.info("대안을 입력하면 LCC·NPV·회수기간이 계산됩니다. (권장: A안 기존 유지 / B안 동일 성능 교체 / C안 고효율·시스템 개선)")
        return

    res = {r.label: r for r in an["results"]}
    order = s.sort_values("LCC")
    best = order.iloc[0]
    colors = {lab: ALT_COLORS[i % len(ALT_COLORS)] for i, lab in enumerate(s["대안"])}

    # ------------------------------------------------------------------ results
    with t_res:
        cand = s[s["대안"] != an["baseline"]] if an["baseline"] else s
        top_npv = cand.loc[cand.NPV.idxmax()] if len(cand) else best
        kpi_row([
            {"label": "최저 LCC 대안", "value": best["대안"].split(":")[0], "sub": f"LCC {krw(best['LCC'])} ({a.analysis_years}년)"},
            {"label": "최고 NPV", "value": krw(top_npv["NPV"]), "sub": f"{top_npv['대안'].split(':')[0]} · " + (f"기준: {an['baseline'].split(':')[0]}" if an["baseline"] else "자체 편익 기준"),
             "tone": "bad" if top_npv["NPV"] < 0 else None},
            {"label": "단순 회수기간", "value": "회수 불가" if pd.isna(top_npv["단순 회수(년)"]) else f"{top_npv['단순 회수(년)']:.1f}", "unit": "" if pd.isna(top_npv["단순 회수(년)"]) else "년",
             "sub": "할인 회수 " + ("—" if pd.isna(top_npv["할인 회수(년)"]) else f"{top_npv['할인 회수(년)']:.1f}년")},
            {"label": "ROI", "value": "—" if pd.isna(top_npv["ROI(%)"]) else f"{top_npv['ROI(%)']:.0f}", "unit": "%" if not pd.isna(top_npv["ROI(%)"]) else "",
             "sub": "IRR " + ("—" if pd.isna(top_npv.get("IRR(%)")) else f"{top_npv['IRR(%)']:.1f}% (명목)") + " · 누적 순편익 / 추가 투자비"},
            {"label": "분석 조건", "value": f"{a.discount_rate*100:.1f}%", "sub": f"할인율 · 에너지 +{a.energy_escalation*100:.1f}%/년 · {'명목' if a.basis == 'nominal' else '실질'}"},
        ])
        g1, g2 = st.columns([1.1, 1], gap="medium")
        with g1, st.container(key=f"card_{key}_stack"):
            st.markdown('<div class="card-h"><span class="t">LCC 구성 비교</span><span class="s">현재가치 · ' + C.MONEY_UNIT + '</span></div>', unsafe_allow_html=True)
            fig = go.Figure()
            for comp, col in [("초기 투자비", "#0E2547"), ("에너지비 PV", "#1E4FA3"), ("유지관리비 PV", "#5B8DEF"), ("교체비 PV", "#A9C3EE"), ("잔존가치 PV", "#12805C")]:
                fig.add_bar(name=comp, x=s["대안"].str.split(":").str[0], y=s[comp], marker_color=col,
                            hovertemplate="%{x} " + comp + ": ₩%{y:,.0f}M<extra></extra>")
            fig.add_scatter(x=s["대안"].str.split(":").str[0], y=s["LCC"], mode="markers+text", name="LCC",
                            text=[f"{v:,.0f}" for v in s.LCC], textposition="top center", marker=dict(color="#B42318", size=9, symbol="diamond"))
            fig.update_layout(barmode="relative")
            st.plotly_chart(style(fig, 340, ""), use_container_width=True, config={"displayModeBar": False})
        with g2, st.container(key=f"card_{key}_cum"):
            st.markdown('<div class="card-h"><span class="t">누적 비용 비교</span><span class="s">누적 현재가치 비용</span></div>', unsafe_allow_html=True)
            fig = go.Figure()
            for lab, r in res.items():
                fig.add_scatter(x=r.flows.year, y=r.flows.cum_pv_cost, mode="lines", name=lab.split(":")[0],
                                line=dict(color=colors[lab], width=2.4), hovertemplate="Y%{x}: ₩%{y:,.0f}M<extra>" + lab + "</extra>")
            fig.update_xaxes(title="Year")
            st.plotly_chart(style(fig, 340, ""), use_container_width=True, config={"displayModeBar": False})

        section("Alternative Comparison", "재무 + 비재무 요소")
        tbl = s.set_index("대안").T
        fmt = lambda v: "—" if v is None or (isinstance(v, float) and v != v) else (f"{v:,.1f}" if isinstance(v, float) else str(v))
        st.dataframe(tbl.map(fmt), use_container_width=True)
        if len(an["nonfin"]):
            g1, g2 = st.columns([1, 1.1], gap="medium")
            with g1, st.container(key=f"card_{key}_radar"):
                st.markdown('<div class="card-h"><span class="t">비재무 평가</span><span class="s">1~5 · 높을수록 유리</span></div>', unsafe_allow_html=True)
                nf = an["nonfin"].fillna(0)
                radar = go.Figure()
                cats = list(nf.columns)
                for lab, r in nf.iterrows():
                    radar.add_trace(go.Scatterpolar(r=list(r.values) + [r.values[0]], theta=cats + [cats[0]], name=lab.split(":")[0],
                                                    line_color=colors.get(lab, "#5B8DEF")))
                radar.update_layout(polar=dict(radialaxis=dict(range=[0, 5], tickfont_size=9)))
                st.plotly_chart(style(radar, 320, ""), use_container_width=True, config={"displayModeBar": False})
            with g2, st.container(key=f"card_{key}_report"):
                st.markdown('<div class="card-h"><span class="t">투자 타당성 검토 요약</span><span class="s">계산 결과 기반 자동 문안</span></div>', unsafe_allow_html=True)
                st.markdown("".join(f'<div class="list-row"><div class="m" style="white-space:normal">{t}</div></div>'
                                    for t in report_generator.feasibility_text(an)), unsafe_allow_html=True)
                if st.button("투자 타당성 보고서 생성 (Excel)", key=f"{key}_rep_{sid}", type="primary"):
                    sens = L.sensitivity(an["alts"], a, an["baseline"], top_npv["대안"]) if an["baseline"] and len(cand) else None
                    p = report_generator.export_feasibility(an, sens)
                    st.session_state[f"{key}_report_path"] = str(p)
                rp = st.session_state.get(f"{key}_report_path")
                if rp:
                    from pathlib import Path
                    if Path(rp).exists():
                        st.download_button("보고서 다운로드", Path(rp).read_bytes(), file_name=Path(rp).name, key=f"{key}_dl_{sid}")

    # ------------------------------------------------------------------ cash flows
    with t_cf:
        lab = st.selectbox("대안", list(res), key=f"{key}_cf_{sid}")
        f = res[lab].flows
        if an["baseline"] and lab != an["baseline"]:
            fig = go.Figure()
            fig.add_bar(x=f.year, y=f.net_saving, name="연간 순절감 (기준 대비)", marker_color=[C.POSITIVE if v >= 0 else C.NEGATIVE for v in f.net_saving])
            fig.add_scatter(x=f.year, y=f.cum_pv_net, name="누적 NPV", mode="lines+markers", line=dict(color=C.NAVY, width=2.2), yaxis="y2")
            fig.add_hline(y=0, line_color="#98A2B3", line_width=1)
            fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False))
            st.plotly_chart(style(fig, 320, f"{lab} — 기준({an['baseline']}) 대비 순절감 및 누적 NPV"), use_container_width=True)
        else:
            fig = go.Figure()
            for comp, nm, col in [("capex", "초기투자", "#0E2547"), ("energy", "에너지비", "#1E4FA3"), ("maintenance", "유지관리비", "#5B8DEF"),
                                  ("replacement", "교체비", "#A9C3EE"), ("residual", "잔존가치(−)", "#12805C")]:
                fig.add_bar(x=f.year, y=f[comp], name=nm, marker_color=col)
            fig.update_layout(barmode="relative")
            st.plotly_chart(style(fig, 320, f"{lab} — 연도별 비용 현금흐름 ({'명목' if a.basis == 'nominal' else '실질'})"), use_container_width=True)
        cols = {"year": "연도", "capex": "초기투자", "energy": "에너지비", "maintenance": "유지관리비", "replacement": "교체비",
                "residual": "잔존가치(−)", "total_cost": "총비용", "discount_factor": "할인계수", "pv_cost": "PV 비용",
                "cum_pv_cost": "누적 PV 비용", "net_saving": "순절감", "pv_net_saving": "PV 순절감", "cum_pv_net": "누적 NPV"}
        view = f[[c for c in cols if c in f]].copy()
        num_cols = [c for c in view.columns if c not in ("year", "discount_factor")]
        view[num_cols] = view[num_cols].round(1) + 0.0          # +0.0 removes "-0"
        view["discount_factor"] = view["discount_factor"].round(4)
        st.dataframe(view.rename(columns=cols), hide_index=True, use_container_width=True, height=420,
                     column_config={v: st.column_config.NumberColumn(format="%.4f" if v == "할인계수" else "localized")
                                    for k, v in cols.items() if k != "year"} | {"연도": st.column_config.NumberColumn(format="%d")})

    # ------------------------------------------------------------------ sensitivity
    with t_sens:
        if use_common and an["alts"]:
            st.markdown('<div class="card-h"><span class="t">에너지 가격 시나리오 (공통 기준)</span>'
                        f'<span class="s">비관 {cur["scenarios"]["비관"]*100:.1f}% · 기준 {cur["scenarios"]["기준"]*100:.1f}% · '
                        f'낙관 {cur["scenarios"]["낙관"]*100:.1f}% / 년 · 다른 조건은 공통 기준과 동일</span></div>', unsafe_allow_html=True)
            sct = eb.scenario_table(an["alts"], an["baseline"], cur)
            st.dataframe(sct.round(1), hide_index=True, use_container_width=True,
                         column_config={c: st.column_config.NumberColumn(format="localized") for c in sct.columns if c != "대안"})
        if not an["baseline"] or s.shape[0] < 2:
            st.info("민감도 분석은 기준 대안이 지정되고 비교 대안이 2개 이상일 때 제공됩니다 ('분석 조건' 탭).")
        else:
            others = [l for l in s["대안"] if l != an["baseline"]]
            tgt = st.selectbox("분석 대상 대안", others, key=f"{key}_sens_{sid}")
            sens = L.sensitivity(an["alts"], a, an["baseline"], tgt)
            fig = go.Figure()
            fig.add_bar(y=sens["변수"], x=sens["하향"] - sens["기준"], base=sens["기준"], orientation="h", name="하향 (−2%p / −10%)", marker_color="#A9C3EE")
            fig.add_bar(y=sens["변수"], x=sens["상향"] - sens["기준"], base=sens["기준"], orientation="h", name="상향 (+2%p / +10%)", marker_color="#1E4FA3")
            fig.add_vline(x=float(sens["기준"].iloc[0]), line_dash="dash", line_color=C.NAVY)
            fig.add_vline(x=0, line_color=C.NEGATIVE, line_width=1)
            fig.update_layout(barmode="overlay")
            st.plotly_chart(style(fig, 320, f"NPV 민감도 (Tornado) — {tgt} vs {an['baseline']}"), use_container_width=True)
            st.dataframe(sens.round(1), hide_index=True, use_container_width=True,
                         column_config={c: st.column_config.NumberColumn(format="localized") for c in ["하향", "기준", "상향", "범위"]})
            st.markdown('<div class="note">요율 변수는 ±2%p, 에너지 단가는 ±10% 변동 시 NPV. 빨간 선(0)을 넘는 변수는 투자 판단을 바꿀 수 있는 핵심 가정입니다.</div>',
                        unsafe_allow_html=True)

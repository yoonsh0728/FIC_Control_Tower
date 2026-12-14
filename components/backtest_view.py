"""Validation › Backtest (예측 vs 실적) — Phase 8-4.
'실제' / '공개 사례' / '가상' are separate views and never combined. The FIC prediction is frozen when a case is created
(current common economic basis); only the actual (투자 후) fields can be entered later. '가상'·'공개 사례' are structure
checks: they do not show the prediction accuracy of FIC."""
from datetime import date

import pandas as pd
import streamlit as st

from components.sidebar import section
from database import db
from services.validation import backtest as bt
from services.validation import backtest_service as bs

SEED = 20261214
KINDS = ["실제", "공개 사례", "가상"]


def _p(v, digits=1, suffix=""):
    return "—" if v is None or (isinstance(v, float) and v != v) else f"{v:,.{digits}f}{suffix}"


def _flash(msg):
    st.session_state["bt_flash"] = msg
    st.rerun()


def _num(c, label, key, help=None):
    v = c.number_input(label, min_value=0.0, value=None, step=1.0, key=key, help=help, placeholder="모름")
    return None if v is None else float(v)


def _new_case_form(kind, CY):
    with st.expander("사례 추가 — 투자 전 입력 (저장 시 FIC 예측을 한 번 계산해 고정)"):
        eq = db.list_equipment()
        eq = eq[eq.is_demo == (1 if kind == "가상" else 0)] if len(eq) else eq
        opts = {None: "설비 연결 안 함"} | {int(r.id): r.name for r in eq.itertuples()}
        with st.form(f"bt_new_{kind}", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("사례명 *")
            eid = c2.selectbox("연결 설비", list(opts), format_func=opts.get)
            base = c3.date_input("기준 시점 (투자 결정일)", value=None)
            label = st.text_input("설비·사업 설명")
            url = note = None
            if kind == "공개 사례":
                url = st.text_input("출처 URL *")
                note = st.text_area("출처 인용 (출처에 적힌 수치만)", height=68)
            st.caption("투자 전 입력 (백만원 · 연) — 비워 두면 '모름'")
            c1, c2, c3 = st.columns(3)
            inp = dict(annual_energy_cost=_num(c1, "연간 에너지비", f"bt_e_{kind}"),
                       annual_om=_num(c2, "연간 유지보수비", f"bt_o_{kind}"),
                       replacement_cost=_num(c3, "교체비", f"bt_r_{kind}"),
                       capex_estimate=_num(c1, "투자비 추정", f"bt_c_{kind}"),
                       design_life_years=_num(c2, "설계 수명 (년)", f"bt_l_{kind}"),
                       keep_failure_annual=_num(c3, "현행 유지 시 연간 고장비 (실측)", f"bt_f_{kind}",
                                                "실측 고장 이력이 있을 때만 입력"))
            if st.form_submit_button("사례 저장"):
                try:
                    cid = bs.create_case(dict(case_name=name, data_kind=kind, equipment_id=eid, equipment_label=label,
                                              source_url=url, source_note=note,
                                              checked_on=date.today().isoformat() if kind == "공개 사례" else None,
                                              baseline_date=base.isoformat() if base else None, inputs=inp))
                    p = bs.get_case(cid)["prediction"]
                    _flash(f"'{name}' 저장 — FIC 예측: {p.get('status')}"
                           + (f" ({p.get('reason')})" if p.get("reason") else ""))
                except db.ValidationError as e:
                    st.error(str(e))


def _actuals_form(kind, rows):
    if not rows:
        return
    with st.expander("실적 입력 (투자 후) — 예측은 바뀌지 않습니다"):
        names = {r["id"]: r["case_name"] for r in rows}
        with st.form(f"bt_act_{kind}"):
            cid = st.selectbox("사례", list(names), format_func=names.get)
            c1, c2, c3, c4 = st.columns(4)
            cap = _num(c1, "실제 투자비", f"bt_ac_{kind}")
            sav = _num(c2, "실제 연간 에너지 절감", f"bt_as_{kind}")
            fail = _num(c3, "투자 후 연간 고장비", f"bt_af_{kind}")
            val = c4.selectbox("사후 판단", bt.BACKTEST_VALUES, index=None, placeholder="모름")
            memo = st.text_input("실적 메모")
            if st.form_submit_button("실적 저장"):
                d = {k: v for k, v in dict(actual_capex=cap, actual_energy_saving=sav, actual_failure_after=fail,
                                           actual_value=val, actual_note=memo or None).items() if v is not None}
                try:
                    db.update_backtest_actuals(cid, d)
                    _flash(f"'{names[cid]}' 실적을 저장했습니다.")
                except db.ValidationError as e:
                    st.error(str(e))


def _summary(s):
    c = st.columns(4)
    c[0].metric("사례 수", s["n"])
    c[1].metric("투자비 오차 평균 (편향)", _p(s["capex"]["bias"], 1, "%"), help=f"실적−예측 / 예측 · {s['capex']['n']}건")
    c[2].metric("에너지 절감 달성률 평균", _p(s["saving"]["mean"], 0, "%"), help=f"실적 / 예측 · {s['saving']['n']}건")
    c[3].metric(f"추천(NPV>0) {s['value']['n']}건 중 '가치 있었음'", _p(s["value"]["pct"], 0, "%"),
                help=f"NPV > 0 으로 추천된 사례 중 사후 판단이 있는 {s['value']['n']}건 기준")
    st.caption(f"투자비 절대 오차 평균(MAPE) {_p(s['capex']['mape'], 1, '%')} · 고장비 감소율 평균 "
               f"{_p(s['failure']['mean'], 0, '%')} ({s['failure']['n']}건) · 보정하지 않은 단순 비교값")
    if s["small_sample"]:
        st.warning(f"표본이 작습니다 (사례 {s['n']}건 < {bt.MIN_SAMPLE}). 결론을 내리기에 부족합니다.")


def render(CY: int):
    if msg := st.session_state.pop("bt_flash", None):
        st.success(msg)
    kind = st.radio("사례 구분", KINDS, horizontal=True, key="bt_kind",
                    help="실제 = 회사가 실제로 집행한 투자 · 공개 사례 = 공개 자료(출처 표시) · 가상 = DEMO 설비로 만든 가상 사례")
    if kind == "가상":
        st.warning("가상 사례입니다. 예측-실적 비교 구조가 맞게 동작하는지 확인하는 용도이며, FIC의 실제 예측 정확도를 뜻하지 않습니다.")
        with st.expander("가상 사례 생성 규칙 (공개)"):
            st.markdown(bs.generate_virtual.__doc__.replace("\n", "  \n"))
        c1, c2 = st.columns(2)
        if c1.button(f"가상 사례 생성 (DEMO 설비, 시드 {SEED})", key="bt_gen"):
            try:
                n = bs.generate_virtual(seed=SEED, current_year=CY)
                _flash(f"가상 사례 {n}건을 만들었습니다 (DEMO 설비).")
            except db.ValidationError as e:
                st.error(str(e))
        if c2.button("가상 사례 삭제 (실제·공개 사례는 지우지 않음)", key="bt_del"):
            _flash(f"가상 사례 {db.delete_virtual_backtests()}건을 삭제했습니다.")
    elif kind == "공개 사례":
        st.info("공개 자료에 실린 사례입니다. 출처에 적힌 수치만 그대로 옮겼고, 실측인지 추정인지는 출처에 적혀 있지 않습니다. "
                "투자 전 에너지비가 공개되지 않아 FIC 예측은 '예측 불가'로 남습니다 — 실적 측 구조와 출처 보존을 확인하는 용도이며, "
                "FIC의 예측 정확도를 뜻하지 않습니다. 통화는 USD 그대로이며 환산하지 않습니다.")
        if st.button(f"공개 사례 {len(bs.PUBLIC_CASES)}건 불러오기 (U.S. DOE 사례 연구)", key="bt_pub"):
            try:
                _flash(f"공개 사례 {bs.load_public_cases()}건을 불러왔습니다.")
            except db.ValidationError as e:
                st.error(str(e))
    else:
        st.caption("실제 투자 사례는 아직 없습니다. 사례를 추가하면 아래 같은 구조로 비교됩니다.")

    _new_case_form(kind, CY)
    r = bs.evaluate(kind)
    rows = r["rows"]
    _actuals_form(kind, rows)

    section("예측 vs 실적", f"{kind} 사례만 집계 — 다른 구분과 합치지 않음")
    if not rows:
        st.info("등록된 사례가 없습니다.")
    else:
        _summary(r["summary"])
        t = pd.DataFrame(rows)
        t["recommended"] = [("투자 추천" if r["recommended"] else "현행 유지가 유리") if r["pred_npv"] is not None
                            else "—" for r in rows]
        num = ["pred_npv", "pred_capex", "actual_capex", "capex_error_pct", "pred_saving_y1", "actual_energy_saving",
               "saving_achievement_pct", "failure_reduction_pct"]
        t[num] = t[num].astype(float).round(1)
        show = t[["case_name", "baseline_date", "prediction_status", "best", "pred_npv", "recommended", "pred_capex", "actual_capex",
                  "capex_error_pct", "pred_saving_y1", "actual_energy_saving", "saving_achievement_pct",
                  "failure_reduction_pct", "actual_value", "currency"]].rename(columns={
            "case_name": "사례", "baseline_date": "기준 시점", "prediction_status": "FIC 예측", "best": "예측 대안",
            "pred_npv": "예측 NPV", "recommended": "FIC 판단 (NPV)", "pred_capex": "예측 투자비", "actual_capex": "실제 투자비", "capex_error_pct": "투자비 오차 %",
            "pred_saving_y1": "예측 절감 (1년차)", "actual_energy_saving": "실제 절감", "saving_achievement_pct": "달성률 %",
            "failure_reduction_pct": "고장비 감소 %", "actual_value": "사후 판단", "currency": "통화"})
        st.dataframe(show, hide_index=True, width="stretch")
        with st.expander("사례 상세 — 예측 스냅샷과 출처"):
            for c in bs.cases(kind):
                p = c["prediction"]
                st.markdown(f"**{c['case_name']}** · 적용 기준 {c['basis_applied']} · 엔진 {p.get('engine', '—')}")
                if c.get("source_url"):
                    st.markdown(f"출처: [{c['source_url']}]({c['source_url']}) (확인일 {c.get('checked_on') or '—'})")
                if c.get("source_note"):
                    st.caption(c["source_note"])
                if p.get("status") == bt.NOT_PREDICTED:
                    st.caption(f"FIC 예측: {bt.NOT_PREDICTED} — {p.get('reason')}")
                else:
                    b = p.get("basis", {})
                    st.caption(f"FIC 예측: {p.get('best')} · NPV {_p(p.get('npv'))} · 투자비 {_p(p.get('capex'))} · "
                               f"효율 개선 {_p((p.get('efficiency_gain') or 0) * 100, 0, '%')} ({p.get('efficiency_gain_source')}) · "
                               f"할인율 {_p((b.get('discount_rate') or 0) * 100, 1, '%')} (예측 시점 공통 기준)")
    st.caption("데이터 출처: " + " · ".join(r["sources"]))

    section("승인된 AI 제안 추적", "승인 당시 기대값 → 교체 계획 → 투자사업 → 투자 실적 (읽기 전용)")
    t = bs.approved_tracking()
    if t.empty:
        st.info("승인된 AI 제안이 없습니다. AI Investment Analyst 에서 제안을 승인하면 여기서 실적 연결 여부를 추적합니다.")
    else:
        st.dataframe(t.rename(columns={"equipment_name": "설비", "decided_at": "승인일", "best": "제안 대안",
                                       "expected_capex": "기대 투자비", "expected_npv": "기대 NPV",
                                       "expected_saving_y1": "기대 절감 (1년차)", "plan_status": "교체 계획",
                                       "project_link": "투자사업 연결", "outcomes": "실적 건수"}),
                     hide_index=True, width="stretch")
        st.caption("실적은 Investment Outcomes 에 입력된 값을 그대로 셉니다 — 보정(정규화)하지 않습니다.")

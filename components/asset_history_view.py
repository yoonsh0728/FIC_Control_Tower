"""Asset History & Data Sufficiency (설비 이력·데이터 충분도) — Phase 7-3.

Inputs for the AI engines: failure / repair events and periodic operating readings per asset, the per-asset data
sufficiency level, and the system-wide change history (audit_log)."""
from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

import config as C
from components.kpi_cards import kpi_row
from components.sidebar import section
from database import db
from services.ai import sufficiency as suf

MONEY = st.column_config.NumberColumn(format="localized")
LEVEL_ORDER = {suf.LOW: 0, suf.MID: 1, suf.HIGH: 2}


def _flash(m):
    st.session_state["flash"] = m
    st.rerun()


def render(sids: list[int]):
    eq = db.list_equipment()
    eq = eq[eq.site_id.isin(sids)]
    if eq.empty:
        st.info("등록된 설비가 없습니다. Engineering Review 에서 설비를 먼저 등록하세요.")
        return
    ev, rd = db.list_asset_events(), db.list_asset_readings()
    ev, rd = ev[ev.site_id.isin(sids)], rd[rd.site_id.isin(sids)]
    T = suf.table(eq, db.list_replacement_plans(), ev, rd)
    cnt = T.level.value_counts()
    kpi_row([
        {"label": "Data Sufficiency (데이터 충분도) 높음", "value": int(cnt.get(suf.HIGH, 0)), "unit": f"/ {len(T)}",
         "sub": "예측값·오차 범위 표시 가능"},
        {"label": "보통", "value": int(cnt.get(suf.MID, 0)), "sub": "규칙 기반 판정만 ('예측 아님')"},
        {"label": "낮음", "value": int(cnt.get(suf.LOW, 0)), "sub": "AI 판정 보류 — 필수 입력 누락",
         "tone": "bad" if cnt.get(suf.LOW, 0) else None},
        {"label": "Events (고장·수선 이력)", "value": len(ev), "sub": f"고장 {int((ev.event_type == '고장').sum()) if len(ev) else 0}건"},
        {"label": "Readings (운영 측정)", "value": len(rd), "sub": "에너지·가동시간·효율"},
    ])
    st.markdown('<div class="note">AI 분석은 설비별 데이터 충분도에 따라 범위가 정해집니다. <b>낮음</b>: 판정하지 않고 필요한 입력만 표시 · '
                '<b>보통</b>: 규칙 기반 판정만 · <b>높음</b>: 설치연도·내용연수·상태·중요도 + 3개 연도 이상 이력.</div>', unsafe_allow_html=True)
    section("Data Sufficiency (설비별 데이터 충분도)", "부족한 입력을 채우면 AI 분석 범위가 넓어집니다")
    view = T.assign(_o=T.level.map(LEVEL_ORDER)).sort_values(["_o", "name"])
    st.dataframe(pd.DataFrame({
        "사업장": view.site_name.str.replace("[DEMO] ", "", regex=False), "설비": view.name, "충분도": view.level,
        "이력 연도 수": view.history_years, "고장·수선": view.event_count, "측정": view.reading_count,
        "실측 비율(%)": ["—" if v != v or v is None else f"{v:.0f}" for v in view.measured_pct], "필요한 입력": [", ".join(n) or "—" for n in view.needs]}),
        hide_index=True, use_container_width=True)

    names = eq.set_index("id")
    label = lambda i: f"{names.name[i]} · {str(names.site_name[i]).replace('[DEMO] ', '')}"
    t_ev, t_rd, t_log = st.tabs(["Events (고장·수선 이력)", "Readings (운영 측정)", "Change History (변경 이력)"])
    with t_ev:
        with st.form("ev_form", clear_on_submit=True):
            c1, c2, c3 = st.columns([2, 1, 1])
            eid = c1.selectbox("설비 *", eq.id.tolist(), format_func=label)
            d = c2.date_input("발생일 *", date.today(), max_value=date.today())
            typ = c3.selectbox("유형 *", db.EVENT_TYPES)
            c4, c5, c6, c7 = st.columns(4)
            dt = c4.number_input("정지시간 (h)", 0.0, value=None, placeholder="모름")
            cost = c5.number_input(f"비용 ({C.MONEY_UNIT})", 0.0, value=None, placeholder="모름")
            loss = c6.number_input(f"생산 손실 ({C.MONEY_UNIT})", 0.0, value=None, placeholder="모름")
            org = c7.selectbox("데이터 출처", db.DATA_ORIGINS)
            e1, e2 = st.columns(2)
            cause = e1.text_input("원인")
            act = e2.text_input("조치")
            if st.form_submit_button("추가", type="primary"):
                try:
                    db.upsert_asset_event(dict(equipment_id=eid, event_date=d.isoformat(), event_type=typ, downtime_hours=dt,
                                               cost=cost, production_loss=loss, cause=cause, action=act, data_origin=org))
                    _flash(f"'{names.name[eid]}' {typ} 이력 추가")
                except db.ValidationError as ex:
                    st.error(str(ex))
        if len(ev):
            st.dataframe(ev[["id", "event_date", "equipment_name", "event_type", "downtime_hours", "cost", "production_loss",
                             "cause", "action", "data_origin"]].rename(columns={
                "event_date": "발생일", "equipment_name": "설비", "event_type": "유형", "downtime_hours": "정지(h)",
                "cost": "비용", "production_loss": "생산 손실", "cause": "원인", "action": "조치", "data_origin": "출처"}),
                hide_index=True, use_container_width=True, column_config={"비용": MONEY, "생산 손실": MONEY})
            g1, g2 = st.columns([3, 1])
            rid = g1.selectbox("삭제할 이력", ev.id.tolist(), key="ev_del_sel",
                               format_func=lambda i: f"#{i} {ev.set_index('id').event_date[i]} {ev.set_index('id').equipment_name[i]}")
            if g2.button("삭제", key="ev_del"):
                db.delete_asset_event(int(rid))
                _flash("이력을 삭제했습니다 (변경 이력에 기록됨).")
        else:
            st.info("등록된 이력이 없습니다.")
    with t_rd:
        with st.form("rd_form", clear_on_submit=True):
            c1, c2, c3 = st.columns([2, 1, 1])
            eid = c1.selectbox("설비 *", eq.id.tolist(), format_func=label, key="rd_eq")
            y = date.today().year - 1
            p0 = c2.date_input("기간 시작 *", date(y, 1, 1))
            p1 = c3.date_input("기간 종료 *", date(y, 12, 31))
            c4, c5, c6, c7 = st.columns(4)
            use = c4.number_input("에너지 사용량", 0.0, value=None, placeholder="모름")
            unit = c5.selectbox("단위", ["kWh", "MWh", "Nm3", "m3", "Gcal", "ton"])
            hrs = c6.number_input("가동시간 (h)", 0.0, value=None, placeholder="모름")
            org = c7.selectbox("데이터 출처", db.DATA_ORIGINS, key="rd_org")
            c8, c9, c10, c11 = st.columns(4)
            out = c8.number_input("생산량·처리량", 0.0, value=None, placeholder="모름")
            out_u = c9.text_input("생산량 단위", placeholder="예: ton, RT·h")
            eff = c10.number_input("효율 지표", 0.0, value=None, placeholder="모름")
            eff_u = c11.text_input("효율 단위", placeholder="예: COP, kW/RT")
            if st.form_submit_button("추가", type="primary"):
                try:
                    db.upsert_asset_reading(dict(equipment_id=eid, period_start=p0.isoformat(), period_end=p1.isoformat(),
                                                 energy_use=use, energy_unit=unit if use is not None else None,
                                                 operating_hours=hrs, output=out, output_unit=out_u or None, efficiency=eff,
                                                 efficiency_unit=eff_u or None, data_origin=org))
                    _flash(f"'{names.name[eid]}' 운영 측정 추가")
                except db.ValidationError as ex:
                    st.error(str(ex))
                except db.IntegrityError:
                    st.error("같은 설비·같은 기간의 측정값이 이미 있습니다.")
        if len(rd):
            st.dataframe(rd[["id", "period_start", "period_end", "equipment_name", "energy_use", "energy_unit", "operating_hours",
                             "output", "output_unit", "efficiency", "efficiency_unit", "data_origin"]].rename(columns={
                "period_start": "시작", "period_end": "종료", "equipment_name": "설비", "energy_use": "에너지",
                "energy_unit": "단위", "operating_hours": "가동(h)", "output": "생산량", "output_unit": "생산 단위",
                "efficiency": "효율", "efficiency_unit": "효율 단위", "data_origin": "출처"}),
                hide_index=True, use_container_width=True, column_config={"에너지": MONEY})
            g1, g2 = st.columns([3, 1])
            rid = g1.selectbox("삭제할 측정", rd.id.tolist(), key="rd_del_sel",
                               format_func=lambda i: f"#{i} {rd.set_index('id').period_start[i]} {rd.set_index('id').equipment_name[i]}")
            if g2.button("삭제", key="rd_del"):
                db.delete_asset_reading(int(rid))
                _flash("측정값을 삭제했습니다 (변경 이력에 기록됨).")
        else:
            st.info("등록된 측정값이 없습니다.")
    with t_log:
        st.caption("시스템 전체의 등록·수정·삭제 기록입니다 (최근 500건). DEMO 데이터 로드는 기록하지 않습니다.")
        tables = ["(전체)"] + db.list_tables()
        tsel = st.selectbox("테이블", tables, key="audit_tbl")
        log = db.list_audit_log(None if tsel == "(전체)" else tsel)
        if log.empty:
            st.info("기록된 변경이 없습니다.")
        else:
            def change(r):
                # missing JSON may come back as NaN (pandas string columns), which is truthy: check the type
                b = json.loads(r.before_json) if isinstance(r.before_json, str) and r.before_json else {}
                a = json.loads(r.after_json) if isinstance(r.after_json, str) and r.after_json else {}
                if r.action == "UPDATE":
                    diff = [f"{k}: {b.get(k)} → {a.get(k)}" for k in a if k != "updated_at" and a.get(k) != b.get(k)]
                    return "; ".join(diff) or "(값 변화 없음)"
                if r.action == "DELETE":
                    return "삭제: " + (b.get("name") or b.get("title") or b.get("label") or f"id {r.row_id}") if b else "삭제"
                if r.action == "INSERT":
                    return "등록: " + str(a.get("name") or a.get("title") or a.get("label") or f"id {r.row_id}")
                return "파라미터: " + (r.params_json if isinstance(r.params_json, str) else "")
            st.dataframe(pd.DataFrame({"시각": log.at, "테이블": log.table_name, "행": log.row_id, "작업": log.action,
                                       "변경 내용": [change(r) for r in log.itertuples()], "사용자": log.actor}),
                         hide_index=True, use_container_width=True)

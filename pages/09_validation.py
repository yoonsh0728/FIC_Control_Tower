"""Module 09 · Validation (판단 검증) — Phase 8. 8-2: data quality & sufficiency of the real data (is_demo = 0).
Every number is counted from stored data; nothing is corrected automatically and no LLM text is produced.
Thresholds that are not decided yet (전년 대비 급변, 검증 시작) are shown as '기준 미설정'."""
from datetime import date

import pandas as pd
import streamlit as st

from components.kpi_cards import kpi_row
from components.sidebar import global_filter, page_header, section, setup_page
from database import db
from services.validation import quality as q
from services.validation import quality_service as qs

setup_page("Validation")
page_header("Validation", "실제 데이터로 FIC 판단의 정확도를 확인합니다 — 먼저 데이터 상태를 점검합니다",
            "MODULE 09", ko="판단 검증")

CY = date.today().year
PCT = st.column_config.NumberColumn(format="%.0f%%")


def pct(v):
    return "—" if v is None else f"{v:.0f}%"


st.markdown('<div class="note"><b>계산 결과만 표시합니다.</b> 아래 지표는 모두 저장된 데이터를 세어 계산한 값이며, 값을 자동으로 고치지 않습니다. '
            '기존 데이터 충분도 규칙(낮음/보통/높음)은 그대로이고, 점검 항목을 더한 것입니다. '
            '담당자 판단 비교(8-3)와 예측 대비 실적(8-4)은 아직 없습니다 <span class="tag">미완성</span>.</div>',
            unsafe_allow_html=True)

gf = global_filter()
sites = db.list_sites()
site_ids = None
if gf["site_id"]:
    site_ids = [gf["site_id"]]
elif gf["country"] != "All":
    site_ids = [int(x) for x in sites[sites.country == gf["country"]].id]

include_demo = st.toggle("DEMO 데이터 포함 (화면 확인용 — 검증 지표 아님)", value=False, key="val_demo")
res = qs.run(current_year=CY, include_demo=include_demo, site_ids=site_ids)
st.caption(f"집계 범위: {res['scope']} · 기준 연도 {CY} · 점검 규칙 {res['engine_version']}")
if include_demo:
    st.warning("DEMO 데이터가 포함되어 있습니다. 이 화면의 수치는 화면 확인용이며 판단 정확도 검증에 쓰지 않습니다.")

if not res["n_assets"]:
    st.info("집계할 실제 설비 데이터(is_demo = 0)가 없습니다. Settings (공통 설정) › Data Import (실제 데이터 가져오기)에서 "
            "엑셀 양식으로 가져오세요. 위 토글을 켜면 DEMO 데이터로 화면을 미리 볼 수 있습니다.")
    st.stop()

if res["install_year_errors"]:
    st.warning(f"설치연도가 현재 연도보다 늦은 설비가 {res['install_year_errors']}개 있습니다. 다른 화면에서는 이 설비를 사용연수·교체 시기 "
               "계산에서 제외합니다. 아래 Anomalies (이상값) 탭에서 확인하고 설비 정보에서 고쳐 주세요 — Validation 목록.")
rd, start, th = res["readiness"], res["start"], res["thresholds"]
ov = res["overview"]
meas = res["measured"]
n_rows = int(meas.rows.sum())
all_meas = (meas.measured.sum() / n_rows * 100) if n_rows else None
kpi_row([
    {"label": "Assets (대상 설비)", "value": res["n_assets"], "unit": "개", "sub": res["scope"]},
    {"label": "Completeness (평균 입력률)", "value": pct(float(res["completeness"].pct.mean())),
     "sub": f"필수 {len(q.FIELDS)}개 항목 기준"},
    {"label": "Measured (실측 비율)", "value": pct(all_meas), "sub": f"이력·측정 {n_rows}행 중 실측"},
    {"label": f"History ≥ {res['min_years']}y (이력 충족)", "value": int(res["history"].meets.sum()), "unit": "개",
     "sub": f"운영 이력 {res['min_years']}개 연도 이상"},
    {"label": "Data Ready (데이터 준비됨)", "value": pct(rd["pct_data_ready"]),
     "sub": f"{rd['data_ready']}개 · 순위 평가 가능 {rd['ready']}개"},
    {"label": "To Check (확인 필요 값)", "value": len(res["anomalies"]), "unit": "건",
     "tone": "bad" if len(res["anomalies"]) else None, "sub": "자동 수정 없음"},
])

t1, t2, t3, t4, t5 = st.tabs(["Completeness (입력률)", "Measured Share (실측 비율)", "History (이력 기간)",
                              "Anomalies (이상값)", "Readiness (판단 가능 비율)"])

with t1:
    section("항목별 입력률", "설비 대장 · 유지관리비 실적 · 교체계획 중요도 기준")
    st.dataframe(res["fields"].rename(columns={"field": "항목", "filled": "입력", "total": "설비", "pct": "입력률"}),
                 hide_index=True, use_container_width=True, column_config={"입력률": PCT})
    c1, c2 = st.columns(2)
    ren = {"assets": "설비", "avg_pct": "평균 입력률", "complete": "전부 입력", "complete_pct": "전부 입력 비율"}
    with c1:
        section("사업장별", "")
        st.dataframe(res["by_site"].rename(columns={"site_name": "사업장", **ren}), hide_index=True,
                     use_container_width=True, column_config={"평균 입력률": PCT, "전부 입력 비율": PCT})
    with c2:
        section("설비군별", "")
        st.dataframe(res["by_type"].rename(columns={"type_name": "설비 분류", **ren}), hide_index=True,
                     use_container_width=True, column_config={"평균 입력률": PCT, "전부 입력 비율": PCT})
    section("빠진 항목이 있는 설비", "입력하면 바로 반영됩니다")
    miss = res["completeness"][res["completeness"].missing.map(len) > 0]
    if miss.empty:
        st.success("모든 설비의 필수 항목이 입력되어 있습니다.")
    else:
        st.dataframe(miss.assign(missing=miss.missing.map(", ".join))[["site_name", "name", "pct", "missing"]]
                     .rename(columns={"site_name": "사업장", "name": "설비", "pct": "입력률", "missing": "빠진 항목"}),
                     hide_index=True, use_container_width=True, column_config={"입력률": PCT})

with t2:
    section("설비별 실측 비율", "고장·정지 이력 + 운영 측정 중 출처가 '실측'인 행의 비율 — 낮은 순")
    m = meas.merge(ov[["id", "site_name", "name"]], on="id")
    m = m.assign(_s=m.pct.map(lambda v: -1 if v is None else v)).sort_values(["_s", "name"]).drop(columns="_s")
    st.dataframe(m[["site_name", "name", "rows", "measured", "estimated", "pct", "flag"]].rename(columns={
        "site_name": "사업장", "name": "설비", "rows": "이력·측정 행", "measured": "실측", "estimated": "추정·기타",
        "pct": "실측 비율", "flag": "구분"}), hide_index=True, use_container_width=True, column_config={"실측 비율": PCT})
    st.caption("추정 기준값(예: 실측 비율 몇 % 미만이면 '추정 의존')은 정하지 않았습니다. 구분은 '이력 없음 / 실측 없음 / 추정 포함 / 전부 실측'만 표시합니다.")

with t3:
    section("운영 이력 연도 수", f"기존 기준: {res['min_years']}개 연도 이상이어야 실측 고장·정지 비용을 경제성에 반영")
    h = res["history"].merge(ov[["id", "site_name", "name", "level"]], on="id").sort_values(["years", "name"])
    h = h.assign(meets=h.meets.map({True: "충족", False: "미충족"}),
                 failure_applied=h.failure_applied.map({True: "반영", False: "미반영"}))
    st.dataframe(h[["site_name", "name", "years", "meets", "failure_applied", "failure_annual", "failure_reason", "level"]]
                 .rename(columns={"site_name": "사업장", "name": "설비", "years": "이력 연도 수", "meets": f"{res['min_years']}년 기준",
                                  "failure_applied": "고장·정지 비용", "failure_annual": "연평균 (백만원)",
                                  "failure_reason": "근거", "level": "데이터 충분도"}),
                 hide_index=True, use_container_width=True,
                 column_config={"연평균 (백만원)": st.column_config.NumberColumn(format="%.1f")})

with t4:
    section("확인이 필요한 값", "목록만 보여주고 값은 고치지 않습니다")
    an_ = res["anomalies"]
    if an_.empty:
        st.success("점검 규칙(음수, 미래 연도·일자, 기간 역전, 단위 혼용)에 걸린 값이 없습니다.")
    else:
        st.dataframe(an_.assign(value=an_.value.astype(str)).rename(columns={
            "target": "자료", "site_name": "사업장", "equipment": "설비", "field": "항목", "value": "값", "rule": "점검 규칙"}),
            hide_index=True, use_container_width=True)
    section("전년 대비 변화", "유지관리비 · 사업장 에너지 사용량 · 설비 운영 측정")
    yoy, flagged = res["yoy"], res["yoy_flagged"]
    if th["yoy_change_pct"] is None:
        st.info("급변 기준(전년 대비 몇 % 이상)이 정해지지 않아 '급변' 판정은 하지 않습니다 — 기준 미설정. "
                "실제 데이터를 본 뒤 기준값을 제안해 승인받습니다. 아래는 변화율이 큰 순서입니다.")
    else:
        st.caption(f"급변 기준 ±{th['yoy_change_pct']:.0f}% · 해당 {0 if flagged is None else len(flagged)}건")
    if yoy.empty:
        st.caption("연속된 두 해의 자료가 있는 항목이 없습니다.")
    else:
        st.dataframe(yoy.rename(columns={"target": "자료", "site_name": "사업장", "equipment": "설비", "field": "항목",
                                         "year": "연도", "prev": "전년", "cur": "해당 연도", "pct": "변화율"}),
                     hide_index=True, use_container_width=True,
                     column_config={"변화율": st.column_config.NumberColumn(format="%+.0f%%"),
                                    "전년": st.column_config.NumberColumn(format="localized"),
                                    "해당 연도": st.column_config.NumberColumn(format="localized"),
                                    "연도": st.column_config.NumberColumn(format="%d")})
        st.caption("전년 값이 0이면 변화율을 계산하지 않습니다. 생산량·기온 보정 전 단순 비교입니다.")

with t5:
    section("판단 가능 비율", "AI Investment Analyst (AI 투자분석)의 평가 상태 규칙을 그대로 사용")
    kpi_row([
        {"label": "Data Ready (데이터 준비됨)", "value": rd["data_ready"], "unit": "개",
         "sub": f"{pct(rd['pct_data_ready'])} · 경제성 만점 기준값 외에 빠진 입력 없음"},
        {"label": "Ranked (순위 평가 가능)", "value": rd["ready"], "unit": "개", "sub": pct(rd["pct_ready"])},
        {"label": "Need CAPEX (투자비 입력 필요)", "value": rd["need_capex"], "unit": "개",
         "tone": "bad" if rd["need_capex"] else None},
        {"label": "Waiting (분석 대기)", "value": rd["waiting"], "unit": "개"},
    ])
    if res["r_full"] is None:
        st.info("경제성 만점 기준값이 미설정이라 순위 평가 가능 설비는 0개입니다(회사 투자수익성 기준 확인 전). "
                "'데이터 준비됨'은 이 기준값만 정해지면 평가할 수 있는 설비 수입니다.")
    if start["status"] == q.UNSET:
        st.markdown(f'검증 시작 기준: <span class="tag">{q.UNSET}</span> — 데이터 준비됨 비율 {pct(start["pct"])}. '
                    '몇 % 이상이면 8-3·8-4 검증을 시작할지는 실제 데이터를 본 뒤 제안해 승인받습니다.', unsafe_allow_html=True)
    else:
        st.markdown(f'검증 시작 기준 {start["min_pct"]:.0f}% · 현재 {pct(start["pct"])} → <b>{start["status"]}</b>',
                    unsafe_allow_html=True)
    s = res["status"].merge(ov[["id", "site_name", "name"]], on="id")
    s = s.assign(missing=s.missing.map(lambda m: ", ".join(x for x in m if x != q.R_FULL_GAP) or "—"))
    st.dataframe(s[["site_name", "name", "status", "missing"]].rename(columns={
        "site_name": "사업장", "name": "설비", "status": "평가 상태", "missing": "빠진 데이터 (만점 기준값 제외)"}),
        hide_index=True, use_container_width=True)

st.caption("데이터 출처: " + " · ".join(res["sources"]))

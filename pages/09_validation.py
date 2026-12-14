"""Module 09 · Validation (판단 검증) — Phase 8. 8-2: data quality & sufficiency of the real data (is_demo = 0);
8-3: staff (virtual for now) assessment vs AI judgement;
8-4: backtest (predicted vs actual) for 실제 / 공개 사례 / 가상 cases, kept separate.
Every number is counted from stored data; nothing is corrected automatically and no LLM text is produced.
Thresholds that are not decided yet (전년 대비 급변, 검증 시작) are shown as '기준 미설정'."""
from datetime import date

import streamlit as st

from components import backtest_view, judgment_view, quality_view
from components.sidebar import global_filter, page_header, setup_page
from database import db

setup_page("Validation")
page_header("Validation", "실제 데이터로 FIC 판단의 정확도를 확인합니다 — 먼저 데이터 상태를 점검합니다",
            "MODULE 09", ko="검증 및 Backtest")

CY = date.today().year
st.markdown('<div class="note"><b>계산 결과만 표시합니다.</b> 아래 지표는 모두 저장된 데이터를 세어 계산한 값이며, 값을 자동으로 고치지 않습니다. '
            '기존 데이터 충분도 규칙(낮음/보통/높음)은 그대로이고, 점검 항목을 더한 것입니다. '
            '가상·공개 사례 비교는 구조 확인용이며 FIC의 실제 예측 정확도를 뜻하지 않습니다.</div>',
            unsafe_allow_html=True)

gf = global_filter()
sites = db.list_sites()
site_ids = None
if gf["site_id"]:
    site_ids = [gf["site_id"]]
elif gf["country"] != "All":
    site_ids = [int(x) for x in sites[sites.country == gf["country"]].id]

t_q, t_j, t_b = st.tabs(["Data Quality (데이터 품질·충분도)", "Staff vs AI (담당자 판단 비교)",
                         "Backtest (예측 vs 실적)"])
with t_q:
    quality_view.render(site_ids, CY)
with t_j:
    judgment_view.render(CY)
with t_b:
    backtest_view.render(CY)

"""Validation › Staff vs AI (담당자 판단 비교) — Phase 8-3.
Blind entry (no AI value on the form), comparison only when the user opens it, disagreement reasons.
'실제' and '가상' are separate views and are never combined; '가상' is labelled as a structure check, not accuracy."""
from datetime import date

import pandas as pd
import streamlit as st

from components.sidebar import section
from database import db
from services import lifecycle_service as ls
from services.validation import agreement as ag
from services.validation import judgment_service as js
from services.validation import synthetic as syn

SEED = 20261214


def _p(v, digits=0):
    return "—" if v is None else f"{v:.{digits}f}"


def _flash(msg):
    st.session_state["val_flash"] = msg
    st.rerun()


def render(CY: int):
    if msg := st.session_state.pop("val_flash", None):
        st.success(msg)
    kind = st.radio("평가 구분", ["실제", "가상"], horizontal=True, key="val_kind",
                    help="실제 = 실제 설비(is_demo = 0)에 대한 담당자 평가 · 가상 = DEMO 설비에 대한 가상 평가자 3명의 평가")
    if kind == "가상":
        st.warning("가상 평가자 데이터입니다. 비교 구조가 맞게 동작하는지 확인하는 용도이며, 실제 판단 정확도를 뜻하지 않습니다.")
        with st.expander("가상 평가자 생성 규칙 (공개)"):
            st.markdown(syn.__doc__.split("\n", 2)[2].replace("\n", "  \n"))
        c1, c2 = st.columns(2)
        if c1.button(f"가상 평가 생성 (DEMO 설비, 시드 {SEED})", key="val_gen"):
            try:
                n = js.generate_virtual(seed=SEED, assessed_on=date.today().isoformat(), current_year=CY)
                _flash(f"가상 평가 {n}건을 만들었습니다 (평가자 3명, DEMO 설비).")
            except db.ValidationError as e:
                st.error(str(e))
        if c2.button("가상 평가 삭제 (실제 평가는 지우지 않음)", key="val_del"):
            n = db.delete_virtual_assessments()
            _flash(f"가상 평가 {n}건을 삭제했습니다.")

    A = ls.assets(current_year=CY)
    scope = A[A.is_demo == (1 if kind == "가상" else 0)] if len(A) else A
    section("평가 입력 (Blind)", "AI 판정·점수·순위는 이 양식에 나오지 않습니다 — 저장 후 아래에서 비교")
    if scope.empty:
        st.info("평가할 실제 설비(is_demo = 0)가 없습니다. Settings (공통 설정) › Data Import 에서 설비 대장을 먼저 가져오세요."
                if kind == "실제" else "DEMO 설비가 없습니다. 사이드바 Demo Data 에서 샘플 데이터를 불러오세요.")
    else:
        names = {int(r.id): f"{r.site_name} · {r.name}" for r in scope.itertuples()}
        with st.form(f"val_assess_{kind}", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            eid = c1.selectbox("설비", list(names), format_func=names.get)
            who = c2.text_input("평가자 *")
            when = c3.date_input("평가일", value=date.today())
            need = c1.radio("교체 필요 여부 *", ag.NEED_OPTIONS, horizontal=True)
            pri = c2.radio("우선순위 등급", ag.PRIORITY_OPTIONS, horizontal=True, index=None)
            alt = c3.selectbox("추천 대안", ag.ALT_OPTIONS, index=None, placeholder="선택")
            basis = st.text_input("주된 근거")
            memo = st.text_area("메모", height=68)
            if st.form_submit_button("평가 저장 (수정하면 새 기록으로 남음)"):
                try:
                    db.add_expert_assessment(dict(equipment_id=eid, assessor=who, assessed_on=when.isoformat(),
                                                  data_kind=kind, need=need, priority=pri, alternative=alt,
                                                  basis=basis, memo=memo))
                    _flash(f"{names[eid]} 평가를 저장했습니다.")
                except db.ValidationError as e:
                    st.error(str(e))

    section("AI 판단과 비교", "평가를 모두 마친 뒤 여세요 (앵커링 방지)")
    if not st.toggle("비교 결과 보기", value=False, key=f"val_show_{kind}"):
        st.caption("비교 결과를 닫아 두었습니다.")
        return
    r = js.compare(data_kind=kind, current_year=CY)
    if not r["n_assessments"]:
        st.info(f"'{kind}' 평가가 아직 없습니다." + (" 위에서 가상 평가를 생성하세요." if kind == "가상" else ""))
        return
    if r["virtual"]:
        st.warning("아래 수치는 가상 평가자와 비교한 결과입니다 — 실제 예측 정확도가 아닙니다.")
    rows = []
    for p in r["per_assessor"]:
        rows.append({"평가자": p["assessor"], "설비": p["n"],
                     "교체 필요 일치율": p["need"]["pct"], "카파 (교체 필요)": p["need_kappa"],
                     "우선순위 일치율": p["priority"]["pct"], "순위 상관 (Lifecycle Risk)": p["priority_spearman_risk"],
                     "순위 상관 (AI 투자 순위)": p["priority_rank"]["status"] if p["priority_rank"]["rho"] is None
                     else f"{p['priority_rank']['rho']:.2f} (n={p['priority_rank']['n']})",
                     f"상위 N 일치": None if p["top_n"]["pct"] is None else f"{p['top_n']['pct']:.0f}% ({p['top_n']['hit']}/{p['top_n']['n']})",
                     "대안 일치율": p["alternative"]["pct"],
                     "표본": "10건 미만 — 통계적 결론 없음" if p["small_sample"] else f"{p['need']['n']}건"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                 column_config={c: st.column_config.NumberColumn(format="%.0f%%") for c in
                                ("교체 필요 일치율", "우선순위 일치율", "대안 일치율")} |
                 {c: st.column_config.NumberColumn(format="%.2f") for c in ("카파 (교체 필요)", "순위 상관 (Lifecycle Risk)")})
    b = r["between"]
    st.caption(f"평가자 간 일치도 (Fleiss 카파, 설비 {b['n_items']}개): 교체 필요 {_p(b['fleiss_need'], 2)} · "
               f"우선순위 {_p(b['fleiss_priority'], 2)} — AI와의 차이를 해석하는 기준입니다. "
               f"AI 투자 순위 비교: {r['rank_status']}.")
    st.caption("AI 쪽 값 (기존 규칙 그대로): 교체 필요 ← 수명 상태 (초과 → 지금 필요 · 임박 → 3년 안 · 정상 → 필요 없음, 판단불가 제외) · "
               "우선순위 ← Lifecycle Risk (≥15 상 · 10~14 중 · <10 하) · 추천 대안 ← AI 투자분석 최선 대안 (NPV > 0일 때, 아니면 현행 유지). "
               "상위 N = 평가자가 '상'으로 매긴 설비 수.")

    section("판단이 다른 설비", "사유를 기록하면 규칙 개선·데이터 보완 후보가 됩니다 (규칙은 자동으로 바꾸지 않음)")
    d = r["disagreements"]
    if d.empty:
        st.success("AI 판단과 다른 평가가 없습니다.")
    else:
        st.dataframe(d.assign(reviewed=d.reviewed.map({True: "기록됨", False: "—"}))[
            ["site_name", "equipment_name", "assessor", "topic", "ai_value", "assessor_value", "reviewed"]].rename(columns={
                "site_name": "사업장", "equipment_name": "설비", "assessor": "평가자", "topic": "항목",
                "ai_value": "AI", "assessor_value": "평가자 판단", "reviewed": "사유"}), hide_index=True, use_container_width=True)
        open_ = d[~d.reviewed]
        if len(open_):
            with st.form(f"val_review_{kind}", clear_on_submit=True):
                labels = {i: f"{x.equipment_name} · {x.assessor} · {x.topic} (AI {x.ai_value} / 평가자 {x.assessor_value})"
                          for i, x in open_.iterrows()}
                i = st.selectbox("사유를 기록할 항목", list(labels), format_func=labels.get)
                c1, c2 = st.columns(2)
                reason = c1.selectbox("사유", ag.REASONS)
                reviewer = c2.text_input("기록자")
                memo = st.text_input("메모")
                if st.form_submit_button("사유 저장 (당시 AI 판단도 함께 저장)"):
                    js.save_review(open_.loc[i].to_dict(), reason, memo, reviewer)
                    _flash("불일치 사유를 저장했습니다.")
    section("불일치 사유 집계", "규칙 개선 후보 = 'AI 규칙이 모르는 사정' · 데이터 보완 후보 = '데이터 오류·부족'")
    st.dataframe(r["reasons"].rename(columns={"reason": "사유", "count": "건수"}), hide_index=True, use_container_width=True)
    st.caption("데이터 출처: " + " · ".join(r["sources"]))

"""Settings (공통 설정) — Investment Policy, Efficiency Data, Version Compare (Phase 7-4)."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

import config
from components.kpi_cards import kpi_row
from components.sidebar import section
from database import db
from services import economic_basis as eb
from services import investment_policy as ip
from services import lcc_service

MONEY = st.column_config.NumberColumn(format="localized")


def policy(key: str):
    cur = ip.current()
    w = cur["weights"]
    st.markdown('<div class="note">AI 투자분석(E03)의 우선순위 점수에 쓰이는 정책입니다. 가중치 합계는 반드시 100%여야 하며, '
                '변경하면 새 버전으로 저장되고 이전 버전은 남습니다. 고효율 교체 효율 개선률은 설비 효율 데이터가 없을 때만 쓰입니다.</div>',
                unsafe_allow_html=True)
    kpi_row([
        {"label": "Current Policy (현재 정책)", "value": f"v{cur['version']}" if cur["version"] else "기본값", "sub": cur["name"]},
        {"label": "Economics (경제성)", "value": f"{w['economics']:g}", "unit": "%",
         "sub": "만점 기준값 " + ("미설정" if cur.get("economics_full_ratio") is None else f"{cur['economics_full_ratio']:g}"),
         "tone": "bad" if cur.get("economics_full_ratio") is None else None},
        {"label": "Energy Saving (에너지 절감)", "value": f"{w['energy']:g}", "unit": "%"},
        {"label": "Stability (운영 안정성)", "value": f"{w['stability']:g}", "unit": "%"},
        {"label": "Urgency (법규·교체 긴급성)", "value": f"{w['urgency']:g}", "unit": "%"},
        {"label": "HE Gain (고효율 개선률)", "value": f"{cur['efficiency_gain']*100:.0f}", "unit": "%",
         "sub": "연간 예산 " + (f"{cur['annual_budget']:,.0f}" if cur["annual_budget"] is not None else "미설정")},
    ])
    section("New Policy Version (새 정책 버전)", "가중치 합계 100% 검증 후 저장")
    with st.form(f"{key}_new"):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("정책명 *", "")
        set_budget = c2.checkbox("연간 예산 한도 설정", value=cur["annual_budget"] is not None)
        budget = c2.number_input(f"연간 예산 한도 ({config.MONEY_UNIT})", 0.0, value=float(cur["annual_budget"] or 0.0), step=100.0)
        eff = c3.date_input("적용 시작일", date.today())
        cols = st.columns(4)
        nw = {k: cols[i].number_input(f"{config.POLICY_WEIGHT_LABELS[k]} (%)", 0.0, 100.0, float(w[k]), step=5.0)
              for i, k in enumerate(ip.WEIGHT_KEYS)}
        d1, d2, d3, d4 = st.columns(4)
        gain = d1.number_input("고효율 교체 효율 개선률 (%) — 효율 데이터 없을 때", 0.0, 89.0, cur["efficiency_gain"] * 100, step=1.0)
        rf = d2.number_input("경제성 만점 기준값 (NPV÷투자비)", min_value=0.0, value=cur.get("economics_full_ratio"),
                             step=0.1, placeholder="미설정",
                             help="경제성 점수 = 100 × min((NPV÷투자비) ÷ 이 값, 1). NPV ≤ 0 이면 0점. 비워 두면 미설정 → 순위 없음")
        who = d3.text_input("승인자")
        notes = d4.text_input("근거·메모")
        st.caption(f"가중치 합계: 입력 후 저장 시 검증 (100% 아니면 저장되지 않음)")
        if st.form_submit_button("새 정책 저장", type="primary"):
            try:
                v = ip.save(dict(name=name, annual_budget=budget if set_budget else None, weights=nw, efficiency_gain=gain / 100,
                                 economics_full_ratio=rf, effective_from=eff.isoformat(), approved_by=who, notes=notes))
                st.success(f"투자 정책 v{v} 저장 완료")
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))
    hist = db.list_investment_policies()
    section("Policy History (정책 이력)", f"{len(hist)}개 버전")
    if hist.empty:
        st.info("저장된 정책이 없습니다. 지금은 2026-12-14 결정 기본값(경제성 40 · 에너지 25 · 안정성 20 · 긴급성 15, "
                "고효율 개선률 10%, 예산 미설정)을 사용합니다.")
    else:
        rows = []
        for r in hist.to_dict("records"):
            p = ip.get_version(int(r["id"]))
            rows.append({"버전": r["id"], "정책명": r["name"], "적용 시작일": r["effective_from"],
                         **{config.POLICY_WEIGHT_LABELS[k]: p["weights"][k] for k in ip.WEIGHT_KEYS},
                         "경제성 만점 기준값": p.get("economics_full_ratio"),
                         "고효율 개선률(%)": round(p["efficiency_gain"] * 100, 1), "연간 예산": p["annual_budget"],
                         "승인자": r["approved_by"], "등록 시각": r["created_at"]})
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def efficiency(key: str):
    st.markdown('<div class="note">설비별 기존·신규(고효율) 효율을 입력하면 AI 투자분석이 정책 기본 개선률 대신 이 값을 씁니다. '
                '기존 효율을 비워 두면 같은 단위의 최근 운영 측정값(Asset History)을 사용합니다. '
                '에너지 감소율 = 1 − 기존/신규 (높을수록 좋은 지표, 예: COP) 또는 1 − 신규/기존 (낮을수록 좋은 지표, 예: kW/RT).</div>',
                unsafe_allow_html=True)
    eq = db.list_equipment()
    if eq.empty:
        st.info("등록된 설비가 없습니다.")
        return
    specs = db.list_efficiency_specs()
    if len(specs):
        st.dataframe(specs[["equipment_name", "current_efficiency", "new_efficiency", "unit", "higher_is_better", "source",
                            "data_origin", "updated_at"]].rename(columns={
            "equipment_name": "설비", "current_efficiency": "기존 효율", "new_efficiency": "신규 효율", "unit": "단위",
            "higher_is_better": "높을수록 좋음", "source": "근거", "data_origin": "데이터 출처", "updated_at": "수정 시각"}),
            hide_index=True, use_container_width=True)
    else:
        st.caption("입력된 효율 데이터가 없습니다. 모든 설비에 정책 기본 개선률이 적용됩니다.")
    names = eq.set_index("id")
    with st.form(f"{key}_eff"):
        c1, c2, c3 = st.columns(3)
        eid = c1.selectbox("설비 *", eq.id, format_func=lambda i: f"{names.name[i]} — {names.site_name[i]}")
        cur_e = c2.number_input("기존 효율 (비우면 운영 측정값)", min_value=0.0, value=None, placeholder="선택")
        new_e = c3.number_input("신규 설비 효율 *", min_value=0.0, value=None, placeholder="필수")
        d1, d2, d3, d4 = st.columns(4)
        unit = d1.text_input("단위 *", "COP")
        hib = d2.selectbox("지표 방향", [1, 0], format_func=lambda v: "높을수록 좋음 (COP 등)" if v else "낮을수록 좋음 (kW/RT 등)")
        src = d3.text_input("근거", placeholder="제조사 견적, 성능시험 등")
        origin = d4.selectbox("데이터 출처", db.DATA_ORIGINS, index=db.DATA_ORIGINS.index("제조사 자료") if "제조사 자료" in db.DATA_ORIGINS else 0)
        if st.form_submit_button("효율 데이터 저장", type="primary"):
            try:
                db.upsert_efficiency_spec(dict(equipment_id=int(eid), current_efficiency=cur_e, new_efficiency=new_e, unit=unit,
                                               higher_is_better=hib, source=src, data_origin=origin))
                st.success("저장 완료")
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))


def _clean(t: pd.DataFrame) -> pd.DataFrame:
    """Numeric columns → float (missing shown blank), text columns → '—' (never the word None)."""
    t = t.copy()
    for c in t.columns:
        num = pd.to_numeric(t[c], errors="coerce")
        if num.notna().sum() == t[c].notna().sum() and t[c].notna().any():
            t[c] = num
        else:
            t[c] = t[c].fillna("—")
    return t


def _fmt_choice(choices):
    m = dict(choices)
    return lambda v: m[v]


def compare(key: str):
    from services.ai import analyst_service as svc
    st.markdown('<div class="note">같은 데이터를 두 기준으로 <b>각각 다시 계산</b>해 비교합니다 (비율 환산 아님). '
                '저장된 데이터와 설비 판정은 바뀌지 않습니다.</div>', unsafe_allow_html=True)
    bch, pch = eb.version_choices(), ip.version_choices()
    bids, pids = [c[0] for c in bch], [c[0] for c in pch]
    c1, c2 = st.columns(2)
    c1.markdown("**변경 전**")
    c2.markdown("**변경 후**")
    b0 = c1.selectbox("경제성 기준 (전)", bids, index=max(0, len(bids) - 2), format_func=_fmt_choice(bch), key=f"{key}_b0")
    b1 = c2.selectbox("경제성 기준 (후)", bids, index=len(bids) - 1, format_func=_fmt_choice(bch), key=f"{key}_b1")
    p0 = c1.selectbox("투자 정책 (전)", pids, index=max(0, len(pids) - 2), format_func=_fmt_choice(pch), key=f"{key}_p0")
    p1 = c2.selectbox("투자 정책 (후)", pids, index=len(pids) - 1, format_func=_fmt_choice(pch), key=f"{key}_p1")
    A = {"basis": eb.get_version(b0), "policy": ip.get_version(p0)}
    B = {"basis": eb.get_version(b1), "policy": ip.get_version(p1)}
    st.caption("전: " + eb.label(A["basis"]) + " / " + ip.label(A["policy"]))
    st.caption("후: " + eb.label(B["basis"]) + " / " + ip.label(B["policy"]))
    section("AI Investment Analyst (설비별 NPV·순위)", "현행 유지 대비 최적 교체 대안")
    t = svc.compare(A, B)
    if t.empty:
        st.info("설비가 없습니다.")
    else:
        moved = int(((t["순위 (변경 전)"] != t["순위 (변경 후)"]) & t["순위 (변경 전)"].notna()).sum())
        kpi_row([{"label": "비교 설비", "value": len(t)},
                 {"label": "순위 변동", "value": moved, "unit": "건"},
                 {"label": "최적 대안 변경", "value": int((t["최적 대안 (변경 전)"].fillna("—") != t["최적 대안 (변경 후)"].fillna("—")).sum()),
                  "unit": "건"}])
        t = _clean(t)
        st.dataframe(t.round(1), hide_index=True, use_container_width=True,
                     column_config={c: MONEY for c in ("NPV (변경 전)", "NPV (변경 후)", "NPV 차이")})
    section("LCC Studies (LCC 분석 건)", "분석 건별 대안 NPV·IRR·LCC·회수기간")
    studies = db.list_lcc_studies()
    if studies.empty:
        st.info("LCC 분석 건이 없습니다.")
        return
    sid = st.selectbox("LCC 분석 건", studies.id, format_func=lambda i: studies.set_index("id").title[i], key=f"{key}_study")
    an = lcc_service.analyze(int(sid))
    if not an["alts"]:
        st.info("대안이 없습니다.")
        return
    t2 = eb.compare_versions(an["alts"], an["baseline"], A["basis"]["assumptions"], B["basis"]["assumptions"])
    st.dataframe(t2.round(1), hide_index=True, use_container_width=True,
                 column_config={c: MONEY for c in t2.columns if c.startswith(("NPV", "LCC"))})

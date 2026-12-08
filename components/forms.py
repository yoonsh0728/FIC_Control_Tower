"""Reusable data-entry forms (site / project)."""
from datetime import date

import streamlit as st

import config
from database import db


def _idx(options, value, default=0):
    try:
        return options.index(value)
    except ValueError:
        return default


def site_form(key: str, site: dict | None = None):
    """Returns dict when submitted, else None."""
    s = site or {}
    ind = db.list_lookup("industries")
    ft = db.list_lookup("facility_types")
    with st.form(key, clear_on_submit=site is None):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("사업장명 *", s.get("name", ""))
        country = c2.text_input("국가 *", s.get("country", ""))
        city = c3.text_input("도시", s.get("city") or "")
        ind_names = ind.name.tolist()
        ft_names = ft.name.tolist()
        industry = c1.selectbox("산업 분류", ind_names, index=_idx(ind_names, s.get("industry")))
        ftype = c2.selectbox("시설 유형", ft_names, index=_idx(ft_names, s.get("facility_type")))
        status = c3.selectbox("운영상태", config.SITE_STATUSES, index=_idx(config.SITE_STATUSES, s.get("status")))
        site_area = c1.number_input("대지면적 (m²)", min_value=0.0, value=float(s.get("site_area_m2") or 0), step=100.0)
        gfa = c2.number_input("연면적 (m²)", min_value=0.0, value=float(s.get("gfa_m2") or 0), step=100.0)
        floors = c3.number_input("층수", min_value=0, value=int(s.get("floors") or 0), step=1)
        year = c1.number_input("준공연도", min_value=1900, max_value=2100, value=int(s.get("completion_year") or 2000))
        aging = c2.slider("시설 노후도 (1 양호 ~ 5 매우 노후)", 1, 5, int(s.get("aging_score") or 3))
        equip = st.text_area("기존 주요 설비", s.get("existing_equipment") or "")
        util = st.text_area("기존 유틸리티 공급능력", s.get("utility_capacity") or "")
        plan = st.text_area("증축 및 투자계획", s.get("expansion_plan") or "")
        ok = st.form_submit_button("저장", type="primary")
    if not ok:
        return None
    return dict(name=name, country=country, city=city,
                industry_id=int(ind.loc[ind.name == industry, "id"].iloc[0]),
                facility_type_id=int(ft.loc[ft.name == ftype, "id"].iloc[0]),
                status=status, site_area_m2=site_area or None, gfa_m2=gfa or None, floors=floors or None,
                completion_year=year, aging_score=aging, existing_equipment=equip,
                utility_capacity=util, expansion_plan=plan)


def _date(v):
    return date.fromisoformat(v) if isinstance(v, str) and v else None


def project_form(key: str, sites, project: dict | None = None):
    p = project or {}
    with st.form(key, clear_on_submit=project is None):
        site_labels = [f"{r.name} ({r.country})" for r in sites.itertuples()]
        site_ids = sites.id.tolist()
        default_site = st.session_state.get("selected_site_id")
        cur_site = p.get("site_id") or default_site
        c1, c2, c3 = st.columns(3)
        site_i = c1.selectbox("사업장 *", range(len(site_ids)), format_func=lambda i: site_labels[i],
                              index=_idx(site_ids, cur_site))
        name = c2.text_input("투자사업명 *", p.get("name", ""))
        itype = c3.selectbox("투자 유형 *", config.INVESTMENT_TYPES, index=_idx(config.INVESTMENT_TYPES, p.get("investment_type")))
        purpose = st.text_input("투자 목적", p.get("purpose") or "")
        cc1, cc2 = st.columns(2)
        necessity = cc1.text_area("투자 필요성", p.get("necessity") or "", height=80)
        background = cc2.text_area("투자 배경", p.get("background") or "", height=80)
        scope = cc1.text_area("투자 범위", p.get("scope") or "", height=80)
        benefit = cc2.text_area("기대효과", p.get("expected_benefit") or "", height=80)
        d1, d2, d3, d4 = st.columns(4)
        start = d1.date_input("착수일", _date(p.get("start_date")), format="YYYY-MM-DD")
        end = d2.date_input("계획 준공일", _date(p.get("end_date")), format="YYYY-MM-DD")
        prio = d3.selectbox("투자 우선순위", config.PRIORITIES, index=_idx(config.PRIORITIES, p.get("priority"), 2))
        status = d4.selectbox("투자 검토 상태", config.REVIEW_STATUSES, index=_idx(config.REVIEW_STATUSES, p.get("review_status")))
        st.markdown(f"**예산·통제 정보** ({config.MONEY_LABEL}) — 미확정 항목은 비워두세요 (0 = 실제 0)")
        b1, b2, b3, b4 = st.columns(4)
        nv = lambda v: None if v is None or v != v else float(v)
        budget = b1.number_input("승인예산", min_value=0.0, value=nv(p.get("approved_budget")), placeholder="미승인")
        contract = b2.number_input("계약금액", min_value=0.0, value=nv(p.get("contract_amount")), placeholder="미계약")
        change = b3.number_input("계약변경 증감액 (±)", value=nv(p.get("change_amount")), placeholder="없음")
        addl = b4.number_input("예상 추가비용", min_value=0.0, value=nv(p.get("expected_additional")), placeholder="없음")
        e1, e2, e3 = st.columns(3)
        spent = e1.number_input("집행액 (누계)", min_value=0.0, value=nv(p.get("actual_expenditure")), placeholder="—")
        pp = e2.number_input("계획 공정률 (%)", min_value=0.0, max_value=100.0, value=nv(p.get("planned_progress")), placeholder="—")
        ap = e3.number_input("실적 공정률 (%)", min_value=0.0, max_value=100.0, value=nv(p.get("actual_progress")), placeholder="—")
        ok = st.form_submit_button("저장", type="primary")
    if not ok:
        return None
    return dict(site_id=int(site_ids[site_i]) if site_ids else None, name=name, investment_type=itype,
                purpose=purpose, necessity=necessity, background=background, scope=scope,
                expected_benefit=benefit, start_date=start, end_date=end, priority=prio, review_status=status,
                approved_budget=budget, contract_amount=contract, change_amount=change,
                expected_additional=addl, actual_expenditure=spent, planned_progress=pp, actual_progress=ap)

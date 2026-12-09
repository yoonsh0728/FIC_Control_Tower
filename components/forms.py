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


UNKNOWN = "Unknown (모름)"
UNKNOWN_HINT = "Unknown (모름) — 비워 두기"


def opt_int(v):
    """None/NaN/'' -> None, otherwise int. Keeps NULL as NULL in edit forms."""
    if v is None or v == "" or (isinstance(v, float) and v != v):
        return None
    return int(v)


def score_select(col, label, current, key=None, help=None):
    """1~5 score with an explicit Unknown option (default when NULL). Returns None or int."""
    opts = [UNKNOWN, 1, 2, 3, 4, 5]
    cur = opt_int(current)
    v = col.selectbox(label, opts, index=opts.index(cur) if cur in opts else 0, key=key,
                      help=help or "모르면 Unknown (모름) 을 그대로 두세요 — 미입력으로 저장되며 임의 값이 들어가지 않습니다")
    return None if v == UNKNOWN else int(v)


def na_text(v, missing="미입력"):
    """Display helper: NULL -> '미입력' (or given text) instead of None/nan."""
    return missing if (v is None or v == "" or (isinstance(v, float) and v != v)) else v


MORE = "Additional Information (추가 정보·선택)"


def _req_note():
    st.caption("✱ 표시만 입력하면 저장됩니다. 나머지는 **Additional Information (추가 정보·선택)** 에서 나중에 입력해도 됩니다.")


def site_form(key: str, site: dict | None = None):
    """Returns dict when submitted, else None. Same fields and values as before; optional ones are folded."""
    s = site or {}
    ind = db.list_lookup("industries")
    ft = db.list_lookup("facility_types")
    with st.form(key, clear_on_submit=site is None):
        _req_note()
        c1, c2 = st.columns(2)
        name = c1.text_input("Site Name (사업장명) *", s.get("name", ""), placeholder="예: 본사 사옥, 2공장, 물류센터 A")
        country = c2.text_input("Country (국가) *", s.get("country", ""), placeholder="예: Korea, USA, Germany")
        ind_names = ind.name.tolist()
        ft_names = ft.name.tolist()
        k1, k2, k3 = st.columns(3)
        industry = k1.selectbox("Industry (산업 분류)", ind_names, index=_idx(ind_names, s.get("industry")),
                                help="목록에 없으면 Categories (분류 관리) 탭에서 추가할 수 있습니다")
        ftype = k2.selectbox("Facility Type (시설 유형)", ft_names, index=_idx(ft_names, s.get("facility_type")),
                             help="공장·사무동·창고·연구동 등 시설의 용도")
        status = k3.selectbox("Status (운영 상태)", config.SITE_STATUSES, index=_idx(config.SITE_STATUSES, s.get("status")))
        with st.expander(MORE, expanded=site is not None):
            c1, c2, c3 = st.columns(3)
            city = c1.text_input("City (도시)", s.get("city") or "", placeholder="예: 평택, Austin")
            site_area = c2.number_input("Site Area (대지면적, m²)", min_value=0.0, value=float(s.get("site_area_m2") or 0), step=100.0,
                                        help="땅 전체 면적. 모르면 0 으로 두세요")
            gfa = c3.number_input("Gross Floor Area (연면적, m²)", min_value=0.0, value=float(s.get("gfa_m2") or 0), step=100.0,
                                  help="모든 층 바닥면적의 합. 면적당 투자비·에너지 분석에 쓰입니다")
            floors = c1.number_input("Floors (층수)", min_value=0, value=int(s.get("floors") or 0), step=1)
            year = c2.number_input("Completion Year (준공연도)", min_value=1900, max_value=2100, value=opt_int(s.get("completion_year")),
                                   placeholder=UNKNOWN_HINT, help="건물이 완공된 해. 모르면 비워 두세요 (미입력으로 저장)")
            aging = score_select(c3, "Aging Level (시설 노후도: 1 양호 ~ 5 매우 노후)", s.get("aging_score"))
            equip = st.text_area("Major Equipment (기존 주요 설비)", s.get("existing_equipment") or "",
                                 placeholder="예: 냉동기 3대, 보일러 2대, 변압기 2,000kVA")
            util = st.text_area("Utility Capacity (기존 유틸리티 공급능력)", s.get("utility_capacity") or "",
                                placeholder="예: 수전 5,000kW, 용수 300톤/일")
            plan = st.text_area("Expansion Plan (증축·투자 계획)", s.get("expansion_plan") or "",
                                placeholder="예: 2027년 2층 증축 검토")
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
        _req_note()
        site_labels = [f"{r.name} ({r.country})" for r in sites.itertuples()]
        site_ids = sites.id.tolist()
        default_site = st.session_state.get("selected_site_id")
        cur_site = p.get("site_id") or default_site
        c1, c2, c3 = st.columns(3)
        site_i = c1.selectbox("Site (사업장) *", range(len(site_ids)), format_func=lambda i: site_labels[i],
                              index=_idx(site_ids, cur_site), help="이 투자가 이루어지는 사업장")
        name = c2.text_input("Project Name (투자사업명) *", p.get("name", ""), placeholder="예: 냉동기 교체, 2층 증축, 태양광 설치")
        itype = c3.selectbox("Investment Type (투자 유형) *", config.INVESTMENT_TYPES,
                             index=_idx(config.INVESTMENT_TYPES, p.get("investment_type")))
        nv = lambda v: None if v is None or v != v else float(v)
        with st.expander(MORE, expanded=project is not None):
            st.markdown("**Description (사업 설명)**")
            purpose = st.text_input("Purpose (투자 목적)", p.get("purpose") or "", placeholder="예: 노후 설비 교체로 고장 위험 감소")
            cc1, cc2 = st.columns(2)
            necessity = cc1.text_area("Necessity (투자 필요성)", p.get("necessity") or "", height=80, placeholder="예: 설치 20년 경과, 고장 증가")
            background = cc2.text_area("Background (투자 배경)", p.get("background") or "", height=80, placeholder="예: 작년 여름 냉방 중단 발생")
            scope = cc1.text_area("Scope (투자 범위)", p.get("scope") or "", height=80, placeholder="예: 냉동기 3대 및 냉각탑 교체")
            benefit = cc2.text_area("Expected Benefit (기대효과)", p.get("expected_benefit") or "", height=80, placeholder="예: 에너지 연 15% 절감")
            st.markdown("**Schedule & Status (일정·상태)**")
            d1, d2, d3, d4 = st.columns(4)
            start = d1.date_input("Start Date (착수일)", _date(p.get("start_date")), format="YYYY-MM-DD")
            end = d2.date_input("Planned Completion (계획 준공일)", _date(p.get("end_date")), format="YYYY-MM-DD")
            prio = d3.selectbox("Priority (우선순위)", config.PRIORITIES, index=_idx(config.PRIORITIES, p.get("priority"), 2))
            status = d4.selectbox("Review Status (검토 상태)", config.REVIEW_STATUSES, index=_idx(config.REVIEW_STATUSES, p.get("review_status")))
            st.markdown(f"**Budget & Progress (예산·진행률)** · {config.MONEY_LABEL} — 정해지지 않은 값은 비워 두세요 (0 은 실제 0 으로 저장)")
            b1, b2, b3, b4 = st.columns(4)
            budget = b1.number_input("Approved Budget (승인예산)", min_value=0.0, value=nv(p.get("approved_budget")), placeholder="미승인")
            contract = b2.number_input("Contract Amount (계약금액)", min_value=0.0, value=nv(p.get("contract_amount")), placeholder="미계약")
            change = b3.number_input("Change Amount (계약변경 증감액 ±)", value=nv(p.get("change_amount")), placeholder="없음")
            addl = b4.number_input("Expected Additional Cost (예상 추가비용)", min_value=0.0, value=nv(p.get("expected_additional")), placeholder="없음")
            e1, e2, e3 = st.columns(3)
            spent = e1.number_input("Actual Spending (집행액 누계)", min_value=0.0, value=nv(p.get("actual_expenditure")), placeholder="—")
            pp = e2.number_input("Planned Progress (계획 공정률, %)", min_value=0.0, max_value=100.0, value=nv(p.get("planned_progress")), placeholder="—")
            ap = e3.number_input("Actual Progress (실적 공정률, %)", min_value=0.0, max_value=100.0, value=nv(p.get("actual_progress")), placeholder="—")
        ok = st.form_submit_button("저장", type="primary")
    if not ok:
        return None
    return dict(site_id=int(site_ids[site_i]) if site_ids else None, name=name, investment_type=itype,
                purpose=purpose, necessity=necessity, background=background, scope=scope,
                expected_benefit=benefit, start_date=start, end_date=end, priority=prio, review_status=status,
                approved_budget=budget, contract_amount=contract, change_amount=change,
                expected_additional=addl, actual_expenditure=spent, planned_progress=pp, actual_progress=ap)


def next_steps(slot, title: str, steps: list[tuple[str | None, str, str]]):
    """'What next' card shown once after a save, drawn inside a fixed st.empty() slot
    (keeps the element count above the tabs constant, so the open tab is kept). page None = same screen."""
    with slot.container(border=True):
        st.markdown(f"**Next Step (다음 단계)** · {title}")
        cols = st.columns(len(steps))
        for col, (page, label, hint) in zip(cols, steps):
            if page:
                col.page_link(page, label=label, icon=":material/arrow_forward:")
            else:
                col.markdown(f"**→ {label}**")
            col.caption(hint)

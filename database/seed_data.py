"""DEMO DATA loader — run explicitly; never called automatically on app start.

    python -m database.seed_data          # load demo data (skips if already loaded)
    python -m database.seed_data --reset  # remove demo rows and reload (user data kept)
All figures are fictitious, in 백만원 (KRW million).
"""
from __future__ import annotations

import sys

import pandas as pd

from database import db

SITES = [
    dict(name="[DEMO] Ulsan Component Plant", country="Korea", city="Ulsan", industry="Automotive & Parts",
         ftype="Production Plant", site_area_m2=120000, gfa_m2=68000, floors=2, completion_year=2004,
         status="운영중", aging_score=4, existing_equipment="Centrifugal chiller 3×800RT, Air compressor 4×250kW",
         utility_capacity="수전 22.9kV 20MVA / 냉동 2,400RT / 압축공기 160Nm³/min",
         expansion_plan="2027 생산라인 증설 검토"),
    dict(name="[DEMO] Georgia Battery Site", country="USA", city="Savannah", industry="Battery / Secondary Cell",
         ftype="Battery Plant", site_area_m2=450000, gfa_m2=210000, floors=3, completion_year=2024,
         status="운영중", aging_score=1, existing_equipment="Dry room AHU 24 units, Chiller 6×1,500RT",
         utility_capacity="수전 230kV 120MVA / 냉동 9,000RT", expansion_plan="Phase 2 셀 라인 증설"),
    dict(name="[DEMO] Pyeongtaek Data Center", country="Korea", city="Pyeongtaek", industry="Data Center / ICT",
         ftype="Data Center", site_area_m2=30000, gfa_m2=42000, floors=6, completion_year=2019,
         status="운영중", aging_score=2, existing_equipment="UPS 2N, Chiller 4×1,000RT, Generator 6×2.5MW",
         utility_capacity="IT load 20MW", expansion_plan="IT load 10MW 증설"),
    dict(name="[DEMO] Wroclaw Logistics Hub", country="Poland", city="Wroclaw", industry="Logistics",
         ftype="Warehouse", site_area_m2=80000, gfa_m2=45000, floors=1, completion_year=2012,
         status="운영중", aging_score=3, existing_equipment="Gas boiler 2×2MW", utility_capacity="수전 5MVA",
         expansion_plan="자동화 창고 리모델링"),
    dict(name="[DEMO] Singapore Bio R&D Center", country="Singapore", city="Singapore", industry="Pharma & Bio",
         ftype="Research Center", site_area_m2=15000, gfa_m2=28000, floors=8, completion_year=2016,
         status="운영중", aging_score=2, existing_equipment="Clean room HVAC, Pure water system",
         utility_capacity="수전 8MVA", expansion_plan="GMP 시험동 신축 검토"),
]

PROJECTS = [
    dict(site=0, name="Chiller Plant Replacement", investment_type="노후설비 교체",
         purpose="노후 냉동기 교체 및 냉방 공급 안정성 확보", necessity="설치 20년 경과, 효율 저하 및 고장 증가",
         background="2025년 하절기 냉동기 1대 고장으로 생산 영향 발생", scope="냉동기 3대 및 냉각탑, 자동제어",
         start_date="2026-03-01", end_date="2027-02-28", approved_budget=9500, priority="P1 - 긴급",
         expected_benefit="에너지 절감 연 600백만원, 공급 안정성 확보", review_status="집행중",
         contract_amount=8600, change_amount=350, expected_additional=500, actual_expenditure=4300,
         planned_progress=65, actual_progress=55,
         capex={"기계": 6200, "전기": 1100, "건축": 400, "설계비": 350, "감리비": 250, "기타": 200, "예비비": 700},
         alts=[("A안: 기존 설비 유지(보수)", 800, 2100, 450, 0, 0, 2, 1, 2, 2, "보수 후 사용, 고장 리스크 지속"),
               ("B안: 동일 용량 교체", 8000, 1700, 200, 0, 0, 10, 3, 4, 3, "검증된 방식, 효율 개선 제한적"),
               ("C안: 고효율+시스템 개선", 9500, 1350, 180, 0, 0, 12, 3, 5, 5, "인버터·히트펌프 연계")]),
    dict(site=1, name="Phase 2 Cell Line Expansion", investment_type="생산능력 확대",
         purpose="셀 생산능력 증설", necessity="수주 증가 대응", background="중장기 수요 전망",
         scope="생산동 증축 및 드라이룸, 유틸리티 증설", start_date="2026-01-15", end_date="2028-06-30",
         approved_budget=420000, priority="P1 - 긴급", expected_benefit="생산능력 +15GWh",
         review_status="집행중", contract_amount=395000, change_amount=12000, expected_additional=18000,
         actual_expenditure=96000, planned_progress=30, actual_progress=26,
         capex={"건축": 120000, "기계": 85000, "전기": 70000, "소방": 9000, "토목": 18000,
                "생산 및 특수설비": 70000, "설계비": 12000, "감리비": 6000, "인허가 및 부담금": 4000, "예비비": 26000},
         alts=[]),
    dict(site=2, name="IT Load 10MW Expansion", investment_type="증축",
         purpose="IT 수용용량 확대", necessity="고객 수요 증가", background="가동률 85% 도달",
         scope="전력·냉각 인프라 증설", start_date="2027-01-01", end_date="2028-03-31",
         approved_budget=None, priority="P2 - 높음", expected_benefit="IT load +10MW", review_status="투자심의 대기",
         capex={"전기": 52000, "기계": 38000, "건축": 15000, "소방": 3000, "설계비": 4000, "감리비": 2000, "예비비": 9000},
         alts=[("A안: 기존동 내 증설", 98000, 9000, 2500, 500, 26000, 14, 4, 3, 2, "운영 중 공사로 리스크 높음"),
               ("B안: 신규 모듈동", 123000, 8200, 2200, 500, 27500, 15, 2, 4, 5, "신규 부지 활용, 확장성 우수")]),
    dict(site=3, name="Boiler Efficiency Upgrade", investment_type="에너지 효율 개선",
         purpose="열원 효율 개선", necessity="LNG 비용 상승", background="", scope="콘덴싱 보일러 교체",
         start_date="2026-05-01", end_date="2026-11-30", approved_budget=1300, priority="P3 - 보통",
         expected_benefit="LNG 절감 연 180백만원", review_status="준공", contract_amount=1180, change_amount=-30,
         expected_additional=0, actual_expenditure=1150, planned_progress=100, actual_progress=100,
         capex={"기계": 950, "전기": 120, "설계비": 60, "감리비": 40, "예비비": 80}, alts=[]),
    dict(site=4, name="GMP Test Building", investment_type="신규 건설",
         purpose="GMP 시험동 신축", necessity="시험 능력 부족", background="", scope="4층 시험동",
         start_date="2027-06-01", end_date="2029-03-31", approved_budget=None, priority="P3 - 보통",
         expected_benefit="시험 능력 2배", review_status="검토중", capex={}, alts=[]),
]

RISKS = [(0, "공급 안정성", "냉동기 납기 지연(해외 제작)", 4, 4, "대체 벤더 사전 협의", "설비투자팀"),
         (0, "운영", "교체 공사 중 냉방 공급 중단", 3, 5, "임시 냉동기 렌탈", "공장 유틸리티팀"),
         (1, "예산", "원자재 가격 상승에 따른 설계변경", 4, 4, "물가변동 조항 검토", "PMO"),
         (1, "인허가", "환경영향평가 보완 요청", 3, 3, "사전 협의", "인허가 담당"),
         (2, "공급 안정성", "추가 수전 용량 확보 지연", 3, 5, "한전 협의 조기 착수", "전력 담당")]


def seed_phase2(path=None) -> bool:
    """Engineering Review demo data (utility reviews, equipment, design reviews). Idempotent."""
    with db.get_conn(path) as conn:
        if conn.execute("SELECT 1 FROM utility_reviews WHERE is_demo=1").fetchone():
            return False
    sites = db.list_sites(path).set_index("name")
    projs = db.list_projects(path).set_index("name")
    if "[DEMO] Ulsan Component Plant" not in sites.index:
        return False
    ulsan = int(sites.loc["[DEMO] Ulsan Component Plant", "id"])
    dc = int(sites.loc["[DEMO] Pyeongtaek Data Center", "id"])
    chiller = int(projs.loc["Chiller Plant Replacement", "id"])
    itload = int(projs.loc["IT Load 10MW Expansion", "id"])
    reviews = [
        (dict(site_id=ulsan, project_id=chiller, utility="냉각 및 냉동", unit="RT", existing_capacity=2400, existing_load=1650,
              diversity_factor=0.85, design_margin_pct=10, reserve_target_pct=15, supply_stability=2,
              notes="냉동기 3×800RT, N+0 운전 — 1대 고장 시 공급 부족"),
         [("신규 도장라인 공정냉각", "공정", 2, 180, "설계사 부하계산서(DEMO)"), ("항온 검사실", "공조", 1, 120, "설계사 부하계산서(DEMO)"),
          ("사무동 증축 냉방", "공조", 1, 90, "개략 원단위(DEMO)")]),
        (dict(site_id=ulsan, project_id=None, utility="전력", unit="kW", existing_capacity=16000, existing_load=11200,
              diversity_factor=0.7, design_margin_pct=10, reserve_target_pct=20, power_factor=0.9, supply_stability=4,
              notes="수전 22.9kV 20MVA (역률 0.8 기준 16,000kW)"),
         [("도장라인 설비", "공정", 1, 2200, "설비사 사양(DEMO)"), ("냉동기 교체분(고효율)", "유틸리티", 3, 480, "제조사 데이터(DEMO)"),
          ("압축기 추가", "유틸리티", 1, 250, "제조사 데이터(DEMO)")]),
        (dict(site_id=ulsan, project_id=None, utility="압축공기", unit="Nm³/min", existing_capacity=160, existing_load=118,
              diversity_factor=0.7, design_margin_pct=15, reserve_target_pct=15, supply_stability=3,
              notes="250kW×4대, 노후 1대 상시 정비 중"),
         [("도장 로봇", "공정", 12, 1.8, "설비사 사양(DEMO)"), ("공압 지그", "공정", 30, 0.4, "설비사 사양(DEMO)")]),
        (dict(site_id=dc, project_id=itload, utility="전력", unit="kW", existing_capacity=32000, existing_load=21500,
              diversity_factor=1.0, design_margin_pct=5, reserve_target_pct=10, power_factor=0.95, supply_stability=4,
              notes="IT 20MW + 기반설비, 154kV 수전"),
         [("IT 랙 증설", "IT", 10, 1000, "고객 요구(DEMO)"), ("냉각 설비 증설 (PUE 1.35 가정)", "기반설비", 1, 3500, "개략(DEMO)")]),
    ]
    for d, loads in reviews:
        rid = db.upsert_utility_review(dict(d, is_demo=1), path=path)
        for n, g, q, u, src in loads:
            db.add_utility_load(rid, n, q, u, g, src, path=path)
    types = db.list_lookup("equipment_types", path).set_index("name").id
    equip = [
        ("냉동기 및 냉각수 시스템", "터보냉동기 #1~#3", "고장 빈도 증가, COP 4.2", "RT", 2400, 2900, 2004, 20, 4, 9500, 2100, 450, 7800, 750),
        ("공기압축기 및 압축공기 시스템", "공기압축기 #1~#4", "1대 상시 정비", "Nm³/min", 160, 175, 2009, 15, 4, 1600, 820, 140, 1400, 260),
        ("보일러 및 LNG 열원 시스템", "노통연관 보일러 #1~#2", "운전 양호", "ton/h", 10, 8, 2012, 20, 2, 1200, 650, 60, 1100, 90),
        ("급수 및 펌프 시스템", "공업용수 가압펌프", "정속 운전", "m³/h", 220, 200, 2010, 15, 3, 280, 120, 25, 250, 45),
        ("공조 및 항온항습 시스템", "검사실 항온항습기", "온도 편차 발생", "CMH", 60000, 72000, 2014, 15, 3, 900, 310, 70, 800, 60),
        ("수변전 설비", "22.9kV 수변전", "정기 점검 양호", "kVA", 20000, 18300, 2004, 30, 2, None, None, 40, None, None),
    ]
    for t, n, st_, unit, ec, rc, yr, life, cond, capex, en, mt, rep, sav in equip:
        db.upsert_equipment(dict(site_id=ulsan, type_id=int(types[t]), name=n, current_status=st_, capacity_unit=unit,
                                 existing_capacity=ec, required_capacity=rc, install_year=yr, design_life_years=life,
                                 condition_score=cond, capex_estimate=capex, annual_energy_cost=en,
                                 annual_maintenance_cost=mt, replacement_cost=rep, expected_savings=sav, is_demo=1), path=path)
    rv = db.upsert_design_review(dict(project_id=chiller, title="냉동기 교체 기본설계 대안 검토", submitted_by="DEMO 설계사",
                                      reviewer="시설투자팀", review_date="2026-02-10", verdict="조건부 적정",
                                      selected_option="Option 2: 인버터 터보 4×800RT (N+1)",
                                      rationale="N+1 구성으로 고장 시 공급 안정성 확보, 인버터 적용으로 부분부하 효율 우수",
                                      requests="1) 피크부하 산정 근거(하절기 실측) 제출 2) 냉각탑 증설 용량 재검토 3) 공사 중 임시 냉방 계획 제출",
                                      is_demo=1), path=path)
    opts = [("Option 1: 정속 터보 3×1,000RT", "동일 방식 대형화", 3000, 8200, 1700, 210, 4, 3, 2, 4, 2, 3, 2),
            ("Option 2: 인버터 터보 4×800RT (N+1)", "N+1 다중화", 3200, 9500, 1350, 180, 5, 5, 4, 4, 5, 4, 5),
            ("Option 3: 흡수식+터보 혼합", "LNG 흡수식 1대 병용", 2900, 10400, 1500, 260, 4, 3, 3, 2, 4, 3, 3)]
    for o in opts:
        keys = ["label", "description", "design_capacity", "capex", "annual_energy_cost", "annual_maintenance_cost",
                *db.OPTION_SCORES]
        db.upsert_design_option(dict(zip(keys, o), review_id=rv, capacity_unit="RT"), path=path)
    return True


def seed_phase3(path=None) -> bool:
    """LCC demo study (chiller replacement). Idempotent."""
    with db.get_conn(path) as conn:
        if conn.execute("SELECT 1 FROM lcc_studies WHERE is_demo=1").fetchone():
            return False
    sites, projs = db.list_sites(path).set_index("name"), db.list_projects(path).set_index("name")
    if "[DEMO] Ulsan Component Plant" not in sites.index:
        return False
    ulsan = int(sites.loc["[DEMO] Ulsan Component Plant", "id"])
    eq = db.list_equipment(ulsan, path)
    chiller_eq = eq[eq.name.str.contains("냉동기")]
    sid = db.upsert_lcc_study(dict(title="냉동기 교체 LCC 분석 (20년)", site_id=ulsan, project_id=int(projs.loc["Chiller Plant Replacement", "id"]),
                                   equipment_id=int(chiller_eq.id.iloc[0]) if len(chiller_eq) else None, analysis_years=20,
                                   discount_rate=0.06, inflation_rate=0.02, energy_escalation=0.03, maintenance_escalation=0.025,
                                   basis="nominal", baseline_label="A안: 기존 설비 유지",
                                   notes="DEMO · 전력단가 140원/kWh (산업용 평균 가정) · 교체비/잔존가치는 현재가 기준", is_demo=1), path=path)
    alts = [("A안: 기존 설비 유지", "기존 설비 유지", 800, 15_000_000, 140, 450, 600, 5, 0, 0, 2, 2, 3, 2, 2, 2),
            ("B안: 동일 용량 신규 교체", "동일 성능 신규 교체", 8000, 12_140_000, 140, 200, 900, 10, 1600, 0, 4, 4, 4, 4, 3, 4),
            ("C안: 고효율 + 시스템 개선", "고효율 설비 교체", 9500, 9_640_000, 140, 180, 800, 10, 1900, 0, 5, 5, 4, 5, 5, 5)]
    keys = ["label", "kind", "initial_capex", "energy_use", "energy_price", "annual_maintenance", "replacement_cost",
            "replacement_interval", "residual_value", "annual_other_benefit", *db.LCC_SCORES]
    for a in alts:
        db.upsert_lcc_alternative(dict(zip(keys, a), study_id=sid, energy_unit="kWh"), path=path)
    return True


def seed_phase4(path=None) -> bool:
    """Project Management demo data (contracts, change orders, milestones, plans, decisions). Idempotent."""
    projs = db.list_projects(path)
    projs = projs[projs.is_demo == 1].set_index("name")
    if "Chiller Plant Replacement" not in projs.index:
        return False
    ids = {n: int(projs.loc[n, "id"]) for n in projs.index}
    with db.get_conn(path) as conn:
        q = ",".join("?" * len(ids))
        if conn.execute(f"SELECT 1 FROM milestones WHERE project_id IN ({q})", list(ids.values())).fetchone():
            return False
    ch, cell, boil, it = (ids["Chiller Plant Replacement"], ids["Phase 2 Cell Line Expansion"],
                          ids["Boiler Efficiency Upgrade"], ids["IT Load 10MW Expansion"])
    # monthly plans (계획 집행 곡선, 합계 = 승인예산)
    chp = [200, 250, 350, 500, 700, 1000, 1200, 1300, 1200, 1100, 1000, 700]
    months = pd.period_range("2026-03", periods=12, freq="M").astype(str)
    for m, v in zip(months, chp):
        db.set_monthly_plan(ch, m, v, path)
    import math
    n = 30
    w = [math.sin(math.pi * (i + 0.5) / n) ** 1.5 for i in range(n)]
    vals = [round(420000 * x / sum(w)) for x in w]
    vals[-1] += 420000 - sum(vals)
    for m, v in zip(pd.period_range("2026-01", periods=n, freq="M").astype(str), vals):
        db.set_monthly_plan(cell, m, v, path)
    for m, v in zip(pd.period_range("2026-05", periods=7, freq="M").astype(str), [100, 150, 200, 250, 250, 200, 150]):
        db.set_monthly_plan(boil, m, v, path)
    # contracts
    C = [(ch, "냉동기 구매·설치 공사", "기계", "DEMO 기계설비(주)", "일반경쟁", 4, 8300, 7800, "2026-04-20", "2026-05-01", "2027-02-28", "이행중"),
         (ch, "자동제어·전기 공사", "전기·제어", "DEMO 전기제어(주)", "제한경쟁", 3, 850, 800, "2026-05-10", "2026-06-01", "2027-02-28", "이행중"),
         (cell, "Phase 2 기본·실시설계", "설계", "DEMO 엔지니어링", "수의계약", 1, 12500, 12000, "2025-10-01", "2025-10-15", "2026-09-30", "준공·정산"),
         (cell, "Phase 2 EPC 일괄 공사", "시공", "DEMO 건설 JV", "일반경쟁", 5, 402000, 383000, "2026-01-05", "2026-01-15", "2028-06-30", "이행중"),
         (cell, "건설사업관리(CM)", "감리·CM", "DEMO CM", "제한경쟁", 3, None, None, None, None, None, "입찰 진행"),
         (boil, "콘덴싱 보일러 교체 공사", "기계", "DEMO 에너지설비", "일반경쟁", 6, 1260, 1180, "2026-05-02", "2026-05-10", "2026-11-20", "준공·정산")]
    cid = {}
    for (pid, t, pk, ct, pm, bc, est, amt, aw, s, e, stt) in C:
        cid[t] = db.upsert_contract(dict(project_id=pid, title=t, package=pk, contractor=ct, procurement_method=pm, bidder_count=bc,
                                         estimated_price=est, contract_amount=amt, award_date=aw, start_date=s, end_date=e,
                                         status=stt, notes="DEMO"), path=path)
    CO = [(ch, "냉동기 구매·설치 공사", "냉각탑 용량 증설 (부하 재산정 반영)", "설계변경", 250, 10, "승인", "2026-07-02", "2026-07-20", "설계 검토 요청사항 2) 반영, 공급 안정성 확보"),
          (ch, "냉동기 구매·설치 공사", "공사 중 임시 냉동기 렌탈", "발주자 요청", 100, 0, "승인", "2026-08-05", "2026-08-12", "생산 중단 리스크 대응 (Critical 리스크 완화)"),
          (ch, "냉동기 구매·설치 공사", "냉수 배관 경로 변경", "현장 여건", 180, 14, "검토중", "2026-11-18", None, None),
          (cell, "Phase 2 EPC 일괄 공사", "원자재 물가변동 조정", "물가변동", 9000, 0, "승인", "2026-06-10", "2026-07-15", "계약 물가변동 조항 적용, 지수 조정률 검증"),
          (cell, "Phase 2 EPC 일괄 공사", "드라이룸 이슬점 사양 상향", "발주자 요청", 3000, 20, "승인", "2026-08-01", "2026-09-05", "제품 사양 변경에 따른 필수 반영"),
          (cell, "Phase 2 EPC 일괄 공사", "소방 법규 강화 대응", "법규·인허가", 4500, 30, "요청", "2026-11-25", None, None),
          (boil, "콘덴싱 보일러 교체 공사", "연도 설계 최적화 감액", "설계변경", -30, 0, "승인", "2026-07-01", "2026-07-08", "VE 제안 수용")]
    for (pid, ct, t, rs, a, dd, stt, rq, dc, ra) in CO:
        db.upsert_change_order(dict(project_id=pid, contract_id=cid[ct], title=t, reason=rs, amount=a, schedule_days=dd, status=stt,
                                    requested_date=rq, decided_date=dc, rationale=ra), path=path)
    MS = [(ch, "투자 승인 (Gate 3)", "Gate 3 · 투자 승인", "2026-02-15", None, "2026-02-12"),
          (ch, "시공 계약 체결", "Gate 4 · 실행", "2026-04-15", None, "2026-04-20"),
          (ch, "냉동기 1호기 반입", "Gate 4 · 실행", "2026-09-30", None, "2026-10-21"),
          (ch, "1호기 시운전 완료", "Gate 4 · 실행", "2026-11-30", "2026-12-20", None),
          (ch, "2·3호기 교체 완료", "Gate 4 · 실행", "2027-01-31", "2027-02-20", None),
          (ch, "준공·운영 인계", "Gate 5 · 준공·인계", "2027-02-28", "2027-03-20", None),
          (cell, "착공", "Gate 4 · 실행", "2026-01-15", None, "2026-01-15"),
          (cell, "생산동 골조 완료", "Gate 4 · 실행", "2026-10-31", "2026-12-15", None),
          (cell, "드라이룸 설치 완료", "Gate 4 · 실행", "2027-06-30", None, None),
          (cell, "생산설비 반입", "Gate 4 · 실행", "2027-10-31", None, None),
          (cell, "준공·양산 인계", "Gate 5 · 준공·인계", "2028-06-30", None, None),
          (boil, "준공·운영 인계", "Gate 5 · 준공·인계", "2026-11-30", None, "2026-11-25"),
          (it, "투자심의 (Gate 3)", "Gate 3 · 투자 승인", "2026-12-22", None, None)]
    for (pid, n, g, pl, fc, ac) in MS:
        db.upsert_milestone(dict(project_id=pid, name=n, gate=g, planned_date=pl, forecast_date=fc, actual_date=ac), path=path)
    DC = [(ch, "C안 선정 및 투자 승인", "투자 승인", "시설투자팀", "2026-02-15", "승인", "2026-02-12", "C안(고효율+시스템 개선) 승인, 승인예산 9,500"),
          (ch, "냉수 배관 경로 변경 (+180) 승인 여부", "설계변경", "PMO", "2026-12-15", "대기", None, None),
          (ch, "3호기 교체 시점 조정 (하절기 회피)", "일정", "공장 유틸리티팀", "2026-12-20", "대기", None, None),
          (cell, "소방 법규 강화 대응 (+4,500) 승인 여부", "설계변경", "PMO", "2026-12-31", "대기", None, None),
          (cell, "CM 용역 발주 방식 확정", "계약", "구매팀", "2026-12-12", "대기", None, None),
          (it, "IT Load 10MW 투자 승인 (투자심의)", "투자 승인", "시설투자팀", "2026-12-22", "대기", None, None)]
    for (pid, t, c, rb, due, stt, dd, dcs) in DC:
        db.upsert_decision(dict(project_id=pid, title=t, category=c, requested_by=rb, due_date=due, status=stt,
                                decided_date=dd, decision=dcs), path=path)
    return True


def seed_phase5(path=None) -> bool:
    """Facility Lifecycle demo data (O&M costs, energy usage, replacement plans). Idempotent."""
    with db.get_conn(path) as conn:
        if conn.execute("SELECT 1 FROM energy_usage WHERE is_demo=1").fetchone():
            return False
    sites = db.list_sites(path)
    sites = sites[sites.is_demo == 1].set_index("name")
    if "[DEMO] Ulsan Component Plant" not in sites.index:
        return False
    names = ["[DEMO] Ulsan Component Plant", "[DEMO] Georgia Battery Site", "[DEMO] Pyeongtaek Data Center",
             "[DEMO] Wroclaw Logistics Hub", "[DEMO] Singapore Bio R&D Center"]
    # 2025 costs already seeded in Phase 1; usage derived with fixed DEMO unit prices (백만원/MWh, 백만원/m³)
    cost25 = [(5200, 1100, 180), (21000, 2600, 900), (14500, 100, 220), (900, 650, 40), (2100, 400, 120)]
    elec_p = [0.140, 0.110, 0.135, 0.170, 0.200]
    lng_p, water_p = 0.075, 0.0015
    growth = {2023: (0.93, 0.92), 2024: (0.97, 0.96), 2025: (1.0, 1.0)}   # (usage, unit price) relative to 2025
    for n, (e, g, w), ep in zip(names, cost25, elec_p):
        sid = int(sites.loc[n, "id"])
        mwh25, lng25, w25 = e / ep, g / lng_p, w / water_p
        for y, (fu, fp) in growth.items():
            db.upsert_energy_usage(dict(site_id=sid, year=y, electricity_mwh=round(mwh25 * fu), lng_mwh=round(lng25 * fu),
                                        water_m3=round(w25 * fu), is_demo=1), path)
            if y != 2025:
                db.upsert_energy_cost(sid, y, round(e * fu * fp), round(g * fu * fp), round(w * fu * fp), path)
    ulsan = int(sites.loc[names[0], "id"])
    eq = db.list_equipment(ulsan, path).set_index("name").id
    om = {"터보냉동기 #1~#3": [("예방정비", 300, 310, 320), ("사후정비(고장)", 120, 180, 260)],
          "공기압축기 #1~#4": [("예방정비", 90, 95, 100), ("사후정비(고장)", 30, 45, 55)],
          "노통연관 보일러 #1~#2": [("법정 점검", 20, 20, 22), ("예방정비", 35, 38, 40)],
          "공업용수 가압펌프": [("예방정비", 20, 22, 25)],
          "검사실 항온항습기": [("예방정비", 40, 45, 50), ("사후정비(고장)", 10, 15, 20)],
          "22.9kV 수변전": [("법정 점검", 35, 38, 40)]}
    for en, rows in om.items():
        for cat, *vals in rows:
            for y, v in zip((2023, 2024, 2025), vals):
                db.upsert_om_cost(dict(site_id=ulsan, equipment_id=int(eq[en]), year=y, category=cat, amount=v, notes="DEMO", is_demo=1), path=path)
    for y, v in zip((2023, 2024, 2025), (610, 640, 660)):
        db.upsert_om_cost(dict(site_id=ulsan, year=y, category="운영 인건비", amount=v, notes="DEMO 시설 운영팀", is_demo=1), path=path)
    for n, base in zip(names[1:], (2600, 1900, 310, 720)):
        sid = int(sites.loc[n, "id"])
        for y, f in zip((2023, 2024, 2025), (0.92, 0.96, 1.0)):
            db.upsert_om_cost(dict(site_id=sid, year=y, category="외주 유지관리", amount=round(base * f), notes="DEMO 일괄 FM 계약", is_demo=1), path=path)
    chiller_pid = int(db.list_projects(path).set_index("name").id["Chiller Plant Replacement"])
    plans = [("터보냉동기 #1~#3", "교체", 2026, 9500, 5, "투자사업 전환", chiller_pid, "LCC C안 선정, 투자 승인 완료"),
             ("공기압축기 #1~#4", "교체", 2027, 1400, 4, "계획", None, "사후정비 증가 추세, 내용연수 초과"),
             ("검사실 항온항습기", "성능 개량", 2028, 800, 4, "예산 반영", None, "검사 품질 영향 — 온도 편차"),
             ("노통연관 보일러 #1~#2", "수명 연장(정비)", 2030, 300, 3, "계획", None, "상태 양호, 정밀 진단 후 연장"),
             ("공업용수 가압펌프", "교체", 2025, None, 2, "계획", None, "인버터 적용 검토 — 비용 미산정")]
    for en, stg, yr, cost, crit, stt, pid, why in plans:
        db.upsert_replacement_plan(dict(equipment_id=int(eq[en]), strategy=stg, planned_year=yr, estimated_cost=cost, criticality=crit,
                                        status=stt, project_id=pid, rationale=why), path)
    return True


def seed_phase6(path=None) -> bool:
    """DEMO FX rates (fixed illustrative values, not market data). Idempotent."""
    if not db.has_demo_data(path) or len(db.list_fx_rates(path)):
        return False
    for cur, r in [("USD", 1380.0), ("EUR", 1500.0), ("PLN", 350.0), ("SGD", 1030.0)]:
        db.upsert_fx_rate(cur, r, "2026-12-01", "DEMO 고정값 (시장 환율 아님)", 1, path)
    return True


def seed_phase7(path=None) -> bool:
    """DEMO operating history (Phase 7-3): events and yearly readings for two assets, so data sufficiency shows
    every level. Fictitious values. Idempotent."""
    if not db.has_demo_data(path) or len(db.list_asset_events(path=path)) or len(db.list_asset_readings(path=path)):
        return False
    eq = db.list_equipment(path=path)
    eq = eq[eq.is_demo == 1]
    chiller = eq[eq.name.str.contains("냉동기")]
    comp = eq[eq.name.str.contains("압축기")]
    if len(chiller):
        cid = int(chiller.iloc[0].id)
        for y, kwh, h, cop in [(2023, 4_150_000, 6900, 4.9), (2024, 4_320_000, 7050, 4.7), (2025, 4_510_000, 7120, 4.5)]:
            db.upsert_asset_reading(dict(equipment_id=cid, period_start=f"{y}-01-01", period_end=f"{y}-12-31", energy_use=kwh,
                                         energy_unit="kWh", operating_hours=h, efficiency=cop, efficiency_unit="COP",
                                         data_origin="실측", notes="DEMO", is_demo=1), path=path)
        for d, t, dt, c, cause in [("2023-08-14", "고장", 18, 42, "압축기 베어링 과열"), ("2024-07-02", "고장", 30, 65, "응축기 튜브 누설"),
                                   ("2024-11-20", "예방정비", 8, 25, "정기 분해점검"), ("2025-06-28", "고장", 46, 88, "인버터 소손")]:
            db.upsert_asset_event(dict(equipment_id=cid, event_date=d, event_type=t, downtime_hours=dt, cost=c, cause=cause,
                                       data_origin="실측", is_demo=1), path=path)
    if len(comp):
        pid = int(comp.iloc[0].id)
        db.upsert_asset_reading(dict(equipment_id=pid, period_start="2025-01-01", period_end="2025-12-31", energy_use=2_880_000,
                                     energy_unit="kWh", operating_hours=8100, data_origin="추정", notes="DEMO", is_demo=1), path=path)
        db.upsert_asset_event(dict(equipment_id=pid, event_date="2025-03-11", event_type="수선", downtime_hours=6, cost=12,
                                   cause="드레인 밸브 교체", data_origin="실측", is_demo=1), path=path)
    return True


def seed(path=None, reset: bool = False) -> bool:
    """Load DEMO data. Not written to audit_log (fictitious rows)."""
    with db.audit_paused():
        return _seed(path, reset)


def _seed(path=None, reset: bool = False) -> bool:
    db.init_db(path)
    if reset:
        db.delete_demo_data(path)
    if db.has_demo_data(path):
        seed_phase2(path)
        seed_phase3(path)
        seed_phase4(path)
        seed_phase5(path)
        seed_phase6(path)
        seed_phase7(path)
        return False
    ind = {r.name: r.id for r in db.list_lookup("industries", path).itertuples()}
    ft = {r.name: r.id for r in db.list_lookup("facility_types", path).itertuples()}
    cat = {r.name: r.id for r in db.list_lookup("cost_categories", path).itertuples()}
    site_ids = []
    for s in SITES:
        s = dict(s)
        s["industry_id"], s["facility_type_id"], s["is_demo"] = ind[s.pop("industry")], ft[s.pop("ftype")], 1
        site_ids.append(db.create_site(s, path))
    proj_ids = []
    for p in PROJECTS:
        p = dict(p)
        capex, alts = p.pop("capex"), p.pop("alts")
        p["site_id"], p["is_demo"] = site_ids[p.pop("site")], 1
        pid = db.create_project(p, path)
        proj_ids.append(pid)
        for c, a in capex.items():
            db.add_capex_item(pid, cat[c], a, "DEMO", "DEMO 개략 추정", path)
        for a in alts:
            keys = ["label", "initial_capex", "annual_energy_cost", "annual_maintenance_cost", "annual_other_opex",
                    "annual_benefit", "duration_months", "production_impact", "operational_stability",
                    "expandability", "notes"]
            db.upsert_alternative(dict(zip(keys, a), project_id=pid), path=path)
    for (pi, c, t, l, i, m, o) in RISKS:
        db.execute("INSERT INTO risks(project_id,category,title,likelihood,impact,mitigation,owner) VALUES (?,?,?,?,?,?,?)",
                   (proj_ids[pi], c, t, l, i, m, o), path)
    spend = {0: [600, 900, 1100, 800, 900], 1: [15000, 18000, 21000, 20000, 22000], 3: [300, 450, 400]}
    months = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    for pi, vals in spend.items():
        for m, v in zip(months[-len(vals):], vals):
            db.execute("INSERT INTO monthly_expenditures(project_id, month, amount) VALUES (?,?,?)", (proj_ids[pi], m, v), path)
    for sid, (e, g, w) in zip(site_ids, [(5200, 1100, 180), (21000, 2600, 900), (14500, 100, 220), (900, 650, 40), (2100, 400, 120)]):
        db.execute("INSERT INTO energy_costs(site_id, year, electricity_cost, lng_cost, water_cost) VALUES (?,?,?,?,?)",
                   (sid, 2025, e, g, w), path)
    seed_phase2(path)
    seed_phase3(path)
    seed_phase4(path)
    seed_phase5(path)
    seed_phase6(path)
    seed_phase7(path)
    return True


if __name__ == "__main__":
    loaded = seed(reset="--reset" in sys.argv)
    print("DEMO DATA loaded." if loaded else "DEMO DATA already present (missing Phase 2 demo rows added if any).")

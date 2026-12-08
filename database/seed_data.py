"""DEMO DATA loader — run explicitly; never called automatically on app start.

    python -m database.seed_data          # load demo data (skips if already loaded)
    python -m database.seed_data --reset  # remove demo rows and reload (user data kept)
All figures are fictitious, in 백만원 (KRW million).
"""
from __future__ import annotations

import sys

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


def seed(path=None, reset: bool = False) -> bool:
    db.init_db(path)
    if reset:
        db.delete_demo_data(path)
    if db.has_demo_data(path):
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
    return True


if __name__ == "__main__":
    loaded = seed(reset="--reset" in sys.argv)
    print("DEMO DATA loaded." if loaded else "DEMO DATA already present — nothing changed.")

"""Glossary: one place for every on-screen name, written "English (한국어)".

Display-only. Nothing here changes data, calculations or the database.
"""
import html

# Sidebar navigation (display only): section label -> [(page file, English, Korean, level)], level 1 = sub-item.
NAV_SECTIONS = [
    ("Overview", [("pages/01_dashboard.py", "Dashboard", "대시보드", 0)]),
    ("Assets & Projects", [
        ("pages/02_facility_portfolio.py", "Facility Intelligence", "설비 인텔리전스", 0),
        ("pages/06_facility_lifecycle.py", "Facility Lifecycle", "설비 수명·운영", 1),
        ("pages/03_investment_planning.py", "Investment Management", "투자사업 관리", 0),
        ("pages/04_engineering_review.py", "Engineering Review", "기술 검토", 1),
        ("pages/05_project_management.py", "Project Management", "사업 관리", 1)]),
    ("Analytics", [
        ("pages/10_economic_analysis.py", "Economic Analysis", "경제성 분석", 0),
        ("pages/11_scenario_analysis.py", "Scenario Analysis", "시나리오 분석", 0),
        ("pages/12_monte_carlo.py", "Monte Carlo", "몬테카를로", 0),
        ("pages/07_ai_investment_analyst.py", "AI Investment", "AI 투자분석", 0)]),
    ("Assurance", [
        ("pages/09_validation.py", "Validation", "검증 및 Backtest", 0),
        ("pages/13_reporting.py", "Reporting", "보고서", 0)]),
]
NAV_FOOTER = [("pages/14_data_management.py", "Data Management", "데이터 관리", 0),
              ("pages/08_settings.py", "Settings", "설정", 0)]
# Menu: (page file, English, Korean) in sidebar order
MENU = [(p, en, ko) for _, items in NAV_SECTIONS for p, en, ko, _ in items] + [(p, en, ko) for p, en, ko, _ in NAV_FOOTER]
SECTION_OF = {p: sec for sec, items in NAV_SECTIONS for p, *_ in items} | {p: "System" for p, *_ in NAV_FOOTER}


def bi(en: str, ko: str) -> str:
    """Plain-text bilingual label: 'English (한국어)'."""
    return f"{en} ({ko})" if ko else en


def bi_html(en: str, ko: str) -> str:
    """Bilingual label for HTML: Korean part smaller and muted (class 'ko')."""
    if not ko:
        return html.escape(en)
    return f'{html.escape(en)} <span class="ko">({html.escape(ko)})</span>'


# KPI card labels as the pages pass them  ->  (English, Korean, one-line help)
KPI = {
    "Active Projects": ("Active Projects", "진행 중 사업", "현재 진행 중인 투자사업 수"),
    "Controlled Projects": ("Controlled Projects", "관리 대상 사업", "원가·일정을 관리하는 사업 수"),
    "Actual Expenditure": ("Actual Spending", "집행액", "지금까지 실제로 쓴 금액"),
    "Approved Budget": ("Approved Budget", "승인예산", "승인받은 사업 예산"),
    "승인예산": ("Approved Budget", "승인예산", "승인받은 사업 예산"),
    "승인예산 (BAC)": ("BAC", "승인예산", "BAC: 사업 전체에 승인된 예산"),
    "Total CAPEX": ("Total CAPEX", "총 투자비", "CAPEX: 짓거나 사는 데 드는 초기 투자비"),
    "총 CAPEX": ("Total CAPEX", "총 투자비", "CAPEX: 짓거나 사는 데 드는 초기 투자비"),
    "CAPEX (추정)": ("CAPEX Estimate", "투자비 추정", "현재 입력 기준으로 추정한 초기 투자비"),
    "관련 투자 CAPEX": ("Related CAPEX", "관련 투자비", "이 검토와 연결된 투자사업의 투자비"),
    "CPI": ("CPI", "원가 효율", "CPI(원가 효율): 1 이상이면 예산 안에서 진행 중, 1 미만이면 예산 초과 추세"),
    "Portfolio CPI": ("Portfolio CPI", "전체 원가 효율", "CPI(원가 효율): 1 이상이면 예산 안에서 진행 중, 1 미만이면 예산 초과 추세"),
    "SPI": ("SPI", "일정 효율", "SPI(일정 효율): 1 이상이면 계획보다 빠름, 1 미만이면 지연"),
    "Portfolio SPI": ("Portfolio SPI", "전체 일정 효율", "SPI(일정 효율): 1 이상이면 계획보다 빠름, 1 미만이면 지연"),
    "EAC (CPI 기반)": ("EAC", "예상 최종 원가", "EAC: 지금 원가 효율이 계속될 때 예상되는 최종 비용"),
    "Forecast Final Cost": ("Forecast Final Cost", "예상 준공금액", "계약금액 + 변경 + 예상 추가비용"),
    "예상 준공금액": ("Forecast Final Cost", "예상 준공금액", "계약금액 + 변경 + 예상 추가비용"),
    "잠재 준공금액": ("Potential Final Cost", "잠재 준공금액", "미결 변경까지 모두 승인될 경우의 금액"),
    "Beyond Design Life": ("Beyond Design Life", "내용연수 초과", "설계 수명을 넘긴 설비 수"),
    "Critical Assets": ("Critical Assets", "중점 관리 설비", "상태가 나쁘거나 중요도가 높은 설비"),
    "Registered Assets": ("Registered Assets", "등록 설비", "등록된 설비 수"),
    "등록 설비": ("Registered Assets", "등록 설비", "등록된 설비 수"),
    "Critical Risks": ("Critical Risks", "고위험 리스크", "영향과 가능성이 모두 높은 리스크"),
    "Late Milestones": ("Late Milestones", "지연 마일스톤", "계획일이 지났는데 완료되지 않은 주요 일정"),
    "Pending Changes": ("Pending Changes", "미결 변경 요청", "아직 승인·반려되지 않은 설계변경"),
    "미결 변경 요청": ("Pending Changes", "미결 변경 요청", "아직 승인·반려되지 않은 설계변경"),
    "Pending Decisions": ("Pending Decisions", "미결 의사결정", "결정이 필요한 안건"),
    "ROI": ("ROI", "투자수익률", "투자비 대비 연간 이익의 비율"),
    "최고 NPV": ("Best NPV", "최고 순현재가치", "NPV: 미래 이익을 오늘 가치로 환산한 값. 0보다 크면 이익"),
    "단순 회수기간": ("Simple Payback", "투자 회수기간", "투자비를 연간 절감액으로 다시 버는 데 걸리는 기간"),
    "최저 LCC 대안": ("Lowest Life Cycle Cost", "최저 생애주기 비용 대안", "구입부터 폐기까지 총비용이 가장 적은 안"),
    "최저 생애비용 PV": ("Lowest LCC · PV", "최저 생애주기 비용·현재가치", "생애주기 총비용을 오늘 가치로 환산한 값 중 최저"),
    "최저 초기 투자비": ("Lowest Initial Cost", "최저 초기 투자비", "처음 드는 비용이 가장 적은 안"),
    "최고 기술 점수": ("Best Technical Score", "최고 기술 점수", "기술 평가 점수가 가장 높은 안"),
    "검토 유틸리티": ("Utilities Reviewed", "검토 유틸리티", "전력·용수·가스 등 검토한 공급 항목 수"),
    "계약 건수": ("Contracts", "계약 건수", ""),
    "계약금액 합계": ("Total Contract Value", "계약금액 합계", ""),
    "계획 합계": ("Planned Total", "계획 합계", ""),
    "공급 부족": ("Supply Shortfall", "공급 부족", "수요가 공급능력을 넘는 항목"),
    "공정 편차": ("Progress Variance", "공정 편차", "실적 공정률 − 계획 공정률"),
    "교체·증설 필요": ("Needs Replacement", "교체·증설 필요", ""),
    "기존 공급능력": ("Existing Capacity", "기존 공급능력", ""),
    "대안": ("Alternatives", "대안", ""),
    "비교 대안": ("Alternatives Compared", "비교 대안", ""),
    "면적당 O&M": ("O&M per Area", "면적당 유지관리비", "O&M: 운영·유지관리 비용"),
    "반려": ("Rejected", "반려", ""),
    "변경률": ("Change Rate", "변경률", "계약금액 대비 변경 금액 비율"),
    "분석 조건": ("Assumptions", "분석 조건", ""),
    "사후정비 비중": ("Reactive Maintenance Share", "사후정비 비중", "고장 난 뒤 수리한 비용의 비율. 낮을수록 좋음"),
    "산업 / 시설": ("Industry / Facility", "산업 / 시설", ""),
    "승인 변경액": ("Approved Changes", "승인 변경액", ""),
    "신규 수요": ("New Demand", "신규 수요", ""),
    "여유 / 부족": ("Margin / Shortfall", "여유 / 부족", "공급능력 − 총 수요"),
    "연간 에너지비": ("Annual Energy Cost", "연간 에너지비", ""),
    "연면적": ("GFA", "연면적", "GFA: 건물 모든 층의 바닥면적 합계"),
    "연면적당 투자비": ("CAPEX per GFA", "연면적당 투자비", "총 투자비 ÷ 연면적"),
    "예비비율": ("Contingency Rate", "예비비율", "예상 못 한 비용에 대비한 금액의 비율"),
    "예비율 미달": ("Below Reserve Margin", "예비율 미달", "필요한 여유 용량에 못 미치는 항목"),
    "예산 편차": ("Budget Variance", "예산 편차", "승인예산 − 예상 준공금액"),
    "예상 절감액": ("Expected Savings", "예상 절감액", ""),
    "위치": ("Location", "위치", ""),
    "입력 연도": ("Years Entered", "입력 연도", ""),
    "적정": ("Adequate", "적정", ""),
    "준공 / 노후도": ("Built / Aging", "준공 / 노후도", "노후도 1 양호 ~ 5 매우 노후"),
    "증설 필요량": ("Required Expansion", "증설 필요량", ""),
    "집행 실적 합계": ("Total Actual Spending", "집행 실적 합계", ""),
    "집행률": ("Spending Rate", "집행률", "승인예산 대비 집행액 비율"),
    "총 수요": ("Total Demand", "총 수요", ""),
    "평균 낙찰률": ("Avg. Award Rate", "평균 낙찰률", "예정가격 대비 계약금액 비율"),
    "평균 입찰 참여": ("Avg. Bidders", "평균 입찰 참여", ""),
    "평균 전력 단가": ("Avg. Power Price", "평균 전력 단가", ""),
    "필요 수전용량": ("Required Power Capacity", "필요 수전용량", "한전 등에서 받아야 하는 전력 용량"),
    "필요 투자비 합계": ("Total Required Investment", "필요 투자비 합계", ""),
    "항목 수": ("Items", "항목 수", ""),
    "EUI 최고 사업장": ("Highest Energy Intensity", "에너지 사용 강도 최고 사업장", "EUI: 면적당 연간 에너지 사용량"),
}


def kpi_label(label: str):
    """(html, help) for a KPI label; unknown labels are shown as they are."""
    if label in KPI:
        en, ko, hp = KPI[label]
        return bi_html(en, ko if ko != en else ""), hp
    return label, ""


# Section / card titles (English as the pages pass them) -> Korean
SECTION = {
    "Asset Risk Map": "설비 위험 지도", "Budget Bridge": "예산 변동 내역", "Budget Overrun": "예산 초과 현황",
    "CAPEX Distribution": "투자비 구성", "Corrective Maintenance Trend": "사후정비 추이", "Earned Value": "성과 기반 원가 관리",
    "Energy Cost Trend": "에너지 비용 추이", "Global Facility Intelligence": "국가별 시설 현황", "Key Insights": "주요 시사점",
    "Key Risks": "주요 리스크", "Milestone Timeline": "주요 일정", "Monthly Investment Trend": "월별 투자 집행 추이",
    "O&M Cost by Category": "항목별 유지보수비", "Pending Decisions": "미결 의사결정", "Project Control Summary": "사업 관리 요약",
    "Project Progress Overview": "사업 진행 현황", "Recent Updates": "최근 변경", "Risk Matrix": "리스크 매트릭스",
    "Top Investment Projects": "주요 투자사업", "Energy Use Intensity": "면적당 에너지 사용량",
    "Long-term Replacement Plan": "장기 교체계획", "Search results": "검색 결과",
    "Add / Edit Design Option": "설계 대안 추가·수정", "Add / Update Energy Data": "에너지 데이터 입력",
    "Add / Update O&M Cost": "유지보수비 입력", "Alternative Comparison": "대안 비교",
    "Asset Register & Replacement Plan": "설비 목록·교체계획", "Budget Control": "예산 관리", "CAPEX Line Items": "투자비 항목",
    "Country Comparison": "국가별 비교", "Delete Project": "투자사업 삭제", "Delete Site": "사업장 삭제",
    "Design Reviews": "설계 검토 목록", "Edit Replacement Plan": "교체계획 수정", "Energy Cost": "에너지 비용",
    "Engineering Summary": "기술 검토 요약", "Equipment Investment Screening": "설비 투자 적정성 검토",
    "Equipment Types": "설비 분류", "FX Rates": "환율", "LCC Studies": "생애주기 비용 분석 목록", "Load Schedule": "부하 목록",
    "Monthly Project Report": "월간 사업 보고서", "New Design Review": "새 설계 검토", "New LCC Study": "새 생애주기 비용 분석",
    "Owner Verdict": "발주처 판정", "Project Detail": "투자사업 상세", "Register / Edit Alternative": "대안 등록·수정",
    "Register / Edit Equipment": "설비 등록·수정", "Register / Edit Utility Review": "유틸리티 검토 등록·수정",
    "Related Investment Projects": "관련 투자사업", "Review Detail": "검토 상세", "Site Detail": "사업장 상세",
    "Utility Capacity Summary": "유틸리티 용량 요약",
}


def section_title(title: str) -> str:
    """Append the Korean name to an English-only title (exact match or 'Title {year…}' prefix)."""
    if "(" in title or any("가" <= ch <= "힣" for ch in title):
        return title                      # already has Korean
    for en, ko in SECTION.items():
        if title == en or title.startswith(en + " ") or title.startswith(en + " ·"):
            return f'{title} <span class="ko">({ko})</span>'
    return title

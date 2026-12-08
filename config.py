"""Global configuration for FIC Control Tower."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("FIC_DB_PATH", BASE_DIR / "data" / "fic_control_tower.db"))
UPLOAD_DIR = BASE_DIR / "uploads"
REPORT_DIR = BASE_DIR / "generated_reports"

APP_TITLE = "FIC Control Tower"
APP_SUBTITLE = "Owner's Facility Investment & Project Management Platform"
DISCLAIMER = ("개인 포트폴리오용 가상 시스템입니다. 특정 기업의 공식 시스템이 아니며, "
              "본 시스템의 계산은 개략 검토용으로 실제 설계 승인·법정 검토를 대체하지 않습니다.")

# All money values are stored in one currency unit (Phase 6: multi-currency)
CURRENCY = "KRW"
MONEY_UNIT = "백만원"          # KRW million
MONEY_LABEL = f"{MONEY_UNIT} ({CURRENCY} million)"

# Design tokens (enterprise, restrained palette)
NAVY = "#0F1B2D"       # ink / sidebar
NAVY_2 = "#17263D"
ACCENT = "#1D4F91"     # steel blue (primary)
INK = "#16202E"
MUTED = "#5F6B7A"
RULE = "#D8DDE5"
LIGHT = "#F3F5F8"
NEGATIVE = "#B42318"
POSITIVE = "#067647"
WARNING = "#B54708"
FONT = "Pretendard, -apple-system, 'Segoe UI', 'Malgun Gothic', sans-serif"

DEFAULT_INDUSTRIES = [
    "Automotive & Parts", "Battery / Secondary Cell", "Semiconductor & Display",
    "Electronics & Precision", "Data Center / ICT", "Pharma & Bio", "Chemical & General Industry",
    "Logistics", "R&D / Testing", "Office & Mixed-use", "Other",
]
DEFAULT_FACILITY_TYPES = [
    "Production Plant", "Battery Plant", "Semiconductor Plant", "Data Center", "Warehouse",
    "Research Center", "Laboratory", "Office Building", "Commercial Complex", "Other",
]
DEFAULT_COST_CATEGORIES = [
    "건축", "기계", "전기", "소방", "토목", "생산 및 특수설비", "설계비", "감리비",
    "인허가 및 부담금", "기타", "예비비",
]
INVESTMENT_TYPES = [
    "신규 건설", "증축", "개축 및 리모델링", "노후설비 교체", "생산능력 확대",
    "에너지 효율 개선", "법규 및 안전 개선", "시설 유지보수", "기타 투자",
]
REVIEW_STATUSES = ["구상", "검토중", "투자심의 대기", "승인", "보류", "반려", "집행중", "준공"]
SITE_STATUSES = ["운영중", "건설중", "계획", "가동중단", "매각/폐쇄"]
PRIORITIES = ["P1 - 긴급", "P2 - 높음", "P3 - 보통", "P4 - 낮음"]
RISK_CATEGORIES = ["예산", "일정", "품질", "안전", "인허가", "운영", "공급 안정성"]

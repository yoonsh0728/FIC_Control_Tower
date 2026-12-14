"""Global configuration for FIC Control Tower."""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_env_file(path: Path) -> list[str]:
    """Read KEY=VALUE lines from a local .env file into os.environ (no extra package needed).

    Variables already set in the environment (system settings, Streamlit Cloud secrets, a test) always win,
    so .env never overrides them. Lines starting with # and blank lines are ignored. Returns the keys it set.
    """
    loaded = []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return loaded
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


ENV_FILE_KEYS = load_env_file(BASE_DIR / ".env")   # local settings (DB address, API key) - never committed
# Browser build (stlite / Pyodide): DB lives in an IndexedDB-backed folder of the viewer's own browser
IN_BROWSER = sys.platform == "emscripten"
_default_db = Path("/mnt/fic/fic_control_tower.db") if IN_BROWSER else BASE_DIR / "data" / "fic_control_tower.db"
DB_PATH = Path(os.environ.get("FIC_DB_PATH", _default_db))
# PostgreSQL: set FIC_DATABASE_URL (or DATABASE_URL), e.g. postgresql://user:pass@host:5432/dbname?sslmode=require
# When set, the app stores everything in PostgreSQL; when empty, it uses the SQLite file above.
DATABASE_URL = (os.environ.get("FIC_DATABASE_URL") or os.environ.get("DATABASE_URL") or "").strip()
UPLOAD_DIR = BASE_DIR / "uploads"
REPORT_DIR = Path("/tmp/generated_reports") if IN_BROWSER else BASE_DIR / "generated_reports"

APP_TITLE = "FIC Control Tower"
APP_SUBTITLE = "Owner's Facility Investment & Project Management Platform"
DISCLAIMER = ("개인 포트폴리오용 가상 시스템입니다. 특정 기업의 공식 시스템이 아니며, "
              "본 시스템의 계산은 개략 검토용으로 실제 설계 승인·법정 검토를 대체하지 않습니다.")

# All money values are stored in one currency unit (Phase 6: multi-currency)
CURRENCY = "KRW"
MONEY_UNIT = "백만원"          # KRW million
MONEY_LABEL = f"{MONEY_UNIT} ({CURRENCY} million)"

# Design tokens — Enterprise UI (2026-12): deep navy, slate, off-white, one blue accent. Display only.
NAVY = "#14243A"       # primary: sidebar, headings, key numbers
NAVY_2 = "#1F3A5C"     # sidebar active / hover
SLATE = "#4A6283"      # secondary
ACCENT = "#3478F6"     # accent: buttons, links, focus, primary series
INK = "#1B2635"
MUTED = "#66758A"
RULE = "#E3E8EF"
LIGHT = "#F5F7FA"      # page background
NEGATIVE = "#C93636"
POSITIVE = "#16824F"
WARNING = "#A86A0C"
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

# Phase 2 — 5 core systems get detailed investment review; others are user-defined
DEFAULT_EQUIPMENT_TYPES = [
    ("냉동기 및 냉각수 시스템", 1, "RT"), ("공기압축기 및 압축공기 시스템", 1, "Nm³/min"),
    ("보일러 및 LNG 열원 시스템", 1, "ton/h"), ("급수 및 펌프 시스템", 1, "m³/h"),
    ("공조 및 항온항습 시스템", 1, "CMH"),
    ("수변전 설비", 0, "kVA"), ("비상발전기", 0, "kW"), ("UPS", 0, "kVA"), ("소방 설비", 0, "m³/h"),
    ("배기 및 환경설비", 0, "CMH"),
]

# Country → region (display grouping only)
# Phase 6 — local currency per country (FX rates themselves are user-entered, never fetched or guessed)
COUNTRY_CURRENCY = {"Korea": "KRW", "USA": "USD", "United States": "USD", "Poland": "PLN", "Singapore": "SGD",
                    "Germany": "EUR", "France": "EUR", "Spain": "EUR", "Italy": "EUR", "Netherlands": "EUR",
                    "Japan": "JPY", "China": "CNY", "Vietnam": "VND", "India": "INR", "Hungary": "HUF",
                    "Czech Republic": "CZK", "UK": "GBP", "Canada": "CAD", "Mexico": "MXN", "Indonesia": "IDR"}
# Load DEMO data automatically the first time the DB is empty (useful for a public Streamlit Cloud demo).
# Off by default: a local install starts empty until the user presses "Demo data 로드".
AUTO_DEMO = os.environ.get("FIC_AUTO_DEMO", "").strip().lower() in ("1", "true", "yes", "on")
AI_MODEL = os.environ.get("FIC_AI_MODEL", "claude-opus-5-5")

REGION_MAP = {
    "Korea": "Asia", "Japan": "Asia", "China": "Asia", "Singapore": "Asia", "Vietnam": "Asia", "India": "Asia",
    "Indonesia": "Asia", "Thailand": "Asia", "Taiwan": "Asia", "Malaysia": "Asia",
    "USA": "North America", "United States": "North America", "Canada": "North America", "Mexico": "North America",
    "Poland": "Europe", "Germany": "Europe", "Hungary": "Europe", "Czech Republic": "Europe", "UK": "Europe",
    "France": "Europe", "Spain": "Europe", "Italy": "Europe", "Netherlands": "Europe",
}

# ------------------------------------------------------------------ Phase 7-4: policy values (decided 2026-12-14)
# Policy values live here, never inside calculation modules. Saved versions (Settings screen) override them.
# inflation_rate / maintenance_escalation were not part of the 2026-12-14 decision: the previous LCC defaults are kept.
ECON_DEFAULTS = dict(analysis_years=15, discount_rate=0.05, inflation_rate=0.02, energy_escalation=0.02,
                     maintenance_escalation=0.025, basis="nominal", energy_escalation_low=0.01, energy_escalation_high=0.03)
ECON_PERIOD_OPTIONS = [10, 15, 20]                 # + 사용자 직접 입력
POLICY_WEIGHT_LABELS = {"economics": "경제성 평가", "energy": "에너지 절감 효과", "stability": "운영 안정성",
                        "urgency": "법규 및 교체 긴급성"}
POLICY_DEFAULTS = dict(name="기본 정책 (2026-12-14 결정)", annual_budget=None,
                       weights={"economics": 40, "energy": 25, "stability": 20, "urgency": 15},
                       assumptions={"efficiency_gain": 0.10,           # 고효율 교체 시 에너지 사용량 감소율 (효율 데이터 없을 때)
                                    "failure_per_year_full_score": 2,   # 연 2회 고장 → 운영 안정성 필요도 100점
                                    # Phase 7-5 D1: 경제성 점수 = 100 × min((NPV/투자비) / 이 값, 1). 회사 투자수익성 기준 확인 전 → None (점수·순위 없음)
                                    "economics_full_ratio": None,
                                    # Phase 7-5 D5: 실측 고장 이력이 이 연도 수 이상일 때만 현행 유지 대안에 고장·정지 비용 반영
                                    "failure_cost_min_years": 3})

# ------------------------------------------------------------------ Phase 8-2: validation thresholds (not yet decided)
# Proposed only after real data has been seen (design 2026-12-14, P6). None → '기준 미설정', nothing is judged.
VALIDATION_DEFAULTS = {"yoy_change_pct": None,     # 전년 대비 변화율이 이 값(%) 이상이면 '급변'으로 표시
                       "min_ready_pct": None}      # 데이터가 갖춰진 설비 비율이 이 값(%) 이상이면 '검증 시작 가능'


"""정답 숫자 기준표 (golden values) — 대표 입력과 그 계산 결과를 만드는 곳.

계산 공식은 여기 없습니다. 기존 Python 계산 엔진(LCC · E03 AI 분석 · E04 예산)을 고정된 입력으로 실행할 뿐입니다.
- 테스트 tests/test_golden_values.py 가 이 결과를 tests/golden/golden_values.json 과 비교합니다.
- 기준표 다시 만들기: python scripts/update_golden.py --confirm   (공식 변경이 승인된 경우에만)

고정 입력: 데모 데이터(seed_data) · 기준연도 2026 · 현재 경제성 기준 · 정책 기본값 + 테스트용 R만점 1.0 · 예산 3,000.
R만점 1.0 과 예산 3,000 은 순위 계산을 확인하려는 테스트 전용 값입니다. 회사 기준이 아니며 정책 기본값(미설정)은 바꾸지 않습니다.
"""
from __future__ import annotations

from dataclasses import asdict

from database import seed_data
from services import investment_policy as ip
from services import lcc_calculator as L
from services.ai import budget as bg
from services.ai import budget_service as bsvc

CURRENT_YEAR = 2026
TEST_FULL_RATIO = 1.0
TEST_BUDGET = 3000.0

ROW_KEYS = ("id", "name", "status", "missing", "life_state", "age", "best", "npv", "irr_pct", "simple_payback", "capex",
            "scenarios", "energy_saving_y1", "economics_score", "stability", "urgency", "total", "rank", "verdict",
            "cum_capex", "within_budget")
BUDGET_KEYS = ("ids", "capex", "npv", "npv_pess", "npv_opt", "saving_y1", "score_sum", "remaining")

LCC_CASES = [
    # (이름, 가정, 대안 목록, 기준 대안)
    ("기본 교체 비교 (명목, 20년)", L.Assumptions(20, 0.05, 0.02, 0.02, 0.025, "nominal"),
     [L.Alternative("유지", 0.0, 1_200_000, 120, 40, replacement_cost=80, replacement_interval=7),
      L.Alternative("고효율 교체", 900.0, 1_000_000, 120, 25, residual_value=100)], "유지"),
    ("실질 기준 · 15년 · 3개 대안", L.Assumptions(15, 0.05, 0.02, 0.03, 0.025, "real"),
     [L.Alternative("유지", 0.0, 800_000, 150, 60),
      L.Alternative("부분 개선", 300.0, 720_000, 150, 45),
      L.Alternative("전면 교체", 1500.0, 560_000, 150, 20, residual_value=300, annual_other_benefit=15)], "유지"),
    ("기준 대안 없음 (부가편익만)", L.Assumptions(10, 0.05, 0.02, 0.02, 0.025, "nominal"),
     [L.Alternative("신규 설비", 500.0, 0, 0, 10, annual_other_benefit=90)], None),
]


# 예산 최적화(E04) 고정 사례: 데모 설비는 모두 NPV ≤ 0 이라 최적 조합이 비므로, 손으로 정한 가상 후보로 따로 확인합니다.
BUDGET_ITEMS = [
    dict(id=101, name="가상 A", rank=1, capex=1200.0, npv=150.0, npv_pess=90.0, npv_opt=210.0, saving_y1=40.0, total=82.0),
    dict(id=102, name="가상 B", rank=2, capex=900.0, npv=260.0, npv_pess=180.0, npv_opt=330.0, saving_y1=55.0, total=75.5),
    dict(id=103, name="가상 C", rank=3, capex=800.0, npv=-20.0, npv_pess=-60.0, npv_opt=15.0, saving_y1=10.0, total=70.0),
    dict(id=104, name="가상 D", rank=4, capex=1000.0, npv=240.0, npv_pess=150.0, npv_opt=300.0, saving_y1=35.0, total=64.0),
    dict(id=105, name="가상 E", rank=5, capex=650.5, npv=95.0, npv_pess=40.0, npv_opt=140.0, saving_y1=20.0, total=51.0),
]
FIXED_BUDGET = 2600.0


def _lcc():
    out = []
    for name, a, alts, base in LCC_CASES:
        res = L.compare(alts, a, base)
        out.append({"case": name, "assumptions": asdict(a),
                    "results": [dict(label=r.label, lcc=r.lcc, npv=r.npv, simple_payback=r.simple_payback,
                                     discounted_payback=r.discounted_payback, roi_pct=r.roi_pct, irr_pct=r.irr_pct,
                                     total_nominal_cost=r.total_nominal_cost) for r in res]})
    return out


def compute(dbpath) -> dict:
    """대표 입력의 현재 계산 결과. dbpath 는 비어 있는 테스트 DB."""
    seed_data.seed(dbpath)
    pol = dict(ip.current(dbpath), economics_full_ratio=TEST_FULL_RATIO, annual_budget=TEST_BUDGET)
    res = bsvc.run(path=dbpath, current_year=CURRENT_YEAR, policy=pol)
    rows = sorted(res["analysis"]["rows"], key=lambda r: r["id"])
    c = res["comparison"]
    f = bg.compare([dict(x, site_name="가상") for x in BUDGET_ITEMS], FIXED_BUDGET)
    return {
        "lcc": _lcc(),
        "analyst_rows": [{k: r.get(k) for k in ROW_KEYS} for r in rows],
        "budget": {k: {x: c[k][x] for x in BUDGET_KEYS} for k in ("priority", "optimal")},
        "budget_fixed": {k: {x: f[k][x] for x in BUDGET_KEYS} for k in ("priority", "optimal")},
    }

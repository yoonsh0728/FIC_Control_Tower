"""정답 숫자 기준표: 대표 입력의 계산 결과(NPV·점수·순위·예산 조합)가 저장된 기준표와 같아야 합니다.

이 테스트가 실패하면 계산 결과가 바뀐 것입니다.
- 의도하지 않은 변경 → 코드를 고칩니다.
- 승인된 공식 변경 → python scripts/update_golden.py --confirm 으로 기준표를 다시 만들고, PR 에 바뀐 숫자를 적습니다.
"""
import json
from pathlib import Path

import pytest

from tests import golden_cases as gc

GOLDEN = Path(__file__).resolve().parent / "golden" / "golden_values.json"


def same(exp, got, path=""):
    if isinstance(exp, bool) or exp is None or isinstance(exp, str):
        assert exp == got, f"{path}: 기준 {exp!r} → 현재 {got!r}"
    elif isinstance(exp, (int, float)):
        assert isinstance(got, (int, float)) and not isinstance(got, bool), f"{path}: 기준 {exp!r} → 현재 {got!r}"
        assert got == pytest.approx(exp, rel=1e-9, abs=1e-9), f"{path}: 기준 {exp!r} → 현재 {got!r}"
    elif isinstance(exp, dict):
        assert isinstance(got, dict) and set(exp) == set(got), f"{path}: 항목이 다름 {set(exp) ^ set(got or {})}"
        for k in exp:
            same(exp[k], got[k], f"{path}.{k}")
    elif isinstance(exp, list):
        assert isinstance(got, list) and len(exp) == len(got), f"{path}: 개수 {len(exp)} → {len(got or [])}"
        for i, (a, b) in enumerate(zip(exp, got)):
            same(a, b, f"{path}[{i}]")
    else:
        raise AssertionError(f"{path}: 알 수 없는 값 {exp!r}")


def test_golden_file_exists():
    assert GOLDEN.exists(), "기준표가 없습니다: python scripts/update_golden.py --confirm"


def test_calculation_results_match_golden(dbpath):
    exp = json.loads(GOLDEN.read_text(encoding="utf-8"))
    got = json.loads(json.dumps(gc.compute(dbpath), ensure_ascii=False, default=str))
    same(exp, got, "기준표")


def test_golden_covers_ranked_and_unranked_assets():
    """기준표가 의미 있으려면 순위가 매겨진 설비와 제외된 설비가 모두 들어 있어야 합니다."""
    exp = json.loads(GOLDEN.read_text(encoding="utf-8"))
    rows = exp["analyst_rows"]
    assert sum(1 for r in rows if r["rank"] is not None) >= 3
    assert any(r["rank"] is None for r in rows)
    fx = exp["budget_fixed"]
    assert fx["optimal"]["ids"] and fx["optimal"]["ids"] != fx["priority"]["ids"]  # 두 방식의 차이가 드러나는 사례

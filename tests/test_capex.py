import pytest

from services.capex_calculator import calculate_capex


def test_total_and_share():
    r = calculate_capex([("건축", 400), ("기계", 6200), ("전기", 1100), ("예비비", 700), ("기계", 100)], gfa_m2=68000)
    assert r.total == 8500
    assert r.by_category["기계"] == 6300
    assert abs(sum(r.share_pct.values()) - 100) < 1e-9
    assert r.contingency_ratio_pct == pytest.approx(700 / 7800 * 100)
    assert r.per_gfa_krw == pytest.approx(8500e6 / 68000)


def test_empty_and_missing_gfa():
    r = calculate_capex([], gfa_m2=None)
    assert r.total == 0 and r.per_gfa is None and r.contingency_ratio_pct is None
    assert any("연면적" in w for w in r.warnings)


@pytest.mark.parametrize("bad", [-1, None, "abc", float("nan")])
def test_invalid_amount(bad):
    with pytest.raises(ValueError):
        calculate_capex([("건축", bad)])


def test_negative_gfa():
    with pytest.raises(ValueError):
        calculate_capex([("건축", 10)], gfa_m2=-5)

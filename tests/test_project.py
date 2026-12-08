import pytest

from services import investment_analyzer as ia
from services import project_calculator as pc


def test_forecast_and_variance():
    f = pc.forecast_final_cost(8600, 350, 500)
    assert f == 9450
    assert pc.budget_variance(f, 9500) == -50
    assert pc.budget_variance_pct(f, 9500) == pytest.approx(-50 / 9500 * 100)
    assert pc.forecast_final_cost(1180, -30, 0) == 1150      # 감액 변경 허용


def test_zero_budget_division():
    assert pc.budget_variance_pct(100, 0) is None
    assert pc.execution_rate(10, 0) is None
    assert pc.capex_per_area(100, 0) is None


def test_invalid_inputs():
    with pytest.raises(ValueError):
        pc.forecast_final_cost(-1)
    with pytest.raises(ValueError):
        pc.forecast_final_cost(100, -500)            # 음수 준공금액
    with pytest.raises(ValueError):
        pc.schedule_variance(120, 50)
    with pytest.raises(ValueError):
        pc.risk_score(0, 3)


def test_schedule_and_risk():
    assert pc.schedule_variance(55, 65) == -10
    assert pc.risk_score(4, 4) == 16 and pc.risk_level(16) == "Critical"
    assert pc.risk_level(9) == "Medium"


def test_annuity_factor():
    assert ia.annuity_factor(0, 10) == 10
    assert ia.annuity_factor(0.05, 15) == pytest.approx(10.379658, rel=1e-6)
    with pytest.raises(ValueError):
        ia.annuity_factor(0.05, 0)


def _alt(label, capex, energy, maint, benefit, prod=3, stab=3, exp=3):
    return ia.AltInput(label, capex, energy, maint, 0, benefit, prod, stab, exp)


def test_evaluate_npv_payback():
    r = ia.evaluate(_alt("B", 8000, 1700, 200, 2900), 15, 0.05)
    net = 2900 - 1900
    assert r["연간 순편익"] == net
    assert r["NPV"] == pytest.approx(net * ia.annuity_factor(0.05, 15) - 8000)
    assert r["단순 투자회수기간(년)"] == pytest.approx(8.0)
    assert r["ROI(%)"] == pytest.approx((net * 15 - 8000) / 8000 * 100)


def test_no_positive_payback_when_net_nonpositive():
    r = ia.evaluate(_alt("A", 800, 2100, 450, 0), 15, 0.05)
    assert r["단순 투자회수기간(년)"] is None
    assert "회수 불가" in r["회수 비고"]


def test_compare_not_lowest_capex_by_default():
    cheap_risky = _alt("Cheap", 1000, 500, 100, 900, prod=5, stab=1, exp=1)
    robust = _alt("Robust", 1200, 450, 100, 1000, prod=1, stab=5, exp=5)
    res = {r["대안"]: r for r in ia.compare([cheap_risky, robust], 15, 0.05)}
    assert res["Robust"]["순위"] == 1


def test_compare_weights_validation():
    with pytest.raises(ValueError):
        ia.compare([_alt("A", 1, 0, 0, 1)], weights={k: 0 for k in ia.DEFAULT_WEIGHTS})
    assert ia.compare([]) == []


def test_incremental_vs_baseline():
    a = _alt("A", 800, 2100, 450, 0)
    b = _alt("B", 8000, 1700, 200, 0)
    c = _alt("C", 9500, 1350, 180, 0)
    rows = {r["대안"]: r for r in ia.compare([a, b, c], 15, 0.05, baseline_label="A")}
    assert rows["B"]["Δ초기 투자비(기준대비)"] == 7200
    assert rows["B"]["Δ연간 순편익(기준대비)"] == 650
    assert rows["B"]["증분 회수기간(년)"] == pytest.approx(7200 / 650)
    assert rows["C"]["증분 NPV(기준대비)"] == pytest.approx(1020 * ia.annuity_factor(0.05, 15) - 8700)
    assert rows["A"]["증분 회수기간(년)"] is None and rows["A"]["증분 NPV(기준대비)"] == 0
    # incremental NPV ranking == absolute NPV ranking (differ by a constant)
    order_abs = sorted(rows, key=lambda k: rows[k]["NPV"])
    order_inc = sorted(rows, key=lambda k: rows[k]["증분 NPV(기준대비)"])
    assert order_abs == order_inc


def test_incremental_worse_alt_no_payback():
    a = _alt("A", 100, 500, 0, 0)
    worse = _alt("W", 900, 600, 0, 0)
    r = {x["대안"]: x for x in ia.compare([a, worse], 10, 0.05, baseline_label="A")}
    assert r["W"]["증분 회수기간(년)"] is None


def test_unknown_baseline():
    with pytest.raises(ValueError):
        ia.compare([_alt("A", 1, 0, 0, 1)], baseline_label="Z")

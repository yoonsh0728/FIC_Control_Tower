import pytest

from services import utility_calculator as uc


def test_unit_conversion():
    assert uc.convert(1, "RT", "kW(th)") == pytest.approx(3.51685)
    assert uc.convert(3516.85, "kW(th)", "RT") == pytest.approx(1000)
    assert uc.convert(60, "Nm³/h", "Nm³/min") == pytest.approx(1)
    assert uc.convert(1, "Mcal/h", "kW(th)") == pytest.approx(1.163)
    with pytest.raises(ValueError):
        uc.convert(1, "kW", "RT")          # 전력 vs 냉동 단위 불일치
    with pytest.raises(ValueError):
        uc.convert(1, "kW", "kVA")         # 유효전력 vs 피상전력 구분
    with pytest.raises(ValueError):
        uc.convert(1, "foo", "kW")


def test_kva():
    assert uc.kw_to_kva(900, 0.9) == pytest.approx(1000)
    for pf in (0, 1.2):
        with pytest.raises(ValueError):
            uc.kw_to_kva(100, pf)


def test_capacity_shortage():
    loads = [uc.Load("공정냉각", 2, 180, "공정"), uc.Load("검사실", 1, 120, "공조"), uc.Load("사무동", 1, 90, "공조")]
    r = uc.evaluate_capacity(loads, "RT", 2400, 1650, 0.85, 10, 15)
    assert r.connected_load == 570
    assert r.new_demand == pytest.approx(570 * 0.85 * 1.1)
    assert r.total_demand == pytest.approx(1650 + 532.95)
    assert r.surplus == pytest.approx(2400 - 2182.95)
    assert r.required_capacity == pytest.approx(2182.95 * 1.15)
    assert r.expansion_needed == pytest.approx(2182.95 * 1.15 - 2400)
    assert r.status == "예비율 미달"
    assert r.by_group["공조"] == 210


def test_capacity_states():
    ok = uc.evaluate_capacity([uc.Load("a", 1, 100)], "kW", 1000, 0, 1, 0, 10, power_factor=0.9)
    assert ok.status == "적정" and ok.expansion_needed == 0
    assert ok.kva == pytest.approx(110 / 0.9)
    short = uc.evaluate_capacity([uc.Load("a", 1, 1000)], "kW", 500)
    assert short.status == "부족" and short.surplus == -500
    unknown = uc.evaluate_capacity([uc.Load("a", 1, 10)], "kW", None)
    assert unknown.status == "판단불가" and unknown.expansion_needed is None
    empty = uc.evaluate_capacity([], "kW", 100)
    assert empty.reserve_pct is None or empty.total_demand == 0


def test_capacity_validation():
    with pytest.raises(ValueError):
        uc.evaluate_capacity([uc.Load("a", -1, 10)], "kW", 100)
    with pytest.raises(ValueError):
        uc.evaluate_capacity([], "kW", 100, diversity_factor=0)
    with pytest.raises(ValueError):
        uc.evaluate_capacity([], "kW", 100, design_margin_pct=150)
    with pytest.raises(ValueError):
        uc.evaluate_capacity([], "RT", 100, power_factor=0.9)   # 역률은 전력만
    with pytest.raises(ValueError):
        uc.evaluate_capacity([], "xyz", 100)


def test_equipment_assessment():
    a = uc.equipment_assessment(2400, 2900, 2004, 20, 4, 9500, 750, 2026)
    assert a["capacity_gap"] == 500 and a["age"] == 22 and a["need"] == "교체·증설 필요"
    assert a["simple_payback"] == pytest.approx(9500 / 750)
    b = uc.equipment_assessment(10, 8, 2012, 20, 2, 1200, 0, 2026)
    assert b["need"] == "유지" and b["simple_payback"] is None      # 절감액 0 → 회수기간 없음
    c = uc.equipment_assessment(10, 8, 2010, 20, 2, None, None, 2026)
    assert c["need"] == "교체 계획 수립"                             # 16/20 = 80%
    assert uc.equipment_assessment(None, None, None, None, None, None, None, 2026)["need"] == "판단불가"
    with pytest.raises(ValueError):
        uc.equipment_assessment(1, 1, 2030, 10, 1, None, None, 2026)


def test_design_score_and_pv():
    best = {k: 5 for k in uc.DESIGN_CRITERIA}
    worst = {k: 1 for k in uc.DESIGN_CRITERIA}
    assert uc.design_option_score(best) == 100 and uc.design_option_score(worst) == 0
    with pytest.raises(ValueError):
        uc.design_option_score({**best, "s_capacity": 6})
    assert uc.simple_pv_cost(100, 10, 10, 0) == 200

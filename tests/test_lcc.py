import pytest

from services import lcc_calculator as L


def A(**kw):
    return L.Assumptions(**{**dict(analysis_years=10, discount_rate=0.05, inflation_rate=0.0, energy_escalation=0.0,
                                   maintenance_escalation=0.0, basis="nominal"), **kw})


def alt(label="X", capex=1000, use=1_000_000, price=100, maint=50, **kw):
    return L.Alternative(label, capex, use, price, maint, **kw)


def af(r, n):
    return (1 - (1 + r) ** -n) / r


def test_energy_cost_units():
    assert alt().annual_energy_cost == 100        # 1,000,000 kWh × 100원 = 100백만원


def test_lcc_no_escalation_matches_annuity():
    res = L.lcc(alt(), A())
    assert res.lcc == pytest.approx(1000 + 150 * af(0.05, 10))
    assert res.pv_breakdown["에너지비 PV"] == pytest.approx(100 * af(0.05, 10))


def test_escalation_replacement_residual():
    a = A(energy_escalation=0.03, inflation_rate=0.02)
    x = alt(replacement_cost=200, replacement_interval=4, residual_value=300)
    f = L.cash_flows(x, a)
    assert f.loc[5, "energy"] == pytest.approx(100 * 1.03 ** 5)
    assert f.loc[4, "replacement"] == pytest.approx(200 * 1.02 ** 4)
    assert f.loc[8, "replacement"] == pytest.approx(200 * 1.02 ** 8)
    assert f.replacement[f.year == 10].iloc[0] == 0           # not replaced at end year
    assert f.loc[10, "residual"] == pytest.approx(-300 * 1.02 ** 10)
    res = L.lcc(x, a)
    expected = (1000 + sum(100 * 1.03 ** t / 1.05 ** t + 50 / 1.05 ** t for t in range(1, 11))
                + 200 * 1.02 ** 4 / 1.05 ** 4 + 200 * 1.02 ** 8 / 1.05 ** 8 - 300 * 1.02 ** 10 / 1.05 ** 10)
    assert res.lcc == pytest.approx(expected)


def test_real_and_nominal_give_same_pv():
    x = alt(replacement_cost=200, replacement_interval=3, residual_value=150)
    kw = dict(analysis_years=15, discount_rate=0.07, inflation_rate=0.025, energy_escalation=0.04, maintenance_escalation=0.03)
    nom = L.lcc(x, L.Assumptions(**kw, basis="nominal")).lcc
    real = L.lcc(x, L.Assumptions(**kw, basis="real")).lcc
    assert nom == pytest.approx(real, rel=1e-9)


def test_npv_equals_lcc_difference():
    a = A(energy_escalation=0.03, inflation_rate=0.02, analysis_years=20)
    base = alt("A", capex=800, use=15_000_000, price=140, maint=450, replacement_cost=600, replacement_interval=5)
    new = alt("C", capex=9500, use=9_640_000, price=140, maint=180, replacement_cost=800, replacement_interval=10, residual_value=1900)
    res = {r.label: r for r in L.compare([base, new], a, "A")}
    assert res["C"].npv == pytest.approx(res["A"].lcc - res["C"].lcc)
    assert res["A"].npv == pytest.approx(0)
    assert res["C"].delta_capex == 8700
    y1 = (15_000_000 - 9_640_000) * 140 / 1e6 * 1.03 + (450 - 180) * 1.03 ** 0 * (1.0)
    # maintenance escalation default 0 in A() → year-1 saving
    assert res["C"].year1_net_saving == pytest.approx((15_000_000 - 9_640_000) * 140 / 1e6 * 1.03 + 270)
    assert res["C"].simple_payback == pytest.approx(8700 / res["C"].year1_net_saving)
    assert res["C"].discounted_payback > res["C"].simple_payback


def test_no_positive_payback_when_saving_nonpositive():
    a = A()
    base = alt("A", capex=100, use=1_000_000, price=100, maint=10)
    worse = alt("W", capex=500, use=1_200_000, price=100, maint=10)
    r = {x.label: x for x in L.compare([base, worse], a, "A")}["W"]
    assert r.simple_payback is None and r.discounted_payback is None
    assert r.npv < 0 and any("회수 불가" in n for n in r.notes)


def test_roi_definition():
    a = A()
    base = alt("A", capex=0, use=2_000_000, price=100, maint=0)
    new = alt("B", capex=500, use=1_000_000, price=100, maint=0)
    r = {x.label: x for x in L.compare([base, new], a, "A")}["B"]
    assert r.roi_pct == pytest.approx((100 * 10 - 500) / 500 * 100)


def test_standalone_benefit_npv():
    x = alt(capex=1000, use=0, price=0, maint=0, annual_other_benefit=200)
    r = L.compare([x], A())[0]
    assert r.npv == pytest.approx(200 * af(0.05, 10) - 1000)


@pytest.mark.parametrize("bad", [dict(capex=-1), dict(use=-5), dict(price=float("nan")),
                                 dict(replacement_cost=100), dict(replacement_cost=1, replacement_interval=0)])
def test_invalid_alternative(bad):
    with pytest.raises(ValueError):
        L.lcc(alt(**bad), A())


@pytest.mark.parametrize("bad", [dict(analysis_years=0), dict(discount_rate=-0.01), dict(basis="x"), dict(energy_escalation=2)])
def test_invalid_assumptions(bad):
    with pytest.raises(ValueError):
        L.lcc(alt(), A(**bad))


def test_compare_errors_and_sensitivity():
    with pytest.raises(ValueError):
        L.compare([alt("A"), alt("A")], A())
    with pytest.raises(ValueError):
        L.compare([alt("A")], A(), "Z")
    base, new = alt("A", capex=0, use=2_000_000), alt("B", capex=500, use=1_000_000)
    s = L.sensitivity([base, new], A(energy_escalation=0.03), "A", "B")
    row = s.set_index("변수").loc["할인율"]
    assert row["하향"] > row["기준"] > row["상향"]           # higher discount → lower NPV
    e = s.set_index("변수").loc["에너지 단가 ±10%"]
    assert e["상향"] > e["하향"]

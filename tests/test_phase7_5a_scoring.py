"""Phase 7-5a (tests written before implementation, decisions of 2026-12-14):
D1 economics score = 100 × min((NPV / CAPEX) / R_full, 1); NPV ≤ 0 → 0; no CAPEX / NPV / R_full → not scored.
R_full is a POLICY value chosen by the user: it is NOT fixed here — every boundary test runs for several values.
Evaluation status: 투자비 입력 필요 → 분석 대기 → 투자 우선순위 평가 가능 (only the last is ranked)."""
import random

import pytest

import config
from database import db, seed_data
from services import investment_policy as ip
from services.ai import analyst as an
from services.ai import analyst_service as svc

R_VALUES = [0.5, 1.0, 2.0, 0.3]          # candidate policy values (none of them is the decision)


# ------------------------------------------------------------------ economics score boundary cases (design doc table)
@pytest.mark.parametrize("r", R_VALUES)
def test_negative_and_zero_npv_score_zero(r):
    assert an.economics_score(-500, 1000, r) == 0          # case 1
    assert an.economics_score(0, 1000, r) == 0             # case 2 (boundary)


@pytest.mark.parametrize("r", R_VALUES)
def test_just_above_zero_is_tiny_not_a_jump(r):
    s = an.economics_score(0.01, 1000, r)                  # case 3
    assert 0 < s < 0.01


@pytest.mark.parametrize("r", R_VALUES)
def test_linear_half_full_and_cap(r):
    assert an.economics_score(r * 1000 / 2, 1000, r) == pytest.approx(50)    # case 4
    assert an.economics_score(r * 1000, 1000, r) == pytest.approx(100)       # case 5
    assert an.economics_score(r * 3000, 1000, r) == 100                      # case 6 cap


@pytest.mark.parametrize("npv,capex", [(200, 0), (200, None), (None, 1000), (200, -5), (float("nan"), 1000), (200, float("nan"))])
def test_not_scored_without_capex_or_npv(npv, capex):
    assert an.economics_score(npv, capex, 1.0) is None     # cases 7-9


@pytest.mark.parametrize("r", [None, 0, -1, float("nan")])
def test_not_scored_without_valid_r_full(r):
    assert an.economics_score(500, 1000, r) is None        # case 10 (invalid values are refused by policy save, case 13)


def test_absolute_not_relative():
    """case 11: a candidate's score does not depend on the other candidates."""
    w = config.POLICY_DEFAULTS["weights"]
    a = dict(id=1, economics=an.economics_score(100, 1000, 1.0), energy=10.0, stability=50, urgency=50)
    b = dict(id=2, economics=an.economics_score(-5000, 1000, 1.0), energy=20.0, stability=50, urgency=50)
    alone = {x["id"]: x for x in an.rank([a], w)}[1]["scores"]["economics"]
    both = {x["id"]: x for x in an.rank([a, b], w)}[1]["scores"]["economics"]
    assert alone == both == pytest.approx(10.0)


@pytest.mark.parametrize("r", R_VALUES)
def test_double_capex_halves_score_below_cap(r):
    """case 12: same NPV, twice the investment → half the score."""
    npv = r * 1000 * 0.4
    assert an.economics_score(npv, 2000, r) == pytest.approx(an.economics_score(npv, 1000, r) / 2)


def test_monotone_and_bounded_random():
    rnd = random.Random(7)
    for _ in range(500):
        capex = rnd.uniform(1, 5000)
        r = rnd.choice(R_VALUES)
        n1, n2 = sorted(rnd.uniform(-3000, 8000) for _ in range(2))
        s1, s2 = an.economics_score(n1, capex, r), an.economics_score(n2, capex, r)
        assert 0 <= s1 <= s2 <= 100


@pytest.mark.parametrize("bad", [0, -0.5, "abc"])
def test_policy_rejects_invalid_r_full(dbpath, bad):
    """case 13"""
    with pytest.raises(db.ValidationError):
        ip.save(dict(name="x", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=bad,
                     effective_from="2027-01-01"), dbpath)


def test_policy_r_full_unset_by_default_and_saved(dbpath):
    assert config.POLICY_DEFAULTS["assumptions"]["economics_full_ratio"] == 1.0      # user decision 2026-12-14
    assert ip.current(dbpath)["economics_full_ratio"] == 1.0
    ip.save(dict(name="x", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=0.8,
                 effective_from="2027-01-01"), dbpath)
    assert ip.current(dbpath)["economics_full_ratio"] == 0.8


def test_rank_uses_economics_score_as_given():
    w = {"economics": 40, "energy": 25, "stability": 20, "urgency": 15}
    r = {x["id"]: x for x in an.rank([dict(id=1, economics=50.0, energy=10.0, stability=50, urgency=100),
                                      dict(id=2, economics=0.0, energy=0.0, stability=100, urgency=70)], w)}
    assert r[1]["total"] == pytest.approx((50 * 40 + 100 * 25 + 50 * 20 + 100 * 15) / 100)
    assert r[2]["total"] == pytest.approx((0 + 0 + 100 * 20 + 70 * 15) / 100)


# ------------------------------------------------------------------ evaluation status
BASE = dict(replacement_cost=1000.0, capex_estimate=None, install_year=2010, design_life_years=20, condition_score=3,
            annual_energy_cost=300.0)


def test_status_need_capex_first():
    st = an.evaluation_status(dict(BASE, replacement_cost=None, condition_score=None), r_full=1.0)
    assert st["status"] == an.NEED_CAPEX
    assert "교체비 또는 투자비 추정" in st["missing"] and "상태 점수" in st["missing"]     # every gap listed


def test_status_capex_estimate_counts():
    assert an.evaluation_status(dict(BASE, replacement_cost=None, capex_estimate=500), r_full=1.0)["status"] == an.READY


@pytest.mark.parametrize("field,label", [("install_year", "설치연도"), ("design_life_years", "내용연수"),
                                         ("condition_score", "상태 점수"), ("annual_energy_cost", "연간 에너지비")])
def test_status_waiting_when_core_data_missing(field, label):
    st = an.evaluation_status(dict(BASE, **{field: None}), r_full=1.0)
    assert st["status"] == an.WAITING and label in st["missing"]


def test_status_waiting_when_r_full_unset():
    st = an.evaluation_status(BASE, r_full=None)
    assert st["status"] == an.WAITING and any("만점 기준값" in m for m in st["missing"])


def test_status_ready():
    st = an.evaluation_status(BASE, r_full=1.0)
    assert st["status"] == an.READY and st["missing"] == []


# ------------------------------------------------------------------ service on DEMO data
@pytest.fixture
def demo(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def _set_r(path, r):
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=r,
                 effective_from="2027-01-01"), path)


def test_unset_r_full_ranks_nothing(demo):
    _set_r(demo, None)                                                   # explicitly left blank in a saved policy
    res = svc.run(path=demo, current_year=2026)
    assert all(r["rank"] is None for r in res["rows"])
    assert all(r["status"] != an.READY for r in res["rows"])


def test_only_ready_assets_are_ranked(demo):
    _set_r(demo, 1.0)
    res = svc.run(path=demo, current_year=2026)
    for r in res["rows"]:
        assert (r["rank"] is not None) == (r["status"] == an.READY)
        if r["status"] != an.READY:
            assert r["total"] is None and r["missing"]
    ready = [r for r in res["rows"] if r["status"] == an.READY]
    assert ready and sorted(r["rank"] for r in ready) == list(range(1, len(ready) + 1))
    assert any(r["status"] == an.NEED_CAPEX for r in res["rows"])        # 22.9kV 수변전 has no replacement cost in DEMO


def test_ready_assets_have_all_four_subscores(demo):
    _set_r(demo, 1.0)
    for r in svc.run(path=demo, current_year=2026)["rows"]:
        if r["status"] == an.READY:
            assert r["excluded"] == [] and all(v is not None for v in r["scores"].values())


def test_service_economics_score_matches_formula(demo):
    _set_r(demo, 0.5)
    for r in svc.run(path=demo, current_year=2026)["rows"]:
        if r["status"] == an.READY:
            assert r["scores"]["economics"] == pytest.approx(an.economics_score(r["npv"], r["capex"], 0.5))


def test_r_full_change_shows_in_version_compare(demo):
    _set_r(demo, 0.5)
    a = ip.current(demo)
    _set_r(demo, 2.0)
    b = ip.current(demo)
    t = svc.compare({"basis": svc.eb.current(demo), "policy": a}, {"basis": svc.eb.current(demo), "policy": b}, demo, 2026)
    assert {"총점 (변경 전)", "총점 (변경 후)"} <= set(t.columns)


# ------------------------------------------------------------------ LCC new-study period options
def test_period_options_shared():
    from components import basis_view
    assert basis_view.period_options() == [10, 15, 20, basis_view.CUSTOM]


# ------------------------------------------------------------------ R_full = 1.0 decided (2026-12-14)
def test_default_policy_ranks_ready_assets_with_r_full_1(demo):
    res = svc.run(path=demo, current_year=2026)
    assert res["policy"]["economics_full_ratio"] == 1.0
    ready = [r for r in res["rows"] if r["status"] == an.READY]
    assert ready and all(r["rank"] is not None for r in ready)
    for r in ready:
        assert r["scores"]["economics"] == pytest.approx(an.economics_score(r["npv"], r["capex"], 1.0))


def test_policy_saved_before_r_full_existed_uses_default(dbpath):
    """A 7-4 policy row has no economics_full_ratio key → the decided default applies; an explicit blank stays unset."""
    import json
    db.add_investment_policy(dict(name="7-4", annual_budget=None, weights_json=json.dumps(config.POLICY_DEFAULTS["weights"]),
                                  assumptions_json=json.dumps({"efficiency_gain": 0.1}), effective_from="2026-01-01"),
                             dbpath)
    assert ip.current(dbpath)["economics_full_ratio"] == 1.0

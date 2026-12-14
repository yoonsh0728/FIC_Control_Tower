"""Phase 7-5c (tests written before implementation, D3·D4 approved 2026-12-14): budget optimisation.
Method 1 'priority': fill the annual budget in priority-rank order, skipping items that do not fit.
Method 2 'optimal': exact 0/1 knapsack, maximise total base-case NPV within the budget, NPV > 0 items only;
ties → lower total CAPEX, then higher score sum. CAPEX is rounded UP to whole 백만원 for the search, so the chosen set
always fits the real budget. Mandatory inclusion is an option, default off. Only '투자 우선순위 평가 가능' assets enter."""
import itertools

import pytest

from database import db, seed_data
from services import investment_policy as ip
from services.ai import analyst as an
from services.ai import budget as bg
from services.ai import budget_service as bsvc


def item(i, capex, npv, total=50.0, saving=1.0, pess=None, opt=None):
    return dict(id=i, name=f"E{i}", rank=i, capex=capex, npv=npv, npv_pess=npv if pess is None else pess,
                npv_opt=npv if opt is None else opt, saving_y1=saving, total=total)


def brute(items, budget):
    best = (0.0, 0.0, 0.0, ())
    pos = [x for x in items if x["npv"] > 0]
    for k in range(len(pos) + 1):
        for comb in itertools.combinations(pos, k):
            c = sum(x["capex"] for x in comb)
            if c <= budget + 1e-9:
                key = (round(sum(x["npv"] for x in comb), 6), -round(c, 6), round(sum(x["total"] for x in comb), 6))
                if key > best[:3]:
                    best = (*key, tuple(sorted(x["id"] for x in comb)))
    return best


# ---------------------------------------------------------------- method 1: priority order
def test_priority_fill_follows_rank_and_skips_items_that_do_not_fit():
    its = [item(1, 60, 10), item(2, 50, 30), item(3, 30, -5), item(4, 10, 2)]
    r = bg.priority_fill(its, budget=100)
    assert r["ids"] == [1, 3, 4]                     # 2 skipped (60+50>100); 3 kept although NPV<0 (rank order)
    assert r["skipped"] == [2]
    assert r["capex"] == 100 and r["remaining"] == 0


def test_priority_fill_uses_rank_not_list_order():
    its = [item(2, 50, 1), item(1, 60, 1)]
    assert bg.priority_fill(its, budget=60)["ids"] == [1]


# ---------------------------------------------------------------- method 2: optimal combination
def test_optimal_maximises_npv_and_excludes_non_positive_npv():
    its = [item(1, 60, 10), item(2, 50, 30), item(3, 30, 25), item(4, 10, 0), item(5, 5, -3)]
    r = bg.optimal(its, budget=100)
    assert r["ids"] == [2, 3] and r["npv"] == pytest.approx(55)
    assert 4 not in r["ids"] and 5 not in r["ids"]


def test_optimal_tie_break_lower_capex_then_higher_score():
    its = [item(1, 50, 20, total=10), item(2, 40, 20, total=5), item(3, 40, 20, total=9)]
    r = bg.optimal(its, budget=45)
    assert r["ids"] == [3]                          # same NPV: lower capex (40) → among those, higher score


@pytest.mark.parametrize("seed", range(25))
def test_optimal_equals_brute_force_on_random_cases(seed):
    import random
    rnd = random.Random(seed)
    its = [item(i, rnd.randint(1, 40), rnd.choice([-1, 1]) * rnd.randint(0, 50), total=rnd.randint(0, 100))
           for i in range(1, rnd.randint(2, 9))]
    budget = rnd.randint(0, 120)
    r = bg.optimal(its, budget)
    b = brute(its, budget)
    sel = [x for x in its if x["id"] in r["ids"]]
    key = (round(sum(x["npv"] for x in sel), 6), -round(sum(x["capex"] for x in sel), 6),
           round(sum(x["total"] for x in sel), 6))
    assert key == b[:3]                              # same objective + tie-break value as exhaustive search
    assert r["capex"] <= budget


def test_fractional_capex_never_exceeds_budget():
    its = [item(1, 33.4, 10), item(2, 33.4, 10), item(3, 33.4, 10)]
    r = bg.optimal(its, budget=100.2)
    assert r["capex"] <= 100.2 and len(r["ids"]) == 2     # ceil 34×3 = 102 > 100 → 2 items (conservative, documented)
    assert "올림" in r["rounding_note"]


def test_zero_or_missing_capex_items_are_left_out_with_reason():
    its = [item(1, None, 10), item(2, 0, 10), item(3, 10, 5)]
    r = bg.compare(its, budget=100)
    assert r["optimal"]["ids"] == [3] and r["priority"]["ids"] == [3]
    assert {x["id"] for x in r["excluded"]} == {1, 2}


# ---------------------------------------------------------------- mandatory inclusion (option, default off)
def test_mandatory_default_off_and_forced_items_included_first():
    its = [item(1, 60, 10), item(2, 50, 30), item(3, 30, -5)]
    assert bg.optimal(its, 100)["ids"] == [2]
    r = bg.optimal(its, 100, mandatory={3})
    assert r["ids"] == [2, 3] and r["mandatory"] == [3]   # 3 forced even with NPV<0; rest optimised in 70
    p = bg.priority_fill(its, 100, mandatory={3})
    assert p["ids"] == [1, 3]                            # 3 first (30), then rank order: 1 (60) fits, 2 does not


def test_mandatory_over_budget_is_infeasible_not_silently_dropped():
    its = [item(1, 80, 10), item(2, 50, 30)]
    r = bg.optimal(its, 100, mandatory={1, 2})
    assert r["infeasible"] and r["ids"] == [] and "필수" in r["reason"]


# ---------------------------------------------------------------- comparison summary
def test_compare_summary_fields_and_differences():
    its = [item(1, 60, 10, total=90, saving=5, pess=4, opt=15), item(2, 50, 30, total=60, saving=2, pess=20, opt=40),
           item(3, 30, 25, total=40, saving=3, pess=10, opt=30)]
    c = bg.compare(its, budget=100)
    p, o = c["priority"], c["optimal"]
    assert p["ids"] == [1, 3] and o["ids"] == [2, 3]
    for s in (p, o):
        for k in ("ids", "count", "capex", "remaining", "npv", "npv_pess", "npv_opt", "saving_y1", "score_sum"):
            assert k in s
    assert o["npv"] == pytest.approx(55) and o["npv_pess"] == pytest.approx(30) and o["npv_opt"] == pytest.approx(70)
    assert o["saving_y1"] == pytest.approx(5) and o["remaining"] == pytest.approx(20) and o["score_sum"] == pytest.approx(100)
    assert c["added"] == [2] and c["removed"] == [1]
    assert c["budget"] == 100 and c["constraints"]


def test_budget_unset_or_negative_raises():
    with pytest.raises(ValueError):
        bg.compare([item(1, 1, 1)], budget=None)
    with pytest.raises(ValueError):
        bg.compare([item(1, 1, 1)], budget=-1)


# ---------------------------------------------------------------- service (demo data)
def _policy(path, budget=1000.0, r_full=1.0):
    import config
    seed_data.seed(path)
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, annual_budget=budget,
                 economics_full_ratio=r_full, effective_from="2027-01-01"), path)


def test_service_requires_budget(dbpath):
    import config
    seed_data.seed(dbpath)
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 effective_from="2027-01-01"), dbpath)
    out = bsvc.run(path=dbpath, current_year=2026)
    assert out["comparison"] is None and "예산" in out["reason"]


def test_service_uses_only_ready_assets_and_saves_run(dbpath):
    _policy(dbpath)
    out = bsvc.run(path=dbpath, current_year=2026)
    rows = out["analysis"]["rows"]
    ready = {r["id"] for r in rows if r["status"] == an.READY}
    c = out["comparison"]
    assert ready and {x["id"] for x in c["items"]} == ready          # DEMO: 5 evaluable assets, all enter
    by = {r["id"]: r for r in rows}
    for x in c["items"]:                                            # numbers are E03's, not re-estimated
        assert x["capex"] == by[x["id"]]["capex"] and x["npv"] == by[x["id"]]["npv"]
    assert c["optimal"]["ids"] == []                                # all DEMO NPVs < 0 → nothing in the NPV>0 combination
    assert c["priority"]["capex"] <= 1000
    assert set(c["priority"]["ids"]) | set(c["optimal"]["ids"]) <= ready
    assert out["run_id"] is None
    saved = bsvc.run(path=dbpath, current_year=2026, save=True)
    runs = db.list_ai_runs(bg.ENGINE, path=dbpath)
    assert len(runs) == 1 and int(runs.id.iloc[0]) == saved["run_id"]


def test_service_r_unset_has_no_candidates(dbpath):
    _policy(dbpath, r_full=None)
    out = bsvc.run(path=dbpath, current_year=2026)
    assert out["analysis"]["rows"]
    assert out["comparison"]["items"] == [] and out["comparison"]["optimal"]["ids"] == []

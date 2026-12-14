"""Phase 8-3 (tests written before implementation; scope doc 2026-12-14): staff assessment vs AI judgement.
No company data exists yet, so three virtual assessors (fixed seed, rules published) assess the DEMO assets; real staff
assessments of real assets (is_demo = 0) go through the same tables and screens later. Real and virtual are never mixed:
every metric is computed per data_kind and virtual results are never called validated accuracy.
New tables only (expert_assessments append-only, judgment_reviews). Existing rules are only read:
life state (asset_rules) → need, Lifecycle Risk → priority, analyst best alternative → alternative, analyst rank only
when the economics full-score ratio is set (unset by default → '산정 불가')."""
import pandas as pd
import pytest

from database import db, seed_data
from services import asset_rules as ar
from services.ai import analyst as an
from services.validation import agreement as ag
from services.validation import judgment_service as js
from services.validation import synthetic as syn

NOW, SOON, NO = ag.NEED_OPTIONS
HI, MID, LO = ag.PRIORITY_OPTIONS


# ------------------------------------------------------------------ pure: mappings from existing rules
def test_need_mapping_from_life_state():
    assert ag.ai_need(ar.OVERDUE) == NOW and ag.ai_need(ar.NEAR) == SOON and ag.ai_need(ar.NORMAL) == NO
    assert ag.ai_need(ar.UNKNOWN) is None


def test_priority_mapping_from_lifecycle_risk():
    assert ag.ai_priority(15) == HI and ag.ai_priority(25) == HI
    assert ag.ai_priority(10) == MID and ag.ai_priority(14) == MID
    assert ag.ai_priority(9) == LO and ag.ai_priority(1) == LO and ag.ai_priority(None) is None


def test_alternative_mapping_from_analyst():
    assert ag.ai_alternative(an.HIGH_EFF, 120.0) == an.HIGH_EFF
    assert ag.ai_alternative(an.SAME, -5.0) == an.KEEP and ag.ai_alternative(an.SAME, 0.0) == an.KEEP
    assert ag.ai_alternative(None, None) is None


# ------------------------------------------------------------------ pure: metrics (hand-checked)
def test_agreement_and_cohen_kappa():
    a = ["x", "x", "y", "y", "x", "y"]
    b = ["x", "y", "y", "y", "x", "x"]
    r = ag.agreement(a, b)
    assert r["n"] == 6 and r["agree"] == 4 and round(r["pct"], 2) == 66.67
    # po = 4/6, pe = (3/6*3/6)+(3/6*3/6) = 0.5 → kappa = (0.6667-0.5)/0.5 = 0.3333
    assert round(ag.cohen_kappa(a, b), 4) == 0.3333
    assert ag.cohen_kappa(["x", "x"], ["x", "x"]) is None          # pe = 1 → undefined
    assert ag.cohen_kappa([], []) is None and ag.agreement([], [])["pct"] is None


def test_pairs_skip_missing():
    r = ag.agreement(["x", None, "y"], ["x", "y", None])
    assert r["n"] == 1 and r["agree"] == 1


def test_fleiss_kappa_known_value():
    # 4 items × 3 raters, categories a/b.  counts: [3,0],[0,3],[2,1],[1,2]
    items = [["a", "a", "a"], ["b", "b", "b"], ["a", "a", "b"], ["a", "b", "b"]]
    # P_i = (sum n^2 - 3)/(3*2): 1, 1, 1/3, 1/3 → Pbar = 2/3; p_a = p_b = 0.5 → Pe = 0.5 → kappa = 1/3
    assert round(ag.fleiss_kappa(items), 4) == 0.3333
    assert ag.fleiss_kappa([["a", "a", "a"]] * 3) is None
    assert ag.fleiss_kappa([["a", "b"], ["a", "a", "b"]]) is not None   # items without every rater are left out


def test_spearman_with_ties():
    assert round(ag.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 6) == 1.0
    assert round(ag.spearman([1, 2, 3, 4], [4, 3, 2, 1]), 6) == -1.0
    # ties get average ranks: x ranks 1,2.5,2.5,4 ; y ranks 1,2,3,4 → rho = 0.9487
    assert round(ag.spearman([1, 2, 2, 3], [1, 2, 3, 4]), 4) == 0.9487
    assert ag.spearman([1, 1, 1], [1, 2, 3]) is None and ag.spearman([1], [2]) is None


def test_top_n_overlap():
    ai = {1: 20, 2: 15, 3: 9, 4: 4}            # higher = more urgent
    r = ag.top_n_overlap(ai, staff_top={2, 3})
    assert r["n"] == 2 and r["ai_top"] == [1, 2] and r["hit"] == 1 and r["pct"] == 50.0
    assert ag.top_n_overlap(ai, set())["pct"] is None


def test_small_sample_flag():
    assert ag.small_sample(9) and not ag.small_sample(10)


# ------------------------------------------------------------------ pure: virtual assessors
def _assets():
    return [dict(id=i, age=a, design_life=20, condition=c, failures_per_year=f, annual_energy_cost=e, annual_om=o,
                 replacement_cost=r)
            for i, (a, c, f, e, o, r) in enumerate([(25, 4, 1.0, 300, 40, 900), (5, 2, 0.0, 50, 5, 800),
                                                    (17, 3, 0.3, 120, 20, 500), (12, None, None, 80, 10, None)], 1)]


def test_virtual_assessors_are_deterministic_and_labelled():
    a = syn.generate(_assets(), seed=7, assessed_on="2026-12-14")
    b = syn.generate(_assets(), seed=7, assessed_on="2026-12-14")
    assert a == b and len({x["assessor"] for x in a}) == 3
    assert all(x["data_kind"] == "가상" and "seed=7" in x["generator"] for x in a)
    assert all(x["need"] in ag.NEED_OPTIONS and x["priority"] in ag.PRIORITY_OPTIONS for x in a)
    assert all(x["alternative"] in ag.ALT_OPTIONS for x in a)
    c = syn.generate(_assets(), seed=8, assessed_on="2026-12-14")
    assert c != a


def test_virtual_assessor_skips_assets_without_its_inputs():
    a = syn.generate(_assets(), seed=7, assessed_on="2026-12-14")
    b_rows = [x for x in a if x["assessor"] == syn.ASSESSORS[1][0]]     # condition-based: asset 4 has no condition
    c_rows = [x for x in a if x["assessor"] == syn.ASSESSORS[2][0]]     # cost-based: asset 4 has no replacement cost
    assert 4 not in {x["equipment_id"] for x in b_rows} and 4 not in {x["equipment_id"] for x in c_rows}


# ------------------------------------------------------------------ DB: tables and separation
@pytest.fixture
def base(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def _real(path, name="실제 설비 8-3", **kw):
    s = db.list_sites(path=path).iloc[0]
    t = db.list_lookup("equipment_types", path).iloc[0]
    d = dict(site_id=int(s.id), type_id=int(t.id), name=name, capacity_unit="RT", install_year=2000,
             design_life_years=20, condition_score=4, annual_energy_cost=100.0, replacement_cost=500.0)
    d.update(kw)
    return db.upsert_equipment(d, path=path)


def _demo_id(path):
    eq = db.list_equipment(path=path)
    return int(eq[eq.is_demo == 1].id.iloc[0])


def A(eid, kind="실제", who="담당자1", **kw):
    d = dict(equipment_id=eid, assessor=who, assessed_on="2026-12-14", data_kind=kind, need=NOW, priority=HI,
             alternative=an.SAME, basis="노후", memo="")
    d.update(kw)
    return d


def test_assessment_validation_and_kind_rules(base):
    real, demo = _real(base), _demo_id(base)
    db.add_expert_assessment(A(real), path=base)
    db.add_expert_assessment(A(demo, "가상"), path=base)
    with pytest.raises(db.ValidationError):
        db.add_expert_assessment(A(real, "가상"), path=base)          # virtual on a real asset
    with pytest.raises(db.ValidationError):
        db.add_expert_assessment(A(demo, "실제"), path=base)          # real assessment on a DEMO asset
    for bad in (dict(need="곧"), dict(priority="최상"), dict(alternative="모름"), dict(assessor=" "),
                dict(assessed_on="2026-13-01"), dict(data_kind="공개 사례")):
        with pytest.raises(db.ValidationError):
            db.add_expert_assessment(A(real, **bad), path=base)
    assert len(db.list_expert_assessments(path=base)) == 2


def test_assessments_are_append_only_latest_wins(base):
    real = _real(base)
    db.add_expert_assessment(A(real, need=NO), path=base)
    db.add_expert_assessment(A(real, need=NOW), path=base)              # revision = new row
    all_ = db.list_expert_assessments(path=base)
    assert len(all_) == 2
    latest = js.latest(all_)
    assert len(latest) == 1 and latest.iloc[0].need == NOW


def test_virtual_generation_and_delete_never_touch_real(base):
    real = _real(base)
    db.add_expert_assessment(A(real), path=base)
    before = {t: len(db.query_df(f"SELECT * FROM {t}", path=base)) for t in
              ["equipment_systems", "replacement_plans", "asset_events", "investment_policies"]}
    n = js.generate_virtual(path=base, seed=20261214, assessed_on="2026-12-14")
    assert n > 0
    v = db.list_expert_assessments(data_kind="가상", path=base)
    assert len(v) == n and (v.is_demo == 1).all()
    with pytest.raises(db.ValidationError):
        js.generate_virtual(path=base, seed=1, assessed_on="2026-12-14")    # already there: delete first
    assert len(db.list_expert_assessments(data_kind="실제", path=base)) == 1
    db.delete_virtual_assessments(path=base)
    assert db.list_expert_assessments(data_kind="가상", path=base).empty
    assert len(db.list_expert_assessments(data_kind="실제", path=base)) == 1
    after = {t: len(db.query_df(f"SELECT * FROM {t}", path=base)) for t in before}
    assert before == after


# ------------------------------------------------------------------ service: comparison
def test_compare_virtual_kind_only(base):
    _real(base)
    js.generate_virtual(path=base, seed=20261214, assessed_on="2026-12-14")
    real = js.compare(path=base, data_kind="실제", current_year=2026)
    assert real["n_assessments"] == 0 and real["per_assessor"] == []
    v = js.compare(path=base, data_kind="가상", current_year=2026)
    assert v["n_assessments"] > 0 and len(v["per_assessor"]) == 3
    p = v["per_assessor"][0]
    for k in ("need", "need_kappa", "priority_spearman_risk", "priority_rank", "alternative", "top_n", "small_sample"):
        assert k in p
    assert p["priority_rank"]["status"] == js.RANK_UNSET                # full-score ratio unset → no AI rank
    assert v["between"]["fleiss_need"] is None or -1 <= v["between"]["fleiss_need"] <= 1
    assert v["virtual"] is True


def test_compare_hand_checked_on_real_assets(base):
    e1 = _real(base, "실제 A", install_year=2000, design_life_years=20, condition_score=5)   # 초과
    e2 = _real(base, "실제 B", install_year=2020, design_life_years=20, condition_score=1)   # 정상
    db.upsert_replacement_plan(dict(equipment_id=e1, strategy="교체", planned_year=2027, criticality=5), path=base)
    db.upsert_replacement_plan(dict(equipment_id=e2, strategy="유지", criticality=1), path=base)
    db.add_expert_assessment(A(e1, need=NOW, priority=HI), path=base)
    db.add_expert_assessment(A(e2, need=NOW, priority=LO), path=base)          # disagrees on need
    r = js.compare(path=base, data_kind="실제", current_year=2026)
    p = r["per_assessor"][0]
    assert p["need"]["n"] == 2 and p["need"]["agree"] == 1 and p["small_sample"]
    assert r["virtual"] is False
    d = r["disagreements"]
    hit = d[(d.equipment_id == e2) & (d.topic == js.T_NEED)]
    assert len(hit) == 1 and hit.iloc[0].ai_value == NO and hit.iloc[0].assessor_value == NOW


def test_rank_comparison_runs_when_ratio_given(base):
    import copy
    from services import investment_policy as ip
    e1 = _real(base, "실제 A", replacement_cost=100.0, annual_energy_cost=400.0)
    e2 = _real(base, "실제 B", replacement_cost=900.0, annual_energy_cost=50.0, install_year=2015)
    for e in (e1, e2):
        db.upsert_replacement_plan(dict(equipment_id=e, strategy="교체", planned_year=2027, criticality=3), path=base)
        db.add_expert_assessment(A(e), path=base)
    pol = copy.deepcopy(ip.current(base))
    pol["economics_full_ratio"] = 1.0                    # test-only; the default stays unset
    r = js.compare(path=base, data_kind="실제", current_year=2026, policy=pol)
    assert r["per_assessor"][0]["priority_rank"]["status"] == js.RANK_OK


def test_review_saves_ai_snapshot(base):
    e = _real(base)
    aid = db.add_expert_assessment(A(e, need=NO), path=base)
    r = js.compare(path=base, data_kind="실제", current_year=2026)
    row = r["disagreements"].iloc[0].to_dict()
    rid = js.save_review(row, reason=ag.REASONS[0], memo="설치연도 오기", reviewer="검토자", path=base)
    rv = db.list_judgment_reviews(path=base)
    assert len(rv) == 1 and int(rv.iloc[0].id) == rid and int(rv.iloc[0].assessment_id) == aid
    assert rv.iloc[0].ai_value == row["ai_value"] and "life_state" in rv.iloc[0].ai_snapshot_json
    with pytest.raises(db.ValidationError):
        js.save_review(row, reason="그냥", memo="", reviewer="x", path=base)
    r2 = js.compare(path=base, data_kind="실제", current_year=2026)
    assert r2["disagreements"].iloc[0].reviewed


def test_reason_summary_counts(base):
    e = _real(base)
    db.add_expert_assessment(A(e, need=NO, priority=LO), path=base)
    r = js.compare(path=base, data_kind="실제", current_year=2026)
    for row in r["disagreements"].to_dict("records"):
        js.save_review(row, reason=ag.REASONS[1], memo="", reviewer="검토자", path=base)
    s = js.compare(path=base, data_kind="실제", current_year=2026)["reasons"]
    assert s.set_index("reason").loc[ag.REASONS[1], "count"] == len(r["disagreements"])

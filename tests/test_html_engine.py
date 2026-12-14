"""In-browser calculation engine (static/fic_engine.js) must return the same results as the Python engines.
Runs the JS file in Node (skipped when node is not installed) on the same inputs and compares field by field.
No formula is defined here: the Python functions are the reference."""
import json
import random
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import pytest

from database import seed_data
from services import asset_rules as ar
from services import html_dashboard as hd
from services import investment_policy as ip
from services import lcc_calculator as L
from services.ai import analyst as an
from services.ai import analyst_service as asvc
from services.ai import budget as bg
from services.ai import budget_service as bsvc

NODE = shutil.which("node")
ENGINE = Path(__file__).resolve().parents[1] / "static" / "fic_engine.js"
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

RUNNER = """
const E = require(process.argv[1]);
let s = ""; process.stdin.on("data", (d) => (s += d)).on("end", () => {
  const jobs = JSON.parse(s), out = [];
  for (const [fn, args] of jobs) { try { out.push({ok: E[fn].apply(null, args)}); } catch (e) { out.push({err: String(e.message)}); } }
  process.stdout.write(JSON.stringify(out, (k, v) => (v === undefined ? null : v)));
});
"""


def js(jobs):
    p = subprocess.run([NODE, "-e", RUNNER, str(ENGINE)], input=json.dumps(jobs, allow_nan=False), capture_output=True,
                       text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def same(a, b, path="", tol=1e-7):
    """Deep equality with a relative tolerance on numbers (float summation order differs a little)."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str):
        assert a == b, f"{path}: {a!r} != {b!r}"
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        assert b == pytest.approx(a, rel=tol, abs=1e-6), f"{path}: {a!r} != {b!r}"
    elif isinstance(a, dict):
        assert set(a) <= set(b), f"{path}: missing keys {set(a) - set(b)}"
        for k in a:
            same(a[k], b[k], f"{path}.{k}", tol)
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), f"{path}: len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            same(x, y, f"{path}[{i}]", tol)
    else:
        assert a == b, f"{path}: {a!r} != {b!r}"


def assump(rng, basis="nominal"):
    return L.Assumptions(rng.choice([10, 15, 20, 25]), round(rng.uniform(0, 0.12), 4), round(rng.uniform(0, 0.05), 4),
                         round(rng.uniform(-0.02, 0.08), 4), round(rng.uniform(0, 0.06), 4), basis)


def maybe(rng, v, p=0.15):
    return None if rng.random() < p else v


# ------------------------------------------------------------------ LCC engine
def test_lcc_compare_matches_python():
    rng = random.Random(7)
    jobs, ref = [], []
    for i in range(60):
        a = assump(rng, rng.choice(["nominal", "real"]))
        alts = []
        for k in range(rng.randint(1, 4)):
            interval = rng.choice([None, 5, 7])
            alts.append(L.Alternative(f"A{k}", round(rng.uniform(0, 3000), 2) if k else 0.0, rng.uniform(0, 2e6),
                                      rng.uniform(50, 200), rng.uniform(0, 300),
                                      replacement_cost=rng.uniform(0, 500) if interval else 0.0,
                                      replacement_interval=interval, residual_value=rng.uniform(0, 300),
                                      annual_other_benefit=rng.choice([0.0, rng.uniform(0, 80)])))
        base = rng.choice([None, "A0"])
        res = L.compare(alts, a, base)
        ref.append([dict(label=r.label, lcc=r.lcc, npv=r.npv, simple_payback=r.simple_payback,
                         discounted_payback=r.discounted_payback, roi_pct=r.roi_pct, irr_pct=r.irr_pct,
                         delta_capex=r.delta_capex, year1_net_saving=r.year1_net_saving, notes=r.notes,
                         pv_breakdown=r.pv_breakdown, total_nominal_cost=r.total_nominal_cost) for r in res])
        jobs.append(["compare", [[asdict(x) for x in alts], asdict(a), base]])
    for got, exp in zip(js(jobs), ref):
        same(exp, got["ok"])


def test_irr_and_validation_errors_match():
    out = js([["irr", [[-100, 30, 30, 30, 30, 30]]], ["irr", [[100, 10]]],
              ["compare", [[asdict(L.Alternative("x", 0, 1, 1, 1))], asdict(L.Assumptions(0)), None]],
              ["compare", [[asdict(L.Alternative("x", 0, 1, 1, 1))], asdict(L.Assumptions(10, -0.01)), None]]])
    assert out[0]["ok"] == pytest.approx(L.irr([-100, 30, 30, 30, 30, 30]))
    assert out[1]["ok"] is None and L.irr([100, 10]) is None
    assert out[2]["err"] == "분석기간은 1~60년이어야 합니다." and out[3]["err"] == "할인율은 음수일 수 없습니다."


# ------------------------------------------------------------------ E03 pieces
def test_life_state_and_scores_match():
    jobs, ref = [], []
    for age in [None, 0, 3, 8, 15, 16, 20, 21, 40]:
        for life in [None, 10, 20]:
            jobs += [["lifeState", [age, life]], ["urgencyScore", [age, life]]]
            ref += [ar.life_state(age, life), an.urgency_score(age, life)]
    for c in [None, 1, 3, 5]:
        for f in [None, 0.0, 0.5, 3.0]:
            jobs.append(["stabilityScore", [c, f, 2]])
            ref.append(an.stability_score(c, f, 2))
    for npv in [None, -5, 0, 100, 900]:
        for capex in [None, 0, 500]:
            for r in [None, 0, 0.5, 1.0]:
                jobs.append(["economicsScore", [npv, capex, r]])
                ref.append(an.economics_score(npv, capex, r))
    for got, exp in zip(js(jobs), ref):
        same(exp, got["ok"])


def test_failure_cost_matches_event_based_python():
    jobs, ref = [], []
    for n, cost, years in [(0, 0, 5), (3, 90.0, 3), (3, 90.0, 2), (2, None, 4), (5, 412.5, 7)]:
        rows = [{"event_type": "고장", "cost": None if cost is None else cost / n, "production_loss": None,
                 "data_origin": "실측"} for _ in range(n)]
        ev = pd.DataFrame(rows, columns=["event_type", "cost", "production_loss", "data_origin"])
        ref.append(an.failure_cost(ev, years, 3))
        jobs.append(["failureCost", [n, cost, years, 3]])
    for got, exp in zip(js(jobs), ref):
        same(exp, got["ok"])


def _asset(rng):
    return dict(annual_energy_cost=maybe(rng, round(rng.uniform(0, 900), 1)), annual_om=maybe(rng, round(rng.uniform(0, 120), 1)),
                replacement_cost=maybe(rng, round(rng.uniform(0, 4000), 0), 0.3),
                capex_estimate=maybe(rng, round(rng.uniform(100, 3000), 0), 0.5))


def test_alternatives_and_economics_match():
    rng = random.Random(11)
    jobs, ref = [], []
    sc = {"비관": 0.01, "기준": 0.02, "낙관": 0.03}
    for i in range(50):
        asset = _asset(rng)
        g = {"gain": rng.choice([0.1, 0.15, -0.05]), "source": "정책 기본값", "detail": ""}
        fail = rng.choice([None, {"applied": False, "annual": None, "reason": "실측 고장 이력 없음"},
                           {"applied": True, "annual": round(rng.uniform(1, 80), 2), "reason": "실측 고장 3건 · 3개 연도 평균"}])
        a = assump(rng)
        alts, notes, skipped = an.generate_alternatives(asset, g, fail)
        ref.append({"alts": [asdict(x) for x in alts], "notes": notes, "skipped": skipped,
                    "eco": an.economics(alts, a, sc)})
        jobs.append(["generateAlternatives", [asset, g, fail]])
        jobs.append(["economics", [[asdict(x) for x in alts], asdict(a), sc]])
    out = js(jobs)
    for i, exp in enumerate(ref):
        gen, eco = out[2 * i]["ok"], out[2 * i + 1]["ok"]
        same(exp["alts"], gen["alts"])
        assert gen["notes"] == exp["notes"] and gen["skipped"] == exp["skipped"]
        same(exp["eco"], eco)


def test_status_and_rank_match():
    rng = random.Random(3)
    jobs, ref = [], []
    for i in range(40):
        asset = dict(_asset(rng), install_year=maybe(rng, 2000), design_life_years=maybe(rng, 20),
                     condition_score=maybe(rng, 3))
        r = rng.choice([None, 0, 1.0])
        jobs.append(["evaluationStatus", [asset, r]])
        ref.append(an.evaluation_status(asset, r))
    cands = [dict(id=i, economics=maybe(rng, rng.uniform(0, 100)), energy=maybe(rng, rng.uniform(-5, 50)),
                  stability=maybe(rng, rng.uniform(0, 100)), urgency=maybe(rng, rng.uniform(0, 100))) for i in range(25)]
    cands.append(dict(id=99, economics=None, energy=None, stability=None, urgency=None))
    w = {"economics": 40, "energy": 25, "stability": 20, "urgency": 15}
    jobs.append(["rank", [cands, w]])
    ref.append(an.rank(cands, w))
    for got, exp in zip(js(jobs), ref):
        same(exp, got["ok"])


# ------------------------------------------------------------------ whole entry → row, and E04 budget
def _python_row(x, basis, policy, cy):
    """analyst_service.run's per-asset assembly for one entered asset (policy default gain, entered failure totals)."""
    age = None if x["install_year"] is None else cy - x["install_year"]
    n = x["failure_count"] or 0
    ev = pd.DataFrame([{"event_type": "고장", "cost": None if x["failure_cost_total"] is None else x["failure_cost_total"] / n,
                        "production_loss": None, "data_origin": "실측"} for _ in range(n)],
                      columns=["event_type", "cost", "production_loss", "data_origin"])
    hy = x["history_years"] or 0
    g = an.efficiency_gain(None, None, policy["efficiency_gain"])
    fail = an.failure_cost(ev, hy, policy["assumptions"].get("failure_cost_min_years", 3))
    alts, notes, skipped = an.generate_alternatives(x, g, fail)
    e = an.economics(alts, basis["assumptions"], basis["scenarios"])
    best = e["best"]
    fpy = asvc._failures_per_year(ev, hy)
    row = dict(id=x["id"], name=x["name"], site_name=x["site_name"], best=best, life_state=ar.life_state(age, x["design_life_years"]), age=age,
               npv=None if best is None else e["results"][best]["npv"],
               irr_pct=None if best is None else e["results"][best]["irr_pct"],
               capex=None if best is None else next(a.initial_capex for a in alts if a.label == best),
               scenarios=e["scenarios"], energy_saving_y1=e["energy_saving_y1"], alternatives=e["results"],
               notes=notes, skipped=skipped, failure=fail, failures_per_year=fpy, gain=g["gain"], gain_detail=g["detail"],
               stability=an.stability_score(x["condition_score"], fpy, policy["assumptions"].get("failure_per_year_full_score", 2)),
               urgency=an.urgency_score(age, x["design_life_years"]))
    st = an.evaluation_status(x, policy.get("economics_full_ratio"))
    row.update(status=st["status"], missing=st["missing"],
               economics_score=an.economics_score(row["npv"], row["capex"], policy.get("economics_full_ratio")))
    return row


def test_entered_assets_full_pipeline_matches(dbpath):
    rng = random.Random(5)
    cy = 2026
    pol = ip.current(dbpath)
    pol = dict(pol, economics_full_ratio=1.0, annual_budget=2500.0)
    basis = hd._basis(asvc.eb.current(dbpath))
    entries = []
    for i in range(30):
        fc = rng.choice([0, 0, 2, 4])
        entries.append(dict(id=f"L{i:02d}", name=f"설비 {i}", site_name="본사", type_name="펌프",
                            install_year=maybe(rng, rng.randint(1995, 2024), 0.1), design_life_years=maybe(rng, rng.choice([15, 20]), 0.05),
                            condition_score=maybe(rng, rng.randint(1, 5), 0.1), history_years=rng.choice([None, 2, 3, 5]),
                            failure_count=fc, failure_cost_total=None if not fc else maybe(rng, round(rng.uniform(10, 300), 1)),
                            **_asset(rng)))
    pjs = hd._policy(pol)
    ref_rows = [_python_row(x, {"assumptions": L.Assumptions(**basis["assumptions"]), "scenarios": basis["scenarios"]},
                            pol, cy) for x in entries]
    cands = [dict(id=r["id"], economics=r["economics_score"], energy=r["energy_saving_y1"], stability=r["stability"],
                  urgency=r["urgency"]) for r in ref_rows if r["status"] == an.READY]
    ranked = {c["id"]: c for c in an.rank(cands, pol["weights"])}
    for r in ref_rows:
        r.update({k: ranked[r["id"]][k] for k in ("total", "rank", "scores")} if r["id"] in ranked
                 else dict(total=None, rank=None, scores=None))
        r["verdict"] = asvc._verdict(r)
    out = js([["analyze", [entries, basis, pjs, cy]]])[0]["ok"]
    got = {r["id"]: r for r in out}
    assert len(got) == 30 and sum(1 for r in out if r["rank"]) >= 3
    for r in ref_rows:
        same(r, got[r["id"]], r["id"])
    assert [r["rank"] for r in out if r["rank"]] == sorted(r["rank"] for r in out if r["rank"])
    # E04 budget comparison on the same rows
    ref_c = bg.compare(bsvc.items_from(ref_rows), 2500.0)
    c = js([["budgetCompare", [out, 2500.0]]])[0]["ok"]
    for k in ("priority", "optimal"):
        assert c[k]["ids"] == ref_c[k]["ids"]
        same({x: ref_c[k][x] for x in ("capex", "npv", "npv_pess", "npv_opt", "saving_y1", "score_sum", "remaining")}, c[k])
    assert c["added"] == ref_c["added"] and c["removed"] == ref_c["removed"] and c["constraints"] == ref_c["constraints"]


def test_finish_on_snapshot_rows_reproduces_python_ranking(dbpath):
    """Snapshot rows (Python E03) re-ranked in JS give the same ranks, totals, verdicts and cumulative CAPEX."""
    seed_data.seed(dbpath)
    pol = ip.current(dbpath)
    pol["economics_full_ratio"], pol["annual_budget"] = 1.0, 3000
    snap = hd.build(path=dbpath, policy=pol)
    rows = snap["analysis"]["rows"]
    out = js([["finish", [[{k: v for k, v in r.items() if k not in ("verdict", "cum_capex", "within_budget")} for r in rows],
                          snap["policy"]]],
              ["budgetCompare", [rows, 3000]]])
    got = {r["id"]: r for r in out[0]["ok"]}
    for r in rows:
        same({k: r[k] for k in ("rank", "total", "scores", "verdict", "cum_capex", "within_budget")}, got[r["id"]], str(r["id"]))
    ref = snap["budget"]["comparison"]
    assert out[1]["ok"]["priority"]["ids"] == ref["priority"]["ids"] and out[1]["ok"]["optimal"]["ids"] == ref["optimal"]["ids"]


def test_full_ratio_reapplied_like_python(dbpath):
    """Unset R_full in the snapshot → setting it in the browser gives the same status/score as Python with that value."""
    seed_data.seed(dbpath)
    pol0 = ip.current(dbpath)
    assert pol0["economics_full_ratio"] is None
    rows0 = hd.build(path=dbpath, policy=pol0)["analysis"]["rows"]
    pol1 = dict(pol0, economics_full_ratio=0.5)
    rows1 = {r["id"]: r for r in hd.build(path=dbpath, policy=pol1)["analysis"]["rows"]}
    out = js([["applyFullRatio", [r, 0.5]] for r in rows0])
    for r, g in zip(rows0, out):
        exp = rows1[r["id"]]
        same({k: exp[k] for k in ("status", "missing", "economics_score")}, g["ok"], str(r["id"]))


def test_rendered_file_embeds_engine_and_parses(dbpath, tmp_path):
    """The exported HTML carries the engine (one <script>), an empty entry slot, and is valid JavaScript."""
    seed_data.seed(dbpath)
    html = hd.render(hd.build(path=dbpath))
    assert hd.ENGINE_MARK not in html
    assert "root.FIC_ENGINE = API" in html and "const LOCAL0 = null;\nconst D = " in html
    assert html.count("</script>") == 1
    js_src = html[html.index("<script>") + 8:html.index("</script>")]
    f = tmp_path / "page.js"
    f.write_text(js_src, encoding="utf-8")
    p = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "\u2028" not in js_src and "\u2029" not in js_src

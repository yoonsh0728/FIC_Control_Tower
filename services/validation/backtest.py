"""Phase 8-4 backtest calculations (pure). The prediction uses the EXISTING analyst engine only
(analyst.generate_alternatives + analyst.economics on the pre-investment inputs); no new formula.
Errors are '보정 전 단순 비교' (no production/weather normalisation until an M&V standard is approved):
  투자비 오차율      = (실제 − 예측) / 예측 × 100            (+ = 과소 예측)
  에너지 절감 달성률 = 실제 절감 / 예측 1년차 절감 × 100
  고장 비용 감소율   = (현행 유지 시 예측 고장 비용 − 투자 후 실적) / 예측 × 100
  summary: bias = 투자비 오차율 평균, MAPE = 절대 오차율 평균, 교체 권고(NPV > 0) 사례 중 '가치 있었음' 비율. 10건 미만 → 결론 없음."""
from __future__ import annotations

import config
from database.db import BACKTEST_VALUES
from services import economic_basis as eb
from services.ai import analyst as an

PREDICTED, NOT_PREDICTED = "예측함", "예측 불가"
VALUE_YES, VALUE_NO = BACKTEST_VALUES
MIN_SAMPLE = 10


def _na(v):
    return v is None or (isinstance(v, float) and v != v)


def predict(inputs: dict, assumptions, scenarios: dict) -> dict:
    """inputs (pre-investment, 백만원/yr): annual_energy_cost, annual_om, replacement_cost | capex_estimate,
    design_life_years, efficiency_gain (else policy default), keep_failure_annual (measured, optional)."""
    inputs = inputs or {}
    missing = []
    if _na(inputs.get("annual_energy_cost")):
        missing.append("연간 에너지비")
    if _na(inputs.get("replacement_cost")) and _na(inputs.get("capex_estimate")):
        missing.append("교체비 또는 투자비 추정")
    if missing:
        return {"status": NOT_PREDICTED, "reason": "투자 전 입력 없음: " + ", ".join(missing), "engine": an.ENGINE_VERSION}
    g = inputs.get("efficiency_gain")
    gain = {"gain": float(g), "source": "사례 입력", "detail": ""} if not _na(g) else \
        {"gain": float(config.POLICY_DEFAULTS["assumptions"]["efficiency_gain"]), "source": "정책 기본값", "detail": ""}
    fa = inputs.get("keep_failure_annual")
    failure = None if _na(fa) else {"applied": True, "annual": float(fa), "reason": "사례 입력 (실측)"}
    alts, notes, skipped = an.generate_alternatives(
        dict(id=0, name="case", annual_energy_cost=inputs.get("annual_energy_cost"), annual_om=inputs.get("annual_om"),
             replacement_cost=inputs.get("replacement_cost"), capex_estimate=inputs.get("capex_estimate"),
             design_life_years=inputs.get("design_life_years")), gain, failure)
    e = an.economics(alts, assumptions, scenarios)
    best = e["best"]
    capex = None if best is None else next(a.initial_capex for a in alts if a.label == best)
    return {"status": PREDICTED, "best": best, "npv": None if best is None else e["results"][best]["npv"],
            "irr_pct": None if best is None else e["results"][best]["irr_pct"], "capex": capex,
            "energy_saving_y1": e["energy_saving_y1"], "keep_failure_annual": None if failure is None else failure["annual"],
            "efficiency_gain": gain["gain"], "efficiency_gain_source": gain["source"],
            "npv_by_alternative": {k: v["npv"] for k, v in e["results"].items()}, "notes": notes, "skipped": skipped,
            "basis": eb.as_dict(assumptions), "engine": an.ENGINE_VERSION}


def case_errors(pred: dict, actual: dict) -> dict:
    def ratio(p, a, f):
        return None if _na(p) or _na(a) or float(p) <= 0 else f(float(p), float(a))
    return {"capex_error_pct": ratio(pred.get("capex"), actual.get("actual_capex"), lambda p, a: (a - p) / p * 100),
            "saving_achievement_pct": ratio(pred.get("energy_saving_y1"), actual.get("actual_energy_saving"),
                                            lambda p, a: a / p * 100),
            "failure_reduction_pct": ratio(pred.get("keep_failure_annual"), actual.get("actual_failure_after"),
                                           lambda p, a: (p - a) / p * 100)}


def _mean(v):
    v = [x for x in v if not _na(x)]
    return (sum(v) / len(v), len(v)) if v else (None, 0)


def summary(rows: list[dict]) -> dict:
    bias, n = _mean([r.get("capex_error_pct") for r in rows])
    mape, _ = _mean([None if _na(r.get("capex_error_pct")) else abs(r["capex_error_pct"]) for r in rows])
    sav, ns = _mean([r.get("saving_achievement_pct") for r in rows])
    fail, nf = _mean([r.get("failure_reduction_pct") for r in rows])
    rec = [r for r in rows if r.get("recommended") and r.get("actual_value") in BACKTEST_VALUES]
    yes = sum(1 for r in rec if r["actual_value"] == VALUE_YES)
    return {"n": len(rows), "capex": {"n": n, "bias": bias, "mape": mape}, "saving": {"n": ns, "mean": sav},
            "failure": {"n": nf, "mean": fail},
            "value": {"n": len(rec), "yes": yes, "pct": yes / len(rec) * 100 if rec else None},
            "small_sample": len(rows) < MIN_SAMPLE}

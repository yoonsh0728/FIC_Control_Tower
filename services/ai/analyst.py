"""AI Investment Analyst v0 (Phase 7-4, engine E03) — pure calculation, no DB access and no policy constants.

Every number comes from a rule or from the LCC engine; nothing is estimated by an LLM.
  1. efficiency_gain   : energy reduction of a high-efficiency replacement
                         - equipment efficiency data (current vs new) when it exists  → "설비 효율 데이터"
                         - otherwise the policy default (passed in)                   → "정책 기본값"
  2. generate_alternatives : 현행 유지 / 동일 사양 교체 / 고효율 교체 from the asset register
  3. economics         : LCC engine (services.lcc_calculator.compare) on the common economic basis + scenarios
  4. sub-scores        : economics (Phase 7-5: absolute, NPV/CAPEX vs policy R_full), energy (min-max over candidates),
                         stability (condition / failure rule),
                         urgency (life-state rule, services.asset_rules) — then weighted by the investment policy.
Limits (shown on screen): KEEP assumes the asset keeps running at today's cost (failure/downtime cost not priced);
urgency uses design life only (no regulatory inspection data yet).
"""
from __future__ import annotations

from services import asset_rules as ar
from services import lcc_calculator as L

ENGINE = "E03"
ENGINE_VERSION = "analyst-0.1"
KEEP, SAME, HIGH_EFF = "현행 유지", "동일 사양 교체", "고효율 교체"
SCENARIOS = ["비관", "기준", "낙관"]
SUBSCORES = ["economics", "energy", "stability", "urgency"]
# Phase 7-5: evaluation status — only READY assets enter the priority ranking and budget allocation
NEED_CAPEX, WAITING, READY = "투자비 입력 필요", "분석 대기", "투자 우선순위 평가 가능"
STATUSES = [READY, WAITING, NEED_CAPEX]


def _na(v) -> bool:
    return v is None or (isinstance(v, float) and v != v)


# ------------------------------------------------------------------ 1. efficiency gain
def efficiency_gain(spec: dict | None, latest_reading: tuple | None, default: float) -> dict:
    """spec: current_efficiency (may be None), new_efficiency, unit, higher_is_better.
    latest_reading: (efficiency, unit) of the latest operating reading, used when spec has no current value.
    Returns {gain, source, detail}. A negative gain (new worse than current) is returned as is."""
    fallback = lambda why: {"gain": float(default), "source": "정책 기본값",
                            "detail": f"정책 기본값 {float(default)*100:.1f}% 적용" + (f" ({why})" if why else "")}
    if not spec or _na(spec.get("new_efficiency")):
        return fallback("설비 효율 데이터 없음")
    new, unit = float(spec["new_efficiency"]), spec.get("unit")
    cur, cur_src = spec.get("current_efficiency"), "효율 데이터 기존값"
    if _na(cur):
        if latest_reading is None or _na(latest_reading[0]):
            return fallback("기존 효율 없음 (효율 데이터·운영 측정값 모두 없음)")
        if (latest_reading[1] or "").strip() != (unit or "").strip():
            return fallback(f"운영 측정값 단위 {latest_reading[1]} ≠ 효율 데이터 단위 {unit}")
        cur, cur_src = latest_reading[0], "최근 운영 측정값"
    cur = float(cur)
    if cur <= 0 or new <= 0:
        return fallback("효율 값이 0 이하")
    higher = spec.get("higher_is_better") in (1, True, "1", None)
    gain = 1 - cur / new if higher else 1 - new / cur
    rule = "1 − 기존/신규" if higher else "1 − 신규/기존"
    return {"gain": gain, "source": "설비 효율 데이터",
            "detail": f"기존 {cur:g} ({cur_src}) → 신규 {new:g} {unit}, 에너지 감소율 = {rule} = {gain*100:.1f}%"}


# ------------------------------------------------------------------ 1b. failure / downtime cost (Phase 7-5 D5)
def failure_cost(events, history_years: int, min_years) -> dict:
    """Annual failure cost for the KEEP alternative, from measured data only.
    events: rows with event_type, cost, production_loss (백만원), data_origin.
    Applied only if there are '실측' '고장' events carrying an amount AND history_years >= min_years.
    Otherwise annual = None and `reason` says why (never assumed 0, never estimated)."""
    out = {"applied": False, "annual": None, "count": 0, "years": int(history_years or 0), "total": None, "reason": ""}
    if events is None or len(events) == 0:
        out["reason"] = "실측 고장 이력 없음"
        return out
    rows = [r for r in events.to_dict("records") if r.get("event_type") == "고장" and r.get("data_origin") == "실측"]
    if not rows:
        out["reason"] = "실측 고장 이력 없음"
        return out
    amounts = [(0.0 if _na(r.get("cost")) else float(r["cost"])) + (0.0 if _na(r.get("production_loss")) else float(r["production_loss"]))
               for r in rows if not (_na(r.get("cost")) and _na(r.get("production_loss")))]
    out["count"] = len(rows)
    if not amounts:
        out["reason"] = "실측 고장 이력에 비용·생산 손실 금액 없음"
        return out
    if out["years"] < int(min_years):
        out["reason"] = f"이력 {out['years']}개 연도 < 기준 {int(min_years)}개 연도"
        return out
    out.update(applied=True, total=sum(amounts), annual=sum(amounts) / out["years"], count=len(amounts),
               reason=f"실측 고장 {len(amounts)}건 · {out['years']}개 연도 평균")
    return out


# ------------------------------------------------------------------ 2. alternatives
def generate_alternatives(asset: dict, gain_info: dict, failure: dict | None = None
                          ) -> tuple[list[L.Alternative], list[str], list[str]]:
    """asset: annual_energy_cost, annual_om (백만원/yr), replacement_cost or capex_estimate (백만원).
    Returns (alternatives, notes, skipped). Missing inputs are never invented."""
    notes, skipped = [], []
    energy = asset.get("annual_energy_cost")
    energy = None if _na(energy) else float(energy)
    om = asset.get("annual_om")
    if _na(om):
        om = 0.0
        notes.append("유지관리비 미입력 → 모든 대안 0으로 동일 처리 (대안 간 차이에는 영향 없음)")
    om = float(om)
    capex, capex_src = asset.get("replacement_cost"), "설비 대장 교체비"
    if _na(capex):
        capex, capex_src = asset.get("capex_estimate"), "설비 대장 투자비 추정"
    capex = None if _na(capex) else float(capex)
    e = 0.0 if energy is None else energy
    if energy is None:
        notes.append("연간 에너지비 미입력 → 에너지비 0으로 처리")

    def alt(label, cx, en, extra=0.0):
        return L.Alternative(label, cx, energy_use=en * L.WON_PER_MILLION, energy_price=1.0, annual_maintenance=om + extra,
                             energy_unit="원")

    keep_extra = 0.0
    if failure is not None:
        if failure.get("applied"):
            keep_extra = float(failure["annual"])
            notes.append(f"고장·정지 비용 연 {keep_extra:,.1f}백만원을 현행 유지 대안에만 반영 ({failure['reason']}) — "
                         "교체 대안은 신규 설비 고장 실적이 없어 0으로 둠 (교체 시 이 비용이 없어진다는 가정)")
        else:
            notes.append(f"고장·정지 비용 미반영 — {failure.get('reason') or '근거 없음'}")
    alts = [alt(KEEP, 0.0, e, keep_extra)]
    if capex is None or capex <= 0:
        skipped += [f"{SAME}: 교체비·투자비 추정 미입력", f"{HIGH_EFF}: 교체비·투자비 추정 미입력"]
        return alts, notes, skipped
    alts.append(alt(SAME, capex, e))
    notes.append(f"{SAME} 투자비 {capex:,.0f}백만원 ({capex_src})")
    if energy is None or energy <= 0:
        skipped.append(f"{HIGH_EFF}: 연간 에너지비 미입력 → 에너지 절감 산정 불가")
    else:
        g = float(gain_info["gain"])
        alts.append(alt(HIGH_EFF, capex, energy * (1 - g)))
        notes.append(f"고효율 교체 투자비는 동일 사양 교체와 같다고 가정 ({capex:,.0f}백만원) — 견적 확보 시 갱신 필요")
        notes.append(f"고효율 교체 에너지비 = {energy:,.1f} × (1 − {g*100:.1f}%) [{gain_info['source']}]")
    return alts, notes, skipped


# ------------------------------------------------------------------ 3. economics (LCC engine)
def economics(alts: list[L.Alternative], assumptions: L.Assumptions, scenarios: dict) -> dict:
    """NPV etc. of each replacement alternative against 현행 유지, plus the best alternative's NPV per scenario."""
    from dataclasses import replace
    res = {r.label: r for r in L.compare(alts, assumptions, KEEP)}
    out = {"results": {k: dict(npv=r.npv, irr_pct=r.irr_pct, lcc=r.lcc, simple_payback=r.simple_payback,
                               discounted_payback=r.discounted_payback, roi_pct=r.roi_pct,
                               annual_energy_cost=r.annual_energy_cost, notes=list(r.notes)) for k, r in res.items()},
           "best": None, "scenarios": {}, "energy_saving_y1": None}
    cands = [k for k in res if k != KEEP]
    if not cands:
        return out
    best = max(cands, key=lambda k: res[k].npv)
    out["best"] = best
    for s in SCENARIOS:
        a = replace(assumptions, energy_escalation=float(scenarios[s]))
        out["scenarios"][s] = next(r.npv for r in L.compare(alts, a, KEEP) if r.label == best)
    out["energy_saving_y1"] = res[KEEP].annual_energy_cost - res[best].annual_energy_cost
    return out


# ------------------------------------------------------------------ 4. sub-scores and ranking
def stability_score(condition, failures_per_year, full_at) -> float | None:
    """Need for intervention from operation: condition 1(good)~5(poor) → 0~100; failures/yr vs `full_at` → 0~100; max."""
    parts = []
    if not _na(condition):
        parts.append((float(condition) - 1) / 4 * 100)
    if not _na(failures_per_year):
        parts.append(min(100.0, float(failures_per_year) / float(full_at) * 100))
    return max(parts) if parts else None


def urgency_score(age, life) -> float | None:
    """Life-state rule (same as every screen): 초과 100, 임박 70, 정상 = 경과율 × 50."""
    st = ar.life_state(age, life)
    if st == ar.OVERDUE:
        return 100.0
    if st == ar.NEAR:
        return 70.0
    if st == ar.NORMAL:
        return float(age) / float(life) * 50
    return None


def economics_score(npv, capex, full_ratio) -> float | None:
    """Phase 7-5 D1 (approved 2026-12-14): 100 × min((NPV / CAPEX) / full_ratio, 1).
    NPV ≤ 0 → 0. CAPEX missing or ≤ 0, NPV missing, or full_ratio missing / ≤ 0 → None (not scored).
    full_ratio is a policy value (투자 정책 'economics_full_ratio'); it is never assumed here."""
    if _na(npv) or _na(capex) or _na(full_ratio):
        return None
    capex, npv, full_ratio = float(capex), float(npv), float(full_ratio)
    if capex <= 0 or full_ratio <= 0:
        return None
    if npv <= 0:
        return 0.0
    return 100.0 * min(npv / capex / full_ratio, 1.0)


def evaluation_status(asset: dict, r_full) -> dict:
    """투자비 입력 필요 (no replacement cost / capex estimate) → 분석 대기 (other required input or R_full missing)
    → 투자 우선순위 평가 가능. `missing` lists every gap, whatever the status."""
    missing = []
    if _na(asset.get("replacement_cost")) and _na(asset.get("capex_estimate")):
        missing.append("교체비 또는 투자비 추정")
    for f, lab in [("install_year", "설치연도"), ("design_life_years", "내용연수"), ("condition_score", "상태 점수"),
                   ("annual_energy_cost", "연간 에너지비")]:
        if _na(asset.get(f)):
            missing.append(lab)
    if _na(r_full) or float(r_full) <= 0:
        missing.append("경제성 만점 기준값 (투자 정책, 미설정)")
    if "교체비 또는 투자비 추정" in missing:
        status = NEED_CAPEX
    elif missing:
        status = WAITING
    else:
        status = READY
    return {"status": status, "missing": missing}


def rank(cands: list[dict], weights: dict) -> list[dict]:
    """cands: id + economics (absolute 0~100 score from economics_score), energy (saving, raw), stability, urgency (0~100).
    Energy is min-max scaled over the candidates (one distinct value → 100) — unchanged from 7-4.
    Missing sub-scores are excluded and the remaining weights renormalised (listed in `excluded`); with the 7-5
    evaluation status, ranked (READY) assets always have all four."""
    vals = [c["energy"] for c in cands if not _na(c.get("energy"))]
    lo, hi = (min(vals), max(vals)) if vals else (0, 0)
    out = []
    for c in cands:
        e = c.get("energy")
        s = {"economics": None if _na(c.get("economics")) else float(c["economics"]),
             "energy": None if _na(e) else (100.0 if hi == lo else (e - lo) / (hi - lo) * 100),
             "stability": None if _na(c.get("stability")) else float(c["stability"]),
             "urgency": None if _na(c.get("urgency")) else float(c["urgency"])}
        used = {k: float(weights[k]) for k in SUBSCORES if s[k] is not None}
        wsum = sum(used.values())
        total = sum(s[k] * w for k, w in used.items()) / wsum if wsum else None
        out.append({**c, "scores": s, "total": total, "excluded": [k for k in SUBSCORES if s[k] is None]})
    order = sorted([o for o in out if o["total"] is not None], key=lambda o: -o["total"])
    for i, o in enumerate(order, 1):
        o["rank"] = i
    for o in out:
        o.setdefault("rank", None)
    return out

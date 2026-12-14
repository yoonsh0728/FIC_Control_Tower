"""Budget optimisation (Phase 7-5c, decisions D3·D4 approved 2026-12-14). Pure functions, no DB, no LLM.

Input items are assets with status '투자 우선순위 평가 가능' and the numbers the LCC engine produced for their best
replacement alternative (E03): id, name, rank, capex, npv (기준), npv_pess, npv_opt, saving_y1, total (priority score).

Two methods are compared against the same annual budget:
  1. priority_fill — rank order (1, 2, ...); an item is taken if it still fits, otherwise skipped and the next one tried.
     NPV is not filtered here: this is what the priority ranking alone would fund.
  2. optimal       — exact 0/1 knapsack: maximise total base-case NPV, only NPV > 0 items; ties → lower total CAPEX,
     then higher score sum. CAPEX is rounded UP to whole 백만원 for the search (budget rounded down), so the chosen set
     always fits the real budget; this can, rarely, miss a set whose fractional CAPEX fits exactly.
Mandatory inclusion (optional, default off): listed items are taken first in both methods (even with NPV ≤ 0); the rest
of the budget is filled by the method. If the mandatory items alone exceed the budget, the result is infeasible."""
from __future__ import annotations

import math

ENGINE, ENGINE_VERSION = "E04", "0.1"
ROUNDING_NOTE = "최적 조합 탐색은 투자비를 백만원 단위로 올림(예산은 내림)해 계산 — 선정 결과는 항상 실제 예산 이내"
CONSTRAINTS = [
    "대상: 평가 상태 '투자 우선순위 평가 가능' 설비만 (투자비 입력 필요·분석 대기 설비는 제외)",
    "투자비 = 설비별 최적 교체 대안의 초기 투자비 (LCC 엔진 입력값), 선정 설비 투자비 합계 ≤ 연간 예산",
    "설비당 1건, 부분 선정 없음 (0/1)",
    "우선순위 순 배분: 순위대로 담고, 남은 예산에 안 들어가면 건너뛰고 다음 순위 확인 (NPV 조건 없음)",
    "최적 조합: NPV(기준) > 0 설비만 후보, NPV 합계 최대 · 동률이면 투자비 합계 작은 쪽 · 그다음 점수 합계 큰 쪽",
    "필수 포함 설비(선택 기능, 기본 꺼짐): 두 방식 모두 먼저 포함하고 나머지 예산으로 배분",
    ROUNDING_NOTE,
]


def _na(v):
    return v is None or (isinstance(v, float) and v != v)


def _units(capex: float) -> int:
    return int(math.ceil(float(capex) - 1e-9))


def _summary(sel: list[dict], budget: float) -> dict:
    sel = sorted(sel, key=lambda x: (x["rank"] is None, x["rank"] or 0, x["id"]))
    s = lambda k: float(sum(0.0 if _na(x.get(k)) else float(x[k]) for x in sel))
    capex = s("capex")
    return {"ids": [x["id"] for x in sel], "count": len(sel), "capex": capex, "remaining": float(budget) - capex,
            "npv": s("npv"), "npv_pess": s("npv_pess"), "npv_opt": s("npv_opt"), "saving_y1": s("saving_y1"),
            "score_sum": s("total")}


def _check_budget(budget):
    if _na(budget):
        raise ValueError("연간 예산이 설정되지 않았습니다")
    if float(budget) < 0:
        raise ValueError("연간 예산은 0 이상")
    return float(budget)


def _valid(items):
    return [x for x in items if not _na(x.get("capex")) and float(x["capex"]) > 0 and not _na(x.get("npv"))]


def _mandatory(items, mandatory):
    m = [x for x in items if x["id"] in set(mandatory or ())]
    return m, [x for x in items if x["id"] not in set(mandatory or ())]


def priority_fill(items: list[dict], budget: float, mandatory=None) -> dict:
    budget = _check_budget(budget)
    items = _valid(items)
    must, rest = _mandatory(items, mandatory)
    out = {"mandatory": sorted(x["id"] for x in must), "infeasible": False, "reason": "", "skipped": []}
    used = sum(float(x["capex"]) for x in must)
    if used > budget + 1e-9:
        return {**_summary([], budget), **out, "infeasible": True,
                "reason": f"필수 포함 설비 투자비 합계 {used:,.1f} > 예산 {budget:,.1f}"}
    sel = list(must)
    for x in sorted(rest, key=lambda x: (x["rank"] is None, x["rank"] or 0, x["id"])):
        if used + float(x["capex"]) <= budget + 1e-9:
            sel.append(x)
            used += float(x["capex"])
        else:
            out["skipped"].append(x["id"])
    return {**_summary(sel, budget), **out}


def optimal(items: list[dict], budget: float, mandatory=None) -> dict:
    budget = _check_budget(budget)
    items = _valid(items)
    must, rest = _mandatory(items, mandatory)
    out = {"mandatory": sorted(x["id"] for x in must), "infeasible": False, "reason": "", "rounding_note": ROUNDING_NOTE}
    used = sum(float(x["capex"]) for x in must)
    if used > budget + 1e-9:
        return {**_summary([], budget), **out, "infeasible": True,
                "reason": f"필수 포함 설비 투자비 합계 {used:,.1f} > 예산 {budget:,.1f}"}
    cand = [x for x in rest if float(x["npv"]) > 0]
    cap = int(math.floor(budget - used + 1e-9))
    # dp[w] = best (npv, -capex, score) using total rounded capex <= w, with the chosen index set as a bitmask
    zero = ((0.0, 0.0, 0.0), 0)
    dp = [zero] * (cap + 1)
    for i, x in enumerate(cand):
        w = _units(x["capex"])
        if w > cap:
            continue
        v = (float(x["npv"]), -float(x["capex"]), 0.0 if _na(x.get("total")) else float(x["total"]))
        for c in range(cap, w - 1, -1):
            pv, pm = dp[c - w]
            nv = (pv[0] + v[0], pv[1] + v[1], pv[2] + v[2])
            if tuple(round(a, 6) for a in nv) > tuple(round(a, 6) for a in dp[c][0]):
                dp[c] = (nv, pm | (1 << i))
    mask = dp[cap][1] if cap >= 0 else 0
    sel = list(must) + [x for i, x in enumerate(cand) if mask >> i & 1]
    return {**_summary(sel, budget), **out}


def compare(items: list[dict], budget: float, mandatory=None) -> dict:
    budget = _check_budget(budget)
    ok = _valid(items)
    excluded = [{"id": x["id"], "name": x.get("name"), "reason": "투자비 또는 NPV 없음"} for x in items if x not in ok]
    p, o = priority_fill(ok, budget, mandatory), optimal(ok, budget, mandatory)
    return {"budget": budget, "items": ok, "excluded": excluded, "mandatory": sorted(set(mandatory or ())),
            "priority": p, "optimal": o,
            "added": [i for i in o["ids"] if i not in p["ids"]], "removed": [i for i in p["ids"] if i not in o["ids"]],
            "constraints": CONSTRAINTS}

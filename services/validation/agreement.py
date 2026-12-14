"""Phase 8-3 agreement metrics and the mapping of existing FIC judgements onto the staff answer scale (pure functions).

Mapping (proposed 2026-12-14, existing rules only read):
  need        ← asset_rules.life_state : 내용연수 초과 → 지금 필요 · 임박 → 3년 안 · 정상 → 필요 없음 · 판단불가 → 비교 제외
  priority    ← Lifecycle Risk (condition × criticality, project_calculator.risk_level): ≥15 상 · 10~14 중 · <10 하
  alternative ← analyst best replacement alternative if its NPV > 0, otherwise 현행 유지 (no alternative → 비교 제외)
Metrics: agreement %, Cohen's kappa (AI vs one assessor), Fleiss' kappa (between assessors), Spearman rank correlation
(average ranks for ties), top-N overlap. Samples under 10 are flagged: no statistical conclusion."""
from __future__ import annotations

from collections import Counter

from database.db import ALT_OPTIONS, NEED_OPTIONS, PRIORITY_OPTIONS, REVIEW_REASONS as REASONS
from services import asset_rules as ar
from services.ai import analyst as an

MIN_SAMPLE = 10
_NEED = {ar.OVERDUE: NEED_OPTIONS[0], ar.NEAR: NEED_OPTIONS[1], ar.NORMAL: NEED_OPTIONS[2]}
PRIORITY_SCORE = {PRIORITY_OPTIONS[0]: 3, PRIORITY_OPTIONS[1]: 2, PRIORITY_OPTIONS[2]: 1}


def _na(v):
    return v is None or (isinstance(v, float) and v != v)


def ai_need(life_state):
    return _NEED.get(life_state)


def ai_priority(risk):
    if _na(risk):
        return None
    r = float(risk)
    return PRIORITY_OPTIONS[0] if r >= 15 else PRIORITY_OPTIONS[1] if r >= 10 else PRIORITY_OPTIONS[2]


def ai_alternative(best, npv):
    if best is None:
        return None
    return best if (not _na(npv) and float(npv) > 0) else an.KEEP


def _pairs(a, b):
    return [(x, y) for x, y in zip(a, b) if not _na(x) and not _na(y)]


def agreement(a, b) -> dict:
    p = _pairs(a, b)
    agree = sum(1 for x, y in p if x == y)
    return {"n": len(p), "agree": agree, "pct": agree / len(p) * 100 if p else None}


def cohen_kappa(a, b):
    p = _pairs(a, b)
    n = len(p)
    if not n:
        return None
    po = sum(1 for x, y in p if x == y) / n
    ca, cb = Counter(x for x, _ in p), Counter(y for _, y in p)
    pe = sum(ca[k] / n * cb[k] / n for k in set(ca) | set(cb))
    return None if pe >= 1 else (po - pe) / (1 - pe)


def fleiss_kappa(items: list[list]):
    """items: the ratings of each item; only items rated by the full number of raters (the largest count) are used."""
    items = [[x for x in it if not _na(x)] for it in items]
    m = max((len(it) for it in items), default=0)
    items = [it for it in items if len(it) == m]
    if m < 2 or not items:
        return None
    N = len(items)
    cats = sorted({x for it in items for x in it})
    counts = [Counter(it) for it in items]
    P_i = [(sum(c[k] ** 2 for k in cats) - m) / (m * (m - 1)) for c in counts]
    p_j = [sum(c[k] for c in counts) / (N * m) for k in cats]
    Pbar, Pe = sum(P_i) / N, sum(p ** 2 for p in p_j)
    return None if Pe >= 1 else (Pbar - Pe) / (1 - Pe)


def _ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    p = _pairs(x, y)
    if len(p) < 2:
        return None
    rx, ry = _ranks([a for a, _ in p]), _ranks([b for _, b in p])
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx, vy = sum((a - mx) ** 2 for a in rx), sum((b - my) ** 2 for b in ry)
    return None if vx == 0 or vy == 0 else cov / (vx * vy) ** 0.5


def top_n_overlap(ai_scores: dict, staff_top: set) -> dict:
    """N = number of assets the assessor graded 상; AI top N by score (higher = more urgent, ties by id)."""
    n = len(staff_top)
    if not n:
        return {"n": 0, "ai_top": [], "hit": 0, "pct": None}
    top = [k for k, _ in sorted(ai_scores.items(), key=lambda kv: (-kv[1], kv[0]))][:n]
    hit = len(set(top) & set(staff_top))
    return {"n": n, "ai_top": top, "hit": hit, "pct": hit / n * 100}


def small_sample(n: int) -> bool:
    return n < MIN_SAMPLE

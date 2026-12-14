"""Phase 8-3 virtual assessors (가상 평가자). Used ONLY to exercise the comparison structure while no company staff
assessments exist; results are labelled '가상' and are never accuracy evidence.

Each assessor looks at a different subset of the asset register with its own simple rule, plus seeded noise so the
three do not agree perfectly with each other or with the AI. An assessor skips an asset that lacks its inputs.
  가상-A 노후도 중심  r = 사용연수/내용연수 × (1+N(0,0.10)) : r≥1.1 지금 필요, r≥0.75 3년 안, else 필요 없음;
                      priority r≥1.0 상 / r≥0.7 중 / 하;  alternative r≥1.0 동일 사양 교체, else 현행 유지
  가상-B 상태·고장 중심 s = 상태 점수 + 0.5×min(연 고장, 4) + N(0,0.5) : s≥4.5 지금, s≥3.5 3년 안, else 필요 없음;
                      priority s≥4.5 상 / s≥3 중 / 하;  alternative s≥3.5 동일 사양 교체, else 현행 유지
  가상-C 비용 중심     c = (연간 에너지비+유지관리비)/교체비 × (1+N(0,0.15)) : c≥0.5 지금, c≥0.25 3년 안, else 필요 없음;
                      priority c≥0.4 상 / c≥0.2 중 / 하;  alternative c≥0.25 고효율 교체, else 현행 유지
Same seed → same output (random.Random per assessor, seed + fixed offset)."""
from __future__ import annotations

import random

from database.db import ALT_OPTIONS, NEED_OPTIONS, PRIORITY_OPTIONS

VERSION = "virtual-assessors-1.0"
NOW, SOON, NO = NEED_OPTIONS
HI, MID, LO = PRIORITY_OPTIONS
KEEP, SAME, HE = ALT_OPTIONS[0], ALT_OPTIONS[1], ALT_OPTIONS[2]
ASSESSORS = [("가상-A (노후도 중심)", "사용연수/내용연수"), ("가상-B (상태·고장 중심)", "상태 점수, 고장 이력"),
             ("가상-C (비용 중심)", "에너지비·유지관리비 대비 교체비")]


def _na(v):
    return v is None or (isinstance(v, float) and v != v)


def _a(x, rnd):
    if _na(x.get("age")) or _na(x.get("design_life")) or not x["design_life"]:
        return None
    r = float(x["age"]) / float(x["design_life"]) * (1 + rnd.gauss(0, 0.10))
    return (NOW if r >= 1.1 else SOON if r >= 0.75 else NO, HI if r >= 1.0 else MID if r >= 0.7 else LO,
            SAME if r >= 1.0 else KEEP, f"사용연수/내용연수 {float(x['age'])/float(x['design_life']):.2f}")


def _b(x, rnd):
    if _na(x.get("condition")):
        return None
    f = 0.0 if _na(x.get("failures_per_year")) else min(float(x["failures_per_year"]), 4.0)
    s = float(x["condition"]) + 0.5 * f + rnd.gauss(0, 0.5)
    return (NOW if s >= 4.5 else SOON if s >= 3.5 else NO, HI if s >= 4.5 else MID if s >= 3 else LO,
            SAME if s >= 3.5 else KEEP, f"상태 {x['condition']} · 연 고장 {f:.1f}")


def _c(x, rnd):
    rep = x.get("replacement_cost")
    if _na(rep) or not rep or (_na(x.get("annual_energy_cost")) and _na(x.get("annual_om"))):
        return None
    opex = sum(0.0 if _na(x.get(k)) else float(x[k]) for k in ("annual_energy_cost", "annual_om"))
    c = opex / float(rep) * (1 + rnd.gauss(0, 0.15))
    return (NOW if c >= 0.5 else SOON if c >= 0.25 else NO, HI if c >= 0.4 else MID if c >= 0.2 else LO,
            HE if c >= 0.25 else KEEP, f"운영비/교체비 {opex/float(rep):.2f}")


RULES = [_a, _b, _c]


def generate(assets: list[dict], seed: int, assessed_on: str) -> list[dict]:
    """assets: id, age, design_life, condition, failures_per_year, annual_energy_cost, annual_om, replacement_cost."""
    out = []
    for k, ((name, focus), rule) in enumerate(zip(ASSESSORS, RULES)):
        rnd = random.Random(int(seed) * 10 + k)
        for x in sorted(assets, key=lambda a: a["id"]):
            r = rule(x, rnd)
            if r is None:
                continue
            need, pri, alt, why = r
            out.append(dict(equipment_id=int(x["id"]), assessor=name, assessed_on=assessed_on, data_kind="가상",
                            need=need, priority=pri, alternative=alt, basis=f"{focus}: {why}", memo="",
                            generator=f"{VERSION} seed={seed}"))
    return out

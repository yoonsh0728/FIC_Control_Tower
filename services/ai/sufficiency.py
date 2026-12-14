"""Data sufficiency per asset (Phase 7-3) — decides how far an AI engine may go for each piece of equipment.

Levels (shown next to every AI judgement)
  낮음 : 설치연도 · 내용연수 · 상태 점수 중 하나라도 미입력        → 판정하지 않고 필요한 입력만 표시
  보통 : 위 3개 입력, 단 중요도 미입력 또는 운영 이력 3년 미만       → 규칙 기반 판정만, '예측 아님' 표시
  높음 : 위 3개 + 중요도(교체계획) + 운영 이력 3개 연도 이상          → 예측값과 오차 범위 표시 가능
History years = distinct calendar years covered by asset_events (event_date) or asset_readings (period_start..end).
Measured share = 실측 rows / all event + reading rows (None when there are none).
"""
from __future__ import annotations

import pandas as pd

ENGINE_VERSION = "sufficiency-1.0"
HIGH, MID, LOW = "높음", "보통", "낮음"
MIN_HISTORY_YEARS = 3


def _na(v):
    return v is None or v is pd.NA or (isinstance(v, float) and v != v)


def _years(events: pd.DataFrame, readings: pd.DataFrame) -> set[int]:
    ys = set()
    if events is not None and len(events):
        ys |= {int(str(d)[:4]) for d in events.event_date if not _na(d)}
    if readings is not None and len(readings):
        for a, b in zip(readings.period_start, readings.period_end):
            if not _na(a) and not _na(b):
                ys |= set(range(int(str(a)[:4]), int(str(b)[:4]) + 1))
    return ys


def assess(equipment: dict, criticality, events: pd.DataFrame, readings: pd.DataFrame) -> dict:
    """equipment: a row of equipment_systems; criticality: replacement_plans.criticality or None."""
    missing = [lab for f, lab in [("install_year", "설치연도"), ("design_life_years", "내용연수"),
                                  ("condition_score", "상태 점수")] if _na(equipment.get(f))]
    ys = _years(events, readings)
    n_ev = 0 if events is None else len(events)
    n_rd = 0 if readings is None else len(readings)
    origins = ([] if events is None else list(events.data_origin)) + ([] if readings is None else list(readings.data_origin))
    measured = (sum(1 for o in origins if o == "실측") / len(origins) * 100) if origins else None
    needs = list(missing)
    if _na(criticality):
        needs.append("중요도 (교체계획)")
    if len(ys) < MIN_HISTORY_YEARS:
        needs.append(f"운영 이력 {MIN_HISTORY_YEARS}개 연도 이상 (현재 {len(ys)}개)")
    if missing:
        level = LOW
    elif needs:
        level = MID
    else:
        level = HIGH
    return {"level": level, "missing_core": missing, "needs": needs, "history_years": len(ys),
            "event_count": n_ev, "reading_count": n_rd, "measured_pct": measured, "engine_version": ENGINE_VERSION}


def table(equipment: pd.DataFrame, plans: pd.DataFrame, events: pd.DataFrame, readings: pd.DataFrame) -> pd.DataFrame:
    crit = plans.set_index("equipment_id").criticality if len(plans) else pd.Series(dtype=float)
    rows = []
    for r in equipment.to_dict("records"):
        ev = events[events.equipment_id == r["id"]] if len(events) else events
        rd = readings[readings.equipment_id == r["id"]] if len(readings) else readings
        a = assess(r, crit.get(r["id"]), ev, rd)
        rows.append({"id": r["id"], "site_name": r.get("site_name"), "name": r["name"], **a})
    return pd.DataFrame(rows)

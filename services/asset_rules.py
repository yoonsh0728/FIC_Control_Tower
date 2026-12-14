"""Shared asset judgement rules (Phase 7-1). One definition used by every screen and by the AI engines.

Design-life state (age = 기준 연도 − 설치연도, life = 내용연수, remaining = life − age)
  내용연수 초과 : remaining < 0             (age > life; 기준 연도가 설치연도+내용연수를 지남)
  내용연수 임박 : 0 ≤ remaining ≤ 20 % × life (age ≥ 80 % × life, 반올림 없음)
  정상          : 그 외
  판단불가      : 설치연도 또는 내용연수 미입력
Before Phase 7-1, Engineering Review used age/life ≥ 1 for 초과 and ≥ 0.8 for 임박, while
Facility Lifecycle used remaining < 0 and remaining ≤ max(1, round(0.2 × life)); the two disagreed
for 18 (life, age) pairs between 1 and 40 years.
"""
from __future__ import annotations

OVERDUE = "내용연수 초과"
NEAR = "내용연수 임박"
NORMAL = "정상"
UNKNOWN = "판단불가"
NEAR_SHARE = 0.2            # 잔존수명이 내용연수의 20 % 이하이면 임박


def life_state(age: int | None, life: int | None) -> str:
    if age is None or life is None:
        return UNKNOWN
    remaining = int(life) - int(age)
    if remaining < 0:
        return OVERDUE
    if remaining * 5 <= int(life):          # remaining ≤ 0.2 × life, exact in integers
        return NEAR
    return NORMAL


# ------------------------------------------------------------------ install year after the current year (2026-12-14, A)
INSTALL_YEAR_ISSUE = "설치연도 확인 필요 (현재 연도 초과)"


def future_install(install_year, current_year: int) -> bool:
    """True when a stored install year is after the current year. Input and import refuse such a year; rows stored
    earlier are flagged and left out of age-based calculations (the calculators themselves are unchanged)."""
    if install_year is None or (isinstance(install_year, float) and install_year != install_year):
        return False
    try:
        return int(install_year) > int(current_year)
    except (TypeError, ValueError):
        return False

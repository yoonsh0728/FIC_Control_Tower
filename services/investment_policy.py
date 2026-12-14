"""Investment policy (Phase 7-4): scoring weights, annual budget, high-efficiency replacement gain.

Policy values come from config.POLICY_DEFAULTS until a version is saved (database.investment_policies, insert-only).
This module validates and reads policy; it does not score anything (see services/ai/analyst.py).
"""
from __future__ import annotations

import json

import config
from database import db

WEIGHT_KEYS = ["economics", "energy", "stability", "urgency"]


def validate_weights(w: dict) -> None:
    """Raises ValueError unless the four weights are present, each 0~100, and sum exactly to 100."""
    if not isinstance(w, dict) or set(w) != set(WEIGHT_KEYS):
        raise ValueError("가중치는 경제성·에너지 절감·운영 안정성·법규/교체 긴급성 4개 항목이어야 합니다.")
    vals = []
    for k in WEIGHT_KEYS:
        try:
            v = float(w[k])
        except (TypeError, ValueError):
            raise ValueError(f"가중치 '{config.POLICY_WEIGHT_LABELS[k]}' 이(가) 숫자가 아닙니다.")
        if not 0 <= v <= 100:
            raise ValueError(f"가중치 '{config.POLICY_WEIGHT_LABELS[k]}' 은(는) 0~100 이어야 합니다.")
        vals.append(v)
    total = sum(vals)
    if abs(total - 100) > 1e-9:
        raise ValueError(f"가중치 합계가 100%가 아닙니다 (현재 {total:g}%).")
    return None


def _from_row(r: dict | None) -> dict:
    d = config.POLICY_DEFAULTS
    if r is None:
        return {"version": None, "name": d["name"], "source": "기본값 (미설정)", "weights": dict(d["weights"]),
                "efficiency_gain": float(d["assumptions"]["efficiency_gain"]), "annual_budget": d["annual_budget"],
                "economics_full_ratio": d["assumptions"].get("economics_full_ratio"),
                "assumptions": dict(d["assumptions"]), "row": None}
    w = json.loads(r["weights_json"]) if r.get("weights_json") else dict(d["weights"])
    asm = dict(d["assumptions"])
    if r.get("assumptions_json"):
        asm.update(json.loads(r["assumptions_json"]))
    b = r.get("annual_budget")
    b = None if b is None or (isinstance(b, float) and b != b) else float(b)
    return {"version": int(r["id"]), "name": r["name"], "source": "설정", "weights": w,
            "efficiency_gain": float(asm["efficiency_gain"]), "annual_budget": b,
            "economics_full_ratio": asm.get("economics_full_ratio"), "assumptions": asm, "row": r}


def current(path=None) -> dict:
    df = db.list_investment_policies(path)
    return _from_row(None if df.empty else df.iloc[0].to_dict())


def get_version(version_id, path=None) -> dict:
    if version_id is None:
        return _from_row(None)
    df = db.list_investment_policies(path)
    m = df[df["id"] == int(version_id)]
    if m.empty:
        raise KeyError(f"투자 정책 v{version_id} 없음")
    return _from_row(m.iloc[0].to_dict())


def version_choices(path=None) -> list[tuple]:
    df = db.list_investment_policies(path).sort_values("id")
    return [(None, "기본값 (config, 2026-12-14 결정)")] + [(int(r.id), f"v{int(r.id)} · {r.name} · {r.effective_from}")
                                                          for r in df.itertuples()]


def save(data: dict, path=None) -> int:
    """data: name, annual_budget (None = 미설정), weights {4 keys}, efficiency_gain (0~0.9), effective_from, ..."""
    try:
        validate_weights(data.get("weights"))
    except ValueError as e:
        raise db.ValidationError(str(e))
    g = data.get("efficiency_gain")
    try:
        g = float(g)
    except (TypeError, ValueError):
        raise db.ValidationError("'고효율 교체 효율 개선률' 은(는) 숫자여야 합니다.")
    if not 0 <= g < 0.9:
        raise db.ValidationError("'고효율 교체 효율 개선률' 은(는) 0%~90% 범위여야 합니다.")
    rf = data.get("economics_full_ratio")
    if rf in (None, "") or (isinstance(rf, float) and rf != rf):
        rf = None
    else:
        try:
            rf = float(rf)
        except (TypeError, ValueError):
            raise db.ValidationError("'경제성 만점 기준값' 은(는) 숫자여야 합니다.")
        if rf <= 0:
            raise db.ValidationError("'경제성 만점 기준값' 은(는) 0보다 커야 합니다.")
    asm = dict(config.POLICY_DEFAULTS["assumptions"])
    asm.update(data.get("assumptions") or {})
    asm["efficiency_gain"] = g
    asm["economics_full_ratio"] = rf
    return db.add_investment_policy(dict(name=data.get("name"), annual_budget=data.get("annual_budget"),
                                         risk_tolerance=data.get("risk_tolerance"), weights_json=data["weights"],
                                         assumptions_json=asm, mandatory_rules=data.get("mandatory_rules"),
                                         effective_from=data.get("effective_from"), approved_by=data.get("approved_by"),
                                         notes=data.get("notes")), path)


def label(cur: dict) -> str:
    w = cur["weights"]
    v = f"v{cur['version']}" if cur["version"] else "기본값"
    b = f"{cur['annual_budget']:,.0f}백만원" if cur["annual_budget"] is not None else "미설정"
    rf = cur.get("economics_full_ratio")
    rf = "미설정" if rf is None else f"{rf:g}"
    return (f"투자 정책 {v} · 경제성 {w['economics']:g} / 에너지 {w['energy']:g} / 안정성 {w['stability']:g} / "
            f"긴급성 {w['urgency']:g} · 경제성 만점 기준값(NPV÷투자비) {rf} · 고효율 개선률 {cur['efficiency_gain']*100:.0f}% · 연간 예산 {b}")

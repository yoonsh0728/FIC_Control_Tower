"""AI Assistant (Phase 6): report drafting and Q&A over FIC data with the Claude API.

Design rules
- Claude only sees a compact fact sheet built from the DB and existing calculation services
  (build_context). It never sees raw tables it could misread, and it is told to use only those facts.
- Every number in an answer must come from the fact sheet; missing data must be called missing.
- The app works without the SDK or credentials: available() reports why AI is off, nothing else breaks.
- Credentials come from the environment (ANTHROPIC_API_KEY, or an `ant auth login` profile). Never stored in the DB.
"""
from __future__ import annotations

import json
import os
from datetime import date

import pandas as pd

import config
from database import db
from services import lifecycle_service as ls
from services import pm_service
from services import project_calculator as pc
from services.global_metrics import country_table

SYSTEM = """You are the analyst assistant inside FIC Control Tower, an owner-side facility investment and \
project management platform. You answer in Korean for facility investment managers and executives.

Use only the facts in the <fic_data> block of the user message. Money is in 백만원 (KRW million) unless a \
field says otherwise. When you state a number, take it from the data, and say which project, site or \
country it belongs to. If the data does not contain what is needed, say plainly that it is not in the \
system rather than estimating; you may say what input would be needed. Rows marked is_demo are fictitious \
demo data: mention this once when your answer relies on them. Do not give legal, tax or accounting \
opinions; frame recommendations as items for the owner's review.

Write in short sections with plain headings and bullet points. Lead with the conclusion."""

TASKS = {
    "executive": "전사 시설투자 현황에 대한 경영진 보고용 요약을 작성하세요: 핵심 결론 3줄, 예산·원가, 일정, "
                 "리스크, 의사결정 필요 사항, 장기 교체 수요 순서로.",
    "risk": "현재 데이터에서 가장 주의가 필요한 프로젝트·설비 리스크 5가지를 근거 수치와 함께 우선순위로 정리하고, "
            "각각 발주자가 취할 다음 조치를 제안하세요.",
    "monthly": "선택된 프로젝트의 월간 보고 코멘트를 작성하세요: 원가(EVM), 일정(마일스톤), 설계변경, 리스크, "
               "의사결정 요청 순서로.",
}


def _r(v, d=1):
    if v is None or (isinstance(v, float) and v != v) or v is pd.NA:
        return None
    try:
        return round(float(v), d)
    except (TypeError, ValueError):
        return v


def _records(df: pd.DataFrame, cols: dict, limit: int | None = None) -> list[dict]:
    if df is None or df.empty:
        return []
    d = df[[c for c in cols if c in df.columns]].rename(columns=cols)
    if limit:
        d = d.head(limit)
    out = []
    for row in d.to_dict("records"):
        out.append({k: (_r(v) if isinstance(v, float) else (None if v is pd.NA else v)) for k, v in row.items()
                    if not (v is None or (isinstance(v, float) and v != v))})
    return out


def build_context(project_id: int | None = None) -> dict:
    """Compact, deterministic fact sheet (sorted, rounded) so repeated questions reuse the prompt cache."""
    T = pm_service.portfolio_table()
    ctx: dict = {"as_of": date.today().isoformat(), "money_unit": config.MONEY_UNIT}
    ctx["projects"] = _records(T.sort_values("id") if len(T) else T, {
        "name": "project", "site_name": "site", "country": "country", "investment_type": "type", "review_status": "status",
        "priority": "priority", "capex_total": "capex", "approved_budget": "approved_budget",
        "contract_amount": "contract", "change_amount": "approved_changes_in_contract", "forecast_final_cost": "forecast_final_cost",
        "budget_variance": "budget_variance", "budget_variance_pct": "budget_variance_pct", "actual_expenditure": "actual_spend",
        "planned_progress": "planned_progress_pct", "actual_progress": "actual_progress_pct", "CPI": "cpi", "SPI": "spi",
        "EAC": "eac_cpi", "pending_changes": "pending_change_orders", "late_milestones": "late_milestones", "is_demo": "is_demo"})
    rk = db.list_risks()
    if len(rk):
        rk = rk.assign(score=[pc.risk_score(int(a), int(b)) for a, b in zip(rk.likelihood, rk.impact)])
        rk = rk.sort_values(["score", "id"], ascending=[False, True])
    ctx["risks"] = _records(rk, {"project_name": "project", "category": "category", "title": "risk", "score": "score",
                                 "status": "status", "mitigation": "mitigation"}, 15)
    dec = db.list_decisions()
    dec = dec[dec.status == "대기"] if len(dec) else dec
    ctx["pending_decisions"] = _records(dec, {"project_name": "project", "title": "item", "category": "category",
                                              "due_date": "due"})
    A = ls.assets(current_year=date.today().year)
    if len(A):
        A = A.sort_values(["risk", "id"], ascending=[False, True])
    ctx["assets"] = _records(A, {"site_name": "site", "name": "asset", "age": "age", "remaining_life": "remaining_life",
                                 "life_state": "life_state", "condition_score": "condition_1good_5poor", "risk": "lifecycle_risk",
                                 "strategy": "strategy", "plan_year": "plan_year", "cost": "replacement_cost",
                                 "annual_om": "annual_om"}, 20)
    ctx["countries"] = _records(country_table(), {"country": "country", "region": "region", "sites": "sites",
                                                  "projects": "projects", "capex": "capex", "energy_cost": "energy_cost_latest_year",
                                                  "om_cost": "om_cost_latest_year", "energy_per_m2": "energy_cost_won_per_m2"})
    if project_id:
        try:
            b = pm_service.project_bundle(project_id)
            e = b["evm"]
            ms = b["milestones"]
            ctx["focus_project"] = {
                "project": b["project"]["name"],
                "evm": None if e is None else {k: _r(getattr(e, k), 3) for k in
                                               ("bac", "pv", "ev", "ac", "cv", "sv", "cpi", "spi", "eac", "vac")} | {"as_of": e.as_of},
                "evm_unavailable_reason": b["evm_error"],
                "change_orders": b["change_summary"],
                "milestones": _records(ms, {"name": "milestone", "planned_date": "planned", "forecast_date": "forecast",
                                            "actual_date": "actual", "status": "status", "delay_days": "delay_days"}),
                "data_checks": [m for _, _, m in b["checks"]],
            }
        except ValueError:
            pass
    return ctx


def available() -> tuple[bool, str]:
    if config.IN_BROWSER:
        return False, "웹 링크(브라우저 실행) 버전에서는 AI 기능을 사용할 수 없습니다. PC에서 실행하세요."
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False, "anthropic 패키지가 설치되지 않았습니다: pip install anthropic"
    has_cred = any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE")) or \
        os.path.isdir(os.path.expanduser("~/.config/anthropic"))
    if not has_cred:
        return False, "Claude API 인증 정보가 없습니다: 터미널에서 `ant auth login` 또는 ANTHROPIC_API_KEY 환경변수 설정"
    return True, ""


def _user_message(question: str, ctx: dict) -> str:
    data = json.dumps(ctx, ensure_ascii=False, sort_keys=True, default=str)
    return f"<fic_data>\n{data}\n</fic_data>\n\n{question}"


def stream_answer(question: str, ctx: dict, client=None):
    """Yields answer text chunks. Raises RuntimeError with a Korean message on API problems."""
    import anthropic
    client = client or anthropic.Anthropic()
    try:
        with client.beta.messages.stream(
            model=config.AI_MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                       # re-run on a fallback model if a safety classifier declines
            output_config={"effort": "medium"},
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": _user_message(question, ctx)}],
        ) as stream:
            for text in stream.text_stream:
                yield text
            final = stream.get_final_message()
        if final.stop_reason == "refusal":
            yield "\n\n_(요청이 처리되지 않았습니다. 질문을 바꿔 다시 시도하세요.)_"
        elif final.stop_reason == "max_tokens":
            yield "\n\n_(답변이 길어 중간에 끊겼습니다.)_"
    except anthropic.AuthenticationError:
        raise RuntimeError("인증 실패: API 키 또는 `ant auth login` 상태를 확인하세요.")
    except anthropic.PermissionDeniedError:
        raise RuntimeError("권한 없음: 이 키로 해당 모델을 사용할 수 없습니다.")
    except anthropic.RateLimitError:
        raise RuntimeError("요청 한도 초과: 잠시 후 다시 시도하세요.")
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API 오류 ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise RuntimeError("네트워크 오류: Claude API 에 연결할 수 없습니다.")

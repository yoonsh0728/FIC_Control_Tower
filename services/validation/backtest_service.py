"""Phase 8-4 service: backtest cases (predicted vs actual) and tracking of approved AI proposals.
Kinds 실제 / 가상 / 공개 사례 are evaluated separately and never combined; 가상·공개 사례 are structure checks, not accuracy.
The FIC prediction is computed once at case creation with the current common economic basis and frozen."""
from __future__ import annotations

import json
import random
from datetime import date

import pandas as pd

import config
from database import db
from services import economic_basis as eb
from services import lifecycle_service as ls
from services.validation import backtest as bt

BASIS_CURRENT, BASIS_THEN = "현재 기준", "당시 기준"
NO_PROJECT = "투자사업 미연결"
VIRTUAL_VERSION = "virtual-backtest-1.0"
SOURCES = ["backtest_cases (사례·예측 스냅샷·실적)", "AI Investment Analyst 대안 생성·LCC 경제성 (기존 엔진)",
           "economic_basis (공통 경제성 기준)", "ai_recommendations · replacement_plans · investment_outcomes (승인안 추적)"]

# Public case studies: only figures the source states (read 2026-12-14). They give cost and post-project savings but no
# pre-investment baseline (energy cost before), so FIC cannot make a prediction for them: the cases exercise the
# actual-side structure and keep the citation. Whether the savings were measured or estimated is not stated in either.
PUBLIC_CASES = [
    dict(case_name="Indianapolis Casting Corporation — 압축공기 시스템 개선",
         equipment_label="압축공기 시스템 (압축기 4대 6,100 hp): 압력·유량 제어기 2대, 저장탱크 2기, 제습기 2대, 누설 수리",
         source_url="https://docs.nlr.gov/docs/fy02osti/31206.pdf",
         source_note="U.S. DOE Office of Industrial Technologies, BestPractices Technical Case Study, May 2002 "
                     "(DOE/GO-102002-1480): project cost \"$800,000\"; \"annual compressed air energy savings of $325,000 "
                     "and more than 7.2 million kWh\"; \"annual maintenance savings of $70,000\"; payback \"slightly more "
                     "than 2 years\". 실측·추정 여부 미기재, 준공 연도 미기재.",
         currency="USD", actual_capex=800000.0, actual_energy_saving=325000.0,
         actual_note="유지관리비 절감 연 $70,000 별도 (출처 기재). 생산 중단 해소 (시간 미기재)."),
    dict(case_name="BWX Technologies (Lynchburg, VA) — 압축기·제습기 교체",
         equipment_label="노후 압축기와 과대 용량 제습기 교체, 새 제어 방식, 압축기실 열 회수",
         source_url="https://docs.nlr.gov/docs/fy03osti/33118.pdf",
         source_note="U.S. DOE Industrial Technologies Program, Energy Matters, Winter 2003, p.6: cost \"$487,000\"; "
                     "\"The total annual savings were $264,000, or 4.2 million kilowatt hours (kWh)\"; payback \"less than "
                     "2 years\". 실측·추정 여부 미기재, 준공 연도 미기재.",
         currency="USD", actual_capex=487000.0, actual_energy_saving=264000.0, actual_note=None),
]
PUBLIC_CHECKED_ON = "2026-12-14"


def _basis(path):
    cur = eb.current(path)
    return cur, {**eb.as_dict(cur["assumptions"]), "version": cur["version"]}


def create_case(data: dict, path=None) -> int:
    cur, bdict = _basis(path)
    inputs = dict(data.get("inputs") or {})
    pred = bt.predict(inputs, cur["assumptions"], cur["scenarios"])
    pred["basis"] = bdict
    d = {k: v for k, v in data.items() if k != "inputs"}
    d.update(inputs_json=inputs, prediction_json=pred, basis_applied=BASIS_CURRENT)  # prediction always uses the current basis
    return db.add_backtest_case(d, path=path)


def _row(r: dict) -> dict:
    r = {k: (None if isinstance(v, float) and v != v else v) for k, v in r.items()}
    r["inputs"] = json.loads(r.pop("inputs_json") or "{}")
    r["prediction"] = json.loads(r.pop("prediction_json") or "{}")
    return r


def get_case(case_id: int, path=None) -> dict:
    df = db.list_backtest_cases(path=path)
    m = df[df.id == int(case_id)]
    if m.empty:
        raise KeyError(case_id)
    return _row(m.iloc[0].to_dict())


def cases(data_kind: str, path=None) -> list[dict]:
    return [_row(r) for r in db.list_backtest_cases(data_kind=data_kind, path=path).to_dict("records")]


def evaluate(data_kind: str, path=None) -> dict:
    rows = []
    for c in cases(data_kind, path):
        p = c["prediction"]
        e = bt.case_errors(p, c) if p.get("status") == bt.PREDICTED else \
            {"capex_error_pct": None, "saving_achievement_pct": None, "failure_reduction_pct": None}
        rows.append({"id": c["id"], "case_name": c["case_name"], "currency": c["currency"],
                     "baseline_date": c["baseline_date"], "basis_applied": c["basis_applied"],
                     "prediction_status": p.get("status"), "prediction_reason": p.get("reason"),
                     "best": p.get("best"), "pred_capex": p.get("capex"), "pred_npv": p.get("npv"),
                     "pred_saving_y1": p.get("energy_saving_y1"), "actual_capex": c["actual_capex"],
                     "actual_energy_saving": c["actual_energy_saving"], "actual_value": c["actual_value"],
                     "recommended": p.get("npv") is not None and p["npv"] > 0, "source_url": c["source_url"], **e})
    return {"data_kind": data_kind, "virtual": data_kind != "실제", "rows": rows, "summary": bt.summary(rows),
            "sources": SOURCES}


def load_public_cases(path=None) -> int:
    if len(db.list_backtest_cases(data_kind="공개 사례", path=path)):
        raise db.ValidationError("공개 사례가 이미 등록되어 있습니다.")
    for c in PUBLIC_CASES:
        create_case(dict(c, data_kind="공개 사례", checked_on=PUBLIC_CHECKED_ON, inputs={}), path=path)
    return len(PUBLIC_CASES)


def generate_virtual(seed: int = 20261214, path=None, current_year: int | None = None) -> int:
    """Virtual cases from DEMO assets that have an energy cost and a replacement cost. Pre-investment inputs = the DEMO
    register; actuals = prediction × seeded noise (capex +8 % ± 12 %, saving achievement 85 % ± 20 %, failure after =
    20~80 % of the predicted keep cost); '가치 있었음' when the achievement ≥ 75 %. Labelled 가상."""
    if len(db.list_backtest_cases(data_kind="가상", path=path)):
        raise db.ValidationError("가상 사례가 이미 있습니다. 다시 만들려면 먼저 '가상 사례 삭제'를 실행하세요.")
    cy = current_year or date.today().year
    A = ls.assets(current_year=cy, path=path)
    A = A[(A.is_demo == 1)] if len(A) else A
    n = 0
    for k, r in enumerate(A.sort_values("id").to_dict("records")):
        inp = {f: (None if pd.isna(r.get(f)) else float(r[f])) for f in
               ("annual_energy_cost", "annual_om", "replacement_cost", "capex_estimate", "design_life_years")}
        if inp["annual_energy_cost"] is None or (inp["replacement_cost"] is None and inp["capex_estimate"] is None):
            continue
        rnd = random.Random(int(seed) * 100 + k)
        inp["keep_failure_annual"] = round(rnd.uniform(0, 30), 1) if rnd.random() < 0.5 else None
        cid = create_case(dict(case_name=f"[가상] {r['name']}", data_kind="가상", equipment_id=int(r["id"]),
                               baseline_date=f"{cy - 3}-01-01", generator=f"{VIRTUAL_VERSION} seed={seed}",
                               inputs=inp), path=path)
        p = get_case(cid, path)["prediction"]
        if p.get("capex") is None:
            continue
        ach = max(0.0, rnd.gauss(0.85, 0.20))
        act = dict(actual_capex=round(p["capex"] * (1 + rnd.gauss(0.08, 0.12)), 1),
                   actual_energy_saving=round((p["energy_saving_y1"] or 0.0) * ach, 2),
                   actual_failure_after=None if p.get("keep_failure_annual") is None
                   else round(p["keep_failure_annual"] * rnd.uniform(0.2, 0.8), 2),
                   actual_value=bt.VALUE_YES if ach >= 0.75 else bt.VALUE_NO,
                   actual_note="가상 실적 (생성 규칙에 따른 값)")
        db.update_backtest_actuals(cid, act, path=path)
        n += 1
    return n


def approved_tracking(path=None) -> pd.DataFrame:
    """Approved AI proposals with the expected values frozen in their evidence, and whether actuals can follow
    (replacement plan → investment project → investment_outcomes). Read-only."""
    cols = ["recommendation_id", "equipment_id", "equipment_name", "decided_at", "best", "expected_capex",
            "expected_npv", "expected_saving_y1", "plan_status", "project_link", "outcomes"]
    recs = db.list_ai_recommendations("승인", path=path)
    if recs.empty:
        return pd.DataFrame(columns=cols)
    eq = db.list_equipment(path=path).set_index("id")
    plans = db.list_replacement_plans(path).set_index("equipment_id")
    out = []
    for r in recs.to_dict("records"):
        v = json.loads(r["evidence_json"] or "{}").get("values", {})
        eid = None if pd.isna(r.get("equipment_id")) else int(r["equipment_id"])
        p = plans.loc[eid] if eid in plans.index else None
        pid = None if p is None or pd.isna(p.project_id) else int(p.project_id)
        oc = db.list_investment_outcomes(pid, path=path) if pid else pd.DataFrame()
        out.append(dict(recommendation_id=int(r["id"]), equipment_id=eid,
                        equipment_name=eq.name.get(eid) if eid is not None else None, decided_at=r.get("decided_at"),
                        best=v.get("best_alternative"), expected_capex=v.get("capex"), expected_npv=v.get("npv"),
                        expected_saving_y1=v.get("energy_saving_y1"), plan_status=None if p is None else p.status,
                        project_link=NO_PROJECT if pid is None else f"{p.project_name} (실적 {len(oc)}건)",
                        outcomes=len(oc)))
    return pd.DataFrame(out, columns=cols)

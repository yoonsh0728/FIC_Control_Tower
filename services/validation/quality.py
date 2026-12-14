"""Phase 8-2 data quality & sufficiency checks (pure functions, no DB access, nothing is ever corrected).

The existing sufficiency rule (services/ai/sufficiency.py: 낮음 / 보통 / 높음) is unchanged; these checks sit next to it:
  completeness   share of required inputs filled per asset, per field, per site / equipment type
  measured share 실측 rows / all event + reading rows per asset
  history        distinct years of events + readings (same rule as sufficiency) and whether the measured failure cost
                 can enter the economics (same rule as analyst.failure_cost)
  anomalies      values to check by a person (listed only): negative, install year after the current year, future
                 dates, reversed periods, mixed units
  year-over-year changes of O&M cost, site energy use and equipment readings; '급변' only when a threshold is set
  readiness      analyst evaluation status counts; 'data ready' = every data input present (only the policy value
                 R_full may be missing)
Thresholds not yet decided are None and reported as '기준 미설정'."""
from __future__ import annotations

import pandas as pd

from services.ai import analyst as an
from services.ai import sufficiency as suf

ENGINE_VERSION = "quality-1.0"

FIELDS = [("install_year", "설치연도"), ("design_life_years", "내용연수"), ("condition_score", "상태 점수"),
          ("annual_energy_cost", "연간 에너지비"), ("annual_om", "유지관리비 (실적 또는 연간값)"),
          ("_cost", "교체비 또는 투자비 추정"), ("criticality", "중요도 (교체계획)")]

NO_HISTORY, NO_MEASURED, HAS_ESTIMATE, ALL_MEASURED = "이력 없음", "실측 없음", "추정 포함", "전부 실측"

R_NEGATIVE = "음수 값"
R_FUTURE_INSTALL = "설치연도가 현재 연도보다 늦음"
R_FUTURE_DATE = "미래 일자·연도"
R_PERIOD = "기간 종료일이 시작일보다 빠름"
R_ENERGY_UNIT = "에너지 단위 혼용"
R_EFF_UNIT = "효율 단위 불일치"

R_FULL_GAP = "경제성 만점 기준값 (투자 정책, 미설정)"   # wording of analyst.evaluation_status
UNSET, START_OK, START_SHORT, NO_ASSETS = "기준 미설정", "검증 시작 가능", "판단 가능 설비 부족", "대상 설비 없음"


def _na(v):
    return v is None or v is pd.NA or (isinstance(v, float) and v != v)


def _none_nan(s: pd.Series) -> pd.Series:
    """Float column → object column with None for missing (so 'not calculable' stays None, never NaN)."""
    return s.astype(object).where(s.notna(), None)


def _has(df) -> bool:
    return df is not None and len(df) > 0


# ------------------------------------------------------------------ completeness
def completeness(assets: list[dict]) -> pd.DataFrame:
    cols = ["id", "site_name", "type_name", "name", "filled", "total", "pct", "missing"]
    rows = []
    for a in assets:
        a = dict(a)
        a["_cost"] = a.get("replacement_cost") if not _na(a.get("replacement_cost")) else a.get("capex_estimate")
        missing = [lab for f, lab in FIELDS if _na(a.get(f))]
        n = len(FIELDS)
        rows.append(dict(id=a["id"], site_name=a.get("site_name"), type_name=a.get("type_name"), name=a.get("name"),
                         filled=n - len(missing), total=n, pct=(n - len(missing)) / n * 100, missing=missing))
    return pd.DataFrame(rows, columns=cols)


def field_rates(per: pd.DataFrame) -> pd.DataFrame:
    cols = ["field", "filled", "total", "pct"]
    if per.empty:
        return pd.DataFrame(columns=cols)
    n = len(per)
    out = []
    for _, lab in FIELDS:
        miss = sum(1 for m in per.missing if lab in m)
        out.append(dict(field=lab, filled=n - miss, total=n, pct=(n - miss) / n * 100))
    return pd.DataFrame(out, columns=cols)


def completeness_by(per: pd.DataFrame, key: str) -> pd.DataFrame:
    cols = [key, "assets", "avg_pct", "complete", "complete_pct"]
    if per.empty:
        return pd.DataFrame(columns=cols)
    g = per.assign(_k=per[key].fillna("(미지정)")).groupby("_k")
    out = pd.DataFrame({"assets": g.size(), "avg_pct": g.pct.mean(), "complete": g.pct.apply(lambda s: int((s >= 100).sum()))})
    out["complete_pct"] = out.complete / out.assets * 100
    return out.reset_index().rename(columns={"_k": key})[cols]


# ------------------------------------------------------------------ measured share & history
def _sub(df, eid):
    if not _has(df) or "equipment_id" not in df:
        return df.iloc[0:0] if df is not None else None
    return df[df.equipment_id == eid]


def measured_share(events, readings, ids) -> pd.DataFrame:
    rows = []
    for eid in ids:
        origins = []
        for df in (events, readings):
            s = _sub(df, eid)
            if _has(s):
                origins += list(s.data_origin)
        n, m = len(origins), sum(1 for o in origins if o == "실측")
        pct = (m / n * 100) if n else None
        flag = NO_HISTORY if n == 0 else NO_MEASURED if m == 0 else ALL_MEASURED if m == n else HAS_ESTIMATE
        rows.append(dict(id=eid, rows=n, measured=m, estimated=n - m, pct=pct, flag=flag))
    df = pd.DataFrame(rows, columns=["id", "rows", "measured", "estimated", "pct", "flag"])
    df["pct"] = _none_nan(df["pct"])
    return df


def history(events, readings, ids, min_years: int) -> pd.DataFrame:
    rows = []
    for eid in ids:
        ev, rd = _sub(events, eid), _sub(readings, eid)
        years = len(suf._years(ev if _has(ev) else None, rd if _has(rd) else None))
        f = an.failure_cost(ev if _has(ev) else None, years, min_years)
        rows.append(dict(id=eid, years=years, meets=years >= int(min_years), failure_applied=f["applied"],
                         failure_annual=f["annual"], failure_reason=f["reason"]))
    return pd.DataFrame(rows, columns=["id", "years", "meets", "failure_applied", "failure_annual", "failure_reason"])


# ------------------------------------------------------------------ anomalies (listed, never fixed)
EQ_NUM = ["design_life_years", "existing_capacity", "required_capacity", "capex_estimate", "annual_energy_cost",
          "annual_maintenance_cost", "replacement_cost", "expected_savings"]


def anomalies(equipment, events, readings, om, energy, efficiency, current_year: int, today: str) -> pd.DataFrame:
    cols = ["target", "site_name", "equipment", "field", "value", "rule"]
    out = []
    names, sites = {}, {}
    if _has(equipment):
        for r in equipment.to_dict("records"):
            names[r["id"]], sites[r["id"]] = r.get("name"), r.get("site_name")
            if not _na(r.get("install_year")) and int(r["install_year"]) > int(current_year):
                out.append(("설비 대장", r.get("site_name"), r.get("name"), "설치연도", r["install_year"], R_FUTURE_INSTALL))
            for f in EQ_NUM:
                if f in r and not _na(r[f]) and float(r[f]) < 0:
                    out.append(("설비 대장", r.get("site_name"), r.get("name"), f, r[f], R_NEGATIVE))

    def who(r):
        e = r.get("equipment_id")
        return (r.get("site_name") or sites.get(e)), (r.get("equipment_name") or names.get(e))

    if _has(events):
        for r in events.to_dict("records"):
            s, n = who(r)
            if not _na(r.get("event_date")) and str(r["event_date"])[:10] > today:
                out.append(("고장·정지 이력", s, n, "일자", r["event_date"], R_FUTURE_DATE))
            for f in ("cost", "production_loss", "downtime_hours"):
                if f in r and not _na(r[f]) and float(r[f]) < 0:
                    out.append(("고장·정지 이력", s, n, f, r[f], R_NEGATIVE))
    if _has(readings):
        for r in readings.to_dict("records"):
            s, n = who(r)
            a, b = r.get("period_start"), r.get("period_end")
            if not _na(a) and not _na(b) and str(b)[:10] < str(a)[:10]:
                out.append(("운영 측정", s, n, "기간", f"{a} ~ {b}", R_PERIOD))
            for f in ("energy_use", "operating_hours", "output", "efficiency"):
                if f in r and not _na(r[f]) and float(r[f]) < 0:
                    out.append(("운영 측정", s, n, f, r[f], R_NEGATIVE))
        for eid, g in readings.groupby("equipment_id"):
            r0 = g.iloc[0].to_dict()
            s, n = who(r0)
            units = sorted({u for u in g.energy_unit if not _na(u)}) if "energy_unit" in g else []
            if len(units) > 1:
                out.append(("운영 측정", s, n, "에너지 단위", " / ".join(units), R_ENERGY_UNIT))
            eu = sorted({u for u in g.efficiency_unit if not _na(u)}) if "efficiency_unit" in g else []
            spec = None
            if _has(efficiency):
                m = efficiency[efficiency.equipment_id == eid]
                spec = None if m.empty else m.iloc[0].get("unit")
            allu = sorted(set(eu) | ({spec} if spec and eu else set()))
            if len(allu) > 1:
                out.append(("운영 측정", s, n, "효율 단위", " / ".join(allu) + (f" (효율 데이터: {spec})" if spec else ""),
                            R_EFF_UNIT))
    if _has(om):
        for r in om.to_dict("records"):
            s, n = who(r)
            if not _na(r.get("year")) and int(r["year"]) > int(current_year):
                out.append(("유지관리비", s, n, "연도", r["year"], R_FUTURE_DATE))
            if not _na(r.get("amount")) and float(r["amount"]) < 0:
                out.append(("유지관리비", s, n, "금액", r["amount"], R_NEGATIVE))
    if _has(energy):
        for r in energy.to_dict("records"):
            if not _na(r.get("year")) and int(r["year"]) > int(current_year):
                out.append(("에너지 사용량", r.get("site_name"), None, "연도", r["year"], R_FUTURE_DATE))
            for f in ("electricity_mwh", "lng_mwh", "water_m3"):
                if f in r and not _na(r[f]) and float(r[f]) < 0:
                    out.append(("에너지 사용량", r.get("site_name"), None, f, r[f], R_NEGATIVE))
    return pd.DataFrame(out, columns=cols)


# ------------------------------------------------------------------ year-over-year
def _pairs(series: dict, base: dict) -> list[dict]:
    out = []
    for y in sorted(series):
        if y - 1 in series:
            prev, cur = float(series[y - 1]), float(series[y])
            out.append(dict(base, year=int(y), prev=prev, cur=cur, pct=None if prev == 0 else (cur - prev) / prev * 100))
    return out


def yoy_changes(om, energy, readings) -> pd.DataFrame:
    cols = ["target", "site_name", "equipment", "field", "year", "prev", "cur", "pct"]
    out = []
    if _has(om):
        o = om.assign(_e=om.equipment_id.fillna(-1))
        for (site, e), g in o.groupby(["site_name", "_e"], dropna=False):
            name = None if e == -1 else g.equipment_name.dropna().iloc[0] if g.equipment_name.notna().any() else None
            out += _pairs(g.groupby("year").amount.sum().to_dict(),
                          dict(target="유지관리비", site_name=site, equipment=name, field="금액 (백만원)"))
    if _has(energy):
        for site, g in energy.groupby("site_name"):
            for f, lab in (("electricity_mwh", "전력 (MWh)"), ("lng_mwh", "LNG (MWh)"), ("water_m3", "용수 (m3)")):
                if f in g:
                    v = g[g[f].notna()].set_index("year")[f].to_dict()
                    out += _pairs(v, dict(target="에너지 사용량", site_name=site, equipment=None, field=lab))
    if _has(readings):
        r = readings[readings.energy_use.notna() & readings.period_start.notna()].copy()
        if len(r):
            r["_y"] = r.period_start.astype(str).str[:4].astype(int)
            r["_u"] = r.energy_unit.fillna("단위 없음") if "energy_unit" in r else "단위 없음"
            for (eid, unit), g in r.groupby(["equipment_id", "_u"]):
                x = g.iloc[0]
                out += _pairs(g.groupby("_y").energy_use.sum().to_dict(),
                              dict(target="운영 측정", site_name=x.get("site_name"), equipment=x.get("equipment_name"),
                                   field=f"에너지 사용량 ({unit})"))
    df = pd.DataFrame(out, columns=cols)
    if df.empty:
        return df
    df = df.assign(_a=df.pct.astype(float).abs()).sort_values("_a", ascending=False, na_position="last")
    df = df.drop(columns="_a").reset_index(drop=True)
    df["pct"] = _none_nan(df["pct"])
    df["equipment"] = df["equipment"].astype(object).where(df["equipment"].notna(), None)
    return df


def flag_yoy(yoy: pd.DataFrame, threshold_pct) -> pd.DataFrame | None:
    """Rows whose |change| ≥ threshold. threshold None → None (not judged: 기준 미설정)."""
    if threshold_pct is None:
        return None
    if yoy.empty:
        return yoy
    p = pd.to_numeric(yoy.pct, errors="coerce")
    return yoy[p.notna() & (p.abs() >= float(threshold_pct))]


# ------------------------------------------------------------------ readiness
def readiness(statuses: list[dict]) -> dict:
    n = len(statuses)
    ready = sum(1 for s in statuses if s["status"] == an.READY)
    data_ready = sum(1 for s in statuses if s["status"] == an.READY
                     or (s["status"] == an.WAITING and [m for m in s["missing"] if m != R_FULL_GAP] == []))
    need = sum(1 for s in statuses if s["status"] == an.NEED_CAPEX)
    wait = sum(1 for s in statuses if s["status"] == an.WAITING)
    return dict(total=n, ready=ready, data_ready=data_ready, need_capex=need, waiting=wait,
                pct_ready=ready / n * 100 if n else None, pct_data_ready=data_ready / n * 100 if n else None)


def validation_start(r: dict, min_pct) -> dict:
    """Compares the share of data-ready assets with the (not yet decided) minimum share."""
    if not r["total"]:
        return {"status": NO_ASSETS, "min_pct": min_pct, "pct": None}
    if min_pct is None:
        return {"status": UNSET, "min_pct": None, "pct": r["pct_data_ready"]}
    ok = r["pct_data_ready"] >= float(min_pct)
    return {"status": START_OK if ok else START_SHORT, "min_pct": float(min_pct), "pct": r["pct_data_ready"]}

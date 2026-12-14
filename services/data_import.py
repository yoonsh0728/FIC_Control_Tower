"""Real-data import (Phase 8-1, design approved 2026-12-14 · P2 Excel template, P3 overwrite only after confirmation).

Flow: template_bytes() → user fills the Excel template (CSV: one sheet at a time) → read_file() → preview() → apply().
- preview() writes nothing. Each row is 신규 / 같음 / 변경 / 오류; 변경 rows list every field that differs.
- A blank cell means "no change": it never erases an existing value.
- apply() refuses when any row has an error unless skip_errors=True; 변경 rows are written only with confirm_changes=True.
- Rows are written through the existing database.db upsert functions (same validation, audit_log); real data is_demo = 0.
- Every apply() adds one data_imports row (counts + error/failure list).
Existing tables and calculations are not changed."""
from __future__ import annotations

import hashlib
import io
import math
from dataclasses import dataclass, field
from datetime import date, datetime

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

from database import db


class ImportError_(ValueError):
    pass


NEW, SAME, CHANGED, ERROR = "신규", "같음", "변경", "오류"
ACTIONS = [NEW, SAME, CHANGED, ERROR]
SHEET_EQUIPMENT, SHEET_PLANS, SHEET_OM = "설비 대장", "교체계획·중요도", "유지관리비"
SHEET_EVENTS, SHEET_READINGS, SHEET_EFFICIENCY = "고장·정지 이력", "운영 측정", "효율 데이터"
GUIDE_SHEET = "작성 안내"
PROTECTED_PLAN = ("투자사업 전환", "완료")


@dataclass
class Col:
    header: str
    field: str
    kind: str                     # text / int / num / int15 / date / choice / yesno / site / equip / type
    required: bool = False
    options: tuple = ()
    help: str = ""


@dataclass
class Spec:
    sheet: str
    table: str
    columns: list[Col] = field(default_factory=list)
    note: str = ""

    def col(self, header):
        return next((c for c in self.columns if c.header == header), None)


SITE = Col("사업장", "site", "site", True, help="Settings 또는 사업장 화면에 등록된 이름 그대로")
EQUIP = Col("설비명", "equipment", "equip", True, help="설비 대장의 설비명 (같은 파일의 설비 대장 시트에 새로 넣은 설비도 가능)")
ORIGIN = Col("데이터 출처", "data_origin", "choice", False, tuple(db.DATA_ORIGINS), "실측 / 추정 / 제조사 자료 / 기타 (비우면 실측)")

SPECS: list[Spec] = [
    Spec(SHEET_EQUIPMENT, "equipment_systems", [
        SITE, Col("설비명", "name", "text", True, help="사업장 안에서 겹치지 않는 이름"),
        Col("설비 분류", "type", "type", True, help="등록된 설비 분류 이름"),
        Col("용량 단위", "capacity_unit", "text", True, help="RT, kW, kVA, Nm3/h ..."),
        Col("기존 용량", "existing_capacity", "num"), Col("필요 용량", "required_capacity", "num"),
        Col("설치연도", "install_year", "int"), Col("내용연수 (년)", "design_life_years", "int"),
        Col("상태 점수 (1~5)", "condition_score", "int15", help="1 양호 ~ 5 불량"),
        Col("연간 에너지비 (백만원)", "annual_energy_cost", "num"), Col("연간 유지관리비 (백만원)", "annual_maintenance_cost", "num"),
        Col("교체비 (백만원)", "replacement_cost", "num", help="동일 사양 교체 기준"),
        Col("투자비 추정 (백만원)", "capex_estimate", "num", help="교체비가 없을 때 쓰는 투자비 추정"),
        Col("운영 상태", "current_status", "text"), Col("비고", "notes", "text")],
        "한 행 = 설비 하나. 사업장 + 설비명이 같으면 같은 설비로 봅니다."),
    Spec(SHEET_PLANS, "replacement_plans", [
        SITE, EQUIP, Col("중요도 (1~5)", "criticality", "int15", help="5 = 생산·운영에 가장 중요"),
        Col("대응 전략", "strategy", "choice", False, tuple(db.REPLACEMENT_STRATEGIES), "새 계획이면 필수"),
        Col("계획 연도", "planned_year", "int", help="전략이 '유지'가 아니면 새 계획에 필수"),
        Col("예상 비용 (백만원)", "estimated_cost", "num"),
        Col("계획 상태", "status", "choice", False, ("계획", "예산 반영", "보류"), "계획 / 예산 반영 / 보류 (비우면 계획)"),
        Col("근거", "rationale", "text")],
        "설비당 한 행. '투자사업 전환'·'완료' 상태의 계획은 가져오기로 바꾸지 않습니다."),
    Spec(SHEET_OM, "om_costs", [
        SITE, Col("설비명", "equipment", "equip", False, help="비우면 사업장 공통 비용"),
        Col("연도", "year", "int", True), Col("비용 분류", "category", "choice", True, tuple(db.OM_CATEGORIES)),
        Col("금액 (백만원)", "amount", "num", True), Col("비고", "notes", "text")],
        "사업장 + 설비 + 연도 + 비용 분류가 같으면 같은 행으로 봅니다."),
    Spec(SHEET_EVENTS, "asset_events", [
        SITE, EQUIP, Col("발생일", "event_date", "date", True, help="YYYY-MM-DD"),
        Col("유형", "event_type", "choice", True, tuple(db.EVENT_TYPES)),
        Col("정지시간 (h)", "downtime_hours", "num"), Col("생산 손실 (백만원)", "production_loss", "num"),
        Col("비용 (백만원)", "cost", "num", help="수리비"), Col("원인", "cause", "text"), Col("조치", "action", "text"), ORIGIN],
        "설비 + 발생일 + 유형이 같으면 같은 행으로 봅니다. 고장·정지 비용은 '실측' 만 경제성에 반영됩니다."),
    Spec(SHEET_READINGS, "asset_readings", [
        SITE, EQUIP, Col("기간 시작", "period_start", "date", True), Col("기간 종료", "period_end", "date", True),
        Col("에너지 사용량", "energy_use", "num"), Col("에너지 단위", "energy_unit", "text", help="kWh, MWh, Nm3 ..."),
        Col("가동시간 (h)", "operating_hours", "num"), Col("생산량", "output", "num"), Col("생산량 단위", "output_unit", "text"),
        Col("효율", "efficiency", "num"), Col("효율 단위", "efficiency_unit", "text", help="COP, kW/RT, % ..."), ORIGIN,
        Col("비고", "notes", "text")],
        "설비 + 기간 시작 + 기간 종료가 같으면 같은 행으로 봅니다."),
    Spec(SHEET_EFFICIENCY, "equipment_efficiency", [
        SITE, EQUIP, Col("기존 효율", "current_efficiency", "num", help="비우면 운영 측정의 최근 효율 사용"),
        Col("신규 설비 효율", "new_efficiency", "num", help="새 행이면 필수"), Col("효율 단위", "unit", "text", help="새 행이면 필수"),
        Col("높을수록 좋음 (예/아니오)", "higher_is_better", "yesno", help="COP = 예, kW/RT = 아니오"),
        Col("출처", "source", "text", help="제조사 견적, 성능시험 등"),
        Col("데이터 출처", "data_origin", "choice", False, tuple(db.DATA_ORIGINS), "비우면 제조사 자료")],
        "설비당 한 행. 고효율 교체 대안의 효율 개선률에 쓰입니다."),
]
BY_SHEET = {s.sheet: s for s in SPECS}
ORDER = [s.sheet for s in SPECS]          # apply order: equipment first


# ------------------------------------------------------------------ template
def template_bytes() -> bytes:
    wb = openpyxl.Workbook()
    g = wb.active
    g.title = GUIDE_SHEET
    g.append(["FIC 실제 데이터 가져오기 템플릿"])
    g["A1"].font = Font(bold=True, size=13)
    for line in ["· 시트마다 첫 줄은 열 제목입니다. 열 제목은 바꾸지 마세요. 2번째 줄부터 입력합니다.",
                 "· * 표시 열은 필수입니다. 빈 칸은 '변경 없음'으로 처리되어 기존 값을 지우지 않습니다.",
                 "· 금액 단위는 백만원입니다. 날짜는 YYYY-MM-DD 또는 엑셀 날짜 서식으로 입력합니다.",
                 "· 올리면 먼저 미리보기에서 행마다 신규 / 같음 / 변경 / 오류를 보여주고, 확인 후에만 반영합니다.",
                 "· 쓰지 않는 시트는 비워 두면 됩니다.", ""]:
        g.append([line])
    g.append(["시트", "열", "필수", "설명"])
    for c in g[g.max_row]:
        c.font = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DCE6F1")
    for spec in SPECS:
        ws = wb.create_sheet(spec.sheet)
        ws.append([c.header for c in spec.columns])
        for i, c in enumerate(spec.columns, 1):
            cell = ws.cell(row=1, column=i)
            cell.font = Font(bold=True)
            cell.fill = head_fill
            cell.alignment = Alignment(wrap_text=True)
            ws.column_dimensions[cell.column_letter].width = max(12, len(c.header) * 2 + 2)
        ws.freeze_panes = "A2"
        g.append([spec.sheet, "", "", spec.note])
        for c in spec.columns:
            opts = (" · 값: " + " / ".join(c.options)) if c.options else ""
            g.append(["", c.header, "*" if c.required else "", (c.help or "") + opts])
    g.column_dimensions["A"].width = 16
    g.column_dimensions["B"].width = 26
    g.column_dimensions["D"].width = 80
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ reading
def read_file(filename: str, content: bytes, csv_sheet: str | None = None) -> dict[str, pd.DataFrame]:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        if csv_sheet not in BY_SHEET:
            raise ImportError_("CSV 파일은 어느 시트의 데이터인지 선택해야 합니다.")
        for enc in ("utf-8-sig", "cp949"):
            try:
                df = pd.read_csv(io.BytesIO(content), dtype=object, encoding=enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ImportError_("CSV 인코딩을 읽을 수 없습니다 (UTF-8 또는 CP949).")
        return {csv_sheet: df}
    if not name.endswith((".xlsx", ".xlsm")):
        raise ImportError_("엑셀(.xlsx) 또는 CSV 파일만 가져올 수 있습니다.")
    try:
        book = pd.read_excel(io.BytesIO(content), sheet_name=None, dtype=object)
    except Exception as e:  # noqa: BLE001 - surfaced to the user
        raise ImportError_(f"엑셀 파일을 읽을 수 없습니다: {e}") from e
    return {k: v for k, v in book.items() if k in BY_SHEET}


# ------------------------------------------------------------------ cell parsing
def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NaT or (isinstance(v, str) and not v.strip())


def _parse(c: Col, v):
    """Returns the normalised value; raises db.ValidationError with the column header."""
    if _blank(v):
        return None
    lab = c.header
    if c.kind in ("text", "site", "equip", "type"):
        return str(v).strip() if not isinstance(v, float) or not v.is_integer() else str(int(v))
    if c.kind in ("num", "int", "int15"):
        if isinstance(v, str):
            v = v.replace(",", "").strip()
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise db.ValidationError(f"'{lab}' 은(는) 숫자여야 합니다: {v}")
        if x < 0:
            raise db.ValidationError(f"'{lab}' 은(는) 음수일 수 없습니다.")
        if c.kind == "num":
            return x
        if not x.is_integer():
            raise db.ValidationError(f"'{lab}' 은(는) 정수여야 합니다: {v}")
        x = int(x)
        if c.kind == "int15" and not 1 <= x <= 5:
            raise db.ValidationError(f"'{lab}' 은(는) 1~5 범위여야 합니다.")
        if c.field == "install_year" and not 1950 <= x <= date.today().year:
            cy = date.today().year
            raise db.ValidationError(f"'{lab}' 은(는) 1950~{cy}년 범위여야 합니다 (입력값 {x}). "
                                     "현재 연도보다 늦은 설치연도는 반영할 수 없습니다.")
        if c.field in ("year", "planned_year") and not 1950 <= x <= 2100:
            raise db.ValidationError(f"'{lab}' 은(는) 1950~2100 범위여야 합니다.")
        if c.field == "design_life_years" and x <= 0:
            raise db.ValidationError(f"'{lab}' 은(는) 1년 이상이어야 합니다.")
        return x
    if c.kind == "date":
        if isinstance(v, (datetime, pd.Timestamp)):
            return v.date().isoformat()
        if isinstance(v, date):
            return v.isoformat()
        s = str(v).strip()[:10]
        try:
            date.fromisoformat(s)
        except ValueError:
            raise db.ValidationError(f"'{lab}' 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD): {v}")
        return s
    if c.kind == "choice":
        s = str(v).strip()
        if s not in c.options:
            raise db.ValidationError(f"'{lab}' 값이 올바르지 않습니다: {s} (가능: {' / '.join(c.options)})")
        return s
    if c.kind == "yesno":
        s = str(v).strip().lower()
        if s in ("예", "y", "yes", "1", "true", "o"):
            return 1
        if s in ("아니오", "아니요", "n", "no", "0", "false", "x"):
            return 0
        raise db.ValidationError(f"'{lab}' 은(는) 예 또는 아니오로 입력합니다: {v}")
    raise AssertionError(c.kind)


def _same(a, b) -> bool:
    if _blank(a) and _blank(b):
        return True
    if _blank(a) or _blank(b):
        return False
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return str(a) == str(b)


def _plain(v):
    if _blank(v):
        return None
    return v.item() if hasattr(v, "item") else v


# ------------------------------------------------------------------ preview
def preview(frames: dict[str, pd.DataFrame], path=None) -> dict:
    sites = db.list_sites(path=path)
    site_ids = {str(n): int(i) for n, i in zip(sites.name, sites.id)}
    types = db.list_lookup("equipment_types", path)
    type_ids = {str(n): int(i) for n, i in zip(types.name, types.id)}
    eq = db.list_equipment(path=path)
    eq_rows = {(int(r.site_id), str(r["name"])): {k: _plain(v) for k, v in r.items()} for _, r in eq.iterrows()}
    new_equipment: set[tuple[int, str]] = set()
    rows: list[dict] = []
    unknown = [s for s in frames if s not in BY_SHEET]
    for sheet in ORDER:
        df = frames.get(sheet)
        if df is None or df.empty:
            continue
        spec = BY_SHEET[sheet]
        missing_cols = [c.header for c in spec.columns if c.required and c.header not in df.columns]
        seen: dict[tuple, int] = {}
        for i, (_, raw) in enumerate(df.iterrows()):
            if all(_blank(v) for v in raw.values):
                continue
            r = {"sheet": sheet, "row": i + 2, "key": "", "label": "", "action": NEW, "changes": [], "errors": [], "values": {},
                 "target_id": None, "refs": {}}
            rows.append(r)
            r["label"] = " · ".join(str(raw.get(h)).strip() for h in ("사업장", "설비명") if not _blank(raw.get(h)))
            if missing_cols:
                r["errors"].append("열 제목이 없습니다: " + ", ".join(missing_cols))
                r["action"] = ERROR
                continue
            vals = {}
            for c in spec.columns:
                try:
                    vals[c.field] = _parse(c, raw.get(c.header))
                except db.ValidationError as e:
                    r["errors"].append(str(e))
            for c in spec.columns:
                if c.required and c.header in df.columns and vals.get(c.field) is None and not any(
                        c.header in e for e in r["errors"]):
                    r["errors"].append(f"'{c.header}' 은(는) 필수 입력입니다.")
            sid = None
            if vals.get("site") is not None:
                sid = site_ids.get(vals["site"])
                if sid is None:
                    r["errors"].append(f"등록되지 않은 사업장: {vals['site']}")
            r["refs"]["site_id"] = sid
            if r["errors"]:
                r["action"] = ERROR
                continue
            try:
                _resolve_and_compare(spec, r, vals, sid, type_ids, eq_rows, new_equipment, path)
            except db.ValidationError as e:
                r["errors"].append(str(e))
            if r["key"]:
                r["label"] = " · ".join(str(x) for x in (vals.get("site"), *r["key"][2:]) if x is not None)
            if r["errors"]:
                r["action"] = ERROR
                continue
            if r["key"] in seen:
                r["errors"].append(f"파일 안에서 중복된 행입니다 ({seen[r['key']]}행과 같은 대상)")
                r["action"] = ERROR
                continue
            seen[r["key"]] = r["row"]
            if sheet == SHEET_EQUIPMENT and r["action"] == NEW:
                new_equipment.add((sid, vals["name"]))
    summary = {a: sum(1 for r in rows if r["action"] == a) for a in ACTIONS}
    return {"rows": rows, "summary": summary, "ignored_sheets": unknown}


def _equipment_id(sid, name, eq_rows, new_equipment, required=True):
    if name is None:
        if required:
            raise db.ValidationError("'설비명' 은(는) 필수 입력입니다.")
        return None, False
    e = eq_rows.get((sid, name))
    if e is not None:
        return int(e["id"]), False
    if (sid, name) in new_equipment:
        return None, True
    raise db.ValidationError(f"설비 대장에 없는 설비: {name} (같은 파일의 설비 대장 시트에 넣거나 먼저 등록)")


def _compare(r, spec, vals, existing: dict | None, skip=("site", "equipment", "type")):
    given = {c.field: vals.get(c.field) for c in spec.columns if c.field not in skip and vals.get(c.field) is not None}
    r["values"].update(given)
    if existing is None:
        r["action"] = NEW
        return
    r["target_id"] = int(existing["id"]) if existing.get("id") is not None else None
    labels = {c.field: c.header for c in spec.columns}
    r["changes"] = [{"field": f, "label": labels[f], "current": _plain(existing.get(f)), "new": v}
                    for f, v in given.items() if not _same(existing.get(f), v)]
    r["action"] = CHANGED if r["changes"] else SAME
    r["existing"] = existing


def _one(df: pd.DataFrame, what: str) -> dict | None:
    if df.empty:
        return None
    if len(df) > 1:
        raise db.ValidationError(f"기존 {what} 중 같은 대상이 {len(df)}건이라 어느 행인지 정할 수 없습니다 (화면에서 정리 후 다시 시도)")
    return {k: _plain(v) for k, v in df.iloc[0].to_dict().items()}


def _resolve_and_compare(spec, r, vals, sid, type_ids, eq_rows, new_equipment, path):
    s = spec.sheet
    if s == SHEET_EQUIPMENT:
        if vals.get("type") is not None and vals["type"] not in type_ids:
            raise db.ValidationError(f"등록되지 않은 설비 분류: {vals['type']}")
        r["refs"]["type_id"] = type_ids.get(vals.get("type"))
        r["key"] = (s, sid, vals["name"])
        ex = eq_rows.get((sid, vals["name"]))
        if ex is not None and vals.get("type") is not None:
            vals["type_id"] = r["refs"]["type_id"]
        _compare(r, spec, vals, ex)
        if ex is not None and r["refs"]["type_id"] is not None and int(ex["type_id"]) != r["refs"]["type_id"]:
            r["changes"].append({"field": "type_id", "label": "설비 분류", "current": ex.get("type_name"), "new": vals["type"]})
            r["action"] = CHANGED
        merged = {**(ex or {}), **r["values"]}
        if merged.get("design_life_years") is not None and int(merged["design_life_years"]) <= 0:
            raise db.ValidationError("'내용연수' 는 1년 이상이어야 합니다.")
        return
    eid, pending = _equipment_id(sid, vals.get("equipment"), eq_rows, new_equipment, required=spec.col("설비명").required)
    r["refs"].update(equipment_id=eid, equipment_name=vals.get("equipment"), pending=pending)
    if s == SHEET_PLANS:
        r["key"] = (s, sid, vals["equipment"])
        ex = None if eid is None else _one(db.query_df("SELECT * FROM replacement_plans WHERE equipment_id=?", (eid,), path), "교체계획")
        if ex is not None and ex.get("status") in PROTECTED_PLAN:
            raise db.ValidationError(f"기존 계획 상태가 '{ex['status']}' 라 가져오기로 바꾸지 않습니다")
        _compare(r, spec, vals, ex)
        merged = {**(ex or {}), **r["values"]}
        if merged.get("strategy") is None:
            raise db.ValidationError("새 교체계획에는 '대응 전략' 이 필요합니다.")
        if merged["strategy"] != "유지" and merged.get("planned_year") is None:
            raise db.ValidationError("'계획 연도' 가 필요합니다 (전략이 '유지' 가 아닐 때).")
    elif s == SHEET_OM:
        r["key"] = (s, sid, vals.get("equipment"), vals["year"], vals["category"])
        ex = None
        if not pending:
            q = "SELECT * FROM om_costs WHERE site_id=? AND year=? AND category=? AND " + (
                "equipment_id IS NULL" if eid is None else "equipment_id=?")
            prm = [sid, vals["year"], vals["category"]] + ([] if eid is None else [eid])
            ex = _one(db.query_df(q, prm, path), "유지관리비")
        _compare(r, spec, vals, ex)
    elif s == SHEET_EVENTS:
        if vals["event_date"] > date.today().isoformat():
            raise db.ValidationError("'발생일' 이 오늘 이후입니다.")
        r["key"] = (s, sid, vals["equipment"], vals["event_date"], vals["event_type"])
        ex = None if eid is None else _one(db.query_df(
            "SELECT * FROM asset_events WHERE equipment_id=? AND event_date=? AND event_type=?",
            (eid, vals["event_date"], vals["event_type"]), path), "고장·정지 이력")
        _compare(r, spec, vals, ex)
    elif s == SHEET_READINGS:
        if vals["period_end"] < vals["period_start"]:
            raise db.ValidationError("'기간 종료' 가 시작보다 앞섭니다.")
        r["key"] = (s, sid, vals["equipment"], vals["period_start"], vals["period_end"])
        ex = None if eid is None else _one(db.query_df(
            "SELECT * FROM asset_readings WHERE equipment_id=? AND period_start=? AND period_end=?",
            (eid, vals["period_start"], vals["period_end"]), path), "운영 측정")
        _compare(r, spec, vals, ex)
        merged = {**(ex or {}), **r["values"]}
        if merged.get("energy_use") is not None and not merged.get("energy_unit"):
            raise db.ValidationError("에너지 사용량을 입력하면 '에너지 단위' 도 입력해야 합니다.")
        if merged.get("operating_hours") is not None:
            days = (date.fromisoformat(vals["period_end"]) - date.fromisoformat(vals["period_start"])).days + 1
            if merged["operating_hours"] > days * 24:
                raise db.ValidationError(f"'가동시간' 이 기간({days}일 = {days * 24}h)을 넘습니다.")
    elif s == SHEET_EFFICIENCY:
        r["key"] = (s, sid, vals["equipment"])
        ex = None if eid is None else _one(db.query_df("SELECT * FROM equipment_efficiency WHERE equipment_id=?", (eid,), path),
                                           "효율 데이터")
        _compare(r, spec, vals, ex)
        merged = {**(ex or {}), **r["values"]}
        for f, lab in (("new_efficiency", "신규 설비 효율"), ("unit", "효율 단위")):
            if merged.get(f) is None:
                raise db.ValidationError(f"'{lab}' 은(는) 필수 입력입니다.")
        for f, lab in (("current_efficiency", "기존 효율"), ("new_efficiency", "신규 설비 효율")):
            if merged.get(f) is not None and float(merged[f]) <= 0:
                raise db.ValidationError(f"'{lab}' 은(는) 0보다 커야 합니다.")


# ------------------------------------------------------------------ apply
def apply(prev: dict, filename: str, actor: str | None = None, confirm_changes: bool = False, skip_errors: bool = False,
          content: bytes | None = None, path=None) -> dict:
    rows = prev["rows"]
    errs = [r for r in rows if r["action"] == ERROR]
    if errs and not skip_errors:
        raise ImportError_(f"오류 행이 {len(errs)}개 있어 반영하지 않았습니다. 고쳐서 다시 올리거나 '오류 행 건너뛰기'를 선택하세요.")
    out = {"created": 0, "updated": 0, "unchanged": 0, "skipped_changes": 0, "errors": len(errs), "failed": 0}
    details = [{"sheet": r["sheet"], "row": r["row"], "kind": "오류", "message": "; ".join(r["errors"])} for r in errs]
    for sheet in ORDER:
        for r in (x for x in rows if x["sheet"] == sheet):
            if r["action"] == SAME:
                out["unchanged"] += 1
                continue
            if r["action"] == ERROR:
                continue
            if r["action"] == CHANGED and not confirm_changes:
                out["skipped_changes"] += 1
                continue
            try:
                _write(r, path)
                out["created" if r["action"] == NEW else "updated"] += 1
            except (db.ValidationError, ValueError) as e:
                out["failed"] += 1
                details.append({"sheet": r["sheet"], "row": r["row"], "kind": "실패", "message": str(e)})
    sheets = {}
    for r in rows:
        sheets[r["sheet"]] = sheets.get(r["sheet"], 0) + 1
    out["import_id"] = db.add_data_import(dict(
        filename=filename, file_sha256=hashlib.sha256(content).hexdigest() if content else None, sheets_json=sheets,
        details_json=details, actor=(actor or "").strip() or None, **{k: out[k] for k in
                                                                     ("created", "updated", "unchanged", "skipped_changes",
                                                                      "errors", "failed")}), path)
    out["details"] = details
    return out


def _eid(r, path):
    if r["refs"].get("equipment_id"):
        return r["refs"]["equipment_id"]
    name = r["refs"].get("equipment_name")
    if name is None:
        return None
    df = db.query_df("SELECT id FROM equipment_systems WHERE site_id=? AND name=?", (r["refs"]["site_id"], name), path)
    if df.empty:
        raise db.ValidationError(f"설비를 찾을 수 없습니다: {name}")
    return int(df.id.iloc[0])


def _write(r, path):
    s, v, ex = r["sheet"], dict(r["values"]), r.get("existing") or {}
    base = {k: ex.get(k) for k in ex}
    if s == SHEET_EQUIPMENT:
        d = {**{k: base.get(k) for k in db.EQUIP_KEYS}, **v}
        d["site_id"] = r["refs"]["site_id"]
        d["type_id"] = r["refs"]["type_id"] or base.get("type_id")
        d["is_demo"] = 0
        db.upsert_equipment(d, r["target_id"], path=path)
    elif s == SHEET_PLANS:
        d = {**base, **v, "equipment_id": _eid(r, path)}
        d.pop("id", None)
        db.upsert_replacement_plan(d, path=path)
    elif s == SHEET_OM:
        d = {**base, **v, "site_id": r["refs"]["site_id"], "equipment_id": _eid(r, path), "is_demo": 0}
        db.upsert_om_cost(d, r["target_id"], path=path)
    elif s == SHEET_EVENTS:
        d = {**base, **v, "equipment_id": _eid(r, path), "is_demo": 0}
        db.upsert_asset_event(d, r["target_id"], path=path)
    elif s == SHEET_READINGS:
        d = {**base, **v, "equipment_id": _eid(r, path), "is_demo": 0}
        db.upsert_asset_reading(d, r["target_id"], path=path)
    elif s == SHEET_EFFICIENCY:
        d = {**base, **v, "equipment_id": _eid(r, path)}
        db.upsert_efficiency_spec(d, path=path)

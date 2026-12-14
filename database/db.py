"""SQLite data access layer.

All SQL lives here so the backend can later be swapped for PostgreSQL.
init_db() is idempotent: it creates missing tables and lookup values but
never deletes or overwrites user data.
"""
from __future__ import annotations

import datetime as _dt
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

import config
from database import pg

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _integrity_errors():
    errs = [sqlite3.IntegrityError]
    try:
        errs.append(pg.integrity_error())
    except ImportError:
        pass
    return tuple(errs)


IntegrityError = _integrity_errors()


def backend(path=None) -> str:
    """'postgresql' or 'sqlite' for the given target (None = the app's configured database)."""
    if path is None:
        return "postgresql" if pg.is_url(config.DATABASE_URL) else "sqlite"
    return "postgresql" if pg.is_url(path) else "sqlite"


def _target(path=None):
    if path is None:
        return config.DATABASE_URL if backend() == "postgresql" else Path(config.DB_PATH)
    return path if pg.is_url(path) else Path(path)


def _db_path(path: str | Path | None = None) -> Path:
    return Path(path) if path else Path(config.DB_PATH)


@contextmanager
def get_conn(path: str | Path | None = None):
    t = _target(path)
    if isinstance(t, str):                      # PostgreSQL
        conn = pg.connection(t)
        try:
            yield conn
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        return
    p = t
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: str | Path | None = None) -> None:
    with get_conn(path) as conn:
        conn.executescript(pg.schema_sql() if backend(path) == "postgresql" else SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.executemany("INSERT OR IGNORE INTO industries(name) VALUES (?)",
                         [(n,) for n in config.DEFAULT_INDUSTRIES])
        conn.executemany("INSERT OR IGNORE INTO facility_types(name) VALUES (?)",
                         [(n,) for n in config.DEFAULT_FACILITY_TYPES])
        conn.executemany("INSERT OR IGNORE INTO cost_categories(name, sort_order) VALUES (?, ?)",
                         [(n, (i + 1) * 10) for i, n in enumerate(config.DEFAULT_COST_CATEGORIES)])
        conn.executemany("INSERT OR IGNORE INTO equipment_types(name, is_core, default_unit) VALUES (?, ?, ?)",
                         config.DEFAULT_EQUIPMENT_TYPES)
        _add_missing_columns(conn)


# Columns added to tables after they first shipped. CREATE TABLE IF NOT EXISTS does not add them to a DB made
# by an earlier version, so init_db adds them (nullable, no default → existing rows unchanged).
ADDED_COLUMNS = {"economic_basis": [("energy_escalation_low", "REAL"), ("energy_escalation_high", "REAL")]}


def _columns(conn, table) -> set[str]:
    if isinstance(conn, pg.Connection):
        cur = conn.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() "
                           "AND table_name = ?", (table,))
        return {r[0] for r in cur.fetchall()}
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _add_missing_columns(conn):
    for table, cols in ADDED_COLUMNS.items():
        have = _columns(conn, table)
        for name, typ in cols:
            if name not in have:
                typ = "DOUBLE PRECISION" if (isinstance(conn, pg.Connection) and typ == "REAL") else typ
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")


def query_df(sql: str, params: Iterable[Any] = (), path=None) -> pd.DataFrame:
    with get_conn(path) as conn:
        if isinstance(conn, pg.Connection):
            cur = conn.execute(sql, list(params))
            cols = [d.name for d in cur.description] if cur.description else []
            return pd.DataFrame.from_records([tuple(r) for r in cur.fetchall()], columns=cols)
        return pd.read_sql_query(sql, conn, params=list(params))


def execute(sql: str, params: Iterable[Any] = (), path=None) -> int:
    params = list(params)
    with get_conn(path) as conn:
        w = _write_target(sql) if _AUDIT["on"] else None
        before = _row(conn, w[1], params[-1]) if w and w[2] and w[0] in ("UPDATE", "DELETE") and params else None
        cur = conn.execute(sql, params)
        rid = cur.lastrowid
        if w:
            _audit(conn, w, params, before, rid)
        return rid


# ---------------------------------------------------------------- audit log (Phase 7-3)
# Every INSERT / UPDATE / DELETE that goes through execute() is written to audit_log in the same transaction.
# Statements addressed by "WHERE id=?" record the row before and after; others (upserts keyed by
# site/year, month ...) record their parameters. DEMO loading is not logged (audit_paused). Cascaded
# child deletes are not logged row by row: the parent DELETE row is the record.
import json as _json
import os as _os
import re as _re

_AUDIT = {"on": True}
_NO_AUDIT = {"audit_log", "app_settings", "ai_runs"}
_WRITE_RE = _re.compile(r"^\s*(INSERT|UPDATE|DELETE)\s+(?:OR\s+\w+\s+)?(?:INTO\s+|FROM\s+)?(\w+)", _re.I)


@contextmanager
def audit_paused():
    prev = _AUDIT["on"]
    _AUDIT["on"] = False
    try:
        yield
    finally:
        _AUDIT["on"] = prev


def _write_target(sql: str):
    m = _WRITE_RE.match(sql)
    if not m or m.group(2).lower() in _NO_AUDIT:
        return None
    by_id = bool(_re.search(r"WHERE\s+id\s*=\s*\?\s*$", sql.strip(), _re.I))
    act = m.group(1).upper()
    if act == "INSERT" and _re.search(r"ON\s+CONFLICT", sql, _re.I):
        act = "UPSERT"
    return act, m.group(2), by_id


def _row(conn, table, rid):
    try:
        r = conn.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
    except Exception:
        return None
    return None if r is None else {k: r[k] for k in r.keys()}


def _js(v):
    return None if v is None else _json.dumps(v, ensure_ascii=False, default=str)


def _audit(conn, w, params, before, rid):
    act, table, by_id = w
    row_id, after, p = None, None, None
    if act == "INSERT" and rid:
        row_id, after = rid, _row(conn, table, rid)
    elif by_id and act in ("UPDATE", "DELETE"):
        row_id = params[-1]
        after = _row(conn, table, row_id) if act == "UPDATE" else None
    else:
        p = params
    conn.execute("INSERT INTO audit_log(table_name, row_id, action, before_json, after_json, params_json, actor) "
                 "VALUES (?,?,?,?,?,?,?)",
                 (table, None if row_id is None else str(row_id), act, _js(before), _js(after), _js(p),
                  _os.environ.get("FIC_USER", "app")))


def list_audit_log(table: str | None = None, row_id=None, limit: int = 500, path=None) -> pd.DataFrame:
    sql, prm = "SELECT * FROM audit_log", []
    cond = []
    if table:
        cond.append("table_name=?")
        prm.append(table)
    if row_id is not None:
        cond.append("row_id=?")
        prm.append(str(row_id))
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return query_df(sql + f" ORDER BY id DESC LIMIT {int(limit)}", prm, path)


# ---------------------------------------------------------------- validation
class ValidationError(ValueError):
    pass


def _req(value, label):
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValidationError(f"'{label}' 은(는) 필수 입력입니다.")
    return value.strip() if isinstance(value, str) else value


def _nonneg(value, label):
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"'{label}' 은(는) 숫자여야 합니다.")
    if v < 0:
        raise ValidationError(f"'{label}' 은(는) 음수일 수 없습니다.")
    return v


def _pct(value, label):
    v = _nonneg(value, label)
    if v is not None and v > 100:
        raise ValidationError(f"'{label}' 은(는) 0~100% 범위여야 합니다.")
    return v


def _nan_to_none(d: dict) -> dict:
    return {k: (None if isinstance(v, float) and v != v else v) for k, v in d.items()}


# ------------------------------------------------------------------ lookups
LOOKUPS = {"industries", "facility_types", "cost_categories", "equipment_types"}
def list_lookup(table: str, path=None) -> pd.DataFrame:
    assert table in LOOKUPS
    order = "sort_order, name" if table == "cost_categories" else "name"
    return query_df(f"SELECT * FROM {table} ORDER BY {order}", path=path)


def add_lookup(table: str, name: str, path=None) -> int:
    assert table in LOOKUPS
    name = _req(name, "명칭")
    with get_conn(path) as conn:
        if conn.execute(f"SELECT 1 FROM {table} WHERE lower(name)=lower(?)", (name,)).fetchone():
            raise ValidationError(f"'{name}' 은(는) 이미 등록되어 있습니다.")
        if table == "cost_categories":
            cur = conn.execute("INSERT INTO cost_categories(name, sort_order) VALUES (?, 500)", (name,))
        else:
            cur = conn.execute(f"INSERT INTO {table}(name) VALUES (?)", (name,))
        return cur.lastrowid


# -------------------------------------------------------------------- sites
SITE_FIELDS = ["name", "country", "city", "industry_id", "facility_type_id", "site_area_m2",
               "gfa_m2", "floors", "completion_year", "status", "aging_score",
               "existing_equipment", "utility_capacity", "expansion_plan", "is_demo"]


def _clean_site(d: dict) -> dict:
    d = dict(d)
    d["name"] = _req(d.get("name"), "사업장명")
    d["country"] = _req(d.get("country"), "국가")
    for f, lab in [("site_area_m2", "대지면적"), ("gfa_m2", "연면적")]:
        d[f] = _nonneg(d.get(f), lab)
    fl = _nonneg(d.get("floors"), "층수")
    d["floors"] = int(fl) if fl is not None else None
    y = d.get("completion_year")
    if y not in (None, ""):
        y = int(y)
        if not 1900 <= y <= 2100:
            raise ValidationError("'준공연도' 는 1900~2100 범위여야 합니다.")
    d["completion_year"] = y or None
    a = d.get("aging_score")
    if a not in (None, "") and not 1 <= int(a) <= 5:
        raise ValidationError("'노후도' 는 1~5 범위여야 합니다.")
    d.setdefault("is_demo", 0)
    return {k: d.get(k) for k in SITE_FIELDS}


def create_site(data: dict, path=None) -> int:
    d = _clean_site(data)
    try:
        return execute(f"INSERT INTO sites({','.join(d)}) VALUES ({','.join('?' * len(d))})",
                       d.values(), path)
    except IntegrityError as e:
        raise ValidationError(f"사업장 저장 실패 (중복 또는 무결성 오류): {e}")


def update_site(site_id: int, data: dict, path=None) -> None:
    d = _clean_site(data)
    d.pop("is_demo")  # demo flag is never changed by editing
    sets = ",".join(f"{k}=?" for k in d) + ",updated_at=CURRENT_TIMESTAMP"
    try:
        execute(f"UPDATE sites SET {sets} WHERE id=?", [*d.values(), site_id], path)
    except IntegrityError as e:
        raise ValidationError(f"사업장 수정 실패: {e}")


def delete_site(site_id: int, path=None) -> None:
    with get_conn(path) as conn:
        n = conn.execute("SELECT COUNT(*) FROM projects WHERE site_id=?", (site_id,)).fetchone()[0]
        m = conn.execute("SELECT (SELECT COUNT(*) FROM equipment_systems WHERE site_id=?) + "
                         "(SELECT COUNT(*) FROM utility_reviews WHERE site_id=?)", (site_id, site_id)).fetchone()[0]
        if m and not n:
            raise ValidationError(f"연결된 설비·유틸리티 검토 {m}건이 있어 삭제할 수 없습니다. Engineering Review에서 먼저 정리하세요.")
        if n:
            raise ValidationError(f"연결된 투자 프로젝트 {n}건이 있어 삭제할 수 없습니다. 프로젝트를 먼저 정리하세요.")
        before = _row(conn, "sites", site_id) if _AUDIT["on"] else None
        conn.execute("DELETE FROM sites WHERE id=?", (site_id,))
        if _AUDIT["on"]:
            _audit(conn, ("DELETE", "sites", True), [site_id], before, None)


def list_sites(path=None) -> pd.DataFrame:
    return query_df("""
        SELECT s.*, i.name AS industry, t.name AS facility_type,
               (SELECT COUNT(*) FROM projects p WHERE p.site_id=s.id) AS project_count
        FROM sites s
        LEFT JOIN industries i ON i.id=s.industry_id
        LEFT JOIN facility_types t ON t.id=s.facility_type_id
        ORDER BY s.country, s.name""", path=path)


def get_site(site_id: int, path=None) -> dict | None:
    df = list_sites(path)
    df = df[df.id == site_id]
    return None if df.empty else _nan_to_none(df.iloc[0].to_dict())


# ----------------------------------------------------------------- projects
PROJECT_FIELDS = ["site_id", "name", "investment_type", "purpose", "necessity", "background",
                  "scope", "start_date", "end_date", "approved_budget", "priority",
                  "expected_benefit", "review_status", "contract_amount", "change_amount",
                  "expected_additional", "actual_expenditure", "planned_progress",
                  "actual_progress", "is_demo"]


def _clean_project(data: dict) -> dict:
    d = dict(data)
    if not d.get("site_id"):
        raise ValidationError("'사업장' 을 선택해야 합니다.")
    d["name"] = _req(d.get("name"), "투자사업명")
    d["investment_type"] = _req(d.get("investment_type"), "투자 유형")
    for f, lab in [("approved_budget", "승인예산"), ("contract_amount", "계약금액"),
                   ("expected_additional", "예상 추가비용"), ("actual_expenditure", "집행액")]:
        d[f] = _nonneg(d.get(f), lab)
    ca = d.get("change_amount")
    d["change_amount"] = None if ca in (None, "") else float(ca)
    d["planned_progress"] = _pct(d.get("planned_progress"), "계획 공정률")
    d["actual_progress"] = _pct(d.get("actual_progress"), "실적 공정률")
    s, e = d.get("start_date"), d.get("end_date")
    d["start_date"] = str(s) if s else None
    d["end_date"] = str(e) if e else None
    if d["start_date"] and d["end_date"] and d["end_date"] < d["start_date"]:
        raise ValidationError("계획 준공일이 착수일보다 빠를 수 없습니다.")
    d.setdefault("review_status", "구상")
    d.setdefault("is_demo", 0)
    return {k: d.get(k) for k in PROJECT_FIELDS}


def create_project(data: dict, path=None) -> int:
    d = _clean_project(data)
    try:
        return execute(f"INSERT INTO projects({','.join(d)}) VALUES ({','.join('?' * len(d))})",
                       d.values(), path)
    except IntegrityError as e:
        raise ValidationError(f"프로젝트 저장 실패 (중복 또는 무결성 오류): {e}")


def update_project(project_id: int, data: dict, path=None) -> None:
    d = _clean_project(data)
    d.pop("is_demo")
    sets = ",".join(f"{k}=?" for k in d) + ",updated_at=CURRENT_TIMESTAMP"
    try:
        execute(f"UPDATE projects SET {sets} WHERE id=?", [*d.values(), project_id], path)
    except IntegrityError as e:
        raise ValidationError(f"프로젝트 수정 실패: {e}")


def delete_project(project_id: int, path=None) -> None:
    execute("DELETE FROM projects WHERE id=?", (project_id,), path)  # cascades CAPEX/alternatives


def list_projects(path=None, site_id: int | None = None) -> pd.DataFrame:
    sql = """
        SELECT p.*, s.name AS site_name, s.country, s.gfa_m2,
               COALESCE((SELECT SUM(amount) FROM capex_items c WHERE c.project_id=p.id),0) AS capex_total
        FROM projects p JOIN sites s ON s.id=p.site_id"""
    params: list = []
    if site_id:
        sql += " WHERE p.site_id=?"
        params.append(site_id)
    return query_df(sql + " ORDER BY p.priority, p.name", params, path)


def get_project(project_id: int, path=None) -> dict | None:
    df = list_projects(path)
    df = df[df.id == project_id]
    return None if df.empty else _nan_to_none(df.iloc[0].to_dict())


# -------------------------------------------------------------------- capex
def add_capex_item(project_id: int, category_id: int, amount, description="", basis="", path=None) -> int:
    amt = _nonneg(amount, "금액")
    if amt is None:
        raise ValidationError("'금액' 은(는) 필수 입력입니다.")
    if not category_id:
        raise ValidationError("'공종/항목' 을 선택해야 합니다.")
    return execute("INSERT INTO capex_items(project_id, category_id, description, amount, basis) VALUES (?,?,?,?,?)",
                   (project_id, category_id, description, amt, basis), path)


def update_capex_item(item_id: int, amount, description="", basis="", path=None) -> None:
    amt = _nonneg(amount, "금액")
    if amt is None:
        raise ValidationError("'금액' 은(는) 필수 입력입니다.")
    execute("UPDATE capex_items SET amount=?, description=?, basis=? WHERE id=?",
            (amt, description, basis, item_id), path)


def delete_capex_item(item_id: int, path=None) -> None:
    execute("DELETE FROM capex_items WHERE id=?", (item_id,), path)


def list_capex_items(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT c.*, k.name AS category, k.sort_order FROM capex_items c
             JOIN cost_categories k ON k.id=c.category_id"""
    params = []
    if project_id:
        sql += " WHERE c.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY k.sort_order, c.id", params, path)


# ------------------------------------------------------------- alternatives
ALT_FIELDS = ["project_id", "label", "description", "initial_capex", "annual_energy_cost",
              "annual_maintenance_cost", "annual_other_opex", "annual_benefit", "duration_months",
              "production_impact", "operational_stability", "expandability", "notes"]


def _clean_alt(data: dict) -> dict:
    d = dict(data)
    d["label"] = _req(d.get("label"), "대안명")
    if d.get("annual_other_opex") in (None, ""):
        d["annual_other_opex"] = 0.0          # optional field
    for f, lab in [("initial_capex", "초기 투자비"), ("annual_energy_cost", "연간 에너지비"),
                   ("annual_maintenance_cost", "연간 유지관리비"), ("annual_other_opex", "기타 운영비"),
                   ("annual_benefit", "연간 기대효과")]:
        v = _nonneg(d.get(f), lab)
        if v is None:
            raise ValidationError(f"'{lab}' 은(는) 필수 입력입니다 (없으면 0 입력).")
        d[f] = v
    for f, lab in [("production_impact", "생산중단 영향"), ("operational_stability", "운영 안정성"),
                   ("expandability", "확장성")]:
        v = int(d.get(f) or 0)
        if not 1 <= v <= 5:
            raise ValidationError(f"'{lab}' 은(는) 1~5 점수여야 합니다.")
        d[f] = v
    return {k: d.get(k) for k in ALT_FIELDS}


def upsert_alternative(data: dict, alt_id: int | None = None, path=None) -> int:
    d = _clean_alt(data)
    try:
        if alt_id:
            sets = ",".join(f"{k}=?" for k in d)
            execute(f"UPDATE investment_alternatives SET {sets} WHERE id=?", [*d.values(), alt_id], path)
            return alt_id
        return execute(f"INSERT INTO investment_alternatives({','.join(d)}) VALUES ({','.join('?' * len(d))})",
                       d.values(), path)
    except IntegrityError as e:
        raise ValidationError(f"대안 저장 실패 (동일 대안명 중복 등): {e}")


def delete_alternative(alt_id: int, path=None) -> None:
    execute("DELETE FROM investment_alternatives WHERE id=?", (alt_id,), path)


def list_alternatives(project_id: int, path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM investment_alternatives WHERE project_id=? ORDER BY label",
                    (project_id,), path)


# ---------------------------------------------------------- dashboard feeds
def list_risks(path=None) -> pd.DataFrame:
    return query_df("""SELECT r.*, p.name AS project_name, s.name AS site_name
                       FROM risks r JOIN projects p ON p.id=r.project_id JOIN sites s ON s.id=p.site_id""",
                    path=path)


def list_monthly_expenditures(path=None) -> pd.DataFrame:
    return query_df("""SELECT m.*, p.name AS project_name FROM monthly_expenditures m
                       JOIN projects p ON p.id=m.project_id ORDER BY m.month""", path=path)


def list_energy_costs(path=None) -> pd.DataFrame:
    return query_df("""SELECT e.*, s.name AS site_name FROM energy_costs e
                       JOIN sites s ON s.id=e.site_id ORDER BY e.year""", path=path)


def has_demo_data(path=None) -> bool:
    with get_conn(path) as conn:
        return bool(conn.execute("SELECT 1 FROM sites WHERE is_demo=1 LIMIT 1").fetchone())


def delete_demo_data(path=None) -> None:
    with get_conn(path) as conn:
        conn.execute("DELETE FROM fx_rates WHERE is_demo=1")
        conn.execute("DELETE FROM economic_basis WHERE is_demo=1")
        conn.execute("DELETE FROM asset_events WHERE is_demo=1")
        conn.execute("DELETE FROM asset_readings WHERE is_demo=1")
        for t in ("lcc_studies", "design_reviews", "utility_reviews", "om_costs", "energy_usage", "equipment_systems"):
            conn.execute(f"DELETE FROM {t} WHERE is_demo=1")
        conn.execute("DELETE FROM projects WHERE is_demo=1")
        conn.execute("DELETE FROM sites WHERE is_demo=1 AND id NOT IN (SELECT site_id FROM projects)")


# =========================================================== Phase 2: Engineering
def _int15(v, label, required=True):
    if v in (None, ""):
        if required:
            raise ValidationError(f"'{label}' 은(는) 필수 입력입니다.")
        return None
    v = int(v)
    if not 1 <= v <= 5:
        raise ValidationError(f"'{label}' 은(는) 1~5 범위여야 합니다.")
    return v


def _insert_or_update(table, d, row_id, path):
    try:
        if row_id:
            execute(f"UPDATE {table} SET {','.join(f'{k}=?' for k in d)} WHERE id=?", [*d.values(), row_id], path)
            return row_id
        return execute(f"INSERT INTO {table}({','.join(d)}) VALUES ({','.join('?' * len(d))})", d.values(), path)
    except IntegrityError as e:
        raise ValidationError(f"저장 실패 (중복 또는 무결성 오류): {e}")


def upsert_utility_review(data: dict, review_id: int | None = None, path=None) -> int:
    from services.utility_calculator import UTILITIES, UNIT_TO_DIM
    d = dict(data)
    if not d.get("site_id"):
        raise ValidationError("'사업장' 을 선택해야 합니다.")
    d["utility"] = _req(d.get("utility"), "유틸리티")
    d["unit"] = _req(d.get("unit"), "단위")
    if d["unit"] not in UNIT_TO_DIM:
        raise ValidationError(f"지원하지 않는 단위입니다: {d['unit']}")
    if d["utility"] in UTILITIES and d["unit"] not in UTILITIES[d["utility"]][0]:
        raise ValidationError(f"'{d['utility']}' 에 '{d['unit']}' 단위는 사용할 수 없습니다 (단위 불일치).")
    d["existing_capacity"] = _nonneg(d.get("existing_capacity"), "기존 공급능력")
    d["existing_load"] = _nonneg(d.get("existing_load"), "기존 사용량") or 0.0
    df = d.get("diversity_factor", 1.0)
    if df in (None, "") or not 0 < float(df) <= 1:
        raise ValidationError("'동시사용률' 은 0 초과 1 이하여야 합니다.")
    d["diversity_factor"] = float(df)
    d["design_margin_pct"] = _pct(d.get("design_margin_pct", 0), "설계 여유율") or 0.0
    d["reserve_target_pct"] = _pct(d.get("reserve_target_pct", 10), "목표 예비율") or 0.0
    pf = d.get("power_factor")
    if pf in (None, "", 0):
        d["power_factor"] = None
    else:
        if UNIT_TO_DIM[d["unit"]] != "power":
            raise ValidationError("역률은 전력(kW/MW) 검토에만 입력합니다.")
        if not 0 < float(pf) <= 1:
            raise ValidationError("'역률' 은 0 초과 1 이하여야 합니다.")
        d["power_factor"] = float(pf)
    d["supply_stability"] = _int15(d.get("supply_stability"), "공급 안정성", required=False)
    d.setdefault("is_demo", 0)
    keys = ["site_id", "project_id", "utility", "unit", "existing_capacity", "existing_load", "diversity_factor",
            "design_margin_pct", "reserve_target_pct", "power_factor", "supply_stability", "notes", "is_demo"]
    d = {k: d.get(k) for k in keys}
    if review_id:
        d.pop("is_demo")
    return _insert_or_update("utility_reviews", d, review_id, path)


def delete_utility_review(review_id: int, path=None):
    execute("DELETE FROM utility_reviews WHERE id=?", (review_id,), path)


def list_utility_reviews(site_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT u.*, s.name AS site_name, p.name AS project_name FROM utility_reviews u
             JOIN sites s ON s.id=u.site_id LEFT JOIN projects p ON p.id=u.project_id"""
    params = []
    if site_id:
        sql += " WHERE u.site_id=?"
        params.append(site_id)
    return query_df(sql + " ORDER BY s.name, u.utility", params, path)


def add_utility_load(review_id: int, name, quantity, unit_load, group="", source="", path=None) -> int:
    name = _req(name, "부하명")
    q = _nonneg(quantity, "수량")
    u = _nonneg(unit_load, "단위부하")
    if q is None or u is None:
        raise ValidationError("'수량'과 '단위부하' 는 필수 입력입니다.")
    return execute("INSERT INTO utility_loads(review_id,name,load_group,quantity,unit_load,source) VALUES (?,?,?,?,?,?)",
                   (review_id, name, group, q, u, source), path)


def update_utility_load(load_id: int, name, quantity, unit_load, group="", source="", path=None):
    name = _req(name, "부하명")
    q, u = _nonneg(quantity, "수량"), _nonneg(unit_load, "단위부하")
    if q is None or u is None:
        raise ValidationError("'수량'과 '단위부하' 는 필수 입력입니다.")
    execute("UPDATE utility_loads SET name=?, load_group=?, quantity=?, unit_load=?, source=? WHERE id=?",
            (name, group, q, u, source, load_id), path)


def delete_utility_load(load_id: int, path=None):
    execute("DELETE FROM utility_loads WHERE id=?", (load_id,), path)


def list_utility_loads(review_id: int, path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM utility_loads WHERE review_id=? ORDER BY id", (review_id,), path)


EQUIP_KEYS = ["site_id", "type_id", "name", "current_status", "capacity_unit", "existing_capacity",
              "required_capacity", "install_year", "design_life_years", "condition_score", "capex_estimate",
              "annual_energy_cost", "annual_maintenance_cost", "replacement_cost", "expected_savings", "notes", "is_demo"]


def upsert_equipment(data: dict, equip_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("site_id"):
        raise ValidationError("'사업장' 을 선택해야 합니다.")
    if not d.get("type_id"):
        raise ValidationError("'설비 분류' 를 선택해야 합니다.")
    d["name"] = _req(d.get("name"), "설비명")
    d["capacity_unit"] = _req(d.get("capacity_unit"), "용량 단위")
    for f, lab in [("existing_capacity", "기존 용량"), ("required_capacity", "필요 용량"), ("capex_estimate", "초기 투자비"),
                   ("annual_energy_cost", "연간 에너지비"), ("annual_maintenance_cost", "연간 유지관리비"),
                   ("replacement_cost", "예상 교체비"), ("expected_savings", "예상 절감액")]:
        d[f] = _nonneg(d.get(f), lab)
    y = d.get("install_year")
    if y not in (None, ""):
        y = int(y)
        cy = _dt.date.today().year
        if not 1950 <= y <= cy:
            raise ValidationError(f"'설치연도' 는 1950~{cy}년 범위여야 합니다 (입력값 {y}). "
                                  "현재 연도보다 늦은 설치연도는 저장할 수 없습니다.")
    d["install_year"] = y or None
    life = d.get("design_life_years")
    d["design_life_years"] = int(life) if life not in (None, "", 0) else None
    if d["design_life_years"] is not None and d["design_life_years"] <= 0:
        raise ValidationError("'내용연수' 는 1년 이상이어야 합니다.")
    d["condition_score"] = _int15(d.get("condition_score"), "설비 상태", required=False)
    d.setdefault("is_demo", 0)
    d = {k: d.get(k) for k in EQUIP_KEYS}
    if equip_id:
        d.pop("is_demo")
    return _insert_or_update("equipment_systems", d, equip_id, path)


def delete_equipment(equip_id: int, path=None):
    execute("DELETE FROM equipment_systems WHERE id=?", (equip_id,), path)


def list_equipment(site_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT e.*, t.name AS type_name, t.is_core, s.name AS site_name FROM equipment_systems e
             JOIN equipment_types t ON t.id=e.type_id JOIN sites s ON s.id=e.site_id"""
    params = []
    if site_id:
        sql += " WHERE e.site_id=?"
        params.append(site_id)
    return query_df(sql + " ORDER BY t.is_core DESC, t.name, e.name", params, path)


VERDICTS = ["적정", "조건부 적정", "보완 필요", "재검토 필요"]


def upsert_design_review(data: dict, review_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["title"] = _req(d.get("title"), "검토 건명")
    if d.get("verdict") in ("", "미판정"):
        d["verdict"] = None
    if d.get("verdict") and d["verdict"] not in VERDICTS:
        raise ValidationError("검토 결과는 적정/조건부 적정/보완 필요/재검토 필요 중 하나여야 합니다.")
    if d.get("verdict") and d["verdict"] != "적정" and not (d.get("requests") or "").strip():
        raise ValidationError("'적정' 이외의 판정에는 보완 요청사항을 기록해야 합니다.")
    if d.get("verdict") and not (d.get("rationale") or "").strip():
        raise ValidationError("판정 시 판단 근거를 기록해야 합니다.")
    d["review_date"] = str(d["review_date"]) if d.get("review_date") else None
    d.setdefault("is_demo", 0)
    keys = ["project_id", "title", "submitted_by", "reviewer", "review_date", "verdict", "selected_option",
            "rationale", "requests", "is_demo"]
    d = {k: d.get(k) for k in keys}
    if review_id:
        d.pop("is_demo")
    return _insert_or_update("design_reviews", d, review_id, path)


def delete_design_review(review_id: int, path=None):
    execute("DELETE FROM design_reviews WHERE id=?", (review_id,), path)


def list_design_reviews(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT r.*, p.name AS project_name, s.name AS site_name, s.id AS site_id FROM design_reviews r
             JOIN projects p ON p.id=r.project_id JOIN sites s ON s.id=p.site_id"""
    params = []
    if project_id:
        sql += " WHERE r.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY r.id", params, path)


OPTION_SCORES = ["s_capacity", "s_configuration", "s_efficiency", "s_maintainability", "s_supply_stability",
                 "s_expandability", "s_operational_risk"]


def upsert_design_option(data: dict, option_id: int | None = None, path=None) -> int:
    d = dict(data)
    d["label"] = _req(d.get("label"), "대안명")
    d["capex"] = _nonneg(d.get("capex"), "초기 투자비")
    if d["capex"] is None:
        raise ValidationError("'초기 투자비' 는 필수 입력입니다.")
    for f, lab in [("design_capacity", "설계 용량"), ("annual_energy_cost", "연간 에너지비"),
                   ("annual_maintenance_cost", "연간 유지관리비")]:
        d[f] = _nonneg(d.get(f), lab)
    d["annual_energy_cost"] = d["annual_energy_cost"] or 0.0
    d["annual_maintenance_cost"] = d["annual_maintenance_cost"] or 0.0
    for k in OPTION_SCORES:
        d[k] = _int15(d.get(k), k)
    keys = ["review_id", "label", "description", "design_capacity", "capacity_unit", "capex",
            "annual_energy_cost", "annual_maintenance_cost", *OPTION_SCORES]
    return _insert_or_update("design_options", {k: d.get(k) for k in keys}, option_id, path)


def delete_design_option(option_id: int, path=None):
    execute("DELETE FROM design_options WHERE id=?", (option_id,), path)


def list_design_options(review_id: int, path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM design_options WHERE review_id=? ORDER BY label", (review_id,), path)


# =========================================================== Phase 3: LCC
LCC_SCORES = ["s_supply_stability", "s_production_risk", "s_maintainability", "s_availability",
              "s_expandability", "s_operational_risk"]
LCC_KINDS = ["기존 설비 유지", "동일 성능 신규 교체", "고효율 설비 교체", "시스템 개선", "기타"]


def upsert_lcc_study(data: dict, study_id: int | None = None, path=None) -> int:
    d = dict(data)
    d["title"] = _req(d.get("title"), "분석 건명")
    if not d.get("site_id"):
        raise ValidationError("'사업장' 을 선택해야 합니다.")
    y = d.get("analysis_years")
    if y in (None, "") or not 1 <= int(y) <= 60:
        raise ValidationError("'분석기간' 은 1~60년이어야 합니다.")
    d["analysis_years"] = int(y)
    for f, lab in [("discount_rate", "할인율"), ("inflation_rate", "물가상승률"),
                   ("energy_escalation", "에너지 단가 상승률"), ("maintenance_escalation", "유지관리비 상승률")]:
        v = d.get(f, 0)
        if v in (None, ""):
            raise ValidationError(f"'{lab}' 은(는) 필수 입력입니다.")
        v = float(v)
        if not -0.5 < v < 1:
            raise ValidationError(f"'{lab}' 은(는) -50%~100% 범위의 소수(예: 0.05)여야 합니다.")
        d[f] = v
    if d["discount_rate"] < 0:
        raise ValidationError("'할인율' 은 음수일 수 없습니다.")
    if d.get("basis", "nominal") not in ("nominal", "real"):
        raise ValidationError("기준은 nominal 또는 real 이어야 합니다.")
    d.setdefault("basis", "nominal")
    d.setdefault("is_demo", 0)
    keys = ["title", "site_id", "project_id", "equipment_id", "analysis_years", "discount_rate", "inflation_rate",
            "energy_escalation", "maintenance_escalation", "basis", "baseline_label", "notes", "is_demo"]
    d = {k: d.get(k) for k in keys}
    if study_id:
        d.pop("is_demo")
    return _insert_or_update("lcc_studies", d, study_id, path)


def delete_lcc_study(study_id: int, path=None):
    execute("DELETE FROM lcc_studies WHERE id=?", (study_id,), path)


def list_lcc_studies(site_id: int | None = None, project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT l.*, s.name AS site_name, p.name AS project_name, e.name AS equipment_name,
                    (SELECT COUNT(*) FROM lcc_alternatives a WHERE a.study_id=l.id) AS alt_count
             FROM lcc_studies l JOIN sites s ON s.id=l.site_id
             LEFT JOIN projects p ON p.id=l.project_id LEFT JOIN equipment_systems e ON e.id=l.equipment_id"""
    cond, params = [], []
    if site_id:
        cond.append("l.site_id=?")
        params.append(site_id)
    if project_id:
        cond.append("l.project_id=?")
        params.append(project_id)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return query_df(sql + " ORDER BY l.id", params, path)


def upsert_lcc_alternative(data: dict, alt_id: int | None = None, path=None) -> int:
    d = dict(data)
    d["label"] = _req(d.get("label"), "대안명")
    for f, lab in [("initial_capex", "초기 투자비"), ("energy_use", "연간 에너지 사용량"), ("energy_price", "에너지 단가"),
                   ("annual_maintenance", "연간 유지관리비")]:
        v = _nonneg(d.get(f), lab)
        if v is None:
            raise ValidationError(f"'{lab}' 은(는) 필수 입력입니다 (없으면 0).")
        d[f] = v
    for f, lab in [("replacement_cost", "교체비"), ("residual_value", "잔존가치"), ("annual_other_benefit", "기타 연간 편익")]:
        d[f] = _nonneg(d.get(f), lab) or 0.0
    ri = d.get("replacement_interval")
    d["replacement_interval"] = int(ri) if ri not in (None, "", 0) else None
    if d["replacement_cost"] > 0 and not d["replacement_interval"]:
        raise ValidationError("교체비가 있으면 '교체 주기(년)' 를 입력해야 합니다.")
    for k in LCC_SCORES:
        d[k] = _int15(d.get(k), k, required=False)
    d["energy_unit"] = d.get("energy_unit") or "kWh"
    keys = ["study_id", "label", "kind", "initial_capex", "energy_use", "energy_unit", "energy_price", "annual_maintenance",
            "replacement_cost", "replacement_interval", "residual_value", "annual_other_benefit", *LCC_SCORES]
    return _insert_or_update("lcc_alternatives", {k: d.get(k) for k in keys}, alt_id, path)


def delete_lcc_alternative(alt_id: int, path=None):
    execute("DELETE FROM lcc_alternatives WHERE id=?", (alt_id,), path)


def list_lcc_alternatives(study_id: int, path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM lcc_alternatives WHERE study_id=? ORDER BY label", (study_id,), path)


# =========================================================== Phase 4: Project Management
PROCUREMENT_METHODS = ["일반경쟁", "제한경쟁", "지명경쟁", "수의계약", "기타"]
CONTRACT_STATUSES = ["발주 준비", "입찰 진행", "계약 체결", "이행중", "준공·정산", "해지"]
CO_REASONS = ["설계변경", "발주자 요청", "현장 여건", "법규·인허가", "물가변동", "기타"]
CO_STATUSES = ["요청", "검토중", "승인", "반려"]
DECISION_CATEGORIES = ["투자 승인", "설계변경", "계약", "일정", "예산", "기타"]
DECISION_STATUSES = ["대기", "승인", "조건부 승인", "반려", "보류"]
RISK_STATUSES = ["Open", "Monitoring", "Closed"]


def _date(v, label):
    if v in (None, "") or (isinstance(v, float) and v != v):
        return None
    s = str(v)[:10]
    try:
        from datetime import date as _d
        _d.fromisoformat(s)
    except ValueError:
        raise ValidationError(f"'{label}' 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).")
    return s


def _month(v, label="월"):
    s = _req(v, label)
    import re
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(s)):
        raise ValidationError(f"'{label}' 은(는) YYYY-MM 형식이어야 합니다.")
    return str(s)


def _choice(v, options, label):
    if v not in options:
        raise ValidationError(f"'{label}' 값이 올바르지 않습니다: {v}")
    return v


# ---- contracts
def upsert_contract(data: dict, contract_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["title"] = _req(d.get("title"), "계약명")
    for f, lab in [("estimated_price", "예정가격"), ("contract_amount", "계약금액")]:
        d[f] = _nonneg(d.get(f), lab)
    bc = d.get("bidder_count")
    d["bidder_count"] = None if bc in (None, "") else int(bc)
    if d["bidder_count"] is not None and d["bidder_count"] < 0:
        raise ValidationError("'입찰 참여사 수' 는 음수일 수 없습니다.")
    d["status"] = _choice(d.get("status") or "발주 준비", CONTRACT_STATUSES, "계약 상태")
    if d.get("procurement_method"):
        _choice(d["procurement_method"], PROCUREMENT_METHODS, "발주 방식")
    for f, lab in [("award_date", "계약일"), ("start_date", "착수일"), ("end_date", "완료일")]:
        d[f] = _date(d.get(f), lab)
    if d["start_date"] and d["end_date"] and d["end_date"] < d["start_date"]:
        raise ValidationError("계약 완료일이 착수일보다 빠를 수 없습니다.")
    if d["status"] in ("계약 체결", "이행중", "준공·정산") and d["contract_amount"] is None:
        raise ValidationError("계약 체결 이후 상태에서는 '계약금액' 이 필요합니다.")
    keys = ["project_id", "title", "package", "contractor", "procurement_method", "bidder_count", "estimated_price",
            "contract_amount", "award_date", "start_date", "end_date", "status", "notes"]
    return _insert_or_update("contracts", {k: d.get(k) for k in keys}, contract_id, path)


def delete_contract(contract_id: int, path=None):
    execute("DELETE FROM contracts WHERE id=?", (contract_id,), path)


def list_contracts(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT c.*, p.name AS project_name FROM contracts c JOIN projects p ON p.id=c.project_id"
    params = []
    if project_id:
        sql += " WHERE c.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY c.project_id, c.id", params, path)


# ---- change orders
def upsert_change_order(data: dict, co_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["title"] = _req(d.get("title"), "변경 건명")
    d["reason"] = _choice(d.get("reason"), CO_REASONS, "변경 사유")
    a = d.get("amount")
    if a in (None, "") or (isinstance(a, float) and a != a):
        raise ValidationError("'증감액' 은(는) 필수 입력입니다 (감액은 음수, 금액 영향 없으면 0).")
    d["amount"] = float(a)
    d["schedule_days"] = int(d.get("schedule_days") or 0)
    d["status"] = _choice(d.get("status") or "요청", CO_STATUSES, "변경 상태")
    d["requested_date"] = _date(d.get("requested_date"), "요청일")
    d["decided_date"] = _date(d.get("decided_date"), "결정일")
    if d["status"] in ("승인", "반려"):
        if not d["decided_date"]:
            raise ValidationError("승인·반려 시 '결정일' 을 입력해야 합니다.")
        if not (d.get("rationale") or "").strip():
            raise ValidationError("승인·반려 시 '결정 근거' 를 입력해야 합니다.")
    keys = ["project_id", "contract_id", "title", "reason", "amount", "schedule_days", "status",
            "requested_date", "decided_date", "rationale"]
    return _insert_or_update("change_orders", {k: d.get(k) for k in keys}, co_id, path)


def delete_change_order(co_id: int, path=None):
    execute("DELETE FROM change_orders WHERE id=?", (co_id,), path)


def list_change_orders(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT o.*, p.name AS project_name, c.title AS contract_title FROM change_orders o
             JOIN projects p ON p.id=o.project_id LEFT JOIN contracts c ON c.id=o.contract_id"""
    params = []
    if project_id:
        sql += " WHERE o.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY o.project_id, o.id", params, path)


# ---- milestones
def upsert_milestone(data: dict, ms_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["name"] = _req(d.get("name"), "마일스톤명")
    d["planned_date"] = _date(_req(d.get("planned_date"), "계획일"), "계획일")
    d["forecast_date"] = _date(d.get("forecast_date"), "예상일")
    d["actual_date"] = _date(d.get("actual_date"), "실적일")
    keys = ["project_id", "name", "gate", "planned_date", "forecast_date", "actual_date", "notes"]
    return _insert_or_update("milestones", {k: d.get(k) for k in keys}, ms_id, path)


def delete_milestone(ms_id: int, path=None):
    execute("DELETE FROM milestones WHERE id=?", (ms_id,), path)


def list_milestones(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT m.*, p.name AS project_name FROM milestones m JOIN projects p ON p.id=m.project_id"
    params = []
    if project_id:
        sql += " WHERE m.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY m.project_id, m.planned_date", params, path)


# ---- monthly plan / actual (집행 계획·실적)
def set_monthly_plan(project_id: int, month, amount, path=None) -> None:
    m, a = _month(month, "계획 월"), _nonneg(amount, "계획 금액")
    if a is None:
        raise ValidationError("'계획 금액' 은(는) 필수 입력입니다.")
    execute("""INSERT INTO monthly_plans(project_id, month, planned_amount) VALUES (?,?,?)
               ON CONFLICT(project_id, month) DO UPDATE SET planned_amount=excluded.planned_amount""",
            (project_id, m, a), path)


def delete_monthly_plan(project_id: int, month, path=None):
    execute("DELETE FROM monthly_plans WHERE project_id=? AND month=?", (project_id, month), path)


def list_monthly_plans(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT mp.*, p.name AS project_name FROM monthly_plans mp JOIN projects p ON p.id=mp.project_id"
    params = []
    if project_id:
        sql += " WHERE mp.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY mp.month", params, path)


def set_monthly_actual(project_id: int, month, amount, path=None) -> None:
    m, a = _month(month, "집행 월"), _nonneg(amount, "집행 금액")
    if a is None:
        raise ValidationError("'집행 금액' 은(는) 필수 입력입니다.")
    execute("""INSERT INTO monthly_expenditures(project_id, month, amount) VALUES (?,?,?)
               ON CONFLICT(project_id, month) DO UPDATE SET amount=excluded.amount""", (project_id, m, a), path)


def delete_monthly_actual(project_id: int, month, path=None):
    execute("DELETE FROM monthly_expenditures WHERE project_id=? AND month=?", (project_id, month), path)


# ---- risks (CRUD; table from Phase 1)
def upsert_risk(data: dict, risk_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["category"] = _req(d.get("category"), "리스크 분류")
    d["title"] = _req(d.get("title"), "리스크 내용")
    d["likelihood"] = _int15(d.get("likelihood"), "발생 가능성")
    d["impact"] = _int15(d.get("impact"), "영향도")
    d["status"] = _choice(d.get("status") or "Open", RISK_STATUSES, "리스크 상태")
    keys = ["project_id", "category", "title", "likelihood", "impact", "mitigation", "owner", "status"]
    return _insert_or_update("risks", {k: d.get(k) for k in keys}, risk_id, path)


def delete_risk(risk_id: int, path=None):
    execute("DELETE FROM risks WHERE id=?", (risk_id,), path)


# ---- decisions
def upsert_decision(data: dict, decision_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["title"] = _req(d.get("title"), "의사결정 안건")
    d["status"] = _choice(d.get("status") or "대기", DECISION_STATUSES, "의사결정 상태")
    if d.get("category"):
        _choice(d["category"], DECISION_CATEGORIES, "안건 분류")
    d["due_date"] = _date(d.get("due_date"), "결정 기한")
    d["decided_date"] = _date(d.get("decided_date"), "결정일")
    if d["status"] not in ("대기", "보류") and (not d["decided_date"] or not (d.get("decision") or "").strip()):
        raise ValidationError("결정 완료 시 '결정일' 과 '결정 내용' 을 입력해야 합니다.")
    keys = ["project_id", "title", "category", "requested_by", "due_date", "status", "decided_date", "decision"]
    return _insert_or_update("decisions", {k: d.get(k) for k in keys}, decision_id, path)


def delete_decision(decision_id: int, path=None):
    execute("DELETE FROM decisions WHERE id=?", (decision_id,), path)


def list_decisions(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT d.*, p.name AS project_name, s.name AS site_name, p.is_demo FROM decisions d
             JOIN projects p ON p.id=d.project_id JOIN sites s ON s.id=p.site_id"""
    params = []
    if project_id:
        sql += " WHERE d.project_id=?"
        params.append(project_id)
    return query_df(sql + " ORDER BY (d.status='대기') DESC, d.due_date", params, path)


def sync_project_controls(project_id: int, contract_amount=None, change_amount=None, path=None) -> None:
    """Explicit, user-triggered update of project-level control fields from detail registers."""
    sets, params = [], []
    if contract_amount is not None:
        sets.append("contract_amount=?")
        params.append(_nonneg(contract_amount, "계약금액"))
    if change_amount is not None:
        sets.append("change_amount=?")
        params.append(float(change_amount))
    if sets:
        execute(f"UPDATE projects SET {','.join(sets)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", [*params, project_id], path)


def update_project_progress(project_id: int, planned_progress, actual_progress, expected_additional=None, path=None) -> None:
    pp, ap = _pct(planned_progress, "계획 공정률"), _pct(actual_progress, "실적 공정률")
    ea = _nonneg(expected_additional, "예상 추가비용")
    execute("""UPDATE projects SET planned_progress=?, actual_progress=?, expected_additional=?,
               updated_at=CURRENT_TIMESTAMP WHERE id=?""", (pp, ap, ea, project_id), path)


# =========================================================== Phase 5: Facility Lifecycle
OM_CATEGORIES = ["예방정비", "사후정비(고장)", "외주 유지관리", "운영 인건비", "법정 점검", "기타"]
REPLACEMENT_STRATEGIES = ["교체", "성능 개량", "수명 연장(정비)", "유지"]
PLAN_STATUSES = ["계획", "예산 반영", "투자사업 전환", "완료", "보류"]


def _year(v, label="연도", required=True):
    if v in (None, "") or (isinstance(v, float) and v != v):
        if required:
            raise ValidationError(f"'{label}' 은(는) 필수 입력입니다.")
        return None
    y = int(v)
    if not 1950 <= y <= 2100:
        raise ValidationError(f"'{label}' 은(는) 1950~2100 범위여야 합니다.")
    return y


def upsert_om_cost(data: dict, om_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("site_id"):
        raise ValidationError("'사업장' 을 선택해야 합니다.")
    d["year"] = _year(d.get("year"))
    d["category"] = _choice(d.get("category"), OM_CATEGORIES, "비용 분류")
    a = _nonneg(d.get("amount"), "금액")
    if a is None:
        raise ValidationError("'금액' 은(는) 필수 입력입니다.")
    d["amount"] = a
    if d.get("equipment_id"):
        eq = query_df("SELECT site_id FROM equipment_systems WHERE id=?", (d["equipment_id"],), path)
        if eq.empty or int(eq.site_id[0]) != int(d["site_id"]):
            raise ValidationError("선택한 설비가 해당 사업장에 속하지 않습니다.")
    d.setdefault("is_demo", 0)
    keys = ["site_id", "equipment_id", "year", "category", "amount", "notes", "is_demo"]
    d = {k: d.get(k) for k in keys}
    if om_id:
        d.pop("is_demo")
    return _insert_or_update("om_costs", d, om_id, path)


def delete_om_cost(om_id: int, path=None):
    execute("DELETE FROM om_costs WHERE id=?", (om_id,), path)


def list_om_costs(site_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT o.*, s.name AS site_name, e.name AS equipment_name FROM om_costs o
             JOIN sites s ON s.id=o.site_id LEFT JOIN equipment_systems e ON e.id=o.equipment_id"""
    params = []
    if site_id:
        sql += " WHERE o.site_id=?"
        params.append(site_id)
    return query_df(sql + " ORDER BY o.year, s.name", params, path)


def upsert_energy_usage(data: dict, path=None) -> None:
    d = dict(data)
    if not d.get("site_id"):
        raise ValidationError("'사업장' 을 선택해야 합니다.")
    y = _year(d.get("year"))
    vals = [_nonneg(d.get(f), lab) for f, lab in [("electricity_mwh", "전력 사용량"), ("lng_mwh", "LNG 사용량"), ("water_m3", "용수 사용량")]]
    if all(v is None for v in vals):
        raise ValidationError("사용량을 하나 이상 입력해야 합니다.")
    execute("""INSERT INTO energy_usage(site_id, year, electricity_mwh, lng_mwh, water_m3, is_demo) VALUES (?,?,?,?,?,?)
               ON CONFLICT(site_id, year) DO UPDATE SET electricity_mwh=excluded.electricity_mwh,
               lng_mwh=excluded.lng_mwh, water_m3=excluded.water_m3""", (d["site_id"], y, *vals, int(d.get("is_demo") or 0)), path)


def upsert_energy_cost(site_id: int, year, electricity, lng, water, path=None) -> None:
    y = _year(year)
    v = [_nonneg(x, lab) or 0.0 for x, lab in [(electricity, "전력 비용"), (lng, "LNG 비용"), (water, "용수 비용")]]
    execute("""INSERT INTO energy_costs(site_id, year, electricity_cost, lng_cost, water_cost) VALUES (?,?,?,?,?)
               ON CONFLICT(site_id, year) DO UPDATE SET electricity_cost=excluded.electricity_cost,
               lng_cost=excluded.lng_cost, water_cost=excluded.water_cost""", (site_id, y, *v), path)


def list_energy_usage(site_id: int | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT u.*, s.name AS site_name FROM energy_usage u JOIN sites s ON s.id=u.site_id"
    params = []
    if site_id:
        sql += " WHERE u.site_id=?"
        params.append(site_id)
    return query_df(sql + " ORDER BY u.year", params, path)


def upsert_replacement_plan(data: dict, path=None) -> int:
    d = dict(data)
    if not d.get("equipment_id"):
        raise ValidationError("'설비' 를 선택해야 합니다.")
    d["strategy"] = _choice(d.get("strategy"), REPLACEMENT_STRATEGIES, "대응 전략")
    d["planned_year"] = _year(d.get("planned_year"), "계획 연도", required=d["strategy"] != "유지")
    d["estimated_cost"] = _nonneg(d.get("estimated_cost"), "예상 비용")
    d["criticality"] = _int15(d.get("criticality") or 3, "중요도")
    d["status"] = _choice(d.get("status") or "계획", PLAN_STATUSES, "계획 상태")
    if d["status"] == "투자사업 전환" and not d.get("project_id"):
        raise ValidationError("'투자사업 전환' 상태는 연결할 투자사업이 필요합니다.")
    keys = ["equipment_id", "strategy", "planned_year", "estimated_cost", "criticality", "status", "project_id", "rationale"]
    vals = [d.get(k) for k in keys]
    return execute(f"""INSERT INTO replacement_plans({','.join(keys)}) VALUES ({','.join('?' * len(keys))})
                       ON CONFLICT(equipment_id) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in keys[1:])}""", vals, path)


def delete_replacement_plan(equipment_id: int, path=None):
    execute("DELETE FROM replacement_plans WHERE equipment_id=?", (equipment_id,), path)


def list_replacement_plans(path=None) -> pd.DataFrame:
    return query_df("""SELECT r.*, p.name AS project_name FROM replacement_plans r
                       LEFT JOIN projects p ON p.id=r.project_id""", path=path)


# =========================================================== Phase 6: Global (FX)
def upsert_fx_rate(currency, krw_per_unit, as_of, source="", is_demo=0, path=None) -> None:
    import re
    cur = _req(currency, "통화 코드").upper()
    if not re.fullmatch(r"[A-Z]{3}", cur):
        raise ValidationError("통화 코드는 영문 3자리(ISO 4217)여야 합니다. 예: USD")
    if cur == "KRW":
        raise ValidationError("KRW 는 기준 통화라 환율을 입력하지 않습니다.")
    r = _nonneg(krw_per_unit, "환율")
    if not r:
        raise ValidationError("환율은 0보다 커야 합니다.")
    d = _date(_req(as_of, "기준일"), "기준일")
    execute("""INSERT INTO fx_rates(currency, krw_per_unit, as_of, source, is_demo) VALUES (?,?,?,?,?)
               ON CONFLICT(currency) DO UPDATE SET krw_per_unit=excluded.krw_per_unit, as_of=excluded.as_of,
               source=excluded.source, is_demo=excluded.is_demo""", (cur, r, d, source, int(is_demo)), path)


def delete_fx_rate(currency, path=None):
    execute("DELETE FROM fx_rates WHERE currency=?", (currency,), path)


def list_fx_rates(path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM fx_rates ORDER BY currency", path=path)


# =========================================================== Phase 7-2: common economic basis
def add_economic_basis(data: dict, path=None) -> int:
    """Insert a NEW version (rows are never updated). Rates are decimals (0.06 = 6 %)."""
    d = dict(data)
    y = d.get("analysis_years")
    if y in (None, "") or not 1 <= int(y) <= 60:
        raise ValidationError("'분석기간' 은 1~60년이어야 합니다.")
    d["analysis_years"] = int(y)
    for f, lab in [("discount_rate", "할인율"), ("inflation_rate", "물가상승률"),
                   ("energy_escalation", "에너지 단가 상승률"), ("maintenance_escalation", "유지관리비 상승률")]:
        v = d.get(f)
        if v in (None, ""):
            raise ValidationError(f"'{lab}' 은(는) 필수 입력입니다.")
        v = float(v)
        if not -0.5 < v < 1:
            raise ValidationError(f"'{lab}' 은(는) -50%~100% 범위의 소수(예: 0.05)여야 합니다.")
        d[f] = v
    if d["discount_rate"] < 0:
        raise ValidationError("'할인율' 은 음수일 수 없습니다.")
    d["basis"] = d.get("basis") or "nominal"
    if d["basis"] not in ("nominal", "real"):
        raise ValidationError("기준은 nominal 또는 real 이어야 합니다.")
    d["effective_from"] = _date(d.get("effective_from"), "적용 시작일")
    if not d["effective_from"]:
        raise ValidationError("'적용 시작일' 은(는) 필수 입력입니다.")
    for f, lab in [("energy_escalation_low", "비관 시나리오 에너지 상승률"), ("energy_escalation_high", "낙관 시나리오 에너지 상승률")]:
        v = d.get(f)
        if v in (None, "") or (isinstance(v, float) and v != v):
            d[f] = None
            continue
        v = float(v)
        if not -0.5 < v < 1:
            raise ValidationError(f"'{lab}' 은(는) -50%~100% 범위의 소수여야 합니다.")
        d[f] = v
    lo = d["energy_escalation_low"] if d["energy_escalation_low"] is not None else d["energy_escalation"]
    hi = d["energy_escalation_high"] if d["energy_escalation_high"] is not None else d["energy_escalation"]
    if not lo <= d["energy_escalation"] <= hi:
        raise ValidationError("에너지 상승률은 비관 ≤ 기준 ≤ 낙관 순서여야 합니다.")
    d.setdefault("is_demo", 0)
    keys = ["analysis_years", "discount_rate", "inflation_rate", "energy_escalation", "maintenance_escalation",
            "basis", "effective_from", "energy_escalation_low", "energy_escalation_high", "approved_by", "notes", "is_demo"]
    return _insert_or_update("economic_basis", {k: d.get(k) for k in keys}, None, path)


def list_economic_basis(path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM economic_basis ORDER BY id DESC", path=path)


# =========================================================== Phase 7-3: AI-ready data
EVENT_TYPES = ["고장", "수선", "예방정비", "점검", "계획정지", "기타"]
DATA_ORIGINS = ["실측", "추정", "제조사 자료", "기타"]
RECO_STATUSES = ["제안", "검토중", "승인", "반려", "보류", "대체됨"]
# 허용 상태 전이: 승인·반려는 사람만 (decided_by 필수), 승인 이후 되돌리기 없음 (새 제안으로 대체)
RECO_TRANSITIONS = {"제안": {"검토중", "승인", "반려", "보류", "대체됨"}, "검토중": {"승인", "반려", "보류", "대체됨"},
                    "보류": {"검토중", "승인", "반려", "대체됨"}, "승인": {"대체됨"}, "반려": {"대체됨"}, "대체됨": set()}


def _num(v, label, nonneg=True):
    if v in (None, "") or (isinstance(v, float) and v != v):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValidationError(f"'{label}' 은(는) 숫자여야 합니다.")
    if nonneg and x < 0:
        raise ValidationError(f"'{label}' 은(는) 음수일 수 없습니다.")
    return x


def upsert_asset_event(data: dict, event_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("equipment_id"):
        raise ValidationError("'설비' 를 선택해야 합니다.")
    d["event_date"] = _date(d.get("event_date"), "발생일")
    if not d["event_date"]:
        raise ValidationError("'발생일' 은(는) 필수 입력입니다.")
    from datetime import date as _d
    if d["event_date"] > _d.today().isoformat():
        raise ValidationError("'발생일' 이 오늘 이후입니다.")
    d["event_type"] = _choice(d.get("event_type"), EVENT_TYPES, "유형")
    for f, lab in [("downtime_hours", "정지시간"), ("production_loss", "생산 손실"), ("cost", "비용")]:
        d[f] = _num(d.get(f), lab)
    d["data_origin"] = _choice(d.get("data_origin") or "실측", DATA_ORIGINS, "데이터 출처")
    d.setdefault("is_demo", 0)
    keys = ["equipment_id", "event_date", "event_type", "downtime_hours", "production_loss", "cost", "cause", "action",
            "data_origin", "is_demo"]
    d = {k: d.get(k) for k in keys}
    if event_id:
        d.pop("is_demo")
    return _insert_or_update("asset_events", d, event_id, path)


def delete_asset_event(event_id: int, path=None):
    execute("DELETE FROM asset_events WHERE id=?", (event_id,), path)


def list_asset_events(equipment_id: int | None = None, site_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT ev.*, e.name AS equipment_name, e.site_id, s.name AS site_name
             FROM asset_events ev JOIN equipment_systems e ON e.id=ev.equipment_id JOIN sites s ON s.id=e.site_id"""
    cond, prm = [], []
    if equipment_id:
        cond.append("ev.equipment_id=?")
        prm.append(equipment_id)
    if site_id:
        cond.append("e.site_id=?")
        prm.append(site_id)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return query_df(sql + " ORDER BY ev.event_date DESC, ev.id DESC", prm, path)


def upsert_asset_reading(data: dict, reading_id: int | None = None, path=None) -> int:
    d = dict(data)
    if not d.get("equipment_id"):
        raise ValidationError("'설비' 를 선택해야 합니다.")
    d["period_start"] = _date(d.get("period_start"), "기간 시작")
    d["period_end"] = _date(d.get("period_end"), "기간 종료")
    if not d["period_start"] or not d["period_end"]:
        raise ValidationError("'기간 시작·종료' 는 필수 입력입니다.")
    if d["period_end"] < d["period_start"]:
        raise ValidationError("'기간 종료' 가 시작보다 앞섭니다.")
    for f, lab in [("energy_use", "에너지 사용량"), ("operating_hours", "가동시간"), ("output", "생산량"), ("efficiency", "효율")]:
        d[f] = _num(d.get(f), lab)
    from datetime import date as _d
    if d["operating_hours"] is not None:
        days = (_d.fromisoformat(d["period_end"]) - _d.fromisoformat(d["period_start"])).days + 1
        if d["operating_hours"] > days * 24:
            raise ValidationError(f"'가동시간' {d['operating_hours']:,.0f}h 가 기간({days}일 = {days * 24}h)을 넘습니다.")
    if d["energy_use"] is not None and not (d.get("energy_unit") or "").strip():
        raise ValidationError("에너지 사용량을 입력하면 '단위' 도 입력해야 합니다.")
    d["data_origin"] = _choice(d.get("data_origin") or "실측", DATA_ORIGINS, "데이터 출처")
    d.setdefault("is_demo", 0)
    keys = ["equipment_id", "period_start", "period_end", "energy_use", "energy_unit", "operating_hours", "output",
            "output_unit", "efficiency", "efficiency_unit", "data_origin", "notes", "is_demo"]
    d = {k: d.get(k) for k in keys}
    if reading_id:
        d.pop("is_demo")
    return _insert_or_update("asset_readings", d, reading_id, path)


def delete_asset_reading(reading_id: int, path=None):
    execute("DELETE FROM asset_readings WHERE id=?", (reading_id,), path)


def list_asset_readings(equipment_id: int | None = None, site_id: int | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT r.*, e.name AS equipment_name, e.site_id, s.name AS site_name
             FROM asset_readings r JOIN equipment_systems e ON e.id=r.equipment_id JOIN sites s ON s.id=e.site_id"""
    cond, prm = [], []
    if equipment_id:
        cond.append("r.equipment_id=?")
        prm.append(equipment_id)
    if site_id:
        cond.append("e.site_id=?")
        prm.append(site_id)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return query_df(sql + " ORDER BY r.period_start DESC, r.id DESC", prm, path)


def add_investment_policy(data: dict, path=None) -> int:
    """Insert-only versions, like economic_basis."""
    d = dict(data)
    d["name"] = _req(d.get("name"), "정책명")
    d["annual_budget"] = _num(d.get("annual_budget"), "연간 예산 한도")
    d["effective_from"] = _date(d.get("effective_from"), "적용 시작일")
    if not d["effective_from"]:
        raise ValidationError("'적용 시작일' 은(는) 필수 입력입니다.")
    for f in ("weights_json", "assumptions_json"):
        v = d.get(f)
        if isinstance(v, (dict, list)):
            d[f] = _json.dumps(v, ensure_ascii=False)
        elif v not in (None, ""):
            try:
                _json.loads(v)
            except ValueError:
                raise ValidationError(f"'{f}' 은(는) JSON 형식이어야 합니다.")
    if d.get("weights_json"):
        from services.investment_policy import validate_weights
        try:
            validate_weights(_json.loads(d["weights_json"]))
        except ValueError as e:
            raise ValidationError(str(e))
    keys = ["name", "annual_budget", "risk_tolerance", "weights_json", "mandatory_rules", "assumptions_json",
            "effective_from", "approved_by", "notes"]
    return _insert_or_update("investment_policies", {k: d.get(k) for k in keys}, None, path)


def list_investment_policies(path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM investment_policies ORDER BY id DESC", path=path)


OUTCOME_METRICS = ["에너지 사용량", "에너지 비용", "유지관리비", "생산량", "고장 정지시간", "기타"]
VERIFICATION_STATUSES = ["검증 기준 미확정", "미검증", "검증 완료"]


def upsert_investment_outcome(data: dict, outcome_id: int | None = None, path=None) -> int:
    """Expected vs actual per project · metric · period. Normalisation / M&V formulas are NOT implemented (Phase 7):
    an adjusted value may only be stored with its adjustment method, and '검증 완료' requires that method."""
    d = dict(data)
    if not d.get("project_id"):
        raise ValidationError("'투자사업' 을 선택해야 합니다.")
    d["metric"] = _choice(d.get("metric"), OUTCOME_METRICS, "지표")
    d["unit"] = _req(d.get("unit"), "단위")
    d["period_start"] = _date(d.get("period_start"), "기간 시작")
    d["period_end"] = _date(d.get("period_end"), "기간 종료")
    if not d["period_start"] or not d["period_end"] or d["period_end"] < d["period_start"]:
        raise ValidationError("성과 측정 기간이 올바르지 않습니다.")
    for f, lab in [("baseline_value", "기준선"), ("expected_value", "예상치"), ("actual_value", "실적"),
                   ("adjusted_value", "보정 후 실적")]:
        d[f] = _num(d.get(f), lab, nonneg=False)
    method = (d.get("adjustment_method") or "").strip() or None
    d["adjustment_method"] = method
    d["verification_status"] = _choice(d.get("verification_status") or "검증 기준 미확정", VERIFICATION_STATUSES, "검증 상태")
    if d["adjusted_value"] is not None and not method:
        raise ValidationError("보정 후 실적은 보정 방법과 함께만 저장할 수 있습니다 (보정 기준 미확정).")
    if d["verification_status"] == "검증 완료" and not method:
        raise ValidationError("'검증 완료' 는 보정 방법이 정해진 경우에만 선택할 수 있습니다.")
    d["data_origin"] = _choice(d.get("data_origin") or "실측", DATA_ORIGINS, "데이터 출처")
    keys = ["project_id", "lcc_study_id", "expected_source", "metric", "unit", "period_start", "period_end",
            "baseline_value", "expected_value", "actual_value", "adjustment_method", "adjusted_value",
            "verification_status", "data_origin", "notes"]
    return _insert_or_update("investment_outcomes", {k: d.get(k) for k in keys}, outcome_id, path)


def list_investment_outcomes(project_id: int | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT o.*, p.name AS project_name FROM investment_outcomes o JOIN projects p ON p.id=o.project_id"
    return query_df(sql + (" WHERE o.project_id=?" if project_id else "") + " ORDER BY o.period_start DESC, o.metric",
                    [project_id] if project_id else [], path)


def record_ai_run(engine: str, engine_version: str, inputs, outputs=None, sources=None, economic_basis_id=None,
                  policy_id=None, status: str = "완료", error: str | None = None, path=None) -> int:
    if status not in ("완료", "실패"):
        raise ValidationError("status 는 완료 또는 실패")
    return execute("""INSERT INTO ai_runs(engine, engine_version, economic_basis_id, policy_id, inputs_json, outputs_json,
                      sources_json, status, error) VALUES (?,?,?,?,?,?,?,?,?)""",
                   (_req(engine, "engine"), _req(engine_version, "engine_version"), economic_basis_id, policy_id,
                    _js(inputs), _js(outputs), _js(sources), status, error), path)


def list_ai_runs(engine: str | None = None, path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM ai_runs" + (" WHERE engine=?" if engine else "") + " ORDER BY id DESC",
                    [engine] if engine else [], path)


def add_ai_recommendation(data: dict, path=None) -> int:
    """Engine output only. `evidence` (calculated values + sources) is required: a recommendation without evidence is refused."""
    d = dict(data)
    if not d.get("run_id"):
        raise ValidationError("AI 제안에는 실행 기록(run_id)이 필요합니다.")
    if d.get("target_type") not in ("equipment", "project", "site", "portfolio"):
        raise ValidationError("target_type 이 올바르지 않습니다.")
    ev = d.get("evidence")
    if not ev or (isinstance(ev, dict) and not ev.get("sources")):
        raise ValidationError("AI 제안에는 계산 근거와 데이터 출처(evidence.sources)가 필요합니다.")
    row = {"run_id": d["run_id"], "target_type": d["target_type"], "equipment_id": d.get("equipment_id"),
           "project_id": d.get("project_id"), "site_id": d.get("site_id"), "kind": _req(d.get("kind"), "kind"),
           "title": _req(d.get("title"), "title"), "score": _num(d.get("score"), "score", nonneg=False),
           "evidence_json": _js(ev), "narrative": d.get("narrative"), "confidence": d.get("confidence"), "status": "제안"}
    return _insert_or_update("ai_recommendations", row, None, path)


def set_recommendation_status(reco_id: int, status: str, decided_by: str | None = None, note: str | None = None,
                              path=None) -> None:
    cur = query_df("SELECT status FROM ai_recommendations WHERE id=?", (reco_id,), path)
    if cur.empty:
        raise ValidationError("제안을 찾을 수 없습니다.")
    old = cur.iloc[0].status
    if status not in RECO_TRANSITIONS.get(old, set()):
        raise ValidationError(f"'{old}' → '{status}' 로 바꿀 수 없습니다.")
    if status in ("승인", "반려") and not (decided_by or "").strip():
        raise ValidationError("승인·반려에는 결정자 이름이 필요합니다.")
    from datetime import datetime as _dt
    execute("UPDATE ai_recommendations SET status=?, decided_by=?, decided_at=?, decision_note=? WHERE id=?",
            (status, decided_by, _dt.now().isoformat(timespec="seconds") if status in ("승인", "반려", "보류") else None,
             note, reco_id), path)


# =========================================================== Phase 8-1: data import log (append-only)
def add_data_import(data: dict, path=None) -> int:
    keys = ["filename", "file_sha256", "sheets_json", "created", "updated", "unchanged", "skipped_changes", "errors",
            "failed", "details_json", "actor"]
    d = dict(data)
    d["filename"] = _req(d.get("filename"), "파일명")
    for k in ("sheets_json", "details_json"):
        if isinstance(d.get(k), (dict, list)):
            d[k] = _js(d[k])
    return execute(f"INSERT INTO data_imports({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                   [d.get(k) for k in keys], path)


def list_data_imports(path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM data_imports ORDER BY id DESC", path=path)


# =========================================================== Phase 8-3: staff assessments vs AI
DATA_KINDS_ASSESS = ["실제", "가상"]
NEED_OPTIONS = ["지금 필요", "3년 안", "필요 없음"]
PRIORITY_OPTIONS = ["상", "중", "하"]
ALT_OPTIONS = ["현행 유지", "동일 사양 교체", "고효율 교체", "기타"]
REVIEW_REASONS = ["데이터 오류", "데이터 부족", "AI 규칙이 모르는 사정 (법규·생산 계획 등)", "평가자 판단 재검토"]


def add_expert_assessment(data: dict, path=None) -> int:
    """Append-only: a revision is a new row. 가상 only on DEMO assets, 실제 only on real assets (is_demo = 0)."""
    d = dict(data)
    kind = d.get("data_kind")
    if kind not in DATA_KINDS_ASSESS:
        raise ValidationError("'구분' 은 실제 / 가상 중 하나여야 합니다.")
    eid = d.get("equipment_id")
    if not eid:
        raise ValidationError("'설비' 를 선택해야 합니다.")
    with get_conn(path) as conn:
        r = conn.execute("SELECT is_demo FROM equipment_systems WHERE id=?", (int(eid),)).fetchone()
    if r is None:
        raise ValidationError("설비를 찾을 수 없습니다.")
    if kind == "가상" and int(r[0]) != 1:
        raise ValidationError("가상 평가는 DEMO 설비에만 기록할 수 있습니다 (실제 설비와 섞이지 않도록).")
    if kind == "실제" and int(r[0]) != 0:
        raise ValidationError("실제 평가는 실제 설비(DEMO 아님)에만 기록할 수 있습니다.")
    d["assessor"] = _req(d.get("assessor"), "평가자")
    d["assessed_on"] = _date(d.get("assessed_on"), "평가일")
    if not d["assessed_on"]:
        raise ValidationError("'평가일' 은(는) 필수 입력입니다.")
    if d.get("need") not in NEED_OPTIONS:
        raise ValidationError("'교체 필요 여부' 는 " + " / ".join(NEED_OPTIONS) + " 중 하나여야 합니다.")
    for f, opts, lab in (("priority", PRIORITY_OPTIONS, "우선순위 등급"), ("alternative", ALT_OPTIONS, "추천 대안")):
        if d.get(f) in (None, ""):
            d[f] = None
        elif d[f] not in opts:
            raise ValidationError(f"'{lab}' 는 " + " / ".join(opts) + " 중 하나여야 합니다.")
    keys = ["equipment_id", "assessor", "assessed_on", "data_kind", "need", "priority", "alternative", "basis", "memo",
            "generator"]
    d["equipment_id"] = int(eid)
    return execute(f"INSERT INTO expert_assessments({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                   [d.get(k) for k in keys], path)


def list_expert_assessments(data_kind: str | None = None, path=None) -> pd.DataFrame:
    sql = """SELECT a.*, e.name AS equipment_name, e.is_demo, s.name AS site_name FROM expert_assessments a
             JOIN equipment_systems e ON e.id=a.equipment_id JOIN sites s ON s.id=e.site_id"""
    prm = []
    if data_kind:
        sql += " WHERE a.data_kind=?"
        prm.append(data_kind)
    return query_df(sql + " ORDER BY a.id", prm, path)


def delete_virtual_assessments(path=None) -> int:
    """Removes only 가상 rows (and their reviews); real assessments are never deleted here."""
    n = len(query_df("SELECT id FROM expert_assessments WHERE data_kind=?", ["가상"], path))
    execute("DELETE FROM judgment_reviews WHERE data_kind=?", ["가상"], path)          # recorded in audit_log
    execute("DELETE FROM expert_assessments WHERE data_kind=?", ["가상"], path)
    return n


def add_judgment_review(data: dict, path=None) -> int:
    d = dict(data)
    if d.get("reason") not in REVIEW_REASONS:
        raise ValidationError("'사유' 는 " + " / ".join(REVIEW_REASONS) + " 중 하나여야 합니다.")
    if d.get("data_kind") not in DATA_KINDS_ASSESS:
        raise ValidationError("'구분' 은 실제 / 가상 중 하나여야 합니다.")
    d["topic"] = _req(d.get("topic"), "비교 항목")
    if isinstance(d.get("ai_snapshot_json"), (dict, list)):
        d["ai_snapshot_json"] = _js(d["ai_snapshot_json"])
    keys = ["assessment_id", "equipment_id", "data_kind", "topic", "ai_value", "assessor_value", "reason", "memo",
            "ai_snapshot_json", "reviewer"]
    return execute(f"INSERT INTO judgment_reviews({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                   [d.get(k) for k in keys], path)


def list_judgment_reviews(data_kind: str | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT * FROM judgment_reviews"
    prm = []
    if data_kind:
        sql += " WHERE data_kind=?"
        prm.append(data_kind)
    return query_df(sql + " ORDER BY id", prm, path)


# =========================================================== Phase 8-4: backtest cases (predicted vs actual)
BACKTEST_KINDS = ["실제", "가상", "공개 사례"]
BACKTEST_VALUES = ["가치 있었음", "가치 없었음"]
BACKTEST_BASIS = ["당시 기준", "현재 기준"]
_BT_ACTUAL = ["actual_capex", "actual_energy_saving", "actual_failure_after", "actual_value", "actual_note"]


def _bt_actuals(d: dict) -> dict:
    out = {}
    for k, lab in (("actual_capex", "실제 투자비"), ("actual_failure_after", "투자 후 고장 비용")):
        if k in d:
            out[k] = _nonneg(d.get(k), lab)
    if "actual_energy_saving" in d:                 # may be negative (energy cost rose after the investment)
        v = d.get("actual_energy_saving")
        try:
            out["actual_energy_saving"] = None if v in (None, "") or (isinstance(v, float) and v != v) else float(v)
        except (TypeError, ValueError):
            raise ValidationError("'에너지 절감 실적' 은(는) 숫자여야 합니다.")
    if "actual_value" in d:
        v = d.get("actual_value")
        if v in (None, ""):
            out["actual_value"] = None
        elif v not in BACKTEST_VALUES:
            raise ValidationError("'투자 후 평가' 는 " + " / ".join(BACKTEST_VALUES) + " 중 하나여야 합니다.")
        else:
            out["actual_value"] = v
    if "actual_note" in d:
        out["actual_note"] = d.get("actual_note")
    return out


def add_backtest_case(data: dict, path=None) -> int:
    d = dict(data)
    if d.get("data_kind") not in BACKTEST_KINDS:
        raise ValidationError("'구분' 은 " + " / ".join(BACKTEST_KINDS) + " 중 하나여야 합니다.")
    d["case_name"] = _req(d.get("case_name"), "사례명")
    if d["data_kind"] == "공개 사례" and not (d.get("source_url") or "").startswith("http"):
        raise ValidationError("공개 사례는 출처 URL이 필요합니다.")
    d["baseline_date"] = _date(d.get("baseline_date"), "기준 시점")
    d["checked_on"] = _date(d.get("checked_on"), "출처 확인일")
    if d.get("basis_applied") not in (None, *BACKTEST_BASIS):
        raise ValidationError("'적용 기준' 은 당시 기준 / 현재 기준 중 하나여야 합니다.")
    for k in ("inputs_json", "prediction_json"):
        if isinstance(d.get(k), (dict, list)):
            d[k] = _js(d[k])
    d.update(_bt_actuals(d))
    d["currency"] = d.get("currency") or "백만원"
    keys = ["case_name", "data_kind", "equipment_id", "equipment_label", "source_url", "source_note", "checked_on",
            "currency", "baseline_date", "basis_applied", "inputs_json", "prediction_json", *_BT_ACTUAL, "generator"]
    return execute(f"INSERT INTO backtest_cases({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                   [d.get(k) for k in keys], path)


def update_backtest_actuals(case_id: int, data: dict, path=None) -> None:
    """Only the actual (투자 후) fields change; the prediction snapshot is never recomputed."""
    a = _bt_actuals({k: v for k, v in data.items() if k in _BT_ACTUAL})
    if not a:
        return
    sets = ", ".join(f"{k}=?" for k in a) + ", updated_at=CURRENT_TIMESTAMP"
    execute(f"UPDATE backtest_cases SET {sets} WHERE id=?", [*a.values(), int(case_id)], path)


def list_backtest_cases(data_kind: str | None = None, path=None) -> pd.DataFrame:
    sql = "SELECT * FROM backtest_cases"
    prm = []
    if data_kind:
        sql += " WHERE data_kind=?"
        prm.append(data_kind)
    return query_df(sql + " ORDER BY id", prm, path)


def delete_virtual_backtests(path=None) -> int:
    n = len(query_df("SELECT id FROM backtest_cases WHERE data_kind=?", ["가상"], path))
    execute("DELETE FROM backtest_cases WHERE data_kind=?", ["가상"], path)
    return n


# =========================================================== Phase 7-5d: decision history (append-only)
def add_investment_decision(data: dict, path=None) -> int:
    d = dict(data)
    if not d.get("recommendation_id"):
        raise ValidationError("결정 이력에는 제안(recommendation_id)이 필요합니다.")
    for k in ("from_status", "to_status"):
        if d.get(k) not in RECO_STATUSES:
            raise ValidationError(f"{k} 가 올바르지 않습니다.")
    keys = ["recommendation_id", "equipment_id", "from_status", "to_status", "decided_by", "note", "budget_year",
            "plan_action", "plan_before_json", "plan_after_json"]
    vals = [d.get(k) for k in keys]
    return execute(f"INSERT INTO investment_decisions({','.join(keys)}) VALUES ({','.join('?' * len(keys))})", vals, path)


def list_investment_decisions(recommendation_id=None, equipment_id=None, path=None) -> pd.DataFrame:
    cond, prm = [], []
    if recommendation_id is not None:
        cond.append("recommendation_id=?")
        prm.append(int(recommendation_id))
    if equipment_id is not None:
        cond.append("equipment_id=?")
        prm.append(int(equipment_id))
    return query_df("SELECT * FROM investment_decisions" + (" WHERE " + " AND ".join(cond) if cond else "")
                    + " ORDER BY id DESC", prm, path)


def list_ai_recommendations(status: str | None = None, path=None) -> pd.DataFrame:
    return query_df("SELECT * FROM ai_recommendations" + (" WHERE status=?" if status else "") + " ORDER BY id DESC",
                    [status] if status else [], path)


# =========================================================== Phase 7-4: equipment efficiency data
def upsert_efficiency_spec(data: dict, path=None) -> int:
    """One row per equipment (update in place). current_efficiency may be blank → latest reading is used."""
    d = dict(data)
    if not d.get("equipment_id"):
        raise ValidationError("'설비' 를 선택해야 합니다.")
    for f, lab, req in [("current_efficiency", "기존 효율", False), ("new_efficiency", "신규 설비 효율", True)]:
        v = _num(d.get(f), lab)
        if v is None and req:
            raise ValidationError(f"'{lab}' 은(는) 필수 입력입니다.")
        if v is not None and v <= 0:
            raise ValidationError(f"'{lab}' 은(는) 0보다 커야 합니다.")
        d[f] = v
    d["unit"] = _req(d.get("unit"), "효율 단위")
    d["higher_is_better"] = 1 if d.get("higher_is_better") in (1, True, "1", None) else 0
    d["data_origin"] = _choice(d.get("data_origin") or "제조사 자료", DATA_ORIGINS, "데이터 출처")
    keys = ["equipment_id", "current_efficiency", "new_efficiency", "unit", "higher_is_better", "source", "data_origin"]
    d = {k: d.get(k) for k in keys}
    cur = query_df("SELECT id FROM equipment_efficiency WHERE equipment_id=?", (d["equipment_id"],), path)
    if len(cur):
        rid = int(cur.iloc[0].id)
        execute(f"UPDATE equipment_efficiency SET {','.join(f'{k}=?' for k in d)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                [*d.values(), rid], path)
        return rid
    return _insert_or_update("equipment_efficiency", d, None, path)


def delete_efficiency_spec(equipment_id: int, path=None):
    cur = query_df("SELECT id FROM equipment_efficiency WHERE equipment_id=?", (equipment_id,), path)
    if len(cur):
        execute("DELETE FROM equipment_efficiency WHERE id=?", (int(cur.iloc[0].id),), path)


def list_efficiency_specs(path=None) -> pd.DataFrame:
    return query_df("""SELECT f.*, e.name AS equipment_name FROM equipment_efficiency f
                       JOIN equipment_systems e ON e.id=f.equipment_id ORDER BY f.equipment_id""", path=path)


# =========================================================== App settings (one-time flags)
def get_setting(key: str, path=None) -> str | None:
    with get_conn(path) as conn:
        r = conn.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        return r[0] if r else None


def set_setting(key: str, value: str, path=None) -> None:
    execute("""INSERT INTO app_settings(key, value) VALUES (?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP""", (key, value), path)


# =========================================================== Backup / restore (data persistence)
REQUIRED_TABLES = {"sites", "projects", "capex_items"}


def backup_bytes(path=None) -> bytes:
    """Consistent snapshot of the whole SQLite DB (sqlite3 backup API, safe while the app runs)."""
    import tempfile
    _sqlite_only(path, "DB 파일 백업")
    src = _db_path(path)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "backup.db"
        with get_conn(src) as s:
            dst = sqlite3.connect(tmp)
            try:
                s.backup(dst)
            finally:
                dst.close()
        return tmp.read_bytes()


def validate_backup(data: bytes) -> list[str]:
    """Return the problems found in an uploaded DB file (empty list = OK)."""
    import tempfile
    if not data.startswith(b"SQLite format 3\x00"):
        return ["SQLite 데이터베이스 파일이 아닙니다."]
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "check.db"
        tmp.write_bytes(data)
        conn = sqlite3.connect(tmp)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return ["파일이 손상되었습니다 (integrity_check 실패)."]
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    missing = REQUIRED_TABLES - tables
    return [f"FIC Control Tower DB가 아닙니다 (테이블 없음: {', '.join(sorted(missing))})."] if missing else []


def restore_from_bytes(data: bytes, path=None) -> Path:
    """Replace the DB with an uploaded backup. The current DB is first saved to data/backups/.

    Returns the path of the safety copy. Raises ValueError if the file is not a valid FIC DB.
    The schema is then upgraded in place (init_db), so older backups gain new tables without losing rows.
    """
    from datetime import datetime
    _sqlite_only(path, "DB 파일 복원")
    problems = validate_backup(data)
    if problems:
        raise ValueError(" ".join(problems))
    target = _db_path(path)
    bdir = target.parent / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    safety = bdir / f"before_restore_{datetime.now():%Y%m%d_%H%M%S}.db"
    if target.exists():
        safety.write_bytes(backup_bytes(target))
    tmp = target.with_suffix(".restore_tmp")
    tmp.write_bytes(data)
    src = sqlite3.connect(tmp)
    try:
        with get_conn(target) as dst:
            src.backup(dst)
    finally:
        src.close()
        tmp.unlink(missing_ok=True)
    init_db(target)
    return safety


def list_tables(path=None) -> list[str]:
    with get_conn(path) as conn:
        if isinstance(conn, pg.Connection):
            return pg.list_tables(conn)
        return [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name<>'sqlite_sequence' ORDER BY name")]


def table_counts(path=None) -> dict[str, int]:
    names = list_tables(path)
    with get_conn(path) as conn:
        return {n: conn.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in names}


def _sqlite_only(path, what):
    if backend(path) == "postgresql":
        raise ValueError(f"{what} 은(는) SQLite 전용입니다. PostgreSQL 은 DB 서버의 백업(pg_dump, 클라우드 자동 백업)을 사용하세요.")

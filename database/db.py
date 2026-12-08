"""SQLite data access layer.

All SQL lives here so the backend can later be swapped for PostgreSQL.
init_db() is idempotent: it creates missing tables and lookup values but
never deletes or overwrites user data.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

import config

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _db_path(path: str | Path | None = None) -> Path:
    return Path(path) if path else Path(config.DB_PATH)


@contextmanager
def get_conn(path: str | Path | None = None):
    p = _db_path(path)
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
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.executemany("INSERT OR IGNORE INTO industries(name) VALUES (?)",
                         [(n,) for n in config.DEFAULT_INDUSTRIES])
        conn.executemany("INSERT OR IGNORE INTO facility_types(name) VALUES (?)",
                         [(n,) for n in config.DEFAULT_FACILITY_TYPES])
        conn.executemany("INSERT OR IGNORE INTO cost_categories(name, sort_order) VALUES (?, ?)",
                         [(n, (i + 1) * 10) for i, n in enumerate(config.DEFAULT_COST_CATEGORIES)])


def query_df(sql: str, params: Iterable[Any] = (), path=None) -> pd.DataFrame:
    with get_conn(path) as conn:
        return pd.read_sql_query(sql, conn, params=list(params))


def execute(sql: str, params: Iterable[Any] = (), path=None) -> int:
    with get_conn(path) as conn:
        cur = conn.execute(sql, list(params))
        return cur.lastrowid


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
def list_lookup(table: str, path=None) -> pd.DataFrame:
    assert table in {"industries", "facility_types", "cost_categories"}
    order = "sort_order, name" if table == "cost_categories" else "name"
    return query_df(f"SELECT * FROM {table} ORDER BY {order}", path=path)


def add_lookup(table: str, name: str, path=None) -> int:
    assert table in {"industries", "facility_types", "cost_categories"}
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
    except sqlite3.IntegrityError as e:
        raise ValidationError(f"사업장 저장 실패 (중복 또는 무결성 오류): {e}")


def update_site(site_id: int, data: dict, path=None) -> None:
    d = _clean_site(data)
    d.pop("is_demo")  # demo flag is never changed by editing
    sets = ",".join(f"{k}=?" for k in d) + ",updated_at=CURRENT_TIMESTAMP"
    try:
        execute(f"UPDATE sites SET {sets} WHERE id=?", [*d.values(), site_id], path)
    except sqlite3.IntegrityError as e:
        raise ValidationError(f"사업장 수정 실패: {e}")


def delete_site(site_id: int, path=None) -> None:
    with get_conn(path) as conn:
        n = conn.execute("SELECT COUNT(*) FROM projects WHERE site_id=?", (site_id,)).fetchone()[0]
        if n:
            raise ValidationError(f"연결된 투자 프로젝트 {n}건이 있어 삭제할 수 없습니다. 프로젝트를 먼저 정리하세요.")
        conn.execute("DELETE FROM sites WHERE id=?", (site_id,))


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
    except sqlite3.IntegrityError as e:
        raise ValidationError(f"프로젝트 저장 실패 (중복 또는 무결성 오류): {e}")


def update_project(project_id: int, data: dict, path=None) -> None:
    d = _clean_project(data)
    d.pop("is_demo")
    sets = ",".join(f"{k}=?" for k in d) + ",updated_at=CURRENT_TIMESTAMP"
    try:
        execute(f"UPDATE projects SET {sets} WHERE id=?", [*d.values(), project_id], path)
    except sqlite3.IntegrityError as e:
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
    except sqlite3.IntegrityError as e:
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
        conn.execute("DELETE FROM projects WHERE is_demo=1")
        conn.execute("DELETE FROM sites WHERE is_demo=1 AND id NOT IN (SELECT site_id FROM projects)")

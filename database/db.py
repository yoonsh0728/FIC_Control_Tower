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
        conn.executemany("INSERT OR IGNORE INTO equipment_types(name, is_core, default_unit) VALUES (?, ?, ?)",
                         config.DEFAULT_EQUIPMENT_TYPES)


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
        m = conn.execute("SELECT (SELECT COUNT(*) FROM equipment_systems WHERE site_id=?) + "
                         "(SELECT COUNT(*) FROM utility_reviews WHERE site_id=?)", (site_id, site_id)).fetchone()[0]
        if m and not n:
            raise ValidationError(f"연결된 설비·유틸리티 검토 {m}건이 있어 삭제할 수 없습니다. Engineering Review에서 먼저 정리하세요.")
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
        for t in ("lcc_studies", "design_reviews", "utility_reviews", "equipment_systems"):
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
    except sqlite3.IntegrityError as e:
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
        if not 1950 <= y <= 2100:
            raise ValidationError("'설치연도' 는 1950~2100 범위여야 합니다.")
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

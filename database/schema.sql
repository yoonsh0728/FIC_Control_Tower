-- FIC Control Tower schema (SQLite; PostgreSQL-portable types)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS industries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS facility_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    country TEXT NOT NULL,
    city TEXT,
    industry_id INTEGER REFERENCES industries(id) ON DELETE RESTRICT,
    facility_type_id INTEGER REFERENCES facility_types(id) ON DELETE RESTRICT,
    site_area_m2 REAL CHECK (site_area_m2 IS NULL OR site_area_m2 >= 0),
    gfa_m2 REAL CHECK (gfa_m2 IS NULL OR gfa_m2 >= 0),
    floors INTEGER CHECK (floors IS NULL OR floors >= 0),
    completion_year INTEGER,
    status TEXT,
    aging_score INTEGER CHECK (aging_score IS NULL OR aging_score BETWEEN 1 AND 5),
    existing_equipment TEXT,
    utility_capacity TEXT,
    expansion_plan TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    investment_type TEXT NOT NULL,
    purpose TEXT, necessity TEXT, background TEXT, scope TEXT,
    start_date TEXT, end_date TEXT,
    approved_budget REAL CHECK (approved_budget IS NULL OR approved_budget >= 0),
    priority TEXT,
    expected_benefit TEXT,
    review_status TEXT NOT NULL DEFAULT '구상',
    -- project control fields (owner level; detailed in Phase 4)
    contract_amount REAL CHECK (contract_amount IS NULL OR contract_amount >= 0),
    change_amount REAL,                         -- may be negative (감액 변경)
    expected_additional REAL CHECK (expected_additional IS NULL OR expected_additional >= 0),
    actual_expenditure REAL CHECK (actual_expenditure IS NULL OR actual_expenditure >= 0),
    planned_progress REAL CHECK (planned_progress IS NULL OR planned_progress BETWEEN 0 AND 100),
    actual_progress REAL CHECK (actual_progress IS NULL OR actual_progress BETWEEN 0 AND 100),
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (site_id, name)
);

CREATE TABLE IF NOT EXISTS cost_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 100
);

CREATE TABLE IF NOT EXISTS capex_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES cost_categories(id) ON DELETE RESTRICT,
    description TEXT,
    amount REAL NOT NULL CHECK (amount >= 0),
    basis TEXT,                                   -- 산출 근거
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS investment_alternatives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    description TEXT,
    initial_capex REAL NOT NULL CHECK (initial_capex >= 0),
    annual_energy_cost REAL NOT NULL DEFAULT 0 CHECK (annual_energy_cost >= 0),
    annual_maintenance_cost REAL NOT NULL DEFAULT 0 CHECK (annual_maintenance_cost >= 0),
    annual_other_opex REAL NOT NULL DEFAULT 0 CHECK (annual_other_opex >= 0),
    annual_benefit REAL NOT NULL DEFAULT 0 CHECK (annual_benefit >= 0),
    duration_months INTEGER CHECK (duration_months IS NULL OR duration_months >= 0),
    production_impact INTEGER CHECK (production_impact BETWEEN 1 AND 5),   -- 1 낮음 ~ 5 큼
    operational_stability INTEGER CHECK (operational_stability BETWEEN 1 AND 5),
    expandability INTEGER CHECK (expandability BETWEEN 1 AND 5),
    notes TEXT,
    UNIQUE (project_id, label)
);

CREATE TABLE IF NOT EXISTS risks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    likelihood INTEGER NOT NULL CHECK (likelihood BETWEEN 1 AND 5),
    impact INTEGER NOT NULL CHECK (impact BETWEEN 1 AND 5),
    mitigation TEXT, owner TEXT,
    status TEXT NOT NULL DEFAULT 'Open'
);

CREATE TABLE IF NOT EXISTS monthly_expenditures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    month TEXT NOT NULL,                 -- YYYY-MM
    amount REAL NOT NULL CHECK (amount >= 0),
    UNIQUE (project_id, month)
);

CREATE TABLE IF NOT EXISTS energy_costs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    electricity_cost REAL NOT NULL DEFAULT 0 CHECK (electricity_cost >= 0),
    lng_cost REAL NOT NULL DEFAULT 0 CHECK (lng_cost >= 0),
    water_cost REAL NOT NULL DEFAULT 0 CHECK (water_cost >= 0),
    UNIQUE (site_id, year)
);

CREATE INDEX IF NOT EXISTS ix_projects_site ON projects(site_id);
CREATE INDEX IF NOT EXISTS ix_capex_project ON capex_items(project_id);
CREATE INDEX IF NOT EXISTS ix_alt_project ON investment_alternatives(project_id);

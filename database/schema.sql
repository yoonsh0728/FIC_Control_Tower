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

-- ============================ Phase 2: Engineering Review ============================
CREATE TABLE IF NOT EXISTS utility_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    utility TEXT NOT NULL,                 -- 전력, 냉동, 압축공기 ...
    unit TEXT NOT NULL,                    -- review unit; all loads stored in this unit
    existing_capacity REAL CHECK (existing_capacity IS NULL OR existing_capacity >= 0),
    existing_load REAL CHECK (existing_load IS NULL OR existing_load >= 0),   -- current peak use
    diversity_factor REAL NOT NULL DEFAULT 1 CHECK (diversity_factor > 0 AND diversity_factor <= 1),
    design_margin_pct REAL NOT NULL DEFAULT 0 CHECK (design_margin_pct >= 0 AND design_margin_pct <= 100),
    reserve_target_pct REAL NOT NULL DEFAULT 10 CHECK (reserve_target_pct >= 0 AND reserve_target_pct <= 100),
    power_factor REAL CHECK (power_factor IS NULL OR (power_factor > 0 AND power_factor <= 1)),
    supply_stability INTEGER CHECK (supply_stability IS NULL OR supply_stability BETWEEN 1 AND 5),
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    UNIQUE (site_id, utility, project_id)
);

CREATE TABLE IF NOT EXISTS utility_loads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id INTEGER NOT NULL REFERENCES utility_reviews(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    load_group TEXT,                       -- 공정 / 생활 / 난방 / 기타
    quantity REAL NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    unit_load REAL NOT NULL CHECK (unit_load >= 0),
    source TEXT                            -- 근거: 제조사 데이터, 설계사 제출 등
);

CREATE TABLE IF NOT EXISTS equipment_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    is_core INTEGER NOT NULL DEFAULT 0,
    default_unit TEXT
);

CREATE TABLE IF NOT EXISTS equipment_systems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    type_id INTEGER NOT NULL REFERENCES equipment_types(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    current_status TEXT,
    capacity_unit TEXT NOT NULL,
    existing_capacity REAL CHECK (existing_capacity IS NULL OR existing_capacity >= 0),
    required_capacity REAL CHECK (required_capacity IS NULL OR required_capacity >= 0),
    install_year INTEGER,
    design_life_years INTEGER CHECK (design_life_years IS NULL OR design_life_years > 0),
    condition_score INTEGER CHECK (condition_score IS NULL OR condition_score BETWEEN 1 AND 5),
    capex_estimate REAL CHECK (capex_estimate IS NULL OR capex_estimate >= 0),
    annual_energy_cost REAL CHECK (annual_energy_cost IS NULL OR annual_energy_cost >= 0),
    annual_maintenance_cost REAL CHECK (annual_maintenance_cost IS NULL OR annual_maintenance_cost >= 0),
    replacement_cost REAL CHECK (replacement_cost IS NULL OR replacement_cost >= 0),
    expected_savings REAL CHECK (expected_savings IS NULL OR expected_savings >= 0),
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    UNIQUE (site_id, name)
);

CREATE TABLE IF NOT EXISTS design_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    submitted_by TEXT, reviewer TEXT, review_date TEXT,
    verdict TEXT CHECK (verdict IS NULL OR verdict IN ('적정','조건부 적정','보완 필요','재검토 필요')),
    selected_option TEXT,
    rationale TEXT,
    requests TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS design_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id INTEGER NOT NULL REFERENCES design_reviews(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    description TEXT,
    design_capacity REAL CHECK (design_capacity IS NULL OR design_capacity >= 0),
    capacity_unit TEXT,
    capex REAL NOT NULL CHECK (capex >= 0),
    annual_energy_cost REAL NOT NULL DEFAULT 0 CHECK (annual_energy_cost >= 0),
    annual_maintenance_cost REAL NOT NULL DEFAULT 0 CHECK (annual_maintenance_cost >= 0),
    s_capacity INTEGER NOT NULL CHECK (s_capacity BETWEEN 1 AND 5),
    s_configuration INTEGER NOT NULL CHECK (s_configuration BETWEEN 1 AND 5),
    s_efficiency INTEGER NOT NULL CHECK (s_efficiency BETWEEN 1 AND 5),
    s_maintainability INTEGER NOT NULL CHECK (s_maintainability BETWEEN 1 AND 5),
    s_supply_stability INTEGER NOT NULL CHECK (s_supply_stability BETWEEN 1 AND 5),
    s_expandability INTEGER NOT NULL CHECK (s_expandability BETWEEN 1 AND 5),
    s_operational_risk INTEGER NOT NULL CHECK (s_operational_risk BETWEEN 1 AND 5),   -- 5 = 리스크 낮음
    UNIQUE (review_id, label)
);
CREATE INDEX IF NOT EXISTS ix_util_site ON utility_reviews(site_id);
CREATE INDEX IF NOT EXISTS ix_equip_site ON equipment_systems(site_id);

-- ============================ Phase 3: LCC & Investment Analysis ============================
CREATE TABLE IF NOT EXISTS lcc_studies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    site_id INTEGER REFERENCES sites(id) ON DELETE CASCADE,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    equipment_id INTEGER REFERENCES equipment_systems(id) ON DELETE SET NULL,
    analysis_years INTEGER NOT NULL CHECK (analysis_years BETWEEN 1 AND 60),
    discount_rate REAL NOT NULL CHECK (discount_rate >= 0 AND discount_rate < 1),
    inflation_rate REAL NOT NULL DEFAULT 0,
    energy_escalation REAL NOT NULL DEFAULT 0,
    maintenance_escalation REAL NOT NULL DEFAULT 0,
    basis TEXT NOT NULL DEFAULT 'nominal' CHECK (basis IN ('nominal','real')),
    baseline_label TEXT,
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS lcc_alternatives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    study_id INTEGER NOT NULL REFERENCES lcc_studies(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    kind TEXT,                                    -- 기존 유지 / 동일 성능 교체 / 고효율 교체 / 시스템 개선 / 기타
    initial_capex REAL NOT NULL CHECK (initial_capex >= 0),
    energy_use REAL NOT NULL CHECK (energy_use >= 0),
    energy_unit TEXT NOT NULL DEFAULT 'kWh',
    energy_price REAL NOT NULL CHECK (energy_price >= 0),   -- 원/unit
    annual_maintenance REAL NOT NULL CHECK (annual_maintenance >= 0),
    replacement_cost REAL NOT NULL DEFAULT 0 CHECK (replacement_cost >= 0),
    replacement_interval INTEGER CHECK (replacement_interval IS NULL OR replacement_interval > 0),
    residual_value REAL NOT NULL DEFAULT 0 CHECK (residual_value >= 0),
    annual_other_benefit REAL NOT NULL DEFAULT 0 CHECK (annual_other_benefit >= 0),
    s_supply_stability INTEGER CHECK (s_supply_stability BETWEEN 1 AND 5),
    s_production_risk INTEGER CHECK (s_production_risk BETWEEN 1 AND 5),      -- 5 = 생산중단 위험 낮음
    s_maintainability INTEGER CHECK (s_maintainability BETWEEN 1 AND 5),
    s_availability INTEGER CHECK (s_availability BETWEEN 1 AND 5),
    s_expandability INTEGER CHECK (s_expandability BETWEEN 1 AND 5),
    s_operational_risk INTEGER CHECK (s_operational_risk BETWEEN 1 AND 5),    -- 5 = 운영 리스크 낮음
    UNIQUE (study_id, label)
);

-- ============================ Phase 4: Project Management (owner level) ============================
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    package TEXT,                                  -- 발주 패키지 (설계, 시공, 설비구매, 감리 ...)
    contractor TEXT,
    procurement_method TEXT,                       -- 일반경쟁 / 제한경쟁 / 지명경쟁 / 수의계약
    bidder_count INTEGER CHECK (bidder_count IS NULL OR bidder_count >= 0),
    estimated_price REAL CHECK (estimated_price IS NULL OR estimated_price >= 0),   -- 발주자 예정가격
    contract_amount REAL CHECK (contract_amount IS NULL OR contract_amount >= 0),
    award_date TEXT, start_date TEXT, end_date TEXT,
    status TEXT NOT NULL DEFAULT '발주 준비',
    notes TEXT,
    UNIQUE (project_id, title)
);

CREATE TABLE IF NOT EXISTS change_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    contract_id INTEGER REFERENCES contracts(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    reason TEXT NOT NULL,                          -- 설계변경 / 발주자 요청 / 현장 여건 / 법규·인허가 / 물가변동 / 기타
    amount REAL NOT NULL,                          -- 증감액 (감액은 음수)
    schedule_days INTEGER NOT NULL DEFAULT 0,      -- 공기 영향 (일)
    status TEXT NOT NULL DEFAULT '요청',            -- 요청 / 검토중 / 승인 / 반려
    requested_date TEXT, decided_date TEXT,
    rationale TEXT
);

CREATE TABLE IF NOT EXISTS milestones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    gate TEXT,                                     -- Stage gate 구분
    planned_date TEXT NOT NULL,
    forecast_date TEXT,
    actual_date TEXT,
    notes TEXT,
    UNIQUE (project_id, name)
);

CREATE TABLE IF NOT EXISTS monthly_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    month TEXT NOT NULL,                           -- YYYY-MM
    planned_amount REAL NOT NULL CHECK (planned_amount >= 0),
    UNIQUE (project_id, month)
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    category TEXT,                                 -- 투자 승인 / 설계변경 / 계약 / 일정 / 기타
    requested_by TEXT,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT '대기',            -- 대기 / 승인 / 조건부 승인 / 반려 / 보류
    decided_date TEXT,
    decision TEXT
);

CREATE INDEX IF NOT EXISTS ix_co_project ON change_orders(project_id);
CREATE INDEX IF NOT EXISTS ix_ms_project ON milestones(project_id);

-- ============================ Phase 5: Facility Lifecycle ============================
-- Asset register = equipment_systems (Phase 2); no duplicate asset table.
CREATE TABLE IF NOT EXISTS om_costs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    equipment_id INTEGER REFERENCES equipment_systems(id) ON DELETE SET NULL,
    year INTEGER NOT NULL CHECK (year BETWEEN 1950 AND 2100),
    category TEXT NOT NULL,                        -- 예방정비 / 사후정비(고장) / 외주 유지관리 / 운영 인건비 / 법정 점검 / 기타
    amount REAL NOT NULL CHECK (amount >= 0),
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS energy_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    year INTEGER NOT NULL CHECK (year BETWEEN 1950 AND 2100),
    electricity_mwh REAL CHECK (electricity_mwh IS NULL OR electricity_mwh >= 0),
    lng_mwh REAL CHECK (lng_mwh IS NULL OR lng_mwh >= 0),             -- LNG 사용량 (열량 환산 MWh)
    water_m3 REAL CHECK (water_m3 IS NULL OR water_m3 >= 0),
    is_demo INTEGER NOT NULL DEFAULT 0,
    UNIQUE (site_id, year)
);

CREATE TABLE IF NOT EXISTS replacement_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL UNIQUE REFERENCES equipment_systems(id) ON DELETE CASCADE,
    strategy TEXT NOT NULL,                        -- 교체 / 성능 개량 / 수명 연장(정비) / 유지
    planned_year INTEGER CHECK (planned_year IS NULL OR planned_year BETWEEN 1950 AND 2100),
    estimated_cost REAL CHECK (estimated_cost IS NULL OR estimated_cost >= 0),
    criticality INTEGER NOT NULL DEFAULT 3 CHECK (criticality BETWEEN 1 AND 5),   -- 생산·운영 중요도
    status TEXT NOT NULL DEFAULT '계획',            -- 계획 / 예산 반영 / 투자사업 전환 / 완료 / 보류
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    rationale TEXT
);

-- ============================ Phase 6: Global ============================
CREATE TABLE IF NOT EXISTS fx_rates (
    currency TEXT PRIMARY KEY,                     -- ISO 4217 (USD, EUR, PLN ...)
    krw_per_unit REAL NOT NULL CHECK (krw_per_unit > 0),
    as_of TEXT NOT NULL,                           -- 기준일 (사용자 입력)
    source TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0
);

-- ============================ App settings (key/value, e.g. one-time flags) ============================
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================ Phase 7-2: common economic basis (versioned, insert-only) ============================
-- One company-wide set of economic assumptions. Each change is a NEW row (version = id); rows are never
-- updated, so every analysis can record which version it used. Existing lcc_studies keep their own values.
CREATE TABLE IF NOT EXISTS economic_basis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_years INTEGER NOT NULL CHECK (analysis_years BETWEEN 1 AND 60),
    discount_rate REAL NOT NULL CHECK (discount_rate >= 0 AND discount_rate < 1),
    inflation_rate REAL NOT NULL DEFAULT 0,
    energy_escalation REAL NOT NULL DEFAULT 0,
    maintenance_escalation REAL NOT NULL DEFAULT 0,
    basis TEXT NOT NULL DEFAULT 'nominal' CHECK (basis IN ('nominal','real')),
    effective_from TEXT NOT NULL,                  -- YYYY-MM-DD
    energy_escalation_low REAL,                    -- Phase 7-4: 비관 시나리오 에너지 가격 상승률 (NULL = 기준과 같음)
    energy_escalation_high REAL,                   -- Phase 7-4: 낙관 시나리오
    approved_by TEXT,
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================ Phase 7-3: AI-ready data (additive; existing tables unchanged) ============================
-- Data origin used on every measured value: 실측 (measured) / 추정 (estimated) / 제조사 자료 (vendor) / 기타
CREATE TABLE IF NOT EXISTS asset_events (                    -- 고장·수선·점검·정지 이벤트 (Engine 01·02)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL REFERENCES equipment_systems(id) ON DELETE CASCADE,
    event_date TEXT NOT NULL,                      -- YYYY-MM-DD
    event_type TEXT NOT NULL,                      -- 고장 / 수선 / 예방정비 / 점검 / 계획정지 / 기타
    downtime_hours REAL CHECK (downtime_hours IS NULL OR downtime_hours >= 0),
    production_loss REAL CHECK (production_loss IS NULL OR production_loss >= 0),   -- 생산 손실 (백만원)
    cost REAL CHECK (cost IS NULL OR cost >= 0),   -- 백만원
    cause TEXT,
    action TEXT,
    data_origin TEXT NOT NULL DEFAULT '실측',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS asset_readings (                  -- 기간별 설비 운영 측정 (Engine 01·02)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL REFERENCES equipment_systems(id) ON DELETE CASCADE,
    period_start TEXT NOT NULL,                    -- YYYY-MM-DD
    period_end TEXT NOT NULL,
    energy_use REAL CHECK (energy_use IS NULL OR energy_use >= 0),
    energy_unit TEXT,                              -- kWh / MWh / Nm3 / m3 ...
    operating_hours REAL CHECK (operating_hours IS NULL OR operating_hours >= 0),
    output REAL CHECK (output IS NULL OR output >= 0),   -- 생산량·처리량 (단위는 output_unit)
    output_unit TEXT,
    efficiency REAL CHECK (efficiency IS NULL OR efficiency >= 0),   -- 설비별 효율 지표 (COP, kW/RT 등)
    efficiency_unit TEXT,
    data_origin TEXT NOT NULL DEFAULT '실측',
    notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    UNIQUE (equipment_id, period_start, period_end)
);

CREATE TABLE IF NOT EXISTS investment_policies (             -- 사람이 정하는 투자 원칙 (Engine 04·05), 버전형
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    annual_budget REAL CHECK (annual_budget IS NULL OR annual_budget >= 0),   -- 백만원
    risk_tolerance TEXT,                           -- 보수적 / 중립 / 적극적
    weights_json TEXT,                             -- 우선순위 가중치 {"safety":..,"legal":..}
    mandatory_rules TEXT,                          -- 필수 투자 규칙 (안전·법규)
    assumptions_json TEXT,                         -- 대안 생성용 가정값 (예: 고효율 교체 효율 개선률)
    effective_from TEXT NOT NULL,
    approved_by TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS investment_outcomes (             -- 준공 후 성과: 예상 대비 실적 (Engine 05)
    -- 한 행 = 한 투자사업 · 한 지표 · 한 기간. expected 는 투자 결정 당시 예상치(LCC 대안 등), actual 은 실적.
    -- 생산량 보정·M&V 계산식은 검증 기준 확정 전까지 구현하지 않는다: adjusted_value 는 비워 두고
    -- verification_status 로 상태를 표시한다 ('검증 완료' 는 보정 방법이 정해진 경우에만 허용).
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    lcc_study_id INTEGER REFERENCES lcc_studies(id) ON DELETE SET NULL,      -- 예상치의 출처 (있으면)
    expected_source TEXT,                          -- 예: 'LCC 대안 C안', '투자심의 자료', '수기 입력'
    metric TEXT NOT NULL,                          -- 에너지 사용량 / 에너지 비용 / 유지관리비 / 생산량 / 고장 정지시간 / 기타
    unit TEXT NOT NULL,                            -- kWh, 백만원, ton, h ...
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    baseline_value REAL,                           -- 투자 전 기준선 (같은 기간 길이)
    expected_value REAL,                           -- 투자 결정 당시 예상한 투자 후 값
    actual_value REAL,                             -- 실적
    adjustment_method TEXT,                        -- 보정 방법 (검증 기준 확정 후 기록)
    adjusted_value REAL,                           -- 보정 후 실적 — 방법이 없으면 저장 불가
    verification_status TEXT NOT NULL DEFAULT '검증 기준 미확정'
        CHECK (verification_status IN ('검증 기준 미확정','미검증','검증 완료')),
    data_origin TEXT NOT NULL DEFAULT '실측',
    notes TEXT,
    UNIQUE (project_id, metric, period_start, period_end)
);

CREATE TABLE IF NOT EXISTS ai_runs (                         -- 엔진 실행 기록 (재현성)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engine TEXT NOT NULL,                          -- E01 ~ E05, narrative
    engine_version TEXT NOT NULL,
    economic_basis_id INTEGER REFERENCES economic_basis(id) ON DELETE SET NULL,
    policy_id INTEGER REFERENCES investment_policies(id) ON DELETE SET NULL,
    inputs_json TEXT NOT NULL,                     -- 입력 스냅샷
    outputs_json TEXT,
    sources_json TEXT,                             -- 사용한 데이터 행 [{"table":..,"id":..}]
    status TEXT NOT NULL DEFAULT '완료',            -- 완료 / 실패
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ai_recommendations (              -- AI 제안 + 사람 승인 (Engine 05)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES ai_runs(id) ON DELETE RESTRICT,
    target_type TEXT NOT NULL CHECK (target_type IN ('equipment','project','site','portfolio')),
    equipment_id INTEGER REFERENCES equipment_systems(id) ON DELETE SET NULL,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    site_id INTEGER REFERENCES sites(id) ON DELETE SET NULL,
    kind TEXT NOT NULL,                            -- 투자 필요성 / 대안 / 우선순위 / 예산 배분 / 보고서
    title TEXT NOT NULL,
    score REAL,
    evidence_json TEXT NOT NULL,                   -- 계산값 + 근거 (엔진 산출, 숫자의 유일한 출처)
    narrative TEXT,                                -- AI 설명문 (LLM, 계산값과 분리)
    confidence TEXT,                               -- 높음 / 보통 / 낮음 (데이터 충분도)
    status TEXT NOT NULL DEFAULT '제안' CHECK (status IN ('제안','검토중','승인','반려','보류','대체됨')),
    decided_by TEXT, decided_at TEXT, decision_note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS investment_decisions (           -- Phase 7-5d 제안 결정 이력 (append-only, 수정·삭제 없음)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recommendation_id INTEGER NOT NULL REFERENCES ai_recommendations(id) ON DELETE RESTRICT,
    equipment_id INTEGER REFERENCES equipment_systems(id) ON DELETE SET NULL,
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    decided_by TEXT,
    note TEXT,
    budget_year INTEGER,                           -- 승인 시 교체계획 연도
    plan_action TEXT NOT NULL,                     -- 연결 안 함 / 신규 생성 / 변경 / 변경 없음 / 보호(미변경)
    plan_before_json TEXT,                         -- 연결 전 교체계획
    plan_after_json TEXT,                          -- 연결 후 교체계획
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS data_imports (                   -- Phase 8-1 실제 데이터 가져오기 이력 (append-only)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    file_sha256 TEXT,
    sheets_json TEXT,                              -- 시트별 행 수
    created INTEGER NOT NULL DEFAULT 0,            -- 신규 반영
    updated INTEGER NOT NULL DEFAULT 0,            -- 변경 반영 (확인 후)
    unchanged INTEGER NOT NULL DEFAULT 0,          -- 기존과 같음
    skipped_changes INTEGER NOT NULL DEFAULT 0,    -- 변경 확인 안 해서 건너뜀
    errors INTEGER NOT NULL DEFAULT 0,             -- 오류 행 (건너뜀)
    failed INTEGER NOT NULL DEFAULT 0,             -- 반영 중 실패
    details_json TEXT,                             -- 오류·실패 행 목록
    actor TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS expert_assessments (             -- Phase 8-3 담당자 독립 평가 (append-only, 수정 = 새 행)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL REFERENCES equipment_systems(id) ON DELETE CASCADE,
    assessor TEXT NOT NULL,
    assessed_on TEXT NOT NULL,                     -- YYYY-MM-DD
    data_kind TEXT NOT NULL CHECK (data_kind IN ('실제', '가상')),   -- 가상 = 가상 평가자 (DEMO 설비만)
    need TEXT NOT NULL,                            -- 지금 필요 / 3년 안 / 필요 없음
    priority TEXT,                                 -- 상 / 중 / 하
    alternative TEXT,                              -- 현행 유지 / 동일 사양 교체 / 고효율 교체 / 기타
    basis TEXT,                                    -- 주된 근거
    memo TEXT,
    generator TEXT,                                -- 가상 평가 생성 규칙·시드 (실제는 NULL)
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS judgment_reviews (               -- Phase 8-3 AI 판단과 다른 평가의 사유 기록
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id INTEGER NOT NULL REFERENCES expert_assessments(id) ON DELETE CASCADE,
    equipment_id INTEGER NOT NULL REFERENCES equipment_systems(id) ON DELETE CASCADE,
    data_kind TEXT NOT NULL CHECK (data_kind IN ('실제', '가상')),
    topic TEXT NOT NULL,                           -- 교체 필요 여부 / 우선순위 등급 / 추천 대안
    ai_value TEXT,
    assessor_value TEXT,
    reason TEXT NOT NULL,                          -- 데이터 오류 / 데이터 부족 / AI 규칙이 모르는 사정 / 평가자 판단 재검토
    memo TEXT,
    ai_snapshot_json TEXT,                         -- 기록 시점의 AI 판단 (규칙이 바뀌어도 당시 비교 재현)
    reviewer TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS backtest_cases (                -- Phase 8-4 예측 vs 실적 (과거 사례 역검증)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_name TEXT NOT NULL,
    data_kind TEXT NOT NULL CHECK (data_kind IN ('실제', '가상', '공개 사례')),
    equipment_id INTEGER REFERENCES equipment_systems(id) ON DELETE SET NULL,
    equipment_label TEXT,                          -- 설비 종류·설명 (설비 대장에 없는 공개 사례)
    source_url TEXT,                               -- 공개 사례 출처 (필수)
    source_note TEXT,                              -- 출처에 적힌 그대로의 수치·쪽
    checked_on TEXT,                               -- 출처 확인일
    currency TEXT NOT NULL DEFAULT '백만원',        -- 사례 금액 단위 (공개 사례는 원문 통화)
    baseline_date TEXT,                            -- 기준 시점 (투자 결정일) — 이후 데이터는 예측에 쓰지 않음
    basis_applied TEXT,                            -- 당시 기준 / 현재 기준
    inputs_json TEXT,                              -- 투자 전 입력
    prediction_json TEXT,                          -- FIC 예측 스냅샷 (생성 시 고정, 다시 계산하지 않음)
    actual_capex REAL,
    actual_energy_saving REAL,                     -- 투자 후 연간 에너지비 절감 실적 (보정 전)
    actual_failure_after REAL,                     -- 투자 후 연간 고장·정지 비용 실적
    actual_value TEXT,                             -- 투자 후 평가: 가치 있었음 / 가치 없었음
    actual_note TEXT,
    generator TEXT,                                -- 가상 사례 생성 규칙·시드
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (                       -- 변경 이력 (append-only)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,
    row_id TEXT,
    action TEXT NOT NULL,                          -- INSERT / UPDATE / DELETE / UPSERT
    before_json TEXT,
    after_json TEXT,
    params_json TEXT,                              -- id 로 행을 찾을 수 없는 문장은 파라미터만 기록
    actor TEXT,
    at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_events_equip ON asset_events(equipment_id);
CREATE INDEX IF NOT EXISTS ix_readings_equip ON asset_readings(equipment_id);
CREATE INDEX IF NOT EXISTS ix_reco_status ON ai_recommendations(status);
CREATE INDEX IF NOT EXISTS ix_decision_reco ON investment_decisions(recommendation_id);
CREATE INDEX IF NOT EXISTS ix_audit_table ON audit_log(table_name, row_id);

-- ============================ Phase 7-4: equipment efficiency data (for high-efficiency replacement) ============================
CREATE TABLE IF NOT EXISTS equipment_efficiency (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id INTEGER NOT NULL UNIQUE REFERENCES equipment_systems(id) ON DELETE CASCADE,
    current_efficiency REAL CHECK (current_efficiency IS NULL OR current_efficiency > 0),   -- NULL → 최근 운영 측정값 사용
    new_efficiency REAL NOT NULL CHECK (new_efficiency > 0),        -- 신규(고효율) 설비 효율
    unit TEXT NOT NULL,                                             -- COP, kW/RT, % ...
    higher_is_better INTEGER NOT NULL DEFAULT 1 CHECK (higher_is_better IN (0,1)),
    source TEXT,                                                    -- 제조사 견적, 성능시험 등
    data_origin TEXT NOT NULL DEFAULT '제조사 자료',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

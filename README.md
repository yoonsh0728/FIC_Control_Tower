# FIC Control Tower
**Facility Investment & Construction Control Tower — Owner's Facility Investment & Project Management Platform**

> 개인 포트폴리오용 가상 시스템입니다. 특정 기업의 공식 시스템이 아니며, 모든 샘플은 `[DEMO]` 로 표시된 가상 데이터입니다.
> 계산은 개략 검토용이며 실제 설계 승인·법정 검토를 대체하지 않습니다.

발주처(Owner) 관점에서 **투자 의사결정 → 기술검토 → 프로젝트 통제 → 시설 운영**을 다루는 범용(산업 비종속) 플랫폼입니다.
시공사 현장관리 기능(Shop drawing, 물량, 작업일보, 자재반입 등)은 의도적으로 범위에서 제외했습니다.

## 실행
```bash
pip install -r requirements.txt
python -m database.seed_data          # (선택) DEMO DATA 로드 — 앱 실행과 분리됨
streamlit run app.py
python -m pytest -q tests             # 테스트
```
- DB: `data/fic_control_tower.db` (환경변수 `FIC_DB_PATH` 로 변경 가능)
- `init_db()` 는 멱등이며 **사용자 데이터를 초기화하지 않습니다**. DEMO DATA는 `is_demo=1` 로 구분되며 `--reset` / 사이드바에서 DEMO만 삭제·재로드할 수 있습니다.
- 금액 단위: **백만원 (KRW million)**

## 아키텍처
```
 UI (Streamlit pages/)  ──►  components/ (sidebar, KPI cards, charts, forms)
        │
        ▼
 services/ (순수 Python 계산 — UI·DB 비의존, 단위테스트 대상)
   capex_calculator · project_calculator · investment_analyzer · portfolio_metrics
   utility_calculator(P2) · lcc_calculator(P3) · report_generator(Excel)
        │
        ▼
 database/db.py (모든 SQL·검증 집중 → PostgreSQL 전환 지점)  ──►  SQLite (schema.sql)
```
- 계산은 서비스 계층에서만 수행 → 향후 Claude API 보고서 기능은 **계산 결과를 입력으로만** 사용 (AI가 수치를 생성하지 않음).
- 검증은 2중: `db.py` 의 `ValidationError` (사용자 메시지) + SQLite `CHECK`/`FOREIGN KEY` 제약 (백스톱).

## ERD (Phase 1)
```mermaid
erDiagram
  industries ||--o{ sites : classifies
  facility_types ||--o{ sites : classifies
  sites ||--o{ projects : "hosts (RESTRICT delete)"
  sites ||--o{ energy_costs : has
  projects ||--o{ capex_items : "CASCADE"
  cost_categories ||--o{ capex_items : categorizes
  projects ||--o{ investment_alternatives : "CASCADE"
  projects ||--o{ risks : "CASCADE"
  projects ||--o{ monthly_expenditures : "CASCADE"
  sites { int id PK; text name UK; text country; real gfa_m2; int aging_score; int is_demo }
  projects { int id PK; int site_id FK; text name; text investment_type; real approved_budget; real contract_amount; real change_amount; real expected_additional; text review_status }
  capex_items { int id PK; int project_id FK; int category_id FK; real amount; text basis }
  investment_alternatives { int id PK; int project_id FK; text label; real initial_capex; real annual_energy_cost; real annual_maintenance_cost; real annual_benefit; int operational_stability }
```

## 디자인 시스템 (v0.2)
- Global Enterprise Dashboard 스타일: 네이비 사이드바 + 라이트 그레이 캔버스 + 화이트 카드 (radius 10px, 1px 테두리)
- 폰트: Pretendard (앱 내장 `static/fonts`, OFL) · 숫자 tabular · 금액 표기 ₩M/₩B (DB 단위 백만원)
- 공통 컴포넌트: `components/sidebar.py`(셸·CSS·Global View 필터·헤더), `kpi_cards.py`(아이콘 KPI 카드), `charts.py`(Plotly 스타일),
  `format.py`(통일 포맷), `icons.py`(SVG 아이콘) · 상태색: 예산 초과/부족 = 빨강, 정상 = 중립
- 대시보드 표시용 분류(프로젝트 상태·지역)는 `services/dashboard_data.py`에 규칙 명시 — 기존 계산 로직은 변경하지 않음
- 반응형: KPI 6→3→2열, 모바일에서 사이드바 자동 접힘, 컬럼 자동 스택

## Phase 2 — Engineering Review
- **유틸리티 수요·용량**: 전력/냉동/압축공기/용수/열원/공조/배기/소방/특수 · 부하 목록(근거 기록) → 연결부하, 동시사용률, 설계 여유율,
  총수요(기존+신규), 여유/부족, 예비율, 증설 필요량, 전력은 kW→kVA(역률) · 단위 변환·불일치 검증 (1 USRT = 3.51685 kW)
- **설비 투자 검토**: 5대 핵심 설비 + 사용자 정의 설비 · 용량 부족, 내용연수, 상태 → 교체·증설 판정, 투자비·에너지비·유지관리비·교체비·절감액, 단순 회수기간
- **설계 대안 검토**: 7개 기술 기준 가중 점수 + 개략 생애비용 PV · 판정(적정/조건부 적정/보완 필요/재검토 필요) · 판단 근거·보완 요청 필수
- 사업장 상세 화면에 유틸리티 판정·설비 판정 요약 연동

## Phase 3 — LCC & Investment Analysis
- 범용 LCC 엔진 `services/lcc_calculator.py` (설비 비종속): 초기투자, 에너지(사용량×단가), 유지관리비, 정기 교체비, 잔존가치,
  분석기간·할인율·물가·에너지/유지관리비 상승률, 명목/실질(Fisher) 기준 — 두 기준의 PV 동일성 테스트
- LCC·NPV·ROI·단순/할인 회수기간을 **동일 현금흐름·동일 할인 기준**으로 산정 (NPV = LCC기준 − LCC대안), 순절감 ≤ 0 → 회수 불가
- 연도별 현금흐름, 누적비용, LCC 구성, 비재무 평가(공급 안정성·생산중단 위험·유지관리·가용성·증설·운영 리스크), NPV 민감도(Tornado)
- 투자 타당성 보고서 Excel (Summary·Assumptions·Inputs·Results·대안별 CF·Non-financial·Sensitivity) — 문안은 계산 결과만으로 생성
- 화면: Investment Planning › LCC · 경제성 분석, Facility Lifecycle › Lifecycle Investment

## 화면 구조
| 메뉴 | Phase 1 상태 |
|---|---|
| 01 Executive Dashboard | KPI 10종, 국가/사업장/진행률/월별집행/예산 vs 예상준공/공종비중/리스크매트릭스/에너지/우선순위/심의대기, 상세 이동 |
| 02 Facility Portfolio | 사업장 CRUD, 필터, 산업·시설유형 사용자 추가, 사업장 상세(관련 프로젝트·CAPEX·에너지) |
| 03 Investment Planning | 투자사업 CRUD(사업장 연결), CAPEX 항목 CRUD·자동집계·산출식, 공종 사용자 추가, 투자대안 비교(절대/증분), Excel 내보내기 |
| 04 Engineering Review | 유틸리티 수요·용량, 설비 투자 검토, 설계 대안 검토, 설비 분류 관리 |
| 05~06 | Phase 4/5 예정 (05는 리스크 조회만) |

## 핵심 계산 (services/)
- 총 CAPEX = Σ 공종별 투자비 · 연면적당 투자비 = 총 CAPEX / 연면적 · 예비비율 = 예비비/(총액−예비비)
- 예상 준공금액 = 계약금액 + 계약변경 증감액 + 예상 추가비용 *(계약 전이면 산정하지 않음)*
- 예산 편차 = 예상 준공금액 − 승인예산, 편차율 = 편차/승인예산×100 *(승인예산 0 → 계산 불가)*
- 공정 편차 = 실적 − 계획 · Risk Score = 가능성 × 영향도
- 대안 비교: NPV = 연간순편익×연금현가계수 − 초기투자, 단순 회수기간(순편익 ≤ 0 → 회수 불가),
  **증분 분석**(기준 대안 대비 ΔCAPEX·Δ순편익), 재무+기술·운영 가중 종합점수 (최저가 자동추천 아님)
- Phase 1 가정: 연간 금액 일정, 상승률·잔존가치·교체비 미반영 → Phase 3 LCC 엔진에서 고도화

## Phase 4 — Project Management (owner level)
- 테이블: `contracts`, `change_orders`, `milestones`, `monthly_plans`, `decisions` (+ `risks` CRUD)
- 계산: `services/project_control.py` — EVM(PV·EV·AC·CPI·SPI·EAC·VAC·TCPI), S-curve, 마일스톤 지연, 설계변경 요약, 낙찰률, 잠재 준공금액
- 조립: `services/pm_service.py` — 프로젝트 번들, 포트폴리오 표, 대장↔프로젝트 관리값 정합성 점검(자동 덮어쓰기 없음, 사용자가 "반영" 클릭 시에만 저장)
- 보고: `report_generator.export_monthly_report` — Cover·Narrative·Cost·EVM·Milestones·Changes·Risks·Decisions
- 대시보드: 월별 추이에 계획(Plan) 연결, Pending Decisions 를 의사결정 대장 기준으로 표시
- 범위 제외: 시공사 현장 관리(시공도, 물량, 작업일보, 자재 반입, 검측)

## Phase 5 — Facility Lifecycle
- 자산 대장 = Engineering Review 설비(`equipment_systems`) 재사용 (중복 테이블 없음)
- 테이블: `om_costs`(운영·유지관리비), `energy_usage`(전력·LNG·용수 사용량), `replacement_plans`(설비별 대응 전략·계획 연도·예상 비용·중요도·투자사업 연결)
- 계산: `services/lifecycle_calculator.py` — 잔존수명, 교체 시기(계획 우선 → 설치+내용연수), Lifecycle Risk(상태×중요도), 10년 교체 소요(비용 미산정 별도), EUI, 전력 단가, YoY, 유지비/교체비 비율
- 화면: 자산·장기 교체계획 / 운영·유지관리비 / 에너지 관리 / LCC·교체 의사결정(Phase 3)

## Phase 6 — AI & Global
- **AI Assistant** (`services/ai_assistant.py`, `components/ai_panel.py`): Executive Dashboard 하단 Q&A·경영진 요약·리스크 우선순위, Project Management 월간 보고 탭의 AI 코멘트
  - Claude API (`claude-opus-5-5`, 스트리밍, 서버측 refusal fallback). DB에서 만든 fact sheet 만 전달하고, 화면에서 그대로 확인 가능
  - 인증: `ant auth login` 또는 `ANTHROPIC_API_KEY`. 인증이 없거나 웹 링크 버전이면 AI 기능만 꺼지고 나머지는 동작
- **Global 비교 · 통화** (Facility Portfolio 탭): 국가별 사업장·CAPEX·예산·에너지·O&M·면적당 에너지비, 표시 통화 전환
  - 환율은 `fx_rates` 에 사용자가 입력한 값만 사용 (자동 조회·추정 없음). DEMO 환율은 고정 예시값
- **PostgreSQL 준비**: `python -m database.export_data <dir>` (외래키 순서 CSV), `docs/POSTGRESQL_MIGRATION.md`

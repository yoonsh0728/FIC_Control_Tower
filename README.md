# FIC Control Tower
**Facility Investment & Construction Control Tower — Owner's Facility Investment & Project Management Platform**

> 개인 포트폴리오용 가상 시스템입니다. 특정 기업의 공식 시스템이 아니며, 모든 샘플은 `[DEMO]` 로 표시된 가상 데이터입니다.
> 계산은 개략 검토용이며 실제 설계 승인·법정 검토를 대체하지 않습니다.

발주처(Owner) 관점에서 **투자 의사결정 → 기술검토 → 프로젝트 통제 → 시설 운영**을 다루는 범용(산업 비종속) 플랫폼입니다.
시공사 현장관리 기능(Shop drawing, 물량, 작업일보, 자재반입 등)은 의도적으로 범위에서 제외했습니다.

## 빠른 시작

### Windows (권장 순서)
1. **Python 3.11 ~ 3.13** 설치: https://www.python.org/downloads/ (설치 화면에서 *Add python.exe to PATH* 체크)
2. ZIP 압축을 풀고 폴더를 엽니다 (경로에 한글이 있어도 동작하지만, `C:\FIC_Control_Tower` 처럼 짧은 경로를 권장).
3. `setup_windows.bat` 더블클릭 → `.venv` 가상환경 생성 + `requirements.txt` 설치 (최초 1회, 1~3분)
   - Python 3.13 → 3.12 → 3.11 순으로 자동 선택. 설치 실패 시 오류 마지막 부분을 화면에 보여주고 전체 로그는 `setup_log.txt` 에 남깁니다.
   - 다시 실행해도 `data/` (내 DB)와 `.env` 는 건드리지 않습니다.
4. (선택) PostgreSQL 을 쓰려면 `.env.example` 을 `.env` 로 복사해 `FIC_DATABASE_URL` 을 채웁니다. 비밀번호·API Key 는 코드가 아니라 `.env` 에만 넣습니다 (`.env` 는 Git·ZIP 제외). 비워 두면 SQLite.
5. `run_windows.bat` 더블클릭 → 몇 초 뒤 브라우저에서 **http://localhost:8501** 이 자동으로 열립니다. 종료는 창에서 `Ctrl+C`.
6. (선택) `test_windows.bat` → 자동 테스트 실행

명령 프롬프트(PowerShell)로 직접 실행할 경우:
```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```

### macOS / Linux
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
pip install -r requirements-dev.txt && python -m pytest -q     # 테스트 (선택)
```

### 처음 실행하면
- DB는 **비어 있는 상태**로 시작합니다. 둘러보려면 사이드바 **Demo data → Demo data 로드** (모든 샘플은 `[DEMO]` 표시, `is_demo=1`).
- 실제 데이터를 입력한 뒤 **Demo data 삭제**를 누르면 DEMO 행만 지워지고 사용자 데이터는 그대로 남습니다.
- 금액 단위: **백만원 (KRW million)**

## PC · 스마트폰 (반응형 웹)
설치 앱 없이 **웹 링크 하나로 PC와 스마트폰에서 같은 화면·같은 데이터**를 사용합니다.
- 화면 폭 760px 이하(스마트폰)에서 자동 전환: 좌측 메뉴는 상단 **☰ 메뉴** 버튼으로 여닫는 접이식 메뉴, 메뉴를 누르면 자동으로 닫힘
- KPI 카드 6열 → 3열(태블릿) → 2열(스마트폰), 폼의 여러 열 입력칸은 한 열로 세로 배치
- 버튼·입력창·탭 최소 높이 44px(터치 기준), 입력 글자 16px (아이폰에서 입력 시 화면 확대 방지)
- 표는 좌우 스크롤, 차트는 화면 폭에 맞춰 크기 조정
- 사업장·투자사업·CAPEX·대안 등록/수정/삭제를 스마트폰에서도 동일하게 사용 (브라우저 시나리오 테스트로 확인, `tests/e2e/`)
- 760px 초과(PC) 화면의 디자인과 기능은 변경 없음

접속 방법
- **어디서나 (권장):** Streamlit Community Cloud 에 배포한 `https://<이름>.streamlit.app` 링크 → PC·폰 공용. 데이터 유지를 위해 PostgreSQL 사용 (아래).
- **같은 Wi-Fi 안에서:** `run_windows.bat` 은 보안상 **내 PC(localhost)에서만** 열리도록 실행합니다. 폰에서 접속하려면
  **`run_mobile_windows.bat`** 을 더블클릭 → 창에 표시되는 주소 (예: `http://192.168.0.10:8501`) 를 폰 브라우저에 입력 (PC와 폰이 같은 Wi-Fi).
  Windows 방화벽이 묻으면 *개인 네트워크* 허용.

## 데이터 저장 · 영속성
저장소는 두 가지 중 선택합니다 (코드 수정 없음, 환경변수 하나):
- **SQLite (기본)** — 설정 없이 `data/fic_control_tower.db` 파일에 저장. 내 PC 에서 혼자 쓸 때.
- **PostgreSQL** — `FIC_DATABASE_URL` 을 설정하면 DB 서버에 저장. Streamlit Cloud 배포·장기 운영용 (재시작해도 유지).
  기존 SQLite 데이터는 `python -m database.migrate_to_postgres` 로 검증과 함께 옮깁니다 → [`docs/POSTGRESQL_MIGRATION.md`](docs/POSTGRESQL_MIGRATION.md)

| 항목 | 위치 / 방법 |
|---|---|
| 데이터베이스 | SQLite: `data/fic_control_tower.db` (`FIC_DB_PATH` 로 변경) · PostgreSQL: `FIC_DATABASE_URL` |
| 스키마 | `database/schema.sql` — 앱 시작 시 `init_db()` 가 **없는 테이블만** 생성 (멱등, 기존 데이터 삭제·초기화 없음) |
| DEMO / 사용자 구분 | 주요 테이블의 `is_demo` 컬럼 (1 = DEMO). 사용자 입력은 항상 0 |
| 백업 | SQLite: 사이드바 **데이터 백업 · 복원 → 백업 파일 만들기 → DB 백업 다운로드** · PostgreSQL: DB 서비스 자동 백업 / `pg_dump` |
| 복원 | 같은 메뉴에서 `.db` 업로드 → **복원 실행**. 파일 검사(SQLite 여부·무결성·필수 테이블) 후 교체하며, 교체 전 DB는 `data/backups/before_restore_*.db` 로 자동 보관. 구버전 백업도 복원 후 새 테이블이 자동 추가됨 |
| CSV 내보내기 | 같은 메뉴 **CSV 내보내기** (전체 37개 테이블, FK 순서, UTF-8) 또는 `python -m database.export_data export/` |
| Excel 보고서 | `generated_reports/` (Git 제외) |

**지원하지 않는 것 (명시)**
- SQLite ↔ PostgreSQL **자동 이전·자동 동기화는 없습니다.** 저장소를 바꿔도 데이터가 따라가지 않으며, 두 저장소는 서로 독립입니다.
  제공되는 것은 **수동 1회 복사 도구** `python -m database.migrate_to_postgres` (SQLite → PostgreSQL 한 방향, 대상이 비어 있어야 함, 행 수·합계 검증) 뿐입니다. PostgreSQL → SQLite 도구는 없습니다 (CSV 내보내기로 보관).
- `.db` 백업 다운로드·복원 버튼은 SQLite 전용입니다. PostgreSQL 에서는 숨겨지며 DB 서비스의 백업 / `pg_dump` 를 사용합니다.

> **Streamlit Community Cloud 주의:** 클라우드 서버의 디스크는 재시작·재배포 시 초기화됩니다. 클라우드에서 실제 데이터를 입력한다면
> **PostgreSQL(`FIC_DATABASE_URL`)을 사용**하세요. SQLite 로 둔다면 작업 후 **DB 백업 다운로드**, 다시 열었을 때 **복원**이 필요합니다.

## 배포 (GitHub · Streamlit Community Cloud)
자세한 순서는 [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). 요약:
1. GitHub에 저장소를 만들고 이 폴더를 push (`data/*.db`, 백업, 보고서, secrets 는 `.gitignore` 로 제외됨)
2. https://share.streamlit.io → **Create app** → 저장소 / 브랜치 `main` / Main file `app.py` / Python 3.12
3. **Advanced settings → Secrets** 에 `.streamlit/secrets.toml.example` 참고해 입력
   - `FIC_DATABASE_URL` : PostgreSQL 주소 (실제 데이터를 클라우드에 보관할 때 **필수**)
   - `FIC_AUTO_DEMO = "1"` : 빈 DB로 처음 열릴 때 DEMO 자동 로드 (공개 데모용)
   - `ANTHROPIC_API_KEY` : AI Assistant 사용 시에만

## 환경변수 / Secrets
| 이름 | 기본값 | 설명 |
|---|---|---|
| `FIC_DATABASE_URL` | (없음 = SQLite) | PostgreSQL 주소 `postgresql://user:pass@host:5432/db?sslmode=require`. `DATABASE_URL` 도 인식 |
| `FIC_DB_PATH` | `data/fic_control_tower.db` | SQLite 파일 위치 (PostgreSQL 미사용 시) |
| `FIC_AUTO_DEMO` | (꺼짐) | `1` 이면 DB가 비어 있을 때 최초 1회 DEMO 로드. DEMO를 직접 삭제한 뒤에는 다시 로드하지 않음 |
| `ANTHROPIC_API_KEY` | (없음) | AI Assistant. 없으면 AI 패널만 꺼지고 나머지 기능은 정상 |
| `FIC_AI_MODEL` | `claude-opus-5-5` | AI 모델 |

## Phase 7 — AI-Ready Architecture (진행 중)
현황·변경 파일·테스트 결과: [`docs/PHASE7_STATUS.md`](docs/PHASE7_STATUS.md)
- **7-1** 내용연수 판정 기준 통일(`services/asset_rules.py`), 기준 대안 회수기간 점수 수정, LCC 엔진 IRR
- **7-2** 공통 경제성 기준(`economic_basis`, 버전·insert-only) · 엔진 교차 확인
- **7-3** AI용 테이블(`asset_events`, `asset_readings`, `investment_policies`, `investment_outcomes`, `ai_runs`, `ai_recommendations`, `audit_log`),
  Facility Lifecycle › Asset History 탭(이력·측정 입력, 데이터 충분도, 변경 이력)
- **7-4** **Settings (공통 설정)** 화면: 공통 경제성 기준(기본 15년 · 5.0 % · 에너지 2.0 %, 비관 1.0 / 낙관 3.0) · 투자 정책(가중치 40/25/20/15, 합계 100 검증 · 예산 · 고효율 개선률 10 %) · 설비 효율 데이터 · 기준 변경 전후 비교.
  **AI Investment Analyst (AI 투자분석)** 화면: 대안 생성 → LCC 엔진 경제성(시나리오) → 정책 가중치 우선순위 → 근거와 함께 제안 저장·승인. 정책값은 `config.py`, 계산은 `services/ai/analyst.py`
- 원칙: 기존 계산식 변경 없음(추가만), AI 제안은 근거·출처 필수, 승인·반려는 사람만, 숫자는 계산 엔진에서만

## 테스트 결과
최종 검증 결과와 실행/미실행 구분: [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md)

## 문제 해결
- `'streamlit' is not recognized` → `run_windows.bat` 을 쓰거나 `.venv\Scripts\python.exe -m streamlit run app.py` 로 실행
- 포트 사용 중 → `python -m streamlit run app.py --server.port 8502`
- `pip install` 실패 → Python 버전 확인 (3.11~3.13), 회사망이면 프록시 설정 필요
- `PostgreSQL 에 연결할 수 없습니다` → 주소·비밀번호·`?sslmode=require` 확인, DB 서비스의 외부 접속 허용 확인
- 화면이 빈 상태 → 정상입니다. 사이드바 **Demo data 로드** 또는 데이터 입력

## 프로젝트 구조
```
app.py                 진입점 (streamlit run app.py)
config.py              경로·단위·디자인 토큰·환경변수
pages/                 8개 메뉴 화면 (01_dashboard ~ 08_settings)
components/            사이드바·KPI·차트·AI 패널 등 UI 부품
services/              계산 로직 (CAPEX·EVM·LCC·수명주기·환율·AI) — UI/DB 비의존
database/              schema.sql · db.py(모든 SQL) · pg.py(PostgreSQL 어댑터) · migrate_to_postgres.py
                       seed_data.py(DEMO) · export_data.py(CSV)
tests/                 pytest (계산·DB·백업·UI·PostgreSQL) — SQLite/PostgreSQL 양쪽에서 실행 가능
static/fonts/          Pretendard 폰트 (OFL)
data/                  SQLite DB (Git 제외)
docs/                  배포·PostgreSQL 전환 가이드, 스크린샷
.streamlit/            테마(config.toml) · secrets 예시
web/                   (실험) 브라우저 전용 빌드 — 현재 claude.ai 링크에서는 동작하지 않음. 정식 실행은 위 방법 사용
```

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
| 02 Facility Intelligence | 사업장 CRUD, 필터, 산업·시설유형 사용자 추가, 사업장 상세(관련 프로젝트·CAPEX·에너지) |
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
- **Global 비교 · 통화** (Facility Intelligence 탭): 국가별 사업장·CAPEX·예산·에너지·O&M·면적당 에너지비, 표시 통화 전환
  - 환율은 `fx_rates` 에 사용자가 입력한 값만 사용 (자동 조회·추정 없음). DEMO 환율은 고정 예시값
- **PostgreSQL 준비**: `python -m database.export_data <dir>` (외래키 순서 CSV), `docs/POSTGRESQL_MIGRATION.md`

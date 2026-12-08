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

## 화면 구조
| 메뉴 | Phase 1 상태 |
|---|---|
| 01 Executive Dashboard | KPI 10종, 국가/사업장/진행률/월별집행/예산 vs 예상준공/공종비중/리스크매트릭스/에너지/우선순위/심의대기, 상세 이동 |
| 02 Facility Portfolio | 사업장 CRUD, 필터, 산업·시설유형 사용자 추가, 사업장 상세(관련 프로젝트·CAPEX·에너지) |
| 03 Investment Planning | 투자사업 CRUD(사업장 연결), CAPEX 항목 CRUD·자동집계·산출식, 공종 사용자 추가, 투자대안 비교(절대/증분), Excel 내보내기 |
| 04~06 | Phase 2/4/5 예정 (05는 리스크 조회만) |

## 핵심 계산 (services/)
- 총 CAPEX = Σ 공종별 투자비 · 연면적당 투자비 = 총 CAPEX / 연면적 · 예비비율 = 예비비/(총액−예비비)
- 예상 준공금액 = 계약금액 + 계약변경 증감액 + 예상 추가비용 *(계약 전이면 산정하지 않음)*
- 예산 편차 = 예상 준공금액 − 승인예산, 편차율 = 편차/승인예산×100 *(승인예산 0 → 계산 불가)*
- 공정 편차 = 실적 − 계획 · Risk Score = 가능성 × 영향도
- 대안 비교: NPV = 연간순편익×연금현가계수 − 초기투자, 단순 회수기간(순편익 ≤ 0 → 회수 불가),
  **증분 분석**(기준 대안 대비 ΔCAPEX·Δ순편익), 재무+기술·운영 가중 종합점수 (최저가 자동추천 아님)
- Phase 1 가정: 연간 금액 일정, 상승률·잔존가치·교체비 미반영 → Phase 3 LCC 엔진에서 고도화

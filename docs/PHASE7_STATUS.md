# Phase 7 — AI-Ready Architecture 진행 현황

기준일 2026-12-13 · 설계서: Phase 7 진단·설계 문서 (프로젝트 문서, 승인 범위 7-1~7-3)

Phase 7의 목표는 AI 기능을 먼저 붙이는 것이 아니라, AI가 같은 데이터와 같은 기준으로 판단할 수 있는 구조를 만드는 것이다.
원칙: 기존 테이블·컬럼·계산식은 바꾸지 않고 추가만 한다(7-1의 승인된 기준 통일 제외). 숫자는 계산 엔진에서만 나오고, LLM은 설명만 한다.

## 단계별 상태

| 단계 | 내용 | 상태 | PR |
|---|---|---|---|
| 7-1 | 내용연수 판정 기준 통일, 기준 대안 회수기간 점수 수정, IRR | 구현 완료 · 테스트 완료 | #1 |
| 7-2 | 공통 경제성 기준(버전), 화면별 적용 기준 표시, 엔진 교차 확인 | 구현 완료 · 테스트 완료 | #2 |
| 7-3 | AI용 테이블 7개, 설비 이력·측정 입력 화면, 변경 이력, 데이터 충분도 | 구현 완료 · 테스트 완료 | #3 |
| 7-4 | AI Investment Analyst v0 (필요성 진단 · 대안 생성 · 경제성 · 근거 저장) | 미완성 (다음 단계) | — |
| 7-5 | 예산 최적화 v0 + 승인 대기함 | 미완성 | — |
| 7-6 | LLM 검토 보고서 + 숫자 대조 | 미완성 | — |

### 추가 검증 필요
- ESCO 투자 분석 · 생산량 보정 · 검증 실적(M&V) · 투자성과 검증: 이 저장소에 코드가 없음. `investment_outcomes` 테이블은 자리만 만들었고, 보정 계산식은 해당 코드 확인 후 그 기준에 맞춘다.
- Windows 실행(`run_windows.bat`)은 이번 단계에서 실행해 보지 않음.
- 실제 Claude API 호출(기존 AI Assistant)은 API 키가 없는 환경이라 미검증.

## 7-1 판정 기준 통일
- `services/asset_rules.life_state`: 초과 = 잔존수명 < 0, 임박 = 0 ≤ 잔존수명 ≤ 내용연수 × 20 % (반올림 없음). Engineering Review · Facility Lifecycle · 사업장 상세가 같은 함수를 쓴다.
- 대안 비교 종합점수: 기준 대안(추가 투자 없음)의 투자회수기간 항목은 '해당 없음' → 최저점.
- IRR: LCC 엔진 `compare()`가 NPV와 같은 증분 현금흐름으로 계산. 항상 명목 IRR(실질 기준이면 Fisher 환산). 해가 없으면 None + 비고, 부호가 여러 번 바뀌면 경고.

## 7-2 공통 경제성 기준
- `economic_basis` (insert-only, 버전 = id). 미설정이면 LCC 엔진 기본값(20년 · 6 % · 물가 2 % · 에너지 3 % · 유지관리 2.5 % · 명목)을 "기본값(미설정)"으로 표시.
- `services/economic_basis.py`: `current()`, `differences()`, `cross_check()`.
- 교차 확인: 대안 비교(일정 현금흐름) 입력을 LCC 엔진에 넣어 같은 조건이면 NPV가 같음을 확인(테스트), 공통 기준 NPV·IRR을 참고값으로 표시.

## 7-3 AI용 데이터 구조
| 테이블 | 용도 | 화면 |
|---|---|---|
| `asset_events` | 고장·수선·점검·정지 이력 (정지시간, 비용, 생산 손실, 원인, 조치, 데이터 출처) | Facility Lifecycle › Asset History |
| `asset_readings` | 기간별 에너지 사용량·가동시간·생산량·효율 (데이터 출처) | Facility Lifecycle › Asset History |
| `investment_policies` | 예산 한도·위험 허용·가중치·필수 규칙·대안 생성 가정 (버전) | 7-4에서 화면 추가 |
| `investment_outcomes` | 준공 후 기준선 대비 실적, 보정 방법, 보정 후 절감액 | 7-4 이후 (ESCO·M&V 기준 확인 후) |
| `ai_runs` | 엔진 실행 기록: 엔진·버전·경제성 기준·정책·입력·결과·사용한 데이터 행 | 7-4 |
| `ai_recommendations` | AI 제안: 근거(evidence, 출처 필수), AI 설명문(분리), 신뢰도, 상태(제안→검토중→승인/반려/보류→대체됨), 결정자 | 7-5 |
| `audit_log` | 변경 이력: `db.execute()`를 거치는 모든 등록·수정·삭제를 같은 트랜잭션에 기록 | Asset History › Change History |

- 변경 이력 범위: `WHERE id=?` 로 지정되는 수정·삭제는 변경 전·후 행 전체, 그 외(연도·월 기준 upsert)는 파라미터를 기록. DEMO 로드는 기록하지 않음. 부모 삭제로 함께 지워지는 하위 행은 개별 기록하지 않음(부모 삭제 기록이 근거). 사용자 이름은 로그인 도입 전까지 환경변수 `FIC_USER`(기본 `app`).
- AI 제안 통제: 근거와 데이터 출처가 없는 제안은 저장 거부. 승인·반려는 결정자 이름 필수, 승인 후 되돌리기 없음(새 제안으로 대체).
- 데이터 충분도(`services/ai/sufficiency.py`): 낮음 = 설치연도·내용연수·상태 중 누락 → 판정 보류 · 보통 = 중요도 누락 또는 이력 3개 연도 미만 → 규칙 판정만 · 높음 = 모두 입력 + 3개 연도 이상 이력.

## 테스트 (2026-12-13)
- SQLite: 207 passed, 4 skipped (PostgreSQL 전용)
- PostgreSQL 16 (로컬 설치, `FIC_TEST_DATABASE_URL`): 207 passed, 4 skipped(SQLite 파일 전용)
- 화면: Chromium 1440px · 390px에서 Economic Basis, Asset History 탭 확인, 가로 넘침 없음 (scrollWidth = viewport)
- 7-1 전후 비교(DEMO): 설비 판정 변화 0건, 대안 종합점수 변화 4건(순위 변화 없음) — PR #1 참조

## 변경 파일 (7-1 ~ 7-3)
- 신규: `services/asset_rules.py`, `services/economic_basis.py`, `services/ai/__init__.py`, `services/ai/sufficiency.py`,
  `components/basis_view.py`, `components/asset_history_view.py`, `tests/test_phase7_consistency.py`, `tests/test_economic_basis.py`, `tests/test_ai_data.py`, `docs/PHASE7_STATUS.md`
- 수정: `database/schema.sql`(테이블 추가만), `database/db.py`, `database/export_data.py`, `database/seed_data.py`,
  `services/utility_calculator.py`, `services/lifecycle_calculator.py`, `services/investment_analyzer.py`, `services/lcc_calculator.py`,
  `services/lcc_service.py`, `services/report_generator.py`, `components/lcc_view.py`, `pages/03_investment_planning.py`,
  `pages/04_engineering_review.py`, `pages/06_facility_lifecycle.py`, `tests/test_ui.py`, `README.md`

## 다음 단계 (7-4 착수 전 결정 필요)
1. 공통 경제성 기준 값(분석기간·할인율·상승률) 확정 — 기준에 따라 DEMO 대안의 NPV 부호가 바뀜(PR #2 표)
2. 투자 정책: 연간 예산 한도, 우선순위 가중치(안전·법규·생산중단·중요도·경제성), 고효율 교체 효율 개선률 등 대안 생성 가정값
3. ESCO·M&V 코드 위치

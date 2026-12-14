# Phase 7 — AI-Ready Architecture 진행 현황

기준일 2026-12-14 · 설계서: Phase 7 진단·설계 문서 (프로젝트 문서, 승인 범위 7-1~7-4)

Phase 7의 목표는 AI 기능을 먼저 붙이는 것이 아니라, AI가 같은 데이터와 같은 기준으로 판단할 수 있는 구조를 만드는 것이다.
원칙: 기존 테이블·컬럼·계산식은 바꾸지 않고 추가만 한다(7-1의 승인된 기준 통일 제외). 숫자는 계산 엔진에서만 나오고, LLM은 설명만 한다.

## 단계별 상태

| 단계 | 내용 | 상태 | PR |
|---|---|---|---|
| 7-1 | 내용연수 판정 기준 통일, 기준 대안 회수기간 점수 수정, IRR | 구현 완료 · 테스트 완료 | #1 |
| 7-2 | 공통 경제성 기준(버전), 화면별 적용 기준 표시, 엔진 교차 확인 | 구현 완료 · 테스트 완료 | #2 |
| 7-3 | AI용 테이블 7개, 설비 이력·측정 입력 화면, 변경 이력, 데이터 충분도 | 구현 완료 · 테스트 완료 | #3 |
| 7-4 | 공통 설정 화면(경제성 기준·시나리오·투자 정책·효율 데이터·전후 비교), AI Investment Analyst v0 (대안 생성 · LCC 경제성 · 점수 · 근거 저장) | 구현 완료 · 테스트 완료 (LLM 설명·법규 긴급성은 미완성) | #4 |
| 7-5a | 경제성 점수 절대평가(NPV÷투자비, 만점 기준값은 정책값), 평가 상태 3단계, LCC 신규 등록 기간 선택 통일, 물가 2.0%·유지관리 2.5% 확정 | 구현 완료 · 테스트 완료 (만점 기준값은 사용자 선택 대기) | #5 |
| 7-5b | 고장·정지 비용: 실측 고장 이력 3개 연도 이상일 때만 현행 유지 대안 운영비에 연평균 반영, 없으면 '미반영' 표시 | 구현 완료 · 테스트 완료 | #6 |
| 7-5c | 예산 최적화: 우선순위 순 배분 vs NPV 최대 조합(0/1 배낭 정확해) 비교, 필수 포함 선택 기능(기본 꺼짐), 실행 기록(E04) | 구현 완료 · 테스트 완료 | #7 |
| 7-5d | 승인 대기함: 제안→검토중→승인/반려/보류, 승인안 교체계획 연결(변경 내용 확인 후), 결정 이력 보존(`investment_decisions`) | 구현 완료 · 테스트 완료 | #8 |
| 7-5b~d | 고장·정지 비용(실측 3개 연도 이상), 예산 최적화(순위 순 vs 총 NPV 최적), 승인 대기함·교체계획 연결 | 미완성 (승인된 설계: Phase 7-5 설계 제안 문서) | — |
| 7-6 | LLM 검토 보고서 + 숫자 대조 | 미완성 | — |

### 미완성 (검증 기준 확정 전까지 구현하지 않음)
- ESCO 투자 분석, 생산량 보정, M&V 절감량 산정, 투자성과 검증 정산: 기존 코드 없음(2026-12-13 확인). FIC 내부 신규 기능으로 개발한다. 아래 "ESCO · 성과 검증 설계 방향" 참조.

### 추가 검증 필요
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
| `investment_outcomes` | 투자사업 · 지표 · 기간별 기준선 / 예상치 / 실적, 예상치 출처, 보정 방법·보정 후 실적, 검증 상태 | 7-4 이후 |
| `ai_runs` | 엔진 실행 기록: 엔진·버전·경제성 기준·정책·입력·결과·사용한 데이터 행 | 7-4 |
| `ai_recommendations` | AI 제안: 근거(evidence, 출처 필수), AI 설명문(분리), 신뢰도, 상태(제안→검토중→승인/반려/보류→대체됨), 결정자 | 7-5 |
| `audit_log` | 변경 이력: `db.execute()`를 거치는 모든 등록·수정·삭제를 같은 트랜잭션에 기록 | Asset History › Change History |

- 변경 이력 범위: `WHERE id=?` 로 지정되는 수정·삭제는 변경 전·후 행 전체, 그 외(연도·월 기준 upsert)는 파라미터를 기록. DEMO 로드는 기록하지 않음. 부모 삭제로 함께 지워지는 하위 행은 개별 기록하지 않음(부모 삭제 기록이 근거). 사용자 이름은 로그인 도입 전까지 환경변수 `FIC_USER`(기본 `app`).
- AI 제안 통제: 근거와 데이터 출처가 없는 제안은 저장 거부. 승인·반려는 결정자 이름 필수, 승인 후 되돌리기 없음(새 제안으로 대체).
- 데이터 충분도(`services/ai/sufficiency.py`): 낮음 = 설치연도·내용연수·상태 중 누락 → 판정 보류 · 보통 = 중요도 누락 또는 이력 3개 연도 미만 → 규칙 판정만 · 높음 = 모두 입력 + 3개 연도 이상 이력.

## 7-4 공통 기준 · 투자 정책 · AI Investment Analyst v0
결정(2026-12-14): 분석기간 15년(10/15/20/직접 입력) · 할인율 5.0 % · 에너지 가격 상승률 기준 2.0 % / 낙관 3.0 % / 비관 1.0 % ·
가중치 경제성 40 / 에너지 절감 25 / 운영 안정성 20 / 법규·교체 긴급성 15 (합계 100 검증, 수정 가능) · 연간 예산 미설정 · 고효율 교체 개선률 10 % (효율 데이터 우선).

- **정책값과 계산 로직 분리**: 정책값은 `config.ECON_DEFAULTS`, `config.POLICY_DEFAULTS` 에만 있고, 저장된 버전이 있으면 그 버전이 우선. 계산 모듈(`services/ai/analyst.py`)은 값을 인자로만 받음.
- 물가상승률 2.0 %, 유지관리비 상승률 2.5 % 는 이번 결정에 없어 기존 LCC 기본값을 유지 → **추가 검증 필요 (확인 요청)**.
- `economic_basis` 에 `energy_escalation_low/high` 컬럼 추가(널 허용, 기존 행 영향 없음). 이전 버전 DB는 `init_db` 가 컬럼을 추가(SQLite·PostgreSQL 테스트).
- 신규 테이블 `equipment_efficiency` (설비당 1행: 기존 효율(비우면 같은 단위 최근 운영 측정값), 신규 효율, 단위, 지표 방향, 근거).
- 화면: **Settings (공통 설정)** 신설 — Economic Basis(Investment Planning 탭에서 이동) · Investment Policy · Efficiency Data · Version Compare.
  대안 비교·설계 검토의 기간/할인율 기본값 = 공통 기준(화면에서 바꾸면 그 비교에만 적용, 경고 표시). LCC 분석 건은 공통 기준으로 계산한 결과가 기본, 저장 조건 보기 선택 가능, 에너지 가격 시나리오 표 추가.
- **AI Investment Analyst (E03 v0)**: 설비별 현행 유지 / 동일 사양 교체 / 고효율 교체 대안 생성 → LCC 엔진으로 NPV·IRR·회수기간(3개 시나리오) →
  세부 점수(경제성·에너지: 설비 간 최소-최대 환산, 운영 안정성: 상태점수·연 고장횟수, 긴급성: 내용연수 규칙) × 정책 가중치 → 순위.
  데이터 충분도 '낮음'은 점수 없음. '제안으로 저장' 시 `ai_runs` + `ai_recommendations`(근거·출처 포함, 상태 '제안', 이전 미결 제안은 '대체됨'). 승인·반려 화면 포함.
- 한계(화면에 표시): 현행 유지 대안은 고장·정지 비용을 금액으로 반영하지 않음 · 고효율 교체 투자비는 견적 없으면 동일 사양 교체비로 가정 ·
  법규 점검 데이터 없음(긴급성 = 내용연수만, **추가 검증 필요**) · LLM 문장 설명 **미완성**.
- 회귀: DEMO 데이터에서 설비 판정, 생애주기 상태·위험도, 저장된 LCC 분석 건의 조건과 저장 조건 기준 결과가 7-3 브랜치와 동일(0건 변화).
  바뀌는 것: 공통 기준이 미설정일 때의 기본값(20년·6 %·에너지 3 % → 15년·5 %·2 %), LCC 분석 건 화면의 기본 표시 기준(저장 조건 → 공통 기준).

## 7-5a 점수 체계 · 평가 상태 (2026-12-14 승인 D1)
- 경제성 점수 = 100 × min((NPV ÷ 투자비) ÷ 만점 기준값, 1). NPV ≤ 0 → 0점. 투자비·NPV·만점 기준값 중 하나라도 없으면 산정하지 않음. 설비 자체 값으로만 계산(상대평가 아님). `services/ai/analyst.economics_score`
- 만점 기준값은 투자 정책 가정값 `economics_full_ratio` (Settings › Investment Policy). **사용자 결정 전이라 기본값 없음** → 모든 설비 '분석 대기', 순위 없음.
- 평가 상태 `analyst.evaluation_status`: 투자비 입력 필요(교체비·투자비 추정 없음) → 분석 대기(설치연도·내용연수·상태·연간 에너지비·만점 기준값 중 누락) → 투자 우선순위 평가 가능. 평가 가능 설비만 순위에 들어감. 나머지는 '평가 전 설비' 목록.
- 에너지 점수는 7-4와 같이 평가 설비 간 최소-최대(이번 지시 범위 밖).
- LCC 분석 건 신규 등록 기간 = 10/15/20/직접 입력 (`basis_view.period_input`, 모든 화면 공용).
- 회귀: 7-4 테스트 원본 250개 중 246 통과, 4개는 승인된 규칙 변경(경제성 상대→절대, 만점 기준값 필요)으로 수정. 데모 데이터의 설비 판정·LCC 결과·대안별 NPV/IRR/에너지 절감/안정성/긴급성은 7-4와 동일.
- 테스트: SQLite 300 passed · PostgreSQL 16 300 passed (각 4 skipped). 화면 `docs/screenshots/phase7_5a/`.

## 7-5b 고장·정지 비용 (2026-12-14 승인 D5)
- `analyst.failure_cost(events, history_years, min_years)`: `asset_events` 중 유형 '고장' · 출처 '실측' 인 건의 수리비(cost) + 생산 손실(production_loss) 합계 ÷ 운영 이력 연도 수.
- 반영 조건: 금액이 있는 실측 고장 건이 있고, 운영 이력이 정책값 `failure_cost_min_years`(기본 3) 이상. 조건 미충족 시 0원 가정·추정 없이 `미반영` + 사유(실측 이력 없음 / 금액 없음 / 이력 n년 < 기준).
- 반영 위치: 현행 유지 대안의 연간 유지관리비에만 더함 (LCC 엔진 입력값, 엔진 수정 없음). 교체 대안은 신규 설비 고장 실적이 없어 0 — 교체하면 이 비용이 없어진다는 가정이며 화면 비고에 표시.
- 화면: 우선순위·평가 전 설비 표에 '고장·정지 비용' 열(반영 금액/미반영), 근거 상세에 사유·계산식. 근거 기록(evidence)에 `failure_cost` 저장.
- 회귀(7-5a 대비): 설비 판정·LCC 결과 동일. 데모에서 반영되는 설비는 터보냉동기 #1~#3 하나뿐 (실측 고장 42·65·88 백만원, 3개 연도 → 연 65.0). 이 설비의 고효율 교체 NPV −5,282.3 → −4,473.9 (차이 808.4 = 65.0 × 유지관리비 상승 2.5 %·할인율 5 %·15년 현가계수 12.44). 나머지 설비 수치 동일.
- 테스트: `tests/test_phase7_5b_failure.py` 11개 + UI 1개. SQLite 312 passed · PostgreSQL 16 312 passed (각 4 skipped).

## 7-5c 예산 최적화 (2026-12-14 승인 D3·D4)
- 대상: 평가 상태 '투자 우선순위 평가 가능' 설비만. 투자비·NPV는 E03(LCC 엔진) 최적 교체 대안 값을 그대로 사용 (`services/ai/budget_service.items_from`).
- ① 우선순위 순 배분 `budget.priority_fill`: 순위대로 담고, 남은 예산에 안 들어가면 건너뛰고 다음 순위 확인. NPV 조건 없음 (순위만으로 배분했을 때의 결과).
- ② 최적 조합 `budget.optimal`: NPV(기준) > 0 설비만 후보, 0/1 배낭 동적계획법으로 NPV 합계 최대(정확해). 동률 → 투자비 합계 작은 쪽 → 점수 합계 큰 쪽. 투자비는 백만원 단위 올림·예산은 내림으로 탐색 → 선정 결과는 항상 실제 예산 이내 (소수점 투자비가 정확히 맞는 조합을 드물게 놓칠 수 있음, 화면에 표기).
- 필수 포함(선택, 기본 꺼짐): 두 방식 모두 먼저 포함, 남은 예산으로 배분. 필수 설비만으로 예산 초과 시 '배분 불가'로 표시 (조용히 빼지 않음).
- 비교 항목: 선정 설비 수, 총투자비, 예산 잔액, 예상 NPV 합계(기준·비관·낙관), 1년차 에너지 절감 합계, 점수 합계, 방식 간 추가·제외 설비, 제약 조건 목록.
- 기록: '비교 결과 기록' → `ai_runs` 1행 (engine E04, 입력: 예산·필수 설비·정책/기준 버전·후보 설비 값·제약 조건, 결과: 두 방식 선정 결과). 설계 문서의 `budget_runs` 신규 테이블 대신 기존 `ai_runs` 를 사용 → **스키마 변경 없음**. 계획·설비 데이터 변경 없음.
- 예산 미설정 → 비교하지 않음. 경제성 만점 기준값 미설정 → 평가 가능 설비가 없어 후보 0.
- 회귀(7-5b 대비): 설비 판정·LCC 결과·E03 수치 동일. 근거 상세의 대안 표 빈 값 'None' → '—' 표시 정리.
- 테스트: `tests/test_phase7_5c_budget.py` 38개 (무작위 25개 사례에서 전수 탐색 결과와 목적값 일치 포함) + UI 2개. SQLite 352 passed · PostgreSQL 16 352 passed (각 4 skipped). 화면 `docs/screenshots/phase7_5c/` (만점 기준값 1.0·예산 1,000은 화면 확인용 예시 값, 결정 아님).

## 7-5d 승인 대기함 · 교체계획 연결
- 상태 전이는 기존 규칙(`db.RECO_TRANSITIONS`) 그대로: 제안 → 검토중 → 승인 / 반려 / 보류 (보류 → 검토중 가능). 승인·반려는 결정자 필수. '대체됨'은 E03 재실행만 사용.
- `services/ai/decisions.decide`: 모든 검증(전이·결정자·예산 연도·기존 계획 확인)을 먼저 한 뒤 쓰기 → 거부되면 아무것도 바뀌지 않음.
- 승인 + '교체계획에 연결'(기본 켜짐): 대응 전략 교체 · 계획 연도 = 예산 연도 · 예상 비용 = 저장된 제안 근거의 투자비 · 계획 상태 '예산 반영' · 근거 "AI 제안 #n 승인 (대안)". 중요도·연결 투자사업은 기존 값 유지 (계획이 없으면 중요도 3).
- 기존 계획과 다르면 화면에 항목별 현재/승인 후 값을 보여주고 '기존 계획 변경 확인'을 선택해야 저장. 같으면 다시 쓰지 않음. '투자사업 전환'·'완료' 계획은 바꾸지 않고 제안 상태만 승인.
- 이력: 신규 테이블 `investment_decisions` (결정마다 1행, 이전/이후 상태·결정자·메모·예산 연도·계획 처리 결과·계획 전후 값, 수정·삭제 함수 없음). 계획 변경 자체는 기존 `audit_log` 에도 기록. 화면: Proposals 탭의 Approval Inbox · Decision History.
- DB 변경: 테이블 1개 추가만 (기존 테이블·컬럼 변경 없음). 7-4 시점 DB 사본에 `init_db` → 신규 테이블만 생기고 기존 행 수 변화 0. 백업(export) 목록에 추가.
- 회귀(7-5c 대비): 설비 판정·LCC·E03 수치 동일. 저장된 제안 표 빈 값 'None' → '—'.
- 테스트: `tests/test_phase7_5d_decisions.py` 12개 + UI 1개. SQLite 365 passed · PostgreSQL 16 365 passed (각 4 skipped). 화면 `docs/screenshots/phase7_5d/`.

## HTML 결과 대시보드 (단일 파일 내보내기, 2026-12-14)
- 목적: 참고 파일(단일 HTML 시뮬레이터)처럼 FIC 결과를 HTML 파일 하나로 편하게 보기. 더블클릭·Teams/SharePoint·모바일 브라우저에서 바로 열림, 인터넷·Python·FIC 실행 불필요.
- 만들기: Dashboard 화면 › Export HTML Dashboard (HTML 대시보드 내보내기) › HTML 만들기 → 다운로드. 또는 `python -m services.html_dashboard [출력.html]`.
- 구성: 탭 5개 (포트폴리오 개요 · 투자 우선순위 E03 · 설비 생애주기 · 예산 최적화 E04 · 승인 현황) + 오른쪽 패널 (기준·정책 / 설비 상세 / 데이터·주의). 투자 판단 맵(NPV÷투자비 × 종합점수)에서 설비를 누르면 대안별 NPV·IRR·LCC, 시나리오, 근거가 오른쪽에 표시. 인쇄/PDF 버튼은 모든 탭을 A4 가로로 이어서 출력.
- 원칙: 숫자는 기존 서비스(`dashboard_data`·`portfolio_metrics`·`lifecycle_service`·`analyst_service`·`budget_service`·`investment_decisions`) 결과 그대로. 이 기능에서 새로 계산·추정하지 않고, DB에 아무것도 쓰지 않음(E03·E04 save=False, 테스트로 확인). 계산식·DB 변경 없음.
- 파일: `services/html_dashboard.py` (자료 수집·JSON 변환), `static/dashboard_template.html` (화면, 외부 파일 없음, 기존 FIC 색·글꼴). 데이터 안의 `<` 는 `\u003c` 로 넣어 스크립트 탈출 불가.
- 테스트: `tests/test_html_dashboard.py` 9개 (엔진 수치 일치, 읽기 전용, 만점 기준값 미설정 시 순위 없음, 승인 이력, 외부 링크 없음, 화면 버튼). SQLite 374 passed, 4 skipped. 1600px·390px 화면, 콘솔 오류 0, 가로 넘침 없음.

## ESCO · 성과 검증 설계 방향 (미완성)
| 기능 | Phase 7에서 한 것 | 구현 조건 |
|---|---|---|
| 투자성과 기록 (예상 대비 실적) | `investment_outcomes`: 한 행 = 투자사업 · 지표(에너지 사용량·에너지 비용·유지관리비·생산량·고장 정지시간·기타) · 기간. 기준선·예상치·실적·예상치 출처 저장. `services/outcomes.py` 는 **보정 전 단순 비교**만 계산 (예상 변화량, 실적 변화량, 달성률, 예상 대비 차이) | 구현 완료 · 테스트 완료 (입력 화면은 7-4) |
| 생산량 보정 · M&V | 계산식 없음. `adjusted_value` 는 보정 방법(`adjustment_method`)을 함께 적어야만 저장 가능, `검증 완료` 상태도 방법이 있어야 선택 가능. 기본 상태 `검증 기준 미확정` | 검증 기준(기준선 기간, 독립변수, 회귀식 또는 비율 보정, 허용 오차) 문서 승인 후 |
| ESCO 투자 분석 | 설계만. LCC 엔진(`lcc_calculator`)을 현금흐름 계산 기반으로 쓰고, 그 위에 계약 구조(성과보증형·공유절감형, 계약기간, 절감 분배율, 보증 절감량, ESCO 투자비·금융비용)를 더하는 별도 분석으로 만든다. 발주자 관점과 ESCO 관점 현금흐름을 나눠 NPV·IRR 산출 | 계약 유형과 정산 규칙 확정 후 (테이블 `esco_contracts` 는 그때 추가) |

## 테스트 (2026-12-14, 7-4 포함)
- SQLite: 250 passed, 4 skipped · PostgreSQL 16: 250 passed, 4 skipped
- 화면: AI Investment Analyst(우선순위·근거), Settings(기준·정책·전후 비교) 1440px · 390px, 가로 넘침 없음 (`docs/screenshots/phase7_4/`)

## 테스트 (2026-12-13)
- SQLite: 207 passed, 4 skipped (PostgreSQL 전용)
- PostgreSQL 16 (로컬 설치, `FIC_TEST_DATABASE_URL`): 207 passed, 4 skipped(SQLite 파일 전용)
- 화면: Chromium 1440px · 390px에서 Economic Basis, Asset History 탭 확인, 가로 넘침 없음 (scrollWidth = viewport)
- 7-1 전후 비교(DEMO): 설비 판정 변화 0건, 대안 종합점수 변화 4건(순위 변화 없음) — PR #1 참조

## 변경 파일 (7-1 ~ 7-3)
- 신규: `services/asset_rules.py`, `services/economic_basis.py`, `services/outcomes.py`, `services/ai/__init__.py`, `services/ai/sufficiency.py`,
  `components/basis_view.py`, `components/asset_history_view.py`, `tests/test_phase7_consistency.py`, `tests/test_economic_basis.py`, `tests/test_ai_data.py`, `docs/PHASE7_STATUS.md`
- 수정: `database/schema.sql`(테이블 추가만), `database/db.py`, `database/export_data.py`, `database/seed_data.py`,
  `services/utility_calculator.py`, `services/lifecycle_calculator.py`, `services/investment_analyzer.py`, `services/lcc_calculator.py`,
  `services/lcc_service.py`, `services/report_generator.py`, `components/lcc_view.py`, `pages/03_investment_planning.py`,
  `pages/04_engineering_review.py`, `pages/06_facility_lifecycle.py`, `tests/test_ui.py`, `README.md`

## 변경 파일 (7-4)
- 신규: `services/investment_policy.py`, `services/ai/analyst.py`, `services/ai/analyst_service.py`, `components/policy_view.py`,
  `pages/07_ai_investment_analyst.py`, `pages/08_settings.py`, `tests/test_phase7_4_policy.py`, `tests/test_phase7_4_analyst.py`, `docs/screenshots/phase7_4/*`
- 수정: `config.py`(정책값), `database/schema.sql`(컬럼 2개·테이블 1개 추가), `database/db.py`, `database/export_data.py`, `services/economic_basis.py`,
  `services/lcc_service.py`(기준 지정 인자 추가), `services/lifecycle_service.py`(path 인자 추가), `components/basis_view.py`, `components/lcc_view.py`,
  `components/terms.py`, `components/sidebar.py`, `pages/03_investment_planning.py`, `pages/04_engineering_review.py`,
  `tests/test_ui.py`, `tests/test_economic_basis.py`·`tests/test_ai_data.py`(결정된 기본값·가중치 규칙 반영)

## 다음 단계
1. 물가상승률 2.0 % · 유지관리비 상승률 2.5 % 유지 여부 확인
2. 7-5 예산 최적화 v0 + 승인 대기함 (연간 예산 한도 설정 후 의미 있음)
3. 법규 점검 데이터 구조 (긴급성 점수 보완), 고효율 교체 견적 입력
4. ESCO·M&V 검증 기준 문서 승인 후 구현

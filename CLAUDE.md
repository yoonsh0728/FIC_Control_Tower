# FIC Control Tower — AI 작업 규칙서

이 저장소에서 일하는 AI(Claude 등)와 사람이 지키는 규칙입니다. 저장소 주인(성훈 님)은 개발자가 아니며 앱을 설치하지 않고
HTML 결과 파일로 확인합니다. 보고는 **쉬운 한국어**로, 결과부터 씁니다.

## 1. 절대 규칙 (승인 없이 하지 않음)
- **기존 계산 공식·정책 기본값·DB 구조를 승인 없이 바꾸지 않습니다.** 새 기능은 *추가*로만 만듭니다 (새 파일·새 테이블·새 컬럼).
  공식을 바꿔야 하면 먼저 바꿀 식과 영향(바뀌는 숫자)을 제안하고 승인을 받습니다.
- 계산 로직과 정책 값은 분리합니다. 정책 값은 `config.py` (`ECON_DEFAULTS`, `POLICY_DEFAULTS`, `VALIDATION_DEFAULTS`)와 Settings 화면에만 둡니다.
- **확정되지 않은 값은 비워 둡니다.** 특히 경제성 만점 기준(R만점, `economics_full_ratio`)·연간 예산·회사 투자 기준(목표 IRR/회수기간)은
  기본값 `None`(미설정 → '분석 대기' / '기준 미설정')을 유지합니다. 테스트에서 임시 값을 쓸 때는 테스트 안에서만 씁니다.
- 공식이 정해지지 않은 기능(생산량 보정, M&V, ESCO 성과검증, 회사 기준 등)은 만들지 않고 **'미완성' / '미검증'** 으로 표시합니다.
- 실측이 아닌 값은 계산에 섞지 않습니다. 예: 고장·정지 비용은 실측 이력 3년 이상일 때만, 아니면 '미반영'.
- **가상·공개 사례 데이터로 실제 정확도를 검증했다고 말하지 않습니다.** 데이터 종류(실제 / 가상 / 공개 사례)는 항상 구분해 저장·표시합니다.
- 데모 데이터(`is_demo = 1`)와 실제 데이터(`is_demo = 0`)를 섞지 않습니다.
- AI(LLM)는 숫자를 만들지 않습니다. 모든 수치는 `services/` 계산 엔진의 결과입니다.

## 2. 구조
- `services/` 순수 계산 계층 (화면·DB와 분리). 핵심: `lcc_calculator.py`(LCC·NPV·IRR), `ai/analyst.py`(E03 점수·순위),
  `ai/budget.py`(E04 예산 조합), `asset_rules.py`(수명 판정).
- `database/` SQLite·PostgreSQL 공통 (`db.py`, `schema.sql`). 모든 변경은 `db.execute` 를 거쳐 `audit_log` 에 남습니다.
- `pages/` Streamlit 화면. 메뉴 이름은 **영어 + (한국어)** 형식.
- HTML 대시보드: `services/html_dashboard.py` + `static/fic_engine.js` (브라우저 안 계산). JS 계산은 Python 엔진을 그대로 옮긴 것입니다.
- 진행 상황 문서: `docs/PHASE7_STATUS.md`, `docs/PHASE8_STATUS.md`, 디자인: `docs/UI_DESIGN.md`.

## 3. 함께 바꿔야 하는 것
- **Python 계산을 바꾸면 `static/fic_engine.js` 도 같은 PR 에서 바꿉니다.** `tests/test_html_engine.py` 가 둘의 결과를 비교합니다.
- 계산 결과가 바뀌면 `tests/test_golden_values.py`(정답 숫자 기준표)가 실패합니다. 승인된 변경일 때만
  `python scripts/update_golden.py --confirm` 으로 기준표를 다시 만들고, PR 에 바뀐 숫자와 이유를 적습니다.
- 화면 문구·메뉴를 바꾸면 `tests/test_ui.py` 를 확인합니다.
- HTML 샘플은 손으로 만들지 않고 `python scripts/make_samples.py` 로 만듭니다 (임시 DB + 데모 데이터, 실제 DB 안 건드림, HTML 대시보드 PR 병합 후 동작).

## 4. 작업 순서
1. 요청이 애매하면 가장 그럴듯한 해석으로 시작하고, 어떻게 이해했는지 먼저 밝힙니다. 공식·정책 결정은 제안 후 승인.
2. **테스트를 먼저** 씁니다 (기대 동작을 테스트로 고정 → 구현).
3. 단계별로 작은 PR 을 만들고, 병합은 사용자가 합니다. 이어지는 PR 은 앞 PR 브랜치 위에 쌓고 병합 순서를 적습니다.
4. PR 전 점검 (아래 명령이 모두 통과해야 합니다):
   ```bash
   pip install -r requirements-dev.txt
   python -m pytest -q                                   # SQLite
   FIC_TEST_DATABASE_URL=postgresql://... python -m pytest -q   # PostgreSQL (DB 가 테스트마다 지워짐 — 실제 DB 금지)
   ```
   HTML 계산 일치 테스트는 Node.js 가 필요합니다. `FIC_CI=1` 이면 Node 가 없을 때 건너뛰지 않고 실패합니다.
   GitHub 에서는 PR 마다 `.github/workflows/tests.yml` 이 두 DB 로 자동 실행합니다.
5. PR 본문은 `.github/pull_request_template.md` 점검표를 쉬운 한국어로 채웁니다 (테스트 수 전/후, 공식·DB 변경 여부, 미검증 항목).
6. 상태 문서(`docs/PHASE*_STATUS.md`)를 갱신합니다.

## 5. 보고 방식
- 결과 → 사용자가 할 일 → 근거 순. 비개발자용 쉬운 말, 코드 용어는 풀어서.
- 실행하지 않은 것은 '실행 안 함 / 미검증'으로 분명히 적습니다 (예: Windows 실행 확인).
- 숫자를 말할 때는 어떤 데이터(데모·가상·실제)로 나온 숫자인지 함께 적습니다.

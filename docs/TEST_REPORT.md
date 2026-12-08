# 이번 작업 검증 결과 (2026-12-08, 2차) — 메뉴 이름 변경 · Windows 실행 환경 · PostgreSQL 점검

검증 환경: Linux 클라우드 컨테이너, Python 3.13, Streamlit 1.68, PostgreSQL 16, Chromium. **Windows PC 에서는 실행하지 않았습니다.**

## 1. 회귀 테스트 — 수정 전 / 수정 후
| 구분 | 수정 전 (기존) | 수정 후 (이번) |
|---|---|---|
| pytest · SQLite | 120 passed, 4 skipped (124개) | **127 passed, 4 skipped** (131개, 신규 7개) |
| pytest · PostgreSQL | 120 passed, 4 skipped | **127 passed, 4 skipped** |
| 최소 지원 버전 (Streamlit 1.46 · pandas 2.2.3 · plotly 5.24.1 · openpyxl 3.1.2 · anthropic 2.0.0 · psycopg 3.2.2) | 양쪽 120 passed | 새로 복제한 폴더에서 **양쪽 127 passed, 4 skipped** |

skip 4개 = 반대쪽 DB 전용 테스트(예: `.db` 백업은 SQLite 전용). 실패 0. 신규 테스트: 최종 메뉴 이름·순서, `.env` 읽기(BOM 포함·기존 환경변수 우선), `FIC_DATABASE_URL` > `DATABASE_URL` 우선순위, 잘못된 URL 오류 표시, 비밀번호 가림·원인 안내.

영역별 (수정 후, SQLite): CAPEX 7 · 설비/유틸리티 용량 7 · LCC/NPV/ROI·대안 18 · 예산/공정(투자·PM·EVM) 22 · 수명주기 6 · 저장/조회 28 · PostgreSQL 변환/이전 9(+4 skip) · 설정 4 · 화면 로딩/UI 19 · AI(키 없음)/환율 7 — 모두 통과.

## 2. 실제 실행 (서버 + Chromium)
| 항목 | 결과 |
|---|---|
| 6개 메뉴 로딩 (Executive Dashboard, **Facility Intelligence**, Investment Planning, Engineering Review, Project Management, Facility Lifecycle) | 6/6 PASS, 화면 예외 0, JS 오류 0, 화면에 옛 이름(Facility Portfolio/Overview) 0건 |
| 입력 → 서버 재시작 → 유지 (SQLite, PC·모바일) | 사업장 등록/수정/삭제, CAPEX 1,980, 대안 A/B/C — PASS |
| `.env` 만으로 PostgreSQL 사용 (새 복제 폴더) | 입력 → 재시작 → 유지 PASS, DB 직접 조회로 저장 확인 |
| 기존 DB 호환 (변경 전 코드로 만든 SQLite, 27개 테이블·297행) | 새 코드로 열면 `app_settings` 1개만 추가, 기존 데이터 해시 동일 |

## 3. PostgreSQL 점검
| 항목 | 결과 |
|---|---|
| 환경변수 인식 | 없음 → SQLite / `DATABASE_URL` → PostgreSQL / `FIC_DATABASE_URL` → PostgreSQL (둘 다 있으면 `FIC_DATABASE_URL` 우선) |
| 연결 · 테이블 초기화 | 비밀번호 인증 계정으로 연결, 28개 테이블 + 기준코드 생성. 재실행해도 중복 생성·삭제 없음 |
| 저장 → 재조회 · 재시작 후 유지 | 새 프로세스에서 재조회 PASS |
| 실패 메시지 | 비밀번호 오류 / DB 없음 / 포트 거부 / 호스트 오류 / URL 형식 오류 → 각각 "원인 추정" 안내 + 비밀번호 `****` 가림. SQLite 로 몰래 바뀌지 않고 멈춤 |
| SQLite fallback | URL 이 비어 있으면 SQLite 사용 (유지) |
| **미지원** | SQLite ↔ PostgreSQL **자동 이전·동기화 없음.** 수동 1회 복사 도구(`python -m database.migrate_to_postgres`, SQLite→PostgreSQL 한 방향)만 제공 |

## 4. Windows — 미검증 (사용자 확인 필요)
이 세션에는 Windows PC 가 연결되어 있지 않아 **아래 항목은 실행하지 않았습니다.** 통과로 보지 마세요.
대신 확인한 것: `.bat` 는 ASCII·CRLF, `run_windows.bat` 의 Streamlit 실행 옵션은 Linux 에서 그대로 실행해 localhost 전용·첫 실행 이메일 질문 없음 확인, `requirements.txt` 새 가상환경 설치 성공.

직접 확인할 체크리스트:
- [ ] `setup_windows.bat` — Python 버전 표시, 설치 완료 메시지 (실패 시 화면 오류 + `setup_log.txt`)
- [ ] `run_windows.bat` — 몇 초 뒤 브라우저가 http://localhost:8501 로 자동으로 열림
- [ ] 사이드바 6개 메뉴 이름·이동 (2번째가 Facility Intelligence)
- [ ] 사업장 1건 등록 → 창에서 Ctrl+C 종료 → `run_windows.bat` 재실행 → 데이터 유지
- [ ] `setup_windows.bat` 재실행 후에도 데이터·`.env` 유지
- [ ] (PostgreSQL 사용 시) `.env` 설정 후 사이드바 하단에 `PostgreSQL` 표시

---

# 이전 검증 결과 (2026-12-08, 1차 — 이번 수정 전)

검증 환경: Linux 클라우드 컨테이너, Python 3.13, Streamlit 1.68, PostgreSQL 16, Chromium (Playwright).
**Windows PC 에서는 실행하지 않았습니다** (아래 1·2번 참고).

결과는 세 가지로 구분합니다.
- **자동 테스트 (pytest):** 코드 수준 검사. Streamlit AppTest 로 화면 스크립트도 실행합니다.
- **실제 실행:** Streamlit 서버를 띄우고 실제 브라우저(Chromium)로 클릭·입력한 결과입니다.
- **미실행:** 이 환경에서 할 수 없어 실행하지 않은 항목입니다.

| # | 항목 | 방법 | 결과 |
|---|---|---|---|
| 1 | Windows `setup_windows.bat` 패키지 설치 | **미실행** (Windows 없음) | 대신 Linux 에서 새 가상환경 + `pip install -r requirements.txt` → 설치·import 성공. `.bat` 는 ASCII·CRLF 로 작성(한글 인코딩 문제 제거), 문법은 눈으로 검토 |
| 2 | Windows `run_windows.bat` 실행 | **미실행** (Windows 없음) | 같은 명령(`python -m streamlit run app.py`)을 Linux 에서 실제 실행 → 정상 기동 |
| 3 | 6개 메뉴 이동 | 실제 실행 (PC 1400px, iPhone 13 390px) | 6/6 이동, 탭 39개 열람, 화면 예외 0, 콘솔 오류 0. 모바일은 메뉴 선택 후 메뉴 자동 닫힘 확인 |
| 4 | 사업장 등록·수정·삭제 | 실제 실행 (PC·모바일) + pytest | 등록 / 필수값 누락 오류 / 수정 / 삭제 모두 PASS |
| 5 | 투자사업 등록 · CAPEX 자동 계산 | 실제 실행 (PC·모바일) + pytest | 건축 1,000 + 기계 800 + 예비비 180 → 총 1,980 백만원, 예비비율 10.0% (180/1,800), 연면적당 198,000 원/m² (1,980백만원 / 10,000m²) — 화면값 = 손계산 |
| 6 | 투자 대안 A/B/C 비교 | 실제 실행 (PC·모바일) + pytest | 1순위 C안 (종합점수 76.6). 서비스 함수로 별도 계산: C안 증분 NPV +303.5, 증분 회수기간 9.0년 (=1,980/220) — 화면과 일치 |
| 7 | 종료 후 재실행 시 데이터 유지 | 실제 실행 | 서버 프로세스 종료 → 재기동 → 등록·수정 유지, 삭제분 없음, CAPEX 1,980, 대안 A/B/C 유지. SQLite (PC·모바일) / PostgreSQL (모바일 입력 → 재시작 → PC 확인) 모두 PASS |
| 8 | 전체 pytest | 자동 테스트 | SQLite: **120 passed, 4 skipped** / PostgreSQL: **120 passed, 4 skipped** (skip = 반대쪽 DB 전용 테스트). 새로 복제한 폴더 + 새 가상환경에서도 동일. 최소 지원 버전(Streamlit 1.46 · pandas 2.2 · plotly 5.24 · psycopg 3.2.2)에서도 양쪽 120 passed |
| 9 | API Key 없을 때 | 실제 실행 + pytest | API Key 없는 상태에서 AI 패널은 "AI 기능 꺼짐" 안내만 표시, 나머지 6개 메뉴·입력·계산 정상 (위 3~7번이 모두 Key 없이 실행됨) |
| 10 | GitHub · Streamlit Cloud 준비 | 점검 + 실제 실행 | Git 추적 파일에 DB·secrets·키 없음. `requirements.txt` 로 새 가상환경 설치 성공. `.streamlit/secrets.toml` 로 `FIC_DATABASE_URL`·`FIC_AUTO_DEMO` 지정 시 PostgreSQL 연결·DEMO 자동 로드 확인. **실제 GitHub push / Cloud 배포는 미실행** (이 세션에 GitHub 권한 없음) |

## 이번 검증에서 발견해 수정한 오류
| 오류 | 영향 | 수정 |
|---|---|---|
| 저장 실패(필수값 누락) 시 화면이 첫 번째 탭으로 돌아가 **오류 메시지가 보이지 않음** | 사용자가 저장 실패를 모름 | 성공 메시지 자리를 항상 고정(`st.empty`) → 탭 유지. 5개 화면 적용 |
| 클라우드 재시작 시 "DEMO 1회 자동 로드" 표시가 지워져, 삭제한 DEMO 가 PostgreSQL 에 다시 생길 수 있음 | DEMO/사용자 데이터 분리 원칙 위반 가능 | 표시를 DB 의 `app_settings` 테이블에 저장. 재시작 시뮬레이션으로 재발 없음 확인 |
| 대시보드 월별 차트 x축 날짜가 잘림 (PC), 장기 교체계획 연도가 "202" 로 잘림 (모바일) | 가독성 | 축 표기 형식·각도 지정 |
| `.bat` 의 한글 메시지 (UTF-8 + chcp) | 일부 Windows 에서 깨지거나 오동작 가능 | 영문 ASCII 메시지로 교체 (기능 동일) |

## 반응형 (모바일) 확인값 — iPhone 13 (390×664), 6개 화면
- 가로 넘침: 0 (scrollWidth = 390)
- 16px 미만 입력창: 0 (작업 전 6~111개 → 0)
- 버튼·입력·탭 최소 높이 44px 적용. 남은 40px 미만 요소는 차트 확대 아이콘, 슬라이더 손잡이 등 보조 요소
- PC(1400px) 화면: 변경 전과 동일 레이아웃, 예외 0

## 재현 방법
```bash
pip install -r requirements-dev.txt && python -m pytest -q
FIC_TEST_DATABASE_URL=postgresql://.../fic_test python -m pytest -q     # PostgreSQL (테스트 DB 는 매번 지워짐)
# 브라우저 시나리오: tests/e2e/README.md
```

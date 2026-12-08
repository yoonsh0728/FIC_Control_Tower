# 배포 가이드 — GitHub · Streamlit Community Cloud

## 1. GitHub 저장소 만들기
1. GitHub → **New repository** → 이름 `FIC_Control_Tower` (Public 또는 Private) → README 추가하지 않고 생성
2. 이 폴더에서 (Git 설치 필요: https://git-scm.com/download/win)
   ```bash
   git init            # ZIP에 .git 이 포함되어 있으면 생략 (커밋 이력 유지)
   git add -A
   git commit -m "FIC Control Tower"
   git branch -M main
   git remote add origin https://github.com/<계정>/FIC_Control_Tower.git
   git push -u origin main
   ```
3. Push 대상에서 자동 제외되는 것 (`.gitignore`): `data/*.db`, `data/backups/`, `generated_reports/*.xlsx`, `uploads/*`,
   `.venv/`, `.streamlit/secrets.toml`. **실제 입력 데이터와 API 키는 GitHub에 올라가지 않습니다.**

## 2. Streamlit Community Cloud
1. https://share.streamlit.io 에 GitHub 계정으로 로그인 → **Create app → Deploy a public app from GitHub**
2. Repository `<계정>/FIC_Control_Tower`, Branch `main`, Main file path `app.py`
3. **Advanced settings**
   - Python version: **3.12** (3.11~3.13 지원)
   - Secrets (선택):
     ```toml
     FIC_AUTO_DEMO = "1"            # 공개 데모: 빈 DB에 DEMO 자동 로드
     # ANTHROPIC_API_KEY = "..."    # AI Assistant 사용 시
     ```
4. **Deploy** → `https://<이름>.streamlit.app` 링크가 생성됩니다. 이후 GitHub에 push 하면 자동 재배포.

`requirements.txt` 에는 실행에 필요한 패키지만 있습니다 (테스트용 pytest 는 `requirements-dev.txt`).

## 3. 클라우드에서의 데이터 영속성
Streamlit Community Cloud 의 파일 시스템은 **임시**입니다. 앱이 잠들었다 깨거나 재부팅·재배포되면 SQLite 파일이 초기화됩니다.

| 용도 | 권장 방식 |
|---|---|
| 실제 데이터 입력·보관 | **PostgreSQL** (Supabase / Neon 무료 플랜 등). Secrets 에 `FIC_DATABASE_URL = "postgresql://...?sslmode=require"` |
| 기존 PC 데이터를 클라우드로 | PC 에서 `python -m database.migrate_to_postgres --to "<주소>"` 실행 후 Cloud 에 같은 주소 설정 |
| 포트폴리오 공개 데모 | `FIC_AUTO_DEMO = "1"` (SQLite 그대로) — 초기화되어도 DEMO 가 자동으로 다시 로드됨 |

자세한 절차: [`POSTGRESQL_MIGRATION.md`](POSTGRESQL_MIGRATION.md)

## 4. 배포 전 점검 (로컬)
```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # 모두 passed (PostgreSQL 전용 일부는 skipped)
streamlit run app.py                      # 6개 메뉴 이동 확인
```

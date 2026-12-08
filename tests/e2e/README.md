# 브라우저 시나리오 테스트 (실제 서버 + Chromium)

pytest 와 별도로, 실행 중인 앱을 실제 브라우저로 조작해 확인합니다. Node.js 와 Playwright 가 필요합니다.

```bash
npm i playwright && npx playwright install chromium     # 최초 1회
FIC_DB_PATH=/tmp/e2e.db streamlit run app.py --server.port 8611 --server.headless true &
node tests/e2e/scenario.js 8611 desktop write     # 또는 mobile (iPhone 13 화면)
# 서버 종료 → 다시 실행 후
node tests/e2e/scenario.js 8611 desktop verify    # 재시작 후 데이터 유지 확인
```
빈 DB 에서 시작해야 합니다. 시나리오: 사업장 등록·필수값 검증·수정·삭제 → 투자사업 등록 → CAPEX 3개 항목(총 1,980 / 예비비율 10.0% / 198,000 원/m²) → 대안 A/B/C 비교 → (재시작) 유지 확인.

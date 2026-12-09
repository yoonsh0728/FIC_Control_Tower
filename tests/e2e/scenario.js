// End-to-end scenario against a running server: node e2e.js <port> <desktop|mobile> <phase: write|verify>
const { chromium, devices } = require('playwright');
const [port, view, phase] = [process.argv[2], process.argv[3], process.argv[4]];
const OUT = process.env.E2E_OUT || ".";
const ok = (c, m) => { console.log(`${c ? 'PASS' : 'FAIL'}  [${view}] ${m}`); if (!c) process.exitCode = 1; };
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext(view === 'mobile' ? { ...devices['iPhone 13'], deviceScaleFactor: 1 } : { viewport: { width: 1400, height: 900 } });
  const p = await ctx.newPage();
  const settle = async () => { await p.waitForTimeout(1200); await p.waitForFunction(() => !document.querySelector('[data-testid=stStatusWidget]'), null, { timeout: 60000 }); await p.waitForTimeout(700); };
  const go = async (name) => {
    const sb = p.locator('[data-testid=stSidebar]');
    // mobile: the closed menu sits off-screen (x < 0) yet still counts as "visible", so test its position
    if (view === 'mobile' && ((await sb.boundingBox())?.x ?? -1) < 0) { await p.locator('[data-testid=stExpandSidebarButton]').click(); await p.waitForTimeout(700); }
    await sb.getByText(name, { exact: true }).click(); await settle();
  };
  const tab = async (name) => {
    for (let k = 0; k < 4; k++) {
      await settle();
      const t = p.getByRole('tab', { name, exact: true });
      for (let i = 0; i < await t.count(); i++) if (await t.nth(i).isVisible()) { await t.nth(i).click(); break; }
      await p.waitForTimeout(900);
      const sel = await p.getByRole('tab', { name, exact: true, selected: true }).filter({ visible: true }).count();
      if (sel) return;
    } };
  const exc = async () => p.locator('[data-testid=stException]').count();
  const visForm = async (text) => { const f = p.locator('[data-testid=stForm]').filter({ hasText: text }); for (let i = 0; i < await f.count(); i++) if (await f.nth(i).isVisible()) return f.nth(i); return null; };
  const fill = async (form, label, v) => {
    for (let k = 0; k < 3; k++) {
      const el = form.getByLabel(label, { exact: true }).first();
      await el.fill(String(v)); await el.press('Tab'); await p.waitForTimeout(250);
      if ((await el.inputValue()) !== '') return;
      await settle();
    } };
  // open the form's "Additional Information (추가 정보·선택)" section (collapsed on new-entry forms)
  const more = async (form) => {
    const sum = form.locator('summary').filter({ hasText: 'Additional Information' }).first();
    const det = form.locator('details').filter({ hasText: 'Additional Information' }).first();
    if (!(await det.getAttribute('open') !== null)) { await sum.click(); await p.waitForTimeout(500); } };
  const body = async () => p.locator('[data-testid=stMain]').innerText();
  const seen = async (text, ms = 15000) => { try { await p.getByText(text).filter({ visible: true }).first().waitFor({ timeout: ms }); return true; } catch { return false; } };
  const pick = async (comboName, option) => {
    const cb = p.getByRole('combobox', { name: comboName }).filter({ visible: true }).first();
    await cb.scrollIntoViewIfNeeded(); await cb.click(); await p.waitForTimeout(400);
    await p.getByRole('option', { name: option, exact: true }).first().click(); await settle(); };
  const shot = async (n) => p.screenshot({ path: `${OUT}/${view}_${n}.png` });

  await p.goto(`http://localhost:${port}`); await settle();
  if (phase === 'write') {
    // ---- 4. 사업장 등록
    await go('Facility Intelligence (시설 현황)'); await tab('New (신규 등록)');
    let f = await visForm('사업장명');
    ok(!(await f.getByLabel('City (도시)', { exact: true }).first().isVisible()), '등록 화면: 선택 항목은 처음에 접혀 있음 (필수 항목만 표시)');
    await fill(f, 'Site Name (사업장명) *', 'E2E 평택 공장'); await fill(f, 'Country (국가) *', 'Korea');
    await more(f); await fill(f, 'City (도시)', 'Pyeongtaek');
    await fill(f, 'Gross Floor Area (연면적, m²)', 10000);
    await f.getByRole('button', { name: '저장' }).click(); await settle();
    ok(await seen("사업장 'E2E 평택 공장' 이(가) 등록되었습니다"), '사업장 등록 → 성공 메시지');
    ok(await seen('Next Step (다음 단계)', 5000) && await seen('Add Investment Project (투자사업 추가)', 3000), '저장 후 다음 단계 버튼 표시');
    // second site to delete later
    await tab('New (신규 등록)'); f = await visForm('사업장명');
    await fill(f, 'Site Name (사업장명) *', 'E2E 삭제용'); await fill(f, 'Country (국가) *', 'Korea');
    await f.getByRole('button', { name: '저장' }).click(); await settle();
    ok(await seen("사업장 'E2E 삭제용' 이(가) 등록되었습니다"), '필수 2개(사업장명·국가)만 입력해도 저장됨');
    // 필수값 누락 검증
    await tab('New (신규 등록)'); f = await visForm('사업장명');
    await fill(f, 'Country (국가) *', 'Korea'); await f.getByRole('button', { name: '저장' }).click(); await settle();
    ok(await seen("'사업장명' 은(는) 필수 입력입니다"), '필수값(사업장명) 누락 → 오류 메시지, 저장 안 됨');
    await shot('site_new');
    // ---- 사업장 수정
    await tab('Edit (수정·삭제)');
    await pick(/수정할 사업장/, 'E2E 평택 공장');
    f = await visForm('사업장명');
    await more(f); await fill(f, 'City (도시)', 'Pyeongtaek-si'); await f.getByRole('button', { name: '저장' }).click(); await settle();
    ok(await seen("사업장 'E2E 평택 공장' 이(가) 수정되었습니다"), '사업장 수정 → 성공 메시지');
    // ---- 사업장 삭제
    await tab('Edit (수정·삭제)');
    await pick(/수정할 사업장/, 'E2E 삭제용');
    await p.locator('[data-testid=stCheckbox]').filter({ hasText: "'E2E 삭제용' 삭제를 확인합니다" }).filter({ visible: true }).first().locator('label').click(); await settle();
    await p.getByRole('button', { name: '삭제', exact: true }).click(); await settle();
    ok(await seen("사업장 'E2E 삭제용' 이(가) 삭제되었습니다"), '사업장 삭제 → 성공 메시지');
    await shot('site_deleted');

    // ---- 5. 투자사업 등록 + CAPEX
    await go('Investment Planning (투자 계획)'); await tab('New (신규 등록)');
    f = await visForm('투자사업명');
    await fill(f, 'Project Name (투자사업명) *', 'E2E 냉동기 교체');
    await more(f); await fill(f, 'Approved Budget (승인예산)', 2500);
    await f.getByRole('button', { name: '저장' }).click(); await settle();
    ok(await seen("투자사업 'E2E 냉동기 교체' 등록 완료", 15000), '투자사업 등록 → 성공 메시지');
    ok(await seen('Enter CAPEX (투자비 입력)', 5000), '투자사업 저장 후 다음 단계 안내 표시');
    await tab('Project Detail (투자사업 상세)'); await tab('CAPEX (투자비)');
    for (const [cat, amt] of [['건축', 1000], ['기계', 800], ['예비비', 180]]) {
      await settle(); f = await visForm('투자비 항목 추가');
      const cb = f.getByRole('combobox').first(); await cb.scrollIntoViewIfNeeded(); await cb.click(); await p.waitForTimeout(400);
      await p.getByRole('option', { name: cat, exact: true }).first().click(); await p.waitForTimeout(400);
      await fill(f, '금액 (백만원)', amt); await fill(f, '산출 근거 (예: 단가×수량, 견적)', `E2E ${cat}`);
      await f.getByRole('button', { name: '추가' }).click(); await settle(); await tab('Project Detail (투자사업 상세)'); await tab('CAPEX (투자비)');
    }
    const t = await body();
    ok(t.includes('1,980') && t.includes('10.0%') && t.includes('198,000'), 'CAPEX 자동 계산: 총 1,980 백만원 · 예비비율 10.0% (180/1,800) · 연면적당 198,000 원/m²');
    await shot('capex');

    // ---- 6. 대안 A/B/C
    await tab('Alternatives (투자 대안 비교)');
    const alts = [['A안 기존 유지', 0, 300, 120, 0, 2], ['B안 동일 성능 교체', 1500, 220, 60, 0, 3], ['C안 고효율 교체', 1980, 150, 50, 0, 4]];
    for (const [lab, capex, en, mt, bn, st] of alts) {
      f = await visForm('대안명');
      await fill(f, '대안명 *', lab); await fill(f, '초기 투자비 *', capex); await fill(f, '연간 에너지비 *', en);
      await fill(f, '연간 유지관리비 *', mt); await fill(f, '연간 기대효과 (절감·매출증대) *', bn);
      await f.getByRole('button', { name: '대안 저장' }).click(); await settle(); await tab('Project Detail (투자사업 상세)'); await tab('Alternatives (투자 대안 비교)');
    }
    const ta = await body();
    const m = ta.match(/종합평가 1순위: (.+?) \(종합점수 ([\d.]+)\)/);
    ok(['A안 기존 유지', 'B안 동일 성능 교체', 'C안 고효율 교체'].every(x => ta.includes(x)) && !!m, `대안 A/B/C 비교표·추천 표시 → ${m ? m[0] : '없음'}`);
    await shot('alternatives');
    ok((await exc()) === 0, '화면 예외(traceback) 0건');
  } else {
    // ---- 7. 재시작 후 유지 확인
    await go('Facility Intelligence (시설 현황)');
    const t1 = await body();
    ok(t1.includes('E2E 평택 공장') && t1.includes('Pyeongtaek-si') && !t1.includes('E2E 삭제용'), '재시작 후: 등록·수정 내용 유지, 삭제한 사업장은 없음');
    await go('Investment Planning (투자 계획)'); await tab('Project Detail (투자사업 상세)'); await tab('CAPEX (투자비)');
    ok((await body()).includes('1,980'), '재시작 후: CAPEX 합계 1,980 유지');
    await tab('Alternatives (투자 대안 비교)');
    ok((await body()).includes('C안 고효율 교체'), '재시작 후: 대안 A/B/C 유지');
    ok((await exc()) === 0, '화면 예외 0건');
  }
  await b.close();
})().catch(e => { console.log('FAIL  script error:', e.message.split('\n')[0]); process.exitCode = 1; });

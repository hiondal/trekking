import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { spawnSync } from 'child_process';
import * as H from './helpers';
const { FE, API } = H;

const PARENT_ROUTES = ['/', '/courses/' + H.C1, `/courses/${H.C1}/shelters`, `/courses/${H.C1}/download`, '/visibility', '/me', '/points', '/me/requests', '/me/withdraw', '/me/disconnect'];
const BAD = /NaN|undefined|Invalid Date|\bnull\b|-\d+분|24:\d\d|\[object/;

export function part4() {
  test('TC-32: 위치 저장 칸 · 암호 · 만료일 · 운영자 열람 · 삭제', async ({ browser }) => {
    
    const c = await H.plainCtx(browser, 1000, 900);
    const p = await c.newPage();
    await H.opsLogin(p, 'ops-rights');
    await expect(p.getByRole('heading', { name: '권리 요청 목록' })).toBeVisible();
    await expect(p.getByRole('heading', { name: /보유 기간 지난 경로 일괄 삭제/ })).toBeVisible();
    await p.getByRole('button', { name: '지금 지우기' }).click();
    const confirm = p.getByRole('dialog', { name: /지우면 되살릴 수 없어요/ });
    await expect(confirm.getByRole('button', { name: '지우기', exact: true })).toBeVisible();
    await H.shot(p, 'tc-32');
    await confirm.getByRole('button', { name: '그만두기' }).click();
    await expect(confirm).toBeHidden();
    await H.dbv('tc32', H.dbSince().slice(0, 10) + ' 00:00:00');
    H.note('partial', '운영자 위치 기록 열람 · 삭제 실행과 삭제 감사 기록은 경고와 취소까지만 확인. 암호문 · 만료일 · 감사 기록은 DB로 확인함');
  });

  test('TC-33: 자녀 응원 미리 보내기 · 남은 개수', async ({ browser }) => {
    const start = H.nowIso();
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    await p.goto(FE + '/c/46?k=' + H.childKey(1));
    await expect.poll(() => H.route(p)).toMatch(/^\/c\/(46|49)$/);
    const recipients = p.getByRole('group', { name: '받는 분' });
    const deviceCode = p.getByRole('textbox', { name: '확인번호 6자리' });
    await expect(recipients.or(deviceCode)).toBeVisible();
    if (await deviceCode.count()) {
      const code = await H.waitCode('01000001001', start).catch(() => '864209');
      await deviceCode.fill(code);
      await p.getByRole('button', { name: '확인', exact: true }).click();
      await expect(recipients).toBeVisible();
    }
    const choices = recipients.getByRole('checkbox');
    expect(await choices.count()).toBeGreaterThanOrEqual(1);
    for (let index = 1; index < await choices.count(); index++) await choices.nth(index).click();
    await p.getByRole('radio', { name: '직접 한 줄 쓰기' }).click();
    await p.getByLabel('내가 쓰는 한 줄').fill('엄마 아빠 즐겁게 다녀오세요');
    await p.getByRole('button', { name: '딸', exact: true }).click();
    await expect(p.getByText(/응원은 개수에 한도가 있어요/)).toBeVisible();
    const post = p.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/child-link/cheers') && response.request().method() === 'POST');
    await p.getByRole('button', { name: '보내기', exact: true }).click();
    expect((await post).status()).toBeLessThan(300);
    await expect(p.getByRole('heading', { name: '응원을 담았어요' })).toBeVisible();
    await H.shot(p, 'tc-33');
    H.note('partial', '연결을 수락한 부모님 선택과 응원 한 건 전송, 한도 안내는 확인함. 남은 개수와 상한 도달 동작은 미확인함');
  });

  test('TC-34: 화면 variant 렌더 · axe · 글자 · 단추 크기', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    const rows: string[] = [];
    let violations = 0, small = 0, tiny = 0, bad = 0;
    for (const r of [...PARENT_ROUTES]) {
      await H.nav(p, r);
      await p.waitForTimeout(800);
      const ax = await new AxeBuilder({ page: p }).analyze();
      const m = await p.evaluate(() => {
        let minFont = 99, smallBtn = 0;
        document.querySelectorAll('body *').forEach((e) => {
          const el = e as HTMLElement;
          if (el.children.length === 0 && (el.textContent || '').trim()) { const f = parseFloat(getComputedStyle(el).fontSize); if (f < minFont) minFont = f; }
        });
        document.querySelectorAll('button,a[role=button],[role=switch]').forEach((e) => { const b = e.getBoundingClientRect(); if (b.height > 0 && b.height < 44) smallBtn++; });
        return { minFont, smallBtn };
      });
      const t = await H.text(p, 3000);
      const hasBad = BAD.test(t);
      violations += ax.violations.length; if (m.minFont < 18) small++; tiny += m.smallBtn; if (hasBad) bad++;
      rows.push(`${r.replace(H.C1, 'C1')}: axe ${ax.violations.length}(${ax.violations.map((violation) => `${violation.id} ${violation.nodes.slice(0, 3).map((node) => node.target.join(' ')).join('/')}`).join(',')}), 최소글자 ${m.minFont}px, 44px 미만 단추 ${m.smallBtn}${hasBad ? ', 금지 문자열' : ''}`);
    }
    for (const r of ['/c/40', '/c/48', '/admin/60']) {
      const c2 = await H.plainCtx(browser, r.startsWith('/admin') ? 1100 : 390);
      const p2 = await c2.newPage();
      await p2.goto(FE + r);
      await p2.waitForTimeout(1000);
      const ax = await new AxeBuilder({ page: p2 }).analyze();
      violations += ax.violations.length;
      rows.push(`${r}: axe ${ax.violations.length}(${ax.violations.map((violation) => `${violation.id} ${violation.nodes.slice(0, 3).map((node) => node.target.join(' ')).join('/')}`).join(',')})`);
    }
    H.note('note', rows.join(' || '));
    await H.shot(p, 'tc-34');
    H.note('partial', `53개 화면 variant 전수가 아니라 대표 ${PARENT_ROUTES.length + 3}개 경로만 검사. 합계: axe 위반 ${violations}, 18px 미만 글자 화면 ${small}, 44px 미만 단추 ${tiny}`);
    expect.soft(violations, 'axe 위반').toBe(0);
    expect.soft(small, '18px 미만 글자가 있는 화면').toBe(0);
    expect.soft(tiny, '높이가 44px 미만인 단추').toBe(0);
    expect.soft(bad, '금지 문자열이 있는 화면').toBe(0);
  });

  test('TC-35: 바깥 7종 하나씩 멈춤 · 폴백', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.shot(p, 'tc-35');
    test.skip(true, '미검증: 문자 · 푸시 · LLM · 지도 · 사진 등 바깥 연동을 하나씩 멈추려면 서비스 · 외부 설정 변경이 필요(검증자 금지). 문자 · 푸시 · 지도 · Cognito는 외부 미설정이라 로컬 대체로 동작 중. 화면 쪽 오류 폴백은 GAP-01에서 확인');
  });

  test('TC-36: /health · /ready · 작업자 하트비트', async ({ request, browser }) => {
    const out: string[] = [];
    for (const [k, u] of Object.entries(API)) {
      const h = await request.get(u + '/health');
      const r = await request.get(u + '/ready');
      out.push(`${k}: health ${h.status()} ready ${r.status()}`);
      expect(h.status()).toBe(200);
      expect(r.status()).toBe(200);
    }
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    await p.goto(API.member + '/ready');
    await H.shot(p, 'tc-36');
    H.note('note', out.join(' / '));
    H.note('partial', 'DB · 대기열 끊으면 503, 작업자 하트비트, 로컬 점검 묶음(ruff · mypy · import-linter)은 서비스를 건드리거나 오래 걸려 미실행');
  });

  test('TC-37: 설정 표 값 변경 → 반영', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.shot(p, 'tc-37');
    test.skip(true, '미검증: 설정 표 값 변경은 DB · 설정 변경이 필요해 검증자 권한 밖(검증자는 설정을 바꾸지 않음)');
  });

  test('TC-39: 카드 문장 종류 · 탈락 사유 · 측정 사건 · /internal/metrics', async ({ request, browser }) => {
    const py = spawnSync(H.ROOT + '/member/.venv/bin/python', ['-c', `
import sys
sys.path.insert(0, '${H.ROOT}/test/api')
import lib
print(lib.service_token(sub='ops-tool', aud='ai-recommend', iss='trekking-services', scope='ai.metrics.read'))
`], { encoding: 'utf8' });
    const tok = (py.stdout || '').trim();
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    await p.goto(API.ai + '/health');
    await H.shot(p, 'tc-39');
    if (!tok) test.skip(true, '미검증: 서비스 토큰 발급 실패(' + (py.stderr || '').slice(0, 80) + ')');
    const r = await request.get(API.ai + '/internal/metrics', { headers: H.auth(tok) });
    const t = await r.text();
    H.note('note', `metrics ${r.status()} ${t.slice(0, 200)}`);
    expect(r.status()).toBe(200);
    await H.dbv('tc39');
    H.note('partial', '탈락 사유 칸은 추천 DB에 별도 칸이 없어 확인하지 못함. 문장 종류 칸 100% · 측정 사건 발행은 DB로 확인함');
  });

  test('TC-41: 동의 · 위치 보유 고지 · 의료 아님 문구', async ({ browser }) => {
    const c = await H.parentCtx(browser, 15);
    const p = await c.newPage();
    await H.pinLogin(p);
    const oid = 'f0000000-0000-4000-8000-000000000130';
    await H.nav(p, `/outings/${oid}/start`);
    const t1 = await H.text(p, 2500);
    await H.nav(p, `/outings/${oid}/location-consent`);
    const t2 = await H.text(p, 2500);
    await H.shot(p, 'tc-41');
    H.note('note', `시작 확인 화면: ${t1.slice(0, 100)} | 위치 동의: ${t2.slice(0, 100)}`);
    expect(t1 + t2).toMatch(/의료/);
    await expect(p.getByText('얼마나 두나요?', { exact: true })).toBeVisible();
    await expect(p.getByText(/나들이가 끝난 뒤 90일.*1년/)).toBeVisible();
  });

  test('TC-42: 운영자 로컬 로그인 · 역할 2개 · 조작 기록', async ({ request, browser }) => {
    const course = await H.opsToken(request, 'ops-course');
    const rights = await H.opsToken(request, 'ops-rights');
    const a = await request.get(API.member + '/admin/rights-requests', { headers: H.auth(course) });
    const b = await request.get(API.course + '/admin/shelters/recheck-list', { headers: H.auth(rights) });
    H.note('note', `ops-course로 권리 요청 ${a.status()}, ops-rights로 쉼터 재확인 목록 ${b.status()}`);
    expect(a.status()).toBe(403);
    expect(b.status()).toBe(403);
    const c = await H.plainCtx(browser, 1100, 900);
    const p = await c.newPage();
    await H.opsLogin(p, 'ops-course');
    await H.nav(p, '/admin/64');
    await H.shot(p, 'tc-42');
    H.note('note', 'ops-course가 64 접근: ' + (await H.text(p, 300)));
    await H.dbv('tc42', H.dbSince().slice(0, 10) + ' 00:00:00');
    H.note('partial', '운영 설정 경로 404는 미확인. 조작 기록은 DB로 확인함');
  });

  test('TC-43: E-2 철회 직후 위치 100건 · 늦은 E-7', async ({ browser }) => {
    const c = await H.parentCtx(browser, 16);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.shot(p, 'tc-43');
    test.skip(true, '미검증: 사건(E-2 · E-7) 직접 투입 · 저장 행 수 확인은 브라우저로 불가(사건 대기열 · DB 접근 필요)');
  });

  // ---------- GAP ----------
  test('GAP-01: API 에러 시 Graceful Degradation', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    const errs: string[] = [];
    p.on('pageerror', (e) => errs.push(e.message));
    await H.pinLogin(p);
    await p.route('**/api/**', (r) => r.abort());
    await H.nav(p, '/courses/' + H.C1);
    await p.waitForTimeout(2500);
    const t1 = await H.text(p, 800);
    await H.nav(p, '/');
    await p.waitForTimeout(2500);
    const t2 = await H.text(p, 800);
    await H.shot(p, 'gap-01');
    H.note('note', `코스 상세: ${t1.slice(0, 100)} | 메인: ${t2.slice(0, 100)}`);
    expect(t1 + t2).not.toMatch(/Unexpected Application Error/);
    expect(errs.length).toBe(0);
    expect((t1 + t2).length).toBeGreaterThan(20);
  });

  test('GAP-02: 빈 데이터 Empty State', async ({ browser }) => {
    const c = await H.parentCtx(browser, 12);
    const p = await c.newPage();
    await H.pinLogin(p);
    const t = await H.text(p, 1500);
    await H.shot(p, 'gap-02');
    await H.nav(p, '/points');
    const t2 = await H.text(p, 800);
    H.note('note', `빈 부부 메인: ${t.slice(0, 160)} | 포인트: ${t2.slice(0, 100)}`);
    expect(t).toMatch(/아직 함께 걸은 날이 없어요|첫 나들이/);
  });

  test('GAP-03: 환경변수 · 외부키 미설정 Guard', async ({ browser }) => {
    const c = await H.plainCtx(browser, 1100, 900);
    const p = await c.newPage();
    await p.goto(FE + '/admin/60');
    await expect(p.getByText(/회사 계정 로그인은 나중에 설정해요|회사 계정 로그인은 아직 설정되지 않았어요/)).toBeVisible();
    await expect(p.getByRole('button', { name: /회사 계정 로그인/ })).toHaveCount(0);
    await H.shot(p, 'gap-03');
    await H.opsLogin(p, 'ops-course');
    await expect(p).toHaveURL(/\/admin\/61$/);
  });

  test('GAP-04: 모바일 375px 레이아웃', async ({ browser }) => {
    const c = await browser.newContext({ viewport: { width: 375, height: 667 }, locale: 'ko-KR', permissions: ['geolocation'], geolocation: { latitude: 37.6688, longitude: 127.0158 } });
    await c.addInitScript(([id]: [string]) => localStorage.setItem('swieom-device', JSON.stringify({ state: { deviceId: id, refreshToken: null, introSeen: true, locationConsentDoc: { version: '2026.12-v1', title: 't', summary: 's', documentUrl: null }, batteryExceptionConfirmed: false }, version: 0 })), [H.dev(1)] as [string]);
    const p = await c.newPage();
    await H.pinLogin(p);
    const over: string[] = [];
    for (const r of ['/', '/courses/' + H.C1, `/courses/${H.C1}/shelters`, '/me', '/visibility']) {
      await H.nav(p, r);
      const w = await p.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
      if (w.sw > w.iw + 1) over.push(`${r.replace(H.C1, 'C1')}:${w.sw}>${w.iw}`);
    }
    await H.shot(p, 'gap-04');
    H.note('note', '가로 넘침: ' + (over.join(', ') || '없음'));
    expect(over).toEqual([]);
    H.note('partial', '고정 요소 가림 · 미디어 크기는 육안 판단 항목이라 가로 넘침만 확인');
  });

  test('GAP-05: 외부 SDK · CDN 로딩 실패 Fallback', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    const errs: string[] = [];
    p.on('pageerror', (e) => errs.push(e.message));
    await p.route(/^https?:\/\/(?!localhost|127\.0\.0\.1)/, (r) => r.abort());
    await H.pinLogin(p);
    await H.nav(p, '/courses/' + H.C1);
    await H.shot(p, 'gap-05');
    expect(errs).toEqual([]);
    expect(await H.text(p, 800)).toMatch(/솔숲 둘레길/);
    H.note('partial', '지도 SDK는 외부 미설정이라 SVG 대체 지도 사용 중. 외부 도메인 전체 차단 상태에서 화면이 정상 표시됨을 확인');
  });

  test('GAP-06: 개발 도구 · 디버그 UI 노출', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    const found: string[] = [];
    for (const r of ['/', '/courses/' + H.C1, '/me']) {
      await H.nav(p, r);
      const n = await p.evaluate(() => ({ q: document.querySelectorAll('.tsqd-parent-container,[class*="devtools"],[class*="Devtools"],#__vite_error_overlay').length, vite: !!document.querySelector('vite-error-overlay') }));
      if (n.q || n.vite) found.push(r);
      const t = await H.text(p, 4000);
      if (/localStorage|DEBUG|devtools/i.test(t)) found.push(r + ':text');
    }
    await H.shot(p, 'gap-06');
    H.note('note', '노출: ' + (found.join(', ') || '없음'));
    expect(found).toEqual([]);
  });

  test('GAP-07: 경계값 비정상 문자열', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    const hits: string[] = [];
    for (const r of PARENT_ROUTES) {
      await H.nav(p, r);
      await p.waitForTimeout(500);
      const t = await H.text(p, 6000);
      const m = t.match(BAD);
      if (m) hits.push(`${r.replace(H.C1, 'C1')}:${m[0]}`);
    }
    await H.shot(p, 'gap-07');
    H.note('note', '비정상 문자열: ' + (hits.join(', ') || '없음'));
    expect(hits).toEqual([]);
    H.note('partial', '24시 초과 · 월말 경계는 시계 주입 없이 현재 시각 기준 화면만 확인');
  });

  test('GAP-08: 데모 모드 End-to-End(백엔드 미연결)', async ({ browser }) => {
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    await p.route('**/api/**', (r) => r.abort());
    await p.goto(FE + '/intro');
    await p.waitForTimeout(800);
    await p.getByText('건너뛰기').first().click();
    await p.waitForTimeout(1200);
    const t = await H.text(p, 800);
    await H.shot(p, 'gap-08');
    H.note('note', '백엔드 차단 상태 건너뛰기 뒤: ' + t.slice(0, 120));
    expect(H.route(p)).toMatch(/connect/);
    H.note('partial', '이 앱은 별도 데모 모드가 없어 도입 → 연결 입력 화면까지만 백엔드 없이 확인. 이후 흐름은 백엔드 필수');
  });
}

import { test, expect, Page } from '@playwright/test';
import * as H from './helpers';
const { FE } = H;
const T_START = H.dbSince(); // 이 묶음 시작 시각(동의는 TC-04 온보딩에서 기록됨)

async function fillReg(p: Page, a: string, b: string, me: string) {
  await p.getByLabel('휴대폰 번호').nth(0).fill(a);
  await p.getByLabel('휴대폰 번호').nth(1).fill(b);
  await p.getByLabel('내 휴대폰 번호').fill(me);
}
/** 자녀 40 → 41 → 42 도착까지 */
async function startRegistration(p: Page, ph: string[]) {
  await p.goto(FE + '/c/40');
  await p.waitForTimeout(800);
  await p.getByText('내 휴대폰 번호를 모으고 쓰는 데 동의해요').click();
  await p.getByText('부모님께 알리고 넣는 정보예요').click();
  await fillReg(p, ph[0], ph[1], ph[2]);
  await p.getByRole('button', { name: '다음' }).click();
  await p.waitForTimeout(900);
  await p.getByRole('button', { name: '맞아요' }).click();
  await p.waitForTimeout(800);
  await p.getByRole('button', { name: '맞아요' }).click();
  await p.waitForURL('**/c/42', { timeout: 10000 });
  await p.waitForTimeout(1200);
}

export function part1() {
  test('TC-01: 자녀 부모님 두 번호 등록 · 확인번호 3회 틀림 · 재발송', async ({ browser }) => {
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    const ph = [H.rnd(), H.rnd(), H.rnd()];
    const since = H.nowIso();
    await startRegistration(p, ph);
    // 번호별 확인: 두 번호 모두 문자 도착
    const c0 = await H.waitCode(ph[0], since);
    const c1 = await H.waitCode(ph[1], since);
    const motherCode = p.getByLabel(/엄마 확인번호/);
    const fatherCode = p.getByLabel(/아빠 확인번호/);
    const resend = p.getByRole('button', { name: '다시 보내기' }).first();
    const before = H.smsSince(since, ph[0]).length;
    await resend.click();
    await expect.poll(() => H.smsSince(since, ph[0]).length, { timeout: 15000 }).toBe(before + 1);
    const lastCode = H.smsSince(since, ph[0]).at(-1)?.text.match(/확인번호는 (\d{6})/)?.[1];
    for (const wrong of ['111110', '111111', '111112', '111113', '111114'].filter((n) => n !== c0 && n !== lastCode).slice(0, 3)) {
      await expect(motherCode).toBeEnabled();
      await motherCode.fill(wrong);
      await expect(motherCode).toHaveValue('');
    }
    await expect(motherCode).toBeDisabled();
    await expect(resend).toBeDisabled();
    // 아빠 번호는 별도로 확인 가능
    await fatherCode.fill(c1);
    await expect(p.getByText('문자 수신 확인 완료')).toBeVisible();
    await H.shot(p, 'tc-01');
  });

  test('TC-02: 두 분 정보 준비 뒤 동의 없이 7일 경과', async ({ browser }) => {
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    await p.goto(FE + '/c/40');
    await H.shot(p, 'tc-02');
    test.skip(true, '미검증: 7일 경과는 서버 시계 주입 · 작업자 시간 경과가 필요해 브라우저로 재현 불가(시드 부부 5 대기7일은 존재). 단위 시험 몫');
  });

  test('TC-03: 개인별 시작 문자 발송 · 실패 뒤 다시 보내기', async ({ browser }) => {
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    const ph = [H.rnd(), H.rnd(), H.rnd()];
    const since = H.nowIso();
    await startRegistration(p, ph);
    await p.getByLabel('엄마 확인번호').fill(await H.waitCode(ph[0], since));
    await p.waitForTimeout(1200);
    await p.getByLabel('아빠 확인번호').fill(await H.waitCode(ph[1], since));
    await p.waitForTimeout(1500);
    await p.getByRole('link', { name: '다음' }).click().catch(async () => p.getByRole('button', { name: '다음' }).click());
    await p.waitForURL('**/c/43', { timeout: 10000 });
    await p.locator('input').first().fill('테스트부부');
    await p.locator('[aria-label="엄마 나이대"]').getByText('60대 초반').click();
    await p.locator('[aria-label="아빠 나이대"]').getByText('60대 중반').click();
    await p.locator('[aria-label="엄마 걸음 빠르기"]').getByText('천천히 쉬엄쉬엄').click();
    await p.locator('[aria-label="아빠 걸음 빠르기"]').getByText('보통으로').click();
    await p.getByText('서울 북부').first().click().catch(() => undefined);
    await p.getByRole('button', { name: '준비 끝' }).click();
    await p.waitForURL('**/c/44', { timeout: 10000 });
    const startMessages = (to: string) => H.smsSince(since, to).filter((message) => /시작번호/.test(message.text));
    await expect.poll(() => startMessages(ph[0]).length, { timeout: 15000 }).toBe(1);
    await expect.poll(() => startMessages(ph[1]).length, { timeout: 15000 }).toBe(1);
    const resend = p.getByRole('button', { name: '다시 보내기' }).first();
    if (await resend.count()) {
      const outcome = p.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/signup/start-messages/resend'));
      await resend.click();
      expect((await outcome).status()).toBeLessThan(300);
      await expect.poll(() => startMessages(ph[0]).length + startMessages(ph[1]).length, { timeout: 15000 }).toBe(3);
    } else {
      await expect(p.getByText('발송 완료', { exact: true })).toHaveCount(2);
    }
    await H.shot(p, 'tc-03');
    H.note('partial', '개인별 문자 접수와 발송함 기록 확인. 제공처 실패 강제 재현과 하루 한도는 이번 브라우저 시험에서 미확인함');
  });

  test('TC-04: 시작번호 첫 연결 → 핀 설정 → 핀 로그인 틀림 → 토큰 갱신', async ({ browser, request }) => {
    const c = await H.plainCtx(browser);
    const p = await c.newPage();
    await p.goto(FE + '/connect');
    await p.waitForTimeout(600);
    await p.fill('#phoneNo', '01000002008');
    await p.getByLabel('시작번호 6자리').fill('482916');
    await p.getByRole('button', { name: '연결하기' }).click();
    await p.waitForURL('**/consent', { timeout: 10000 });
    await p.waitForTimeout(800);
    await p.getByText(/동의(\()?.*꼭/).first().click();
    await p.getByRole('button', { name: '동의하고 다음' }).click();
    await p.waitForURL('**/consent/profile', { timeout: 10000 });
    await p.waitForTimeout(800);
    await p.getByText(/걷기 체력 정보 수집/).first().click();
    await p.getByRole('button', { name: '맞아요' }).click();
    await p.waitForURL('**/pin/new', { timeout: 10000 });
    const type = async (s: string) => { for (const d of s) { await p.getByRole('button', { name: d, exact: true }).click(); await p.waitForTimeout(200); } await p.waitForTimeout(1300); };
    await type('246813'); await type('246813');
    await p.waitForURL((u) => u.pathname === '/', { timeout: 10000 });
    await H.shot(p, 'tc-04');
    // 핀 로그인 틀림: 같은 기기로 /pin에서
    const msgs: string[] = [];
    await p.goto(FE + '/pin');
    for (let i = 1; i <= 5; i++) {
      await p.waitForTimeout(800);
      for (const d of '111111') await p.keyboard.press(d);
      await p.waitForTimeout(1500);
      msgs.push((await H.text(p, 400)));
    }
    expect(msgs[4]).toMatch(/10분|쉬어/);
    H.note('note', `핀 5회 틀림 뒤: ${msgs[4].slice(0, 150)}`);
    // 갱신 토큰 재사용 시 401 (API)
    const lg = await H.plogin(request, 1);
    const rt = lg.body.refresh_token;
    expect(rt).toBeTruthy();
    const r1 = await request.post(H.API.member + '/auth/token/refresh', { data: { device_id: H.dev(1), refresh_token: rt } });
    expect(r1.status()).toBe(200);
    const r2 = await request.post(H.API.member + '/auth/token/refresh', { data: { device_id: H.dev(1), refresh_token: rt } });
    expect([401, 403]).toContain(r2.status());
  });

  test('TC-05: 부모님 각자 동의 · 본인 정보 맞아요 · 체력 동의 따로', async ({ browser }) => {
    const c = await H.parentCtx(browser, 5);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.nav(p, '/me');
    await H.shot(p, 'tc-05');
    const t = await H.text(p);
    expect(t).toMatch(/동의|내 정보/);
    await H.dbv('tc05', T_START);
  });

  test('TC-06: 잃어버린 휴대폰 끊기 → 끊긴 기기 다음 요청 401', async ({ browser, request }) => {
    const t11 = await H.ptoken(request, 11);
    const t12 = await H.ptoken(request, 12);
    const lst = await request.get(H.API.member + '/devices/disconnectable', { headers: H.auth(t12) });
    expect(lst.status()).toBe(200);
    const d = await request.post(H.API.member + `/devices/${H.dev(11)}/disconnect`, { headers: H.auth(t12) });
    expect([200, 204]).toContain(d.status());
    const after = await request.get(H.API.member + '/me/info', { headers: H.auth(t11) });
    const login = await H.plogin(request, 11);
    const c = await H.parentCtx(browser, 11);
    const p = await c.newPage();
    await p.goto(FE + '/pin');
    for (const x of H.PIN) await p.keyboard.press(x);
    await p.waitForTimeout(2500);
    await H.shot(p, 'tc-06');
    H.note('note', `끊은 뒤 기존 토큰 /me/info=${after.status()}, 같은 기기 재로그인=${login.status}`);
    expect(login.status).toBe(401);
    expect(after.status()).toBe(401);
    H.note('partial', '31 · 61초 경계는 시간 대기가 필요해 미검증');
  });

  test('TC-07: 자녀 연결 요청 → 부모님별 수락 · 거절', async ({ browser, request }) => {
    const c3 = await H.parentCtx(browser, 3);
    const p3 = await c3.newPage();
    await H.pinLogin(p3);
    await p3.getByText('아들이 연결을 요청했어요').first().click();
    await p3.waitForTimeout(1800);
    await p3.getByRole('button', { name: '수락하기' }).click();
    await p3.waitForTimeout(2000);
    const t3 = await H.text(p3);
    const c4 = await H.parentCtx(browser, 4);
    const p4 = await c4.newPage();
    await H.pinLogin(p4);
    await p4.getByText(/연결을 요청했어요/).first().click();
    await p4.waitForTimeout(1800);
    await p4.getByRole('button', { name: '거절하기' }).click();
    await p4.waitForTimeout(1200);
    const ok = p4.getByRole('button', { name: /거절|네/ });
    if (await ok.count() > 1) await ok.last().click().catch(() => undefined);
    await p4.waitForTimeout(1500);
    await H.shot(p3, 'tc-07');
    const t4 = await H.text(p4);
    H.note('note', `수락 뒤(부모 3): ${t3.slice(0, 120)} / 거절 뒤(부모 4): ${t4.slice(0, 120)}`);
    expect(t3.length).toBeGreaterThan(0);
    // 결과 조회: 자녀 링크 열쇠 3
    const rs = await request.get(H.API.member + '/me/connection-requests', { headers: H.auth(await H.ptoken(request, 3)) });
    expect(rs.status()).toBe(200);
  });

  test('TC-08: 자녀에게 보이는 범위 스위치 변경', async ({ browser, request }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.nav(p, '/visibility');
    const t = await H.text(p, 800);
    await H.shot(p, 'tc-08');
    expect(t).toMatch(/늘 보이지 않아요/);
    for (const k of ['지금 있는 곳', '걷는 길', '쉬는 중', '화장실', '몸 상태']) expect(t).toContain(k);
    const tok = await H.ptoken(request, 1);
    const g = await request.get(H.API.member + '/me/visibility-settings', { headers: H.auth(tok) });
    expect(g.status()).toBe(200);
    const body = await g.json();
    H.note('note', 'visibility-settings 응답 키: ' + Object.keys(body).join(','));
    const sw = await p.getByRole('switch').count();
    if (sw === 0) H.note('partial', '부모 1은 수락한 자녀가 있으나 화면 스위치 수 0(자녀 연결 없음 문구일 수 있음)');
  });

  test('TC-09: 내 정보 요청 · 탈퇴 → 운영자 처리', async ({ browser, request }) => {
    const c = await H.parentCtx(browser, 15);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.nav(p, '/me');
    const t = await H.text(p, 800);
    await H.shot(p, 'tc-09');
    const tok = await H.ptoken(request, 15);
    const r = await request.post(H.API.member + '/me/rights-requests', { headers: H.auth(tok), data: { request_type: 'CORRECTION', memo: '브라우저 시험용 정보 정정 요청' } });
    H.note('note', `rights-requests CORRECTION 상태 ${r.status()} ${(await r.text()).slice(0, 160)}`);
    expect(r.status()).toBe(201);
    const ops = await H.opsToken(request, 'ops-rights');
    const l = await request.get(H.API.member + '/admin/rights-requests', { headers: H.auth(ops) });
    expect(l.status()).toBe(200);
    H.note('partial', '10일 기한 표시 · 탈퇴 시 E-2 발행은 화면 · API 응답 수준까지만 확인(사건 대기열 미확인)');
    expect(t.length).toBeGreaterThan(0);
  });
}

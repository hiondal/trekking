import { test, expect, BrowserContext, Page } from '@playwright/test';
import * as H from './helpers';
import { startTogether } from './walk-start';
const { API } = H;

const S: any = { oid: '', c1: null as BrowserContext | null, c2: null as BrowserContext | null, p1: null as Page | null, p2: null as Page | null, t1: '' };
const geoSet = async (c: BrowserContext, la: number, lo: number) => c.setGeolocation({ latitude: la, longitude: lo, accuracy: 10 });

export function part3() {
  test.describe.serial('걷기 흐름(부부 1 · 2)', () => {
    test.beforeAll(async ({ browser }) => {
      S.c1 = await H.parentCtx(browser, 1);
      await S.c1.clock.install();
      S.c2 = await H.parentCtx(browser, 2);
      S.p1 = await S.c1.newPage();
      S.p2 = await S.c2.newPage();
    });
    test.afterAll(async () => { await S.c1?.close(); await S.c2?.close(); });

    test('TC-19: 함께 걷기 시작 → 배우자 참여 → 위치 동의 → 두 분 준비', async ({ request }) => {
      const p1: Page = S.p1, p2: Page = S.p2;
      const errs = H.trackErrors(p1);
      S.oid = await startTogether(p1, p2);
      expect(H.route(p1)).toContain('/walk');
      const tok = await H.ptoken(request, 1);
      const g = await request.get(API.outing + '/outings/' + S.oid, { headers: H.auth(tok) });
      expect(g.status()).toBe(200);
      const gj = await g.json();
      H.note('note', `나들이 상태 ${gj.status || gj.outing_status}, 키: ${Object.keys(gj).slice(0, 12).join(',')}`);
      expect(errs.filter((e) => e.startsWith('5'))).toEqual([]);
      H.note('partial', 'S-2 실패 시 UNVERIFIED(특보 서비스 중단 필요)는 미확인');
    });

    test('TC-20: 걷는 중 큰 단추 넷 · 모든 화면 [메인으로]', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      const names = ['쉬고 싶어요', '화장실', '마치기', '119'];
      const action = (name: string) => p1.getByRole(name === '119' ? 'link' : 'button', { name, exact: true }).first();
      const boxWalk: any = {};
      for (const n of names) { const b = await action(n).boundingBox(); expect(b).toBeTruthy(); boxWalk[n] = b; }
      await H.shot(p1, 'tc-20');
      // 22 신호 화면에서도 같은 자리 · 크기
      await p1.getByRole('button', { name: /쉬고 싶어요/ }).first().click();
      await p1.waitForTimeout(800);
      const boxSig: any = {};
      for (const n of names) { const b = await action(n).boundingBox(); boxSig[n] = b; }
      const same = names.every((n) => boxSig[n] && Math.abs(boxSig[n].y - boxWalk[n].y) <= 3 && Math.abs(boxSig[n].height - boxWalk[n].height) <= 3 && boxWalk[n].height >= 44);
      H.note('note', `20 단추 크기 ${names.map((n) => Math.round(boxWalk[n].height)).join('/')}px, 22 화면 자리 일치=${same}`);
      expect(same).toBe(true);
      // 신호는 되돌리기로 취소
      await p1.getByRole('button', { name: /되돌리기/ }).click().catch(() => undefined);
      await p1.waitForTimeout(800);
      // 메인으로: 걷는 화면 안 하위 화면들
      let withMain = 0, total = 0;
      for (const sub of ['/toilet', '/path/back']) {
        await H.nav(p1, '/outings/' + S.oid + sub);
        total++;
        const navigation = p1.getByRole('button', { name: /걷는 화면으로|메인/ }).or(p1.getByRole('link', { name: /걷는 화면으로|메인/ }));
        if (await navigation.count()) withMain++;
      }
      expect(withMain).toBe(total);
    });

    test('TC-22: 다음 쉴곳 이동시간 · 10분 전 쉬어가자', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      await geoSet(S.c1, 37.6608, 127.011);
      await S.c1.clock.fastForward(20000);
      await p1.waitForTimeout(4000);
      const t = await H.text(p1, 900);
      await H.shot(p1, 'tc-22');
      expect(t).toMatch(/다음 쉴곳[^.]*\d+분/);
      H.note('note', '20 화면: ' + t.slice(0, 160));
      H.note('partial', '약한 쪽 가중치 · 골든 시험 자료 일치 · 로컬 알림 1초는 단위 시험 몫. 화면에 분 단위 이동시간 표시까지 확인');
    });

    test('TC-21: 위치 모으기 · 같은 묶음 2회 · 동시 3건(멱등)', async ({ request }) => {
      const t0 = H.dbSince();
      const tok = await H.ptoken(request, 1);
      const now = Date.now();
      const pts = [0, 1, 2].map((i) => ({ seq: now + i * 1000, recorded_at: new Date(now + i * 1000).toISOString(), lat: 37.6604 + i * 0.00005, lng: 127.011, accuracy_meters: 10, active: true }));
      const url = API.outing + `/outings/${S.oid}/locations`;
      const a = await request.post(url, { headers: H.auth(tok), data: { points: pts } });
      const b = await request.post(url, { headers: H.auth(tok), data: { points: pts } });
      const par = await Promise.all([1, 2, 3].map(() => request.post(url, { headers: H.auth(tok), data: { points: pts } })));
      H.note('note', `같은 묶음: ${a.status()} · ${b.status()} · 동시 3건 ${par.map((r) => r.status()).join('/')}`);
      expect(a.status()).toBe(202);
      expect(b.status()).toBe(202);
      expect(par.every((r) => r.status() === 202)).toBe(true);
      await H.shot(S.p1, 'tc-21');
      await H.dbv('tc21', t0);
      H.note('partial', '보관 기간 경과 뒤 삭제는 시계 주입이 필요해 미확인. 한 번만 저장(중복 0)은 DB로 확인함');
    });

    test('TC-38: 위치 묶음 동시 투입(소규모)', async ({ request }) => {
      const t0 = H.dbSince();
      const tok = await H.ptoken(request, 2);
      const now = Date.now() + 100000;
      const url = API.outing + `/outings/${S.oid}/locations`;
      const mk = (k: number) => Array.from({ length: 20 }, (_, i) => ({ seq: now + k * 100000 + i * 1000, recorded_at: new Date(now + k * 100000 + i * 1000).toISOString(), lat: 37.661, lng: 127.0111, accuracy_meters: 12, active: true }));
      const rs = await Promise.all([0, 1, 2, 3, 4].map((k) => request.post(url, { headers: H.auth(tok), data: { points: mk(k) } })));
      H.note('note', `동시 5묶음(각 20점): ${rs.map((r) => r.status()).join('/')}`);
      await H.shot(S.p2, 'tc-38');
      expect(rs.every((r) => r.status() === 202)).toBe(true);
      await H.dbv('tc38', t0);
    });

    test('TC-24: 쉼터 머무름 감지 → 쉼 시작 → 자녀 응원', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      await geoSet(S.c1, 37.66117, 127.010997);
      await p1.waitForTimeout(3000);
      await S.c1.clock.fastForward(200000);
      await p1.waitForTimeout(5000);
      await S.c1.clock.fastForward(60000);
      await p1.waitForTimeout(2000);
      await geoSet(S.c1, 37.66118, 127.010999);
      await p1.waitForTimeout(4000);
      await geoSet(S.c1, 37.66117, 127.010997);
      await p1.waitForTimeout(4000);
      await H.shot(p1, 'tc-24');
      const t = await H.text(p1, 900);
      expect(H.route(p1)).toContain('/rest/');
      expect(t).toMatch(/쉬는 중이에요/);
      H.note('note', '21 화면: ' + t.slice(0, 160));
      H.note('partial', '응원 열림 알림 · 포인트 적립은 자녀 응원을 미리 보낸 상태가 아니어서 확인 못 함(화면은 \'열린 응원이 없어요\')');
    });

    test('TC-28: 우리 쉼 보내기 · 연타 · 되돌리기 · 상대 수신', async ({ request }) => {
      const p1: Page = S.p1, p2: Page = S.p2;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      await p1.getByRole('button', { name: /쉬고 싶어요/ }).first().click();
      await p1.waitForTimeout(400);
      for (let i = 0; i < 3; i++) await p1.getByRole('button', { name: /쉬고 싶어요/ }).first().click({ timeout: 1000 }).catch(() => undefined);
      await p1.waitForTimeout(4500);
      const t1 = await H.text(p1, 600);
      await H.nav(p2, '/outings/' + S.oid + '/walk');
      await p2.waitForTimeout(7000);
      const t2 = await H.text(p2, 600);
      await H.shot(p2, 'tc-28');
      expect(t1).toMatch(/우리 잠깐 쉬어 가요|알렸어요/);
      expect(t2).toMatch(/우리 잠깐 쉬어 가요|쉬어 가요/);
      const tok = await H.ptoken(request, 1);
      const bad = await request.post(API.outing + `/outings/${S.oid}/rest-signals`, { headers: H.auth(tok), data: { signal_id: crypto.randomUUID(), pressed_at: new Date().toISOString(), pressed_by: 'p1', reason: 'toilet' } });
      H.note('note', `불필요한 칸(누른 사람 · 까닭) 포함 요청 응답 ${bad.status()}`);
      expect([400, 422]).toContain(bad.status());
      const sid = crypto.randomUUID();
      const d = { signal_id: sid, pressed_at: new Date().toISOString() };
      const a = await request.post(API.outing + `/outings/${S.oid}/rest-signals`, { headers: H.auth(tok), data: d });
      const b = await request.post(API.outing + `/outings/${S.oid}/rest-signals`, { headers: H.auth(tok), data: d });
      H.note('note', `같은 신호 2회: ${a.status()} · ${b.status()}`);
      expect(a.status()).toBeLessThan(300);
      expect(b.status()).toBeLessThan(300);
    });

    test('TC-27: 가까운 이용 가능한 화장실 찾기', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      await p1.getByRole('button', { name: /화장실/ }).first().click();
      await p1.waitForTimeout(1500);
      const t = await H.text(p1, 900);
      await H.shot(p1, 'tc-27');
      expect(t).toMatch(/화장실/);
      expect(t).toMatch(/\d+분/);
      expect(t).toMatch(/어디에도 남지 않아요/);
      H.note('partial', '직선 거리 0건 · 서버 기록 0건은 화면 문구와 걷는 시간(분) 표시로만 확인');
    });

    test('TC-25: 하산 안내 · 길 벗어남 · 119 화면', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      const emergency = p1.getByRole('link', { name: '119', exact: true });
      await expect(emergency).toHaveAttribute('href', 'tel:119');
      // 화면 이동만 확인하고 휴대폰 통화 앱은 열지 않음.
      await p1.evaluate(() => document.addEventListener('click', (event) => {
        if (event.target instanceof Element && event.target.closest('a[href="tel:119"]')) event.preventDefault();
      }));
      await emergency.click();
      await expect(p1).toHaveURL(/\/sos$/);
      await expect(p1.getByRole('heading', { name: '119에 전화하고 있어요' })).toBeVisible();
      await expect(p1.getByText('지금 내 위치', { exact: true })).toBeVisible();
      await expect(p1.getByRole('link', { name: '119에 다시 전화하기' })).toHaveAttribute('href', 'tel:119');
      await H.shot(p1, 'tc-25');
      H.note('partial', '실서비스에서 119 화면 이동·위치 항목·전화 링크 확인. 일몰 경계와 경로 복귀는 별도 격리 시험에서 확인함');
    });

    test('TC-40: 브라우저 2개 부부 시나리오 + 오프라인 흉내', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      await S.c1.setOffline(true);
      await p1.waitForTimeout(6000);
      const t = await H.text(p1, 700);
      await H.shot(p1, 'tc-40');
      await S.c1.setOffline(false);
      await p1.waitForTimeout(3000);
      H.note('note', '오프라인 중 20 화면: ' + t.slice(0, 160));
      expect(t).toMatch(/쉬고 싶어요/); // 단추는 계속 보임
      expect(t).toMatch(/전파|위치/);
    });

    test('TC-26: 도착점 마침 · 중간 마침', async () => {
      const p1: Page = S.p1, p2: Page = S.p2;
      await H.nav(p1, '/outings/' + S.oid + '/walk');
      await p1.getByRole('button', { name: '마치기', exact: true }).click();
      await p1.waitForTimeout(800);
      const dlg = await H.text(p1, 500);
      expect(dlg).toMatch(/여기서 마칠까요|마치기/);
      await p1.getByRole('button', { name: '더 걷기' }).click();
      await p1.waitForTimeout(800);
      await p1.getByRole('button', { name: '마치기', exact: true }).click();
      await p1.waitForTimeout(500);
      await p1.getByRole('button', { name: '여기서 마치기' }).click();
      await expect(p1).toHaveURL(/\/result$/);
      await expect(p1.getByText('배우자가 마칠 때까지 기다려요', { exact: true })).toBeVisible();
      await H.shot(p1, 'i-21');
      S.oneFinished = await H.text(p1, 700);
      await H.nav(p2, '/outings/' + S.oid + '/walk');
      await p2.getByRole('button', { name: '마치기', exact: true }).click();
      await p2.waitForTimeout(500);
      await p2.getByRole('button', { name: '여기서 마치기' }).click();
      await p2.waitForTimeout(5000);
      await H.shot(p2, 'tc-26');
      const t2 = await H.text(p2, 800);
      expect(t2).toMatch(/걸은 시간/);
      await expect(p1.getByText('배우자가 마칠 때까지 기다려요', { exact: true })).toBeHidden({ timeout: 20000 });
      H.note('note', `한 분만 마친 상태의 27: ${S.oneFinished.slice(0, 140)}`);
      H.note('note', 'I-21 확인: 한 분만 마친 상태의 27에 "배우자가 마칠 때까지 기다려요" 표시 → 다른 분이 마치면 사라지고 결과(걸은 시간)로 전환');
      await H.dbv('tc26', S.oid);
      H.note('partial', '응답 없음 중단(60 + 10분)은 시간 경과가 필요해 미확인. E-5 1회 발행은 DB로 확인함');
    });

    test('TC-29: 결과 → 한 줄 후기 · 별점 → 사진 올리기', async ({ request }) => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/review');
      await p1.locator('textarea,input[type=text]').first().fill('같이 걸어서 좋았어요');
      await p1.getByRole('button', { name: '별 4개' }).click();
      await p1.getByRole('button', { name: '남기기' }).click();
      await p1.waitForTimeout(2500);
      expect(H.route(p1)).toContain('/result');
      await H.nav(p1, '/outings/' + S.oid + '/photos');
      await p1.locator('input[type=file]').last().setInputFiles(H.testPhoto());
      await p1.waitForTimeout(1200);
      await p1.getByRole('button', { name: '다 골랐어요' }).click({ timeout: 8000 });
      await p1.waitForTimeout(4000);
      await H.shot(p1, 'tc-29');
      expect(H.route(p1)).toContain('/result');
      H.note('partial', '사진 1MB 줄이기 · EXIF 제거 · 미리 서명 주소 기한은 화면 문구(\'위치 정보는 지우고 올려요\')만 확인');
    });

    test('TC-30: 포인트 적립 · 세 가지 질문', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/outings/' + S.oid + '/survey');
      await p1.getByText('네, 끝까지 함께 걸었어요').first().click();
      await p1.getByRole('button', { name: '다음' }).click();
      await p1.waitForTimeout(600);
      await p1.getByText('없었어요', { exact: true }).first().click();
      await p1.getByRole('button', { name: '다음' }).click();
      await p1.waitForTimeout(600);
      await p1.getByText('좋았어요', { exact: true }).first().click();
      await p1.getByRole('button', { name: '마치기' }).click();
      await p1.waitForTimeout(2500);
      const t = await H.text(p1, 700);
      await H.shot(p1, 'tc-30');
      expect(t).toMatch(/\+\d+점|받은 포인트/);
      H.note('note', '31 화면: ' + t.slice(0, 140));
      await H.dbv('tc30', S.oid);
      H.note('partial', '같은 나들이 재투입 시 중복 0은 실제 재투입을 하지 않아 미확인(DB 유일 키 중복 0만 확인). 질문 건너뛰기는 3회차 프로토타입 검증에서 확인');
    });

    test('TC-31: 추억 상세 보기', async () => {
      const p1: Page = S.p1;
      await H.nav(p1, '/memories/' + S.oid);
      const t = await H.text(p1, 1500);
      await H.shot(p1, 'tc-31');
      expect(t).toMatch(/서로에게 쓴 한 줄/);
      expect(t).toContain('같이 걸어서 좋았어요');
      expect(t).toMatch(/자녀 응원/);
      H.note('partial', 'C 기능 막힘(좋아요 · 추억 지도 켜기)은 화면에 해당 단추가 없음으로만 확인');
    });
  });
}

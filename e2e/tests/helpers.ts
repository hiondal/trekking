import { Browser, BrowserContext, Page, APIRequestContext, expect, test } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';
import { execFileSync } from 'child_process';

export const ROOT = path.resolve(__dirname, '../..');
export const ITER = Number(process.env.ITER || 1);
export const ITER_DIR = path.join(ROOT, `.temp/iter-${ITER}`);
export const API = { member: 'http://localhost:8081', course: 'http://localhost:8082', outing: 'http://localhost:8083', ai: 'http://localhost:8084' };
export const FE = `http://localhost:${process.env.FRONTEND_PORT || '3000'}`;
export const dev = (n: number) => `90000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
export const C1 = 'b0000000-0000-4000-8000-000000000001';
export const PIN = '135790';
export const course = (n: number) => `b0000000-0000-4000-8000-${String(n).padStart(12, '0')}`;

export const shot = async (page: Page | null, name: string) => {
  fs.mkdirSync(ITER_DIR, { recursive: true });
  if (page) await page.screenshot({ path: path.join(ITER_DIR, `${name}.png`), fullPage: true, timeout: 5000 });
};
export const note = (kind: 'note' | 'partial', text: string) => test.info().annotations.push({ type: kind, description: text });
export const text = async (p: Page, n = 1500) => ((await p.locator('body').innerText().catch(() => '')) || '').replace(/\s+/g, ' ').slice(0, n);

function observeBrowser(context: BrowserContext) {
  context.on('page', (page) => {
    const record = (type: string, description: string) => {
      try {
        test.info().annotations.push({ type, description });
      } catch {
        // A background page can emit events between tests.
      }
    };
    page.on('response', (response) => {
      if (response.status() < 500) return;
      const { pathname } = new URL(response.url());
      record('network-5xx', `${response.status()} ${response.request().method()} ${pathname}`);
    });
    page.on('console', (message) => {
      if (message.type() === 'error') record('console-error', message.text().split('\n')[0].split('?')[0].slice(0, 180));
    });
    page.on('pageerror', (error) => record('page-error', `${error.name}: ${error.message.split('\n')[0].split('?')[0].slice(0, 120)}`));
  });
}

const INIT = ([id]: [string]) => {
  if (window !== window.top || location.protocol !== 'http:') return;
  if (!localStorage.getItem('swieom-device'))
    localStorage.setItem('swieom-device', JSON.stringify({ state: { deviceId: id, refreshToken: null, introSeen: true, coupleNickname: null, appellation: null, locationConsentDoc: { version: '2026.12-v1', title: '위치 정보 이용 동의', summary: 's', documentUrl: null }, locationConsentVersion: null, batteryExceptionConfirmed: false }, version: 0 }));
};
export async function parentCtx(browser: Browser, n: number, geo = { latitude: 37.6688, longitude: 127.0158 }) {
  const c = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'ko-KR', permissions: ['geolocation'], geolocation: geo });
  c.setDefaultTimeout(12000);
  observeBrowser(c);
  await c.addInitScript(INIT, [dev(n)] as [string]);
  return c;
}
export async function plainCtx(browser: Browser, w = 390, h = 844) {
  const c = await browser.newContext({ viewport: { width: w, height: h }, locale: 'ko-KR', permissions: ['geolocation'], geolocation: { latitude: 37.6688, longitude: 127.0158 } });
  c.setDefaultTimeout(12000);
  observeBrowser(c);
  return c;
}
export async function pinLogin(page: Page, pin = PIN) {
  await page.goto(FE + '/pin');
  await page.waitForTimeout(500);
  for (const d of pin) await page.keyboard.press(d);
  await page.waitForURL((u) => !u.pathname.startsWith('/pin'), { timeout: 10000 });
  await page.waitForTimeout(1000);
}
export async function nav(page: Page, p: string) {
  await page.evaluate((x) => { window.history.pushState({}, '', x); window.dispatchEvent(new PopStateEvent('popstate')); }, p);
  await page.waitForTimeout(1500);
}
export const route = (p: Page) => new URL(p.url()).pathname;

// ---- API ----
export async function plogin(request: APIRequestContext, n: number, pin = PIN) {
  const r = await request.post(API.member + '/auth/pin-login', { data: { device_id: dev(n), pin } });
  return { status: r.status(), body: await r.json().catch(() => ({})) as any };
}
export async function ptoken(request: APIRequestContext, n: number) {
  const r = await plogin(request, n);
  expect(r.status).toBe(200);
  return r.body.access_token as string;
}
export const auth = (t: string) => ({ Authorization: `Bearer ${t}` });
export function opsPw(user: string) {
  const t = fs.readFileSync(path.join(ROOT, 'member/seed/README.md'), 'utf8');
  for (const line of t.split('\n')) if (line.includes('| ' + user + ' |')) return line.split('|')[3].trim().replace(/`/g, '');
  throw new Error('ops pw');
}
export async function opsToken(request: APIRequestContext, user = 'ops-course') {
  const r = await request.post(API.member + '/admin/auth/local-login', { data: { operator_id: user, access_code: opsPw(user) } });
  expect(r.status()).toBe(200);
  return (await r.json()).access_token as string;
}
export async function opsLogin(page: Page, id = 'ops-course') {
  await page.goto(FE + '/admin/60');
  await page.waitForTimeout(600);
  await page.getByLabel('운영자 번호').fill(id);
  await page.getByLabel('접속 암호').fill(opsPw(id));
  await page.getByRole('button', { name: '로그인' }).click();
  await page.waitForURL(/\/admin\/6[1-4]/, { timeout: 10000 });
  await page.waitForTimeout(1500);
}
const OUTBOX = path.join(ROOT, '.temp/member/sms-outbox.jsonl');
export const smsAll = (): any[] => (fs.existsSync(OUTBOX) ? fs.readFileSync(OUTBOX, 'utf8').trim().split('\n').map((l) => JSON.parse(l)) : []).sort((a, b) => (a.sent_at < b.sent_at ? -1 : 1));
export const smsSince = (iso: string, to?: string) => smsAll().filter((x) => x.sent_at > iso && (!to || x.to === to));
export async function waitCode(to: string, since: string, re = /확인번호는 (\d{6})/) {
  for (let i = 0; i < 60; i++) {
    const m = smsSince(since, to).filter((x) => re.test(x.text)).pop();
    if (m) return m.text.match(re)[1] as string;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error('문자 없음 ' + to);
}
export const nowIso = () => new Date(Date.now() - 1500).toISOString().replace('Z', '+00:00');
export const rnd = () => '01000' + String(400000 + Math.floor(Math.random() * 100000));
export const childKey = (n: number) => fs.readFileSync(path.join(ROOT, '.temp/test-data/child-link-keys.txt'), 'utf8').split('\n').find((l) => l.startsWith('key' + n + ' '))!.split(' ').pop()!;

export function trackErrors(page: Page) {
  const errs: string[] = [];
  page.on('response', (r) => { if (r.status() >= 500) errs.push(`${r.status()} ${r.request().method()} ${r.url()}`); });
  page.on('pageerror', (e) => errs.push('PAGEERR ' + e.message.slice(0, 160)));
  return errs;
}

/** Synthetic image for local upload tests. */
export function testPhoto() {
  return { name: 'course-photo.png', mimeType: 'image/png', buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAeklEQVR4nO3PUQkAIBTAwBfHTGYytCH8OITBAtxmnf11wwUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWPHYB7BDg8QvVR7sAAAAASUVORK5CYII=', 'base64') };
}

// DB 읽기 전용 확인(e2e/db-verify.py). 사건은 작업자가 비동기로 발행하므로 최대 20초까지 다시 확인
export const dbSince = () => new Date(Date.now() - 2000).toISOString().replace('T', ' ').slice(0, 23);
export async function dbv(check: string, ...args: string[]) {
  const py = path.join(ROOT, 'member/.venv/bin/python');
  let last = { ok: false, detail: '실행 안 됨' };
  for (let i = 0; i < 10; i++) {
    try {
      last = JSON.parse(execFileSync(py, [path.join(ROOT, 'e2e/db-verify.py'), check, ...args], { encoding: 'utf8' }).trim().split('\n').pop() || '{}');
    } catch (e: any) { last = { ok: false, detail: String(e.message).slice(0, 160) }; }
    if (last.ok) break;
    await new Promise((r) => setTimeout(r, 2000));
  }
  note('note', `DB 확인(${check}): ${last.detail}`);
  expect(last.ok, `DB 확인 ${check}: ${last.detail}`).toBe(true);
  return last;
}

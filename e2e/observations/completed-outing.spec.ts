import { expect, test, type Browser, type BrowserContext, type Page } from '@playwright/test';
import * as H from '../tests/helpers';

const id = process.env.E2E_COMPLETED_OUTING_ID;
const finishSkewMs = 5 * 60_000;

async function completedOuting(browser: Browser): Promise<{ context: BrowserContext; page: Page; outingId: string }> {
  if (!id) throw new Error('E2E_COMPLETED_OUTING_ID가 필요합니다');
  const context = await H.parentCtx(browser, 1);
  await context.addInitScript(({ outingId, finishAt }) => {
    if (window !== window.top || location.protocol !== 'http:') return;
    const outings = { [outingId]: { finishedAt: finishAt, finishType: 'MIDWAY' } };
    localStorage.setItem('swieom-walk', JSON.stringify({ state: { outings }, version: 0 }));
  }, { outingId: id, finishAt: new Date(Date.now() + finishSkewMs).toISOString() });
  const page = await context.newPage();
  await H.pinLogin(page);
  return { context, page, outingId: id };
}

test('TC-30: 포인트 적립 · 세 가지 질문', async ({ browser }) => {
  const { context, page, outingId } = await completedOuting(browser);
  const history = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname.endsWith('/points/history') && url.searchParams.get('outing_id') === outingId;
  }, { timeout: 10000 });
  await H.nav(page, `/outings/${outingId}/done`);
  await expect(page).toHaveURL(new RegExp(`/outings/${outingId}/done$`));
  const response = await history;
  expect(response.status()).toBe(200);
  const { items } = await response.json();
  const received = items.filter((item: { reason: string; points: number }) => ['WALK_REVIEW', 'PHOTO'].includes(item.reason));
  expect(received.map((item: { reason: string; points: number }) => [item.reason, item.points]).sort()).toEqual([['PHOTO', 5], ['WALK_REVIEW', 5]]);
  await expect(page.getByText('+10점', { exact: true })).toBeVisible();
  await expect(page.getByText(/받은 포인트.*(후기.*사진|사진.*후기)/)).toBeVisible();
  await H.shot(page, 'tc-30');
  H.note('partial', '휴대폰 마침 시각을 5분 앞당긴 상태에서도 후기·사진 10점 확인. 질문 저장은 3회차 201 근거를 계승함');
  await context.close();
});

test('TC-31: 추억 상세 보기', async ({ browser }) => {
  const { context, page, outingId } = await completedOuting(browser);
  await H.nav(page, `/outings/${outingId}/done`);
  const detail = page.waitForResponse((response) => new URL(response.url()).pathname.endsWith(`/memories/${outingId}`));
  await page.getByRole('link', { name: '추억 보기', exact: true }).click();
  expect((await detail).status()).toBe(200);
  await expect(page.getByRole('heading', { name: '솔숲 둘레길 1코스' })).toBeVisible();
  await expect(page.getByText('같이 걸어서 좋았어요', { exact: false })).toBeVisible();
  await expect(page.getByRole('img', { name: '나들이 사진' })).toBeVisible();
  await expect(page.getByText('자녀 응원', { exact: true })).toBeVisible();
  await H.shot(page, 'tc-31');
  H.note('partial', '완료 화면에서 추억으로 이동해 후기·사진·자녀 응원 항목 확인. 열린 응원 본문은 이 나들이에 없음');
  await context.close();
});

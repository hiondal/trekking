import { expect, test, type Page } from '@playwright/test';
import * as H from '../tests/helpers';
import { finishWalkingDownload, startTogether } from '../tests/walk-start';

interface MainResponse {
  cards: { course_id: string; course_name: string; rank: number }[];
  weather?: { has_severe_warning: boolean };
}

async function main(page: Page, warning: boolean) {
  const incoming = page.waitForResponse((response) =>
    response.request().method() === 'GET' && new URL(response.url()).pathname.endsWith('/courses/recommendations'),
  );
  await H.pinLogin(page);
  const response = await incoming;
  expect(response.status()).toBe(200);
  const data: MainResponse = await response.json();
  expect(data.weather?.has_severe_warning).toBe(warning);
  await expect(page).toHaveURL(`${H.FE}/`);
  return data.cards.slice().sort((a, b) => a.rank - b.rank);
}

async function openRecommendation(page: Page, cards: MainResponse['cards'], snapshot: string) {
  expect(cards.length).toBeGreaterThan(0);
  const course = cards[0];
  await page.locator(`a.hero-card[href="/courses/${course.course_id}"]`).first().click();
  await expect(page).toHaveURL(`${H.FE}/courses/${course.course_id}`);
  await expect(page.getByRole('heading', { name: course.course_name, exact: true })).toBeVisible();
  await H.shot(page, snapshot);
  return course.course_id;
}

test('PO-01 · SP-01: 특보 메인과 일반 메인에서 추천 탐색', async ({ browser }) => {
  const warningContext = await H.parentCtx(browser, 5);
  const warningPage = await warningContext.newPage();
  const warnings = await main(warningPage, true);
  await expect(warningPage.getByRole('alert').getByText('오늘은 쉬어 가요', { exact: true })).toBeVisible();
  await expect(warningPage.getByRole('heading', { name: '특보가 지나면 가 볼 길' })).toBeVisible();
  await expect(warningPage.getByRole('heading', { name: '오늘 걷기 좋은 길', exact: true })).toHaveCount(0);
  await expect(warningPage.getByText('아직 함께 걸은 날이 없어요', { exact: true })).toBeVisible();
  await expect(warningPage.getByText('특보가 지난 뒤 첫 나들이로 갈 길을 골라 보세요', { exact: true })).toBeVisible();
  await H.shot(warningPage, 'tc-13');
  await openRecommendation(warningPage, warnings, 'product-weather-course');
  await warningContext.close();

  const alternativesContext = await H.parentCtx(browser, 15);
  const alternativesPage = await alternativesContext.newPage();
  const alternatives = await main(alternativesPage, true);
  if (alternatives.length > 1) {
    await expect(alternativesPage.getByRole('heading', { name: '특보가 지나면 가 볼 다른 길' })).toBeVisible();
    await expect(alternativesPage.getByRole('heading', { name: '다른 추천 길', exact: true })).toHaveCount(0);
    await H.shot(alternativesPage, 'product-weather-other-courses');
  } else {
    H.note('partial', '특보 계정의 실제 응답에 추천 한 건만 있어 추가 추천 목록 문구는 브라우저에서 미확인함');
  }
  await alternativesContext.close();

  const normalContext = await H.parentCtx(browser, 1);
  const normalPage = await normalContext.newPage();
  const normal = await main(normalPage, false);
  await expect(normalPage.getByRole('heading', { name: '오늘 걷기 좋은 길', exact: true })).toBeVisible();
  await expect(normalPage.getByText('오늘은 쉬어 가요', { exact: true })).toHaveCount(0);
  await H.shot(normalPage, 'product-normal-main');
  const courseId = await openRecommendation(normalPage, normal, 'product-normal-course');
  await normalPage.getByRole('link', { name: /길 정보 받기/ }).click();
  await expect(normalPage).toHaveURL(`${H.FE}/courses/${courseId}/download`);
  await normalPage.getByRole('button', { name: '다 됐어요', exact: true }).click({ timeout: 15000 });
  await expect(normalPage).toHaveURL(`${H.FE}/courses/${courseId}`);
  await H.shot(normalPage, 'product-normal-download-return');
  await normalContext.close();
  H.note('note', '특보·일반 추천은 로컬 시드와 실제 추천 API 응답으로 확인함. 날씨 응답은 대체하지 않음');
});

async function interruptedDownload(page: Page, outingId: string) {
  const startUrl = `${H.FE}/outings/${outingId}/start`;
  const courseFile = '**/bundles/courses/**';
  let pendingRequest = false;
  let release: () => void = () => {};
  const delayedDownload = new Promise<void>((resolve) => { release = resolve; });
  let readinessRequests = 0;
  page.on('request', (request) => {
    if (request.method() === 'POST' && new URL(request.url()).pathname.endsWith(`/outings/${outingId}/readiness`)) {
      readinessRequests += 1;
    }
  });
  await page.route(courseFile, async (route) => {
    pendingRequest = true;
    await delayedDownload;
    await route.continue().catch(() => undefined);
  });
  try {
    await page.getByRole('link', { name: '길 정보 받기', exact: true }).click();
    await expect(page).toHaveURL(/\/download\?/);
    await expect.poll(() => pendingRequest).toBe(true);
    const progress = page.getByRole('progressbar', { name: '길 정보 받기 진행' });
    await expect(progress).toHaveAttribute('aria-valuenow', /^(?:[1-9]|[1-9][0-9])$/);
    await H.shot(page, 'product-download-in-progress');
    await page.getByRole('button', { name: '받기 멈추기', exact: true }).click();
    await expect(page.getByText('받다가 멈췄어요', { exact: true })).toBeVisible();
    await H.shot(page, 'i-23-paused');
  } finally {
    release();
    await page.unroute(courseFile);
  }

  const start = page.getByRole('button', { name: '함께 걷기 시작', exact: true });
  const resume = page.getByRole('link', { name: '이어 받기', exact: true });
  const unavailable = async () => {
    await expect(page).toHaveURL(startUrl);
    await expect(page.getByText('길 정보를 마저 받아 주세요', { exact: true })).toBeVisible();
    await expect(resume).toBeVisible();
    await expect(start).toHaveCount(0);
    expect(readinessRequests).toBe(0);
  };
  await page.getByRole('button', { name: '뒤로', exact: true }).click();
  await unavailable();
  await H.shot(page, 'tc-19-partial');

  await page.reload();
  await expect(page).toHaveURL(/\/pin$/);
  for (const digit of H.PIN) await page.getByRole('button', { name: digit, exact: true }).click();
  await unavailable();
  await H.shot(page, 'tc-19-partial-reload');

  await resume.click();
  await expect(page).toHaveURL(/\/download\?/);
  const manualResume = page.getByRole('button', { name: '이어 받기', exact: true });
  const completed = page.getByRole('button', { name: '다 됐어요', exact: true });
  await expect(manualResume.or(completed)).toBeVisible();
  if (await manualResume.count()) await manualResume.click();
  await expect(completed).toBeEnabled();
  await H.shot(page, 'i-23-refreshed');
  await finishWalkingDownload(page, outingId);
  await expect(page.getByText('길 정보를 마저 받아 주세요', { exact: true })).toHaveCount(0);
  expect(readinessRequests).toBe(0);
  H.note('note', '첫 코스 파일 응답만 지연하고 실제 받기 멈추기를 누름. 새로고침과 PIN 재입력 뒤에도 이어 받기 전 준비 요청 0건');
}

test('SP-02: 길 받기를 멈춘 상태에서 출발 차단 후 정상 복귀', async ({ browser }) => {
  const starter = await H.parentCtx(browser, 11);
  const invited = await H.parentCtx(browser, 12);
  try {
    await startTogether(await starter.newPage(), await invited.newPage(), interruptedDownload);
  } finally {
    await starter.close();
    await invited.close();
  }
});

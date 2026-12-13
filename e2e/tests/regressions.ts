import { expect, test } from '@playwright/test';
import * as H from './helpers';

const ACTIVE_OUTING = 'f0000000-0000-4000-8000-000000000110';

export function regressions() {
  test('TC-23: 진행 중 나들이의 배우자 알림 목록', async ({ browser, request }) => {
    const context = await H.parentCtx(browser, 3);
    const page = await context.newPage();
    await H.pinLogin(page);
    await H.nav(page, `/outings/${ACTIVE_OUTING}/walk`);
    await expect(page.getByRole('button', { name: /쉬고 싶어요/ }).first()).toBeVisible();
    const token = await H.ptoken(request, 3);
    const response = await request.get(`${H.API.outing}/outings/${ACTIVE_OUTING}/notifications`, { headers: H.auth(token) });
    expect(response.status()).toBe(200);
    const { items } = await response.json();
    expect(Array.isArray(items)).toBe(true);
    expect(new Set(items.map((item: { notification_id: string }) => item.notification_id)).size).toBe(items.length);
    H.note('partial', '현재 알림 목록의 조회와 고유 번호만 확인함. 떨어짐 보정, 5분 경계, 작업자 재기동은 서버 통합 시험 범위임');
    await H.shot(page, 'tc-23');
  });

  test('I-22: 걷는 중 설정에서 출발 때 정한 위치 공개 상태 확인', async ({ browser }) => {
    const context = await H.parentCtx(browser, 3);
    const page = await context.newPage();
    await H.pinLogin(page);
    await H.nav(page, `/outings/${ACTIVE_OUTING}/walk`);
    await page.getByRole('button', { name: '설정', exact: true }).click();
    const settings = page.getByRole('dialog', { name: '걷는 중 설정' });
    const sharing = settings.getByRole('switch', { name: /배우자에게 내 위치/ });
    await expect(sharing).toBeVisible();
    await expect(sharing).toBeDisabled();
    await expect(sharing).toHaveAttribute('aria-checked', /^(true|false)$/);
    await H.shot(page, 'i-22');
  });

  test('I-23: 길 정보 전파 끊김 → 이어 받기 · 처음부터 받기 · 새로 받기', async ({ browser }) => {
    const context = await H.parentCtx(browser, 1);
    const page = await context.newPage();
    await H.pinLogin(page);
    const firstCoursePath = '**/bundles/courses/**';
    let interrupt = true;
    let hold: Promise<void> | undefined;
    await page.route(firstCoursePath, async (route) => {
      if (hold) {
        const release = hold;
        hold = undefined;
        await release;
        await route.continue().catch(() => undefined);
      } else if (interrupt) {
        interrupt = false;
        await route.abort('internetdisconnected');
      } else {
        await route.continue();
      }
    });
    await H.nav(page, `/courses/${H.C1}/download`);
    const resume = page.getByRole('button', { name: '이어 받기' });
    await expect(page.getByText('받다가 멈췄어요', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: '처음부터 받기' })).toBeVisible();
    await H.shot(page, 'i-23');
    await resume.click();
    await expect(page.getByText(/다 받았어요/).first()).toBeVisible();

    await H.nav(page, `/courses/${H.C1}`);
    const secondCourse = H.course(2);
    let finishRequest!: () => void;
    hold = new Promise((resolve) => { finishRequest = resolve; });
    try {
      await H.nav(page, `/courses/${secondCourse}/download`);
      // 3회차 수정: '받기 멈추기' 단추는 없어지고, 받는 중에도 [다 됐어요]를 눌러 나가면 '마저 받고 있어요'로 알림
      await expect(page.getByRole('button', { name: '받기 멈추기' })).toHaveCount(0);
      await page.getByRole('button', { name: '다 됐어요', exact: true }).click();
      await expect(page.getByText(/마저 받고 있어요/).first()).toBeVisible();
      await H.shot(page, 'i-23-paused');
    } finally {
      finishRequest();
    }
    await expect(page.getByText(/다 받았어요/).first()).toBeVisible({ timeout: 20000 });

    await H.nav(page, `/courses/${H.C1}`);
    await page.route('**/bundles/manifest.json', async (route) => {
      const response = await route.fetch();
      const manifest = await response.json();
      const bundle = manifest.courses.find((item: { course_id: string }) => item.course_id === H.C1);
      bundle.version += 1;
      await route.fulfill({ response, json: manifest });
    });
    await H.nav(page, `/courses/${H.C1}/download`);
    await expect(page.getByText('길 정보를 새로 받아 주세요', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: '새로 받기' }).click();
    await expect(page.getByText(/다 받았어요/).first()).toBeVisible();
    await H.shot(page, 'i-23-refreshed');
  });

  test('I-24: 쉬는 중 화면에서 설정 열고 닫기', async ({ browser }) => {
    const context = await H.parentCtx(browser, 3);
    const page = await context.newPage();
    await H.pinLogin(page);
    await H.nav(page, `/outings/${ACTIVE_OUTING}/rest/rst_e2e`);
    await expect(page.getByRole('heading', { name: /쉬는 중이에요/ })).toBeVisible();
    await page.getByRole('button', { name: '설정', exact: true }).click();
    const settings = page.getByRole('dialog', { name: '걷는 중 설정' });
    await expect(settings.getByRole('button', { name: /내 위치.*(켜기|멈추기)/ })).toBeVisible();
    await H.shot(page, 'i-24');
    await settings.getByRole('button', { name: '닫기', exact: true }).click();
    await expect(settings).toBeHidden();
  });
}

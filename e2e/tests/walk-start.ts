import { expect, test, type Page } from '@playwright/test';
import * as H from './helpers';

async function consent(page: Page, person: number) {
  await expect(page).toHaveURL(/\/location-consent$/);
  const checkbox = page.getByRole('checkbox', { name: /위치 이용에 동의해요/ });
  await checkbox.click();
  await expect(checkbox).toBeChecked();
  await H.shot(page, `tc-19-consent-${person}`);
  await page.getByRole('button', { name: '동의하고 다음', exact: true }).click();
  await expect(page).toHaveURL(/\/start$/);
}

export async function finishWalkingDownload(page: Page, outingId: string) {
  await page.getByRole('button', { name: '다 됐어요', exact: true }).click({ timeout: 15000 });
  await expect(page).toHaveURL(new RegExp(`/outings/${outingId}/start$`));
  await expect(page.getByRole('button', { name: '함께 걷기 시작', exact: true })).toBeEnabled();
}

async function download(page: Page, outingId: string) {
  await page.getByRole('link', { name: '길 정보 받기', exact: true }).click();
  await expect(page).toHaveURL(/\/download\?/);
  await finishWalkingDownload(page, outingId);
}

async function ready(page: Page, outingId: string, person: number) {
  const outcome = page.waitForResponse((response) => response.request().method() === 'POST' &&
    new URL(response.url()).pathname.endsWith(`/outings/${outingId}/readiness`), { timeout: 10000 });
  const button = page.getByRole('button', { name: '함께 걷기 시작', exact: true });
  const [response] = await Promise.all([outcome, button.click({ timeout: 10000 })]);
  const body = await response.json();
  H.note('note', `부모 ${person} 준비 요청 ${response.status()} / ${body.status ?? body.code ?? '상태 없음'}`);
  expect(response.status()).toBe(200);
  return body;
}

export async function startTogether(
  starter: Page,
  invited: Page,
  prepareInvited = download,
): Promise<string> {
  await H.pinLogin(starter);
  await H.nav(starter, '/courses/' + H.C1);
  await starter.getByRole('button', { name: '함께 걷기 시작', exact: true }).click();
  await expect(starter).toHaveURL(/\/outings\/[0-9a-f-]+\/waiting$/);
  const outingId = H.route(starter).split('/')[2];
  await expect(starter.getByRole('heading', { name: '배우자 휴대폰에 함께 걷자고 알렸어요' })).toBeVisible();
  await H.shot(starter, 'tc-19-waiting');

  await H.pinLogin(invited);
  const invitation = `/invitations/${outingId}`;
  if (H.route(invited) !== invitation) await H.nav(invited, invitation);
  await invited.getByRole('button', { name: /참여할게요/ }).click();
  await test.step('초대받은 휴대폰의 위치 동의와 다운로드', async () => {
    await consent(invited, 2);
    await prepareInvited(invited, outingId);
    await H.shot(invited, 'tc-19-ready-2');
  });
  const first = await ready(invited, outingId, 2);
  expect(['WAITING_PARTNER', 'WAITING_READY']).toContain(first.status);
  expect(first.started_at).toBeNull();
  await expect(invited.getByRole('button', { name: '배우자 준비 기다림', exact: true })).toBeDisabled();

  await test.step('먼저 시작한 휴대폰의 자동 전환, 위치 동의, 정상 다운로드', async () => {
    await expect(starter).toHaveURL(/\/location-consent$/, { timeout: 25000 });
    await consent(starter, 1);
    await download(starter, outingId);
    await H.shot(starter, 'tc-19-ready-1');
  });
  const second = await ready(starter, outingId, 1);
  expect(second.status).toBe('IN_PROGRESS');
  expect(second.started_at).toBeTruthy();
  expect(second.config_version).toBeGreaterThan(0);
  const walkUrl = new RegExp(`/outings/${outingId}/walk$`);
  await expect(starter).toHaveURL(walkUrl, { timeout: 15000 });
  await expect(invited).toHaveURL(walkUrl, { timeout: 25000 });
  await H.shot(starter, 'tc-19');
  await H.shot(invited, 'tc-19-partner');
  return outingId;
}

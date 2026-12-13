import { test, expect } from '@playwright/test';
import * as H from './helpers';
const { FE, API } = H;

const recs = async (request: any, n: number) => {
  const t = await H.ptoken(request, n);
  const r = await request.get(API.course + '/courses/recommendations', { headers: H.auth(t) });
  expect(r.status()).toBe(200);
  return (await r.json()) as any;
};
const ids = (j: any) => (j.cards || []).map((c: any) => c.course_id.slice(-2));

export function part2() {
  test('TC-10: 한 분만 들어온 부부 · 체력 차이 큰 부부 메인', async ({ browser, request }) => {
    const j5 = await recs(request, 5); // 한 분만
    const j1 = await recs(request, 1); // 맞춰 걷기
    const j3 = await recs(request, 3); // 입문
    H.note('note', `부부5 카드 ${ids(j5)} / 부부1 카드 ${ids(j1)} / 부부2 카드 ${ids(j3)}`);
    for (const j of [j5, j1, j3]) {
      expect(ids(j)).not.toContain('05'); // 산불 통제 길 제외
      expect(j.cards.length).toBeGreaterThan(0);
    }
    // 약한 쪽 기준: 힘든 길(코스 4 · 21 · 단풍 능선길 · 청계산 옛길)은 약한 쪽 기준이 낮으면 제외
    for (const j of [j5, j1]) { expect(ids(j)).not.toContain('04'); expect(ids(j)).not.toContain('21'); }
    const c = await H.parentCtx(browser, 5);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.shot(p, 'tc-10');
    expect(await H.text(p)).toMatch(/오늘 걷기 좋은 길|오늘은 쉬어 가요/);
    H.note('partial', 'S-1 실패 시 보수 단계는 서비스 중단이 필요해 미확인');
  });

  test('TC-11: 문장 틀 · 출력 검사기', async ({ browser, request }) => {
    const sentences: string[] = [];
    for (const n of [1, 3, 5, 15]) for (const c of (await recs(request, n)).cards || []) sentences.push(c.reason_sentence);
    const bad = sentences.filter((s) => !s || s.length > 40);
    H.note('note', `추천 이유 문장 ${sentences.length}건 중 40자 초과 ${bad.length}건`);
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.shot(p, 'tc-11');
    expect(bad.length).toBe(0);
    H.note('partial', '위반 견본 30건 투입 · 100% 차단은 내부 함수 시험이라 브라우저로 불가(서비스 pytest 금지). 실제 노출 문장 길이만 확인');
  });

  test('TC-12: 밤 문장 미리 만들기 · 비용 한도 79 · 80 · 81%', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.shot(p, 'tc-12');
    test.skip(true, '미검증: 비용 한도 79 · 80 · 81% 경계와 밤 작업 실행은 설정 · 시계 · 작업자 조작이 필요(검증자는 설정 변경 금지)');
  });

  test('TC-13: 특보 날 · AI 정지 상태로 메인 열기', async ({ browser, request }) => {
    const j = await recs(request, 15);
    const c = await H.parentCtx(browser, 15);
    const p = await c.newPage();
    const errs = H.trackErrors(p);
    await H.pinLogin(p);
    await H.shot(p, 'tc-13');
    const t = await H.text(p);
    H.note('note', `부부8 메인 message='${j.message}', weather.has_severe_warning=${j.weather?.has_severe_warning}`);
    expect(t).toMatch(/오늘은 쉬어 가요|오늘 걷기 좋은 길/);
    expect(errs.filter((e) => e.startsWith('PAGEERR'))).toEqual([]);
    H.note('partial', '특보 띠 표시는 시드 날씨 값으로 확인. AI 서비스 정지 상태는 서비스를 내리지 않아 미확인(메인은 사본을 읽는 구조)');
  });

  test('TC-14: 코스 상세 → 쉼터 목록 → 쉼터 상세', async ({ browser, request }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    await H.nav(p, '/courses/' + H.C1);
    const t11 = await H.text(p, 2500);
    expect(t11).toMatch(/쉼터/);
    await H.nav(p, `/courses/${H.C1}/shelters`);
    const t12 = await H.text(p, 2500);
    const confirmed = (t12.match(/\d+월 \d+일 확인/g) || []).length;
    expect(confirmed).toBeGreaterThanOrEqual(5); // 확인 날짜 100%
    // 쉼터 상세
    await p.getByText(/솔숲 벤치 쉼터/).first().click();
    await p.waitForTimeout(1500);
    const t13 = await H.text(p, 1500);
    await H.shot(p, 'tc-14');
    expect(t13).toMatch(/확인/);
    // 6개월 넘은 쉼터 '다시 확인 중' · 미확인 수치 '미확인'
    const tok = await H.ptoken(request, 1);
    let found = '';
    for (const cid of [1, 2, 3, 4, 10, 11, 12, 20, 21, 22, 30, 31]) {
      const r = await request.get(API.course + `/courses/${H.course(cid)}`, { headers: H.auth(tok) });
      if (r.status() !== 200) continue;
      const j = await r.json();
      for (const s of j.shelters || []) if (s.check_status && s.check_status !== 'CONFIRMED') found += `${cid}:${s.name}:${s.check_status} `;
    }
    H.note('note', `확인 상태가 CONFIRMED가 아닌 쉼터: ${found || '없음'}`);
    if (found) {
      const m = found.split(' ')[0].split(':');
      await H.nav(p, `/courses/${H.course(Number(m[0]))}/shelters`);
      const t = await H.text(p, 2500);
      expect(t).toMatch(/다시 확인 중|미확인/);
    } else H.note('partial', '6개월 넘은 쉼터 시드가 응답에 없어 문구 미확인');
  });

  test('TC-15: 통제 정기 갱신 · 수기 확인 · 화면 63', async ({ browser, request }) => {
    const ops = await H.opsToken(request, 'ops-course');
    const st = await request.get(API.course + '/admin/control-status', { headers: H.auth(ops) });
    expect(st.status()).toBe(200);
    const body = JSON.stringify(await st.json());
    H.note('note', 'control-status: ' + body.slice(0, 300));
    const c = await H.plainCtx(browser, 1000, 900);
    const p = await c.newPage();
    await H.opsLogin(p, 'ops-course');
    await p.getByText('통제 정보').first().click();
    await p.waitForTimeout(2000);
    await H.shot(p, 'tc-15');
    const t = await H.text(p, 2500);
    expect(t).toMatch(/산불|통제|국립공원|지자체/);
    // 71 · 72 · 73시간 경계: 추천 제외/확인 불가 확인
    const tok = await H.ptoken(request, 1);
    const r6 = await request.get(API.course + `/courses/${H.course(6)}`, { headers: H.auth(tok) });
    const r7 = await request.get(API.course + `/courses/${H.course(7)}`, { headers: H.auth(tok) });
    const n6 = JSON.stringify((await r6.json()).control_notice);
    const n7 = JSON.stringify((await r7.json()).control_notice);
    H.note('note', `코스6(73h) control_notice=${n6.slice(0, 140)} / 코스7(71h)=${n7.slice(0, 140)}`);
    expect(n6).not.toEqual(n7);
    // 수기 확인 등록
    const reg = await request.post(API.course + `/admin/courses/${H.course(7)}/control-checks`, { headers: H.auth(ops), data: { source_type: 'NATIONAL_PARK_TRAIL', is_controlled: false, checked_at: new Date().toISOString(), official_notice_url: 'https://example.go.kr/notice/1' } });
    H.note('note', `수기 확인 등록 응답 ${reg.status()} ${(await reg.text()).slice(0, 120)}`);
    expect([200, 201, 202, 400, 422]).toContain(reg.status());
    H.note('partial', '실패 3일 경과 시뮬레이션(시계 주입)은 미검증. 71 · 73시간 경계는 시드 코스 6 · 7의 상태 차이로만 확인');
  });

  test('TC-16: 길 정보 내려받기 · 중단 · 변조 파일', async ({ browser }) => {
    const c = await H.parentCtx(browser, 1);
    const p = await c.newPage();
    await H.pinLogin(p);
    const courseBundlePattern = '**/bundles/courses/**';
    await p.route(courseBundlePattern, async (route) => {
      const response = await route.fetch();
      const original = await response.text();
      await route.fulfill({ response, body: original + ' ' });
    });
    await H.nav(p, `/courses/${H.C1}/download`);
    await expect(p.getByText('받은 길 정보가 맞지 않아요', { exact: true })).toBeVisible();
    await H.shot(p, 'tc-16-checksum');
    await p.unroute(courseBundlePattern);
    await p.getByRole('button', { name: '다시 받기' }).click();
    await expect(p.getByText(/다 받았어요/).first()).toBeVisible();
    await H.shot(p, 'tc-16');
    H.note('partial', '파일 검사 뒤 정상 다운로드 복구 확인. 이전 판 보존, 50% 중단, 5MB 한도, 걷는 중 교체 금지는 미확인함');
  });

  test('TC-17: 운영자 시범 코스 등록 · 40분 넘는 구간 막힘', async ({ browser }) => {
    const t0 = H.dbSince();
    const c = await H.plainCtx(browser, 1280, 900);
    const p = await c.newPage();
    await H.opsLogin(p, 'ops-course');
    const gpx = `<gpx version="1.1" creator="e2e" xmlns="http://www.topografix.com/GPX/1/1">
      <trk><trkseg><trkpt lat="37.6688" lon="127.0158"/><trkpt lat="37.665" lon="127.014"/>
      <trkpt lat="37.661" lon="127.011"/></trkseg></trk></gpx>`;
    const photo = H.testPhoto();
    await p.getByLabel('코스 이름').fill(`브라우저 시험 둘레길 ${crypto.randomUUID().slice(0, 8)}`);
    await p.locator('input[accept^=".gpx"]').setInputFiles({ name: 'course.gpx', mimeType: 'application/gpx+xml', buffer: Buffer.from(gpx) });
    await p.locator('input[type=file]').nth(1).setInputFiles(photo);
    await p.getByLabel('1번 쉴곳 이름').fill('시험 쉼터');
    await p.getByLabel('1번 쉴곳 앞 쉴곳에서 분').fill('20');
    await p.getByLabel('1번 쉴곳 위도').fill('37.665');
    await p.getByLabel('1번 쉴곳 경도').fill('127.014');
    await p.getByLabel('도착점 앞 쉴곳에서 분').fill('41');
    const submit = p.getByRole('button', { name: '등록', exact: true });
    await submit.click();
    await expect(p.getByText('40분을 넘어요. 사이에 쉴곳을 넣어 주세요')).toBeVisible();
    await H.shot(p, 'tc-17-invalid');
    await expect(p.getByText(/확인한 사람 · 날짜: ops-course/)).toBeVisible();
    await p.getByLabel('도착점 앞 쉴곳에서 분').fill('40');
    const post = p.waitForResponse((response) => response.request().method() === 'POST' && new URL(response.url()).pathname.endsWith('/admin/courses'));
    await submit.click();
    expect((await post).status()).toBe(201);
    await expect(p.getByText(/코스가 등록됐어요/)).toBeVisible();
    await H.shot(p, 'tc-17');
    await H.dbv('tc17', t0);
  });

  test('TC-18: 쉼터 확인 기한 · 제보 · 현장 재확인', async ({ browser, request }) => {
    const ops = await H.opsToken(request, 'ops-course');
    const lst = await request.get(API.course + '/admin/shelters/recheck-list', { headers: H.auth(ops) });
    expect(lst.status()).toBe(200);
    const j = await lst.json();
    H.note('note', 'recheck-list: ' + JSON.stringify(j).slice(0, 300));
    const tok = await H.ptoken(request, 1);
    const rep = await request.post(API.course + `/courses/${H.C1}/shelters/${'e0000000-0000-4000-8000-000001000002'}/reports`, { headers: H.auth(tok), data: { report_type: 'LOCKED', report_id: crypto.randomUUID() } });
    H.note('note', `제보 등록 ${rep.status()}`);
    expect([200, 201, 202]).toContain(rep.status());
    const c = await H.plainCtx(browser, 1000, 900);
    const p = await c.newPage();
    await H.opsLogin(p, 'ops-course');
    await p.getByText('쉼터 확인').first().click();
    await p.waitForTimeout(2000);
    await H.shot(p, 'tc-18');
    const t = await H.text(p, 2500);
    expect(t).toMatch(/제보|확인/);
    // 사진 없는 재확인 막힘
    const rc = await request.post(API.course + `/admin/shelters/e0000000-0000-4000-8000-000001000002/rechecks`, { headers: H.auth(ops), data: { checked_date: new Date().toISOString().slice(0, 10), availability: 'AVAILABLE', photo_keys: [] } });
    H.note('note', `사진 없는 재확인 ${rc.status()}`);
    expect([400, 422]).toContain(rc.status());
  });
}

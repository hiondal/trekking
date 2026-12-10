import { api, operatorAuth, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-쉼터확인기한관리.puml
 * 쉼터 마지막 확인 날짜 기한 6개월(설정값). 같은 실행 번호로 두 번 돌아도 결과 같음(멱등).
 * 제보 들어온 쉼터는 기한과 상관없이 운영자 목록 맨 위. 상태는 운영자 확인 뒤에만 바뀜(UFR-CRSE-120과 연결).
 */
describe('course - 쉼터 확인 기한 관리 · 현장 재확인 · 제보 처리 (AFR-CRSE-020)', () => {
  describe('1. 매일 기한 지남 찾기(Scheduler Agent Supervisor) [기본]', () => {
    it('[기본] 기한(6개월)이 지난 쉼터를 다시 확인 중으로 표시하고 3개월 안 비율을 저장, 바뀐 코스마다 CourseChanged 적재', async () => {
      // 출처: course-쉼터확인기한관리.puml:19-34
      await harness.setClock('2026-12-11T00:00:00Z');
      await harness.seed('shelter', [
        { id: 'sh-fresh', course_id: ids.courseA, last_checked_date: '2026-10-01', check_status: 'CONFIRMED' },
        { id: 'sh-late', course_id: ids.courseB, last_checked_date: '2026-06-01', check_status: 'CONFIRMED' },
      ]);
      const result = await harness.runJob('shelter-check-daily', 'run-1001');
      expect(result).toHaveProperty('recent_check_ratio');
      const late = await harness.table('shelter', { id: 'sh-late' });
      expect(late[0].check_status).toBe('RECHECKING');
      const events = await harness.outbox('CourseChanged');
      expect(events.map((e) => e.payload.course_id)).toEqual([ids.courseB]);
    });

    it('[기본] 같은 실행 번호로 두 번 실행해도 상태 · 사건 수가 같음(멱등)', async () => {
      // 출처: course-쉼터확인기한관리.puml:38 (note: 같은 실행 번호로 두 번 돌아도 결과 같음)
      await harness.runJob('shelter-check-daily', 'run-1002');
      const once = (await harness.outbox('CourseChanged')).length;
      await harness.runJob('shelter-check-daily', 'run-1002');
      expect((await harness.outbox('CourseChanged')).length).toBe(once);
    });
  });

  describe('2. 운영자 목록 보기 [기본]', () => {
    it('[기본] 처리 전 제보가 있는 쉼터는 기한과 상관없이 맨 위, 그다음 기한 지난 날 순으로 200 반환', async () => {
      // 출처: course-쉼터확인기한관리.puml:61
      await harness.seed('shelter_report', [{ shelter_id: ids.shelter, report_type: 'LOCKED', report_count: 2, status: 'PENDING' }]);
      const res = await api().get('/admin/shelters/recheck-list').set(operatorAuth()).expect(200);
      expect(res.body.items[0].shelter_id).toBe(ids.shelter);
      expect(res.body.items[0].pending_reports.length).toBeGreaterThan(0);
      expect(res.body.target_ratio).toBe(0.9); // 3개월 안 확인 비율 목표 90%
      const rest: number[] = res.body.items.slice(1).map((i: any) => i.overdue_days);
      expect(rest).toEqual([...rest].sort((a, b) => b - a));
    });
  });

  describe('3. 현장 재확인 등록', () => {
    const body = (over: Record<string, unknown> = {}) => ({
      checked_date: '2026-12-10', availability: 'UNAVAILABLE', photo_keys: ['photo/key-1'], resolved_report_group_ids: [ids.reportGroup], ...over,
    });

    it('사진이 사진 저장소에 없으면 422로 사진 없이 등록을 막고 쉼터 · 제보는 그대로', async () => {
      // 출처: course-쉼터확인기한관리.puml:80
      await harness.stub('photo-storage', 'ok', { exists: false });
      const res = await api().post(`/admin/shelters/${ids.shelter}/rechecks`).set(operatorAuth()).send(body()).expect(422);
      expectErrorResponse(res.body);
      const sh = await harness.table('shelter', { id: ids.shelter });
      expect(sh[0].check_status).not.toBe('RECHECKED');
      expect(await harness.outbox('CourseChanged')).toHaveLength(0);
    });

    it('사진이 있으면 200으로 재확인됨, 쉼터 · 제보 처리 · CourseChanged · 측정 사건 · 조작 기록을 한 트랜잭션으로 저장', async () => {
      // 출처: course-쉼터확인기한관리.puml:83
      await harness.stub('photo-storage', 'ok', { exists: true });
      const res = await api().post(`/admin/shelters/${ids.shelter}/rechecks`).set(operatorAuth()).send(body()).expect(200);

      expect(res.body.check_status).toBe('RECHECKED');
      expect(res.body.availability).toBe('UNAVAILABLE'); // 다음 묶음에서 화장실 찾기 후보에서 빠짐(UFR-WALK-140)
      expect(res.body.resolved_report_count).toBeGreaterThan(0);
      const events = await harness.outbox('CourseChanged');
      expect(events[0].payload.reason).toBe('SHELTER_RECHECK');
      expect((await harness.outbox('ShelterCheckMeasured')).length).toBe(1);
      const logs = await harness.table('operation_log', { shelter_id: ids.shelter });
      expect(logs).toHaveLength(1);
      expectKeys(logs[0], ['operator_id', 'occurred_at', 'shelter_id', 'action']);
      const rep = await harness.table('shelter_report', { shelter_id: ids.shelter });
      expect(rep.every((r) => r.status === 'RESOLVED')).toBe(true);
    });
  });

  describe('응답 스키마 [스키마]', () => {
    it('[스키마] 200 ShelterRecheckListResponse · ShelterRecheckResponse 필드 · 타입이 API 명세와 일치', async () => {
      // 출처: course-service-api.yaml GET /admin/shelters/recheck-list · POST /admin/shelters/{shelter_id}/rechecks
      const list = await api().get('/admin/shelters/recheck-list').set(operatorAuth()).expect(200);
      expectKeys(list.body, ['recent_check_ratio', 'target_ratio', 'items']);
      expect(typeof list.body.recent_check_ratio).toBe('number');
      for (const i of list.body.items) expectKeys(i, ['shelter_id', 'course_id', 'course_name', 'shelter_name', 'shelter_type', 'check_status', 'pending_reports']);
      await harness.stub('photo-storage', 'ok', { exists: true });
      const done = await api().post(`/admin/shelters/${ids.shelter}/rechecks`).set(operatorAuth()).send({ checked_date: '2026-12-10', availability: 'AVAILABLE', photo_keys: ['photo/key-2'] }).expect(200);
      expectKeys(done.body, ['shelter_id', 'check_status', 'last_checked_date', 'availability', 'resolved_report_count']);
      expect(done.body.shelter_id).toMatch(uuidPattern);
    });

    it('[스키마] 날짜 형식 400 · 토큰 없음 401 · 역할 밖 403 · 없는 쉼터 404 ErrorResponse 반환', async () => {
      // 출처: course-service-api.yaml POST /admin/shelters/{shelter_id}/rechecks 400 · 401 · 403 · 404
      const ok = { checked_date: '2026-12-10', availability: 'AVAILABLE', photo_keys: ['photo/key-2'] };
      expectErrorResponse((await api().post(`/admin/shelters/${ids.shelter}/rechecks`).set(operatorAuth()).send({ ...ok, checked_date: '12/10' }).expect(400)).body);
      expectErrorResponse((await api().post(`/admin/shelters/${ids.shelter}/rechecks`).send(ok).expect(401)).body);
      expectErrorResponse((await api().post(`/admin/shelters/${ids.shelter}/rechecks`).set(parentAuth()).send(ok).expect(403)).body);
      expectErrorResponse((await api().post('/admin/shelters/00000000-0000-4000-8000-0000000000ee/rechecks').set(operatorAuth()).send(ok).expect(404)).body);
    });
  });
});

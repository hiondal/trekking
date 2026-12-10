import { api, operatorAuth, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-통제정보정기갱신.puml
 * 두 출처(산림청 계열 · 국립공원 계열)를 따로 받음. 한 출처 실패 → 그 출처는 마지막 성공값 유지, 다른 출처는 정상 갱신.
 * 통제 상태 3종: 통제 중 · 통제 없음(확인 시각) · 확인 불가. 출처 마지막 성공이 3일 넘음 → 통제 의심 길은 '확인 불가'.
 * 공공누리 상업적 이용 금지 · 변경 금지 유형은 쓰지 않음(NFR-D06).
 * 운영 상태 경로(/health · /ready · /admin/control-status)의 스키마 시험도 이 파일에 둠.
 */
const JOB = 'control-status-refresh';

describe('course - 등산로 · 통제 정보 정기 갱신과 수기 확인 (AFR-CRSE-030, NFR-COMM-030b)', () => {
  describe('1. 정기 갱신(Scheduler Agent Supervisor)', () => {
    describe('출처 1: 산림청 계열(산불 입산통제구역)', () => {
      it('출처 1 조회 성공 시 우리 통제 모델로 바꿔 공공누리 유형 · 출처 기관명을 붙여 통제 목록으로 사용', async () => {
        // 출처: course-통제정보정기갱신.puml:31
        await harness.stub('public-data', 'ok', { items: [{ area: '북한산', controlled: true, kogl_type: 1 }] });
        await harness.stub('national-park', 'ok', { items: [] });
        const result = await harness.runJob(JOB, 'run-0001');
        expect(result.sources.FOREST_SERVICE.success).toBe(true);
        const rec = await harness.table('control_source_fetch', { source_type: 'FOREST_SERVICE' });
        expect(rec[0].kogl_type).toBe(1);
        expect(rec[0].agency_name).toBeTruthy();
      });

      it('출처 1 실패 · 재시도 소진 · 차단기 열림 시 마지막 성공값을 유지하고 출처 2는 정상 갱신', async () => {
        // 출처: course-통제정보정기갱신.puml:35
        const before = await harness.table('control_source_fetch', { source_type: 'FOREST_SERVICE' });
        await harness.stub('public-data', 'timeout');
        await harness.stub('national-park', 'ok', { items: [] });
        const result = await harness.runJob(JOB, 'run-0002');

        expect(result.sources.FOREST_SERVICE.success).toBe(false);
        expect(result.sources.NATIONAL_PARK.success).toBe(true);
        const after = await harness.table('control_source_fetch', { source_type: 'FOREST_SERVICE' });
        expect(after[0].last_success_at).toBe(before[0].last_success_at); // 성공 출처만 시각 저장
        expect(await harness.calls('public-data')).toBe(3); // 재시도 2회(작업자에서만)
      });
    });

    describe('출처 2: 국립공원 계열(탐방로 통제)', () => {
      it('출처 2 조회 성공 시 우리 통제 모델로 바꿔 공공누리 유형을 붙임', async () => {
        // 출처: course-통제정보정기갱신.puml:44
        await harness.stub('public-data', 'ok', { items: [] });
        await harness.stub('national-park', 'ok', { items: [{ trail: '탐방로A', controlled: false, kogl_type: 1 }] });
        const result = await harness.runJob(JOB, 'run-0003');
        expect(result.sources.NATIONAL_PARK.success).toBe(true);
        const rec = await harness.table('control_source_fetch', { source_type: 'NATIONAL_PARK' });
        expect(rec[0].kogl_type).toBe(1);
      });

      it('출처 2 실패 시 그 출처는 마지막 성공값을 유지하고 출처 1은 정상 갱신', async () => {
        // 출처: course-통제정보정기갱신.puml:48
        await harness.stub('public-data', 'ok', { items: [] });
        await harness.stub('national-park', 'error');
        const result = await harness.runJob(JOB, 'run-0004');
        expect(result.sources.NATIONAL_PARK.success).toBe(false);
        expect(result.sources.FOREST_SERVICE.success).toBe(true);
      });
    });

    describe('통제 상태 바뀜 반영', () => {
      it('통제 상태가 바뀐 코스마다 CourseChanged(까닭: 통제 상태)를 적재하고 안 바뀐 코스는 적재하지 않음', async () => {
        // 출처: course-통제정보정기갱신.puml:80 (loop 통제 상태 바뀐 코스마다)
        await harness.seed('course_control', [
          { course_id: ids.courseA, control_status: 'NOT_CONTROLLED' },
          { course_id: ids.courseB, control_status: 'NOT_CONTROLLED' },
        ]);
        await harness.stub('public-data', 'ok', { items: [{ course_id: ids.courseA, controlled: true }] });
        await harness.stub('national-park', 'ok', { items: [] });
        await harness.runJob(JOB, 'run-0005');

        const events = await harness.outbox('CourseChanged');
        expect(events.map((e) => e.payload.course_id)).toEqual([ids.courseA]);
        expect(events[0].payload.reason).toBe('CONTROL_STATUS');
        const row = await harness.table('course_control', { course_id: ids.courseA });
        expect(row[0].control_status).toBe('CONTROLLED');
      });

      it('[기본] 출처 마지막 성공이 3일을 넘으면 그 지역 통제 의심 길을 확인 불가로 다룸(71 · 72 · 73시간 경계)', async () => {
        // 출처: course-통제정보정기갱신.puml:70 (note, 시험 TC-15)
        await harness.setClock('2026-12-11T00:00:00Z');
        for (const [hours, expected] of [[71, 'NOT_CONTROLLED'], [72, 'NOT_CONTROLLED'], [73, 'UNVERIFIABLE']] as const) {
          const last = new Date(Date.parse('2026-12-11T00:00:00Z') - hours * 3600_000).toISOString();
          await harness.seed('control_source_fetch', [{ source_type: 'FOREST_SERVICE', last_success_at: last }]);
          await harness.stub('public-data', 'timeout');
          await harness.runJob(JOB, `run-b-${hours}`);
          const row = await harness.table('course_control', { course_id: ids.courseA });
          expect(row[0].control_status).toBe(expected);
        }
      });
    });
  });

  describe('2. 수기 확인 등록(기계로 받을 수 없는 출처) [기본]', () => {
    it('[기본] 수기 확인을 등록하면 200으로 새 통제 상태를 확정하고, 바뀌었으면 CourseChanged와 조작 기록을 한 트랜잭션으로 남김', async () => {
      // 출처: course-통제정보정기갱신.puml:106
      const body = { source_type: 'LOCAL_GOVERNMENT', is_controlled: true, checked_at: '2026-12-11T01:00:00Z', official_notice_url: 'https://example.go.kr/notice/1' };
      const res = await api().post(`/admin/courses/${ids.courseA}/control-checks`).set(operatorAuth()).send(body).expect(200);
      expect(res.body.control_status).toBe('CONTROLLED');
      expect(res.body.status_changed).toBe(true);
      expect((await harness.outbox('CourseChanged')).length).toBe(1);
      expect((await harness.table('operation_log', { course_id: ids.courseA, action: 'MANUAL_CONTROL_CHECK' })).length).toBe(1);
    });

    it('[스키마] 수기 확인 응답 필드 · 오류 응답(검증 400 · 인증 401 · 역할 403 · 없는 코스 404) 모양이 API 명세와 일치', async () => {
      // 출처: course-service-api.yaml POST /admin/courses/{course_id}/control-checks
      const ok = await api().post(`/admin/courses/${ids.courseA}/control-checks`).set(operatorAuth())
        .send({ source_type: 'LOCAL_GOVERNMENT', is_controlled: false, checked_at: '2026-12-11T01:00:00Z', official_notice_url: 'https://example.go.kr/n/2' }).expect(200);
      expectKeys(ok.body, ['course_id', 'control_status', 'status_changed']);
      expect(ok.body.course_id).toMatch(uuidPattern);
      expect(typeof ok.body.status_changed).toBe('boolean');
      expectErrorResponse((await api().post(`/admin/courses/${ids.courseA}/control-checks`).set(operatorAuth()).send({ source_type: 'NOT_IN_COURSE', is_controlled: true, checked_at: 'x', official_notice_url: 'bad' }).expect(400)).body);
      expectErrorResponse((await api().post(`/admin/courses/${ids.courseA}/control-checks`).send({}).expect(401)).body);
      expectErrorResponse((await api().post(`/admin/courses/${ids.courseA}/control-checks`).set(parentAuth()).send({}).expect(403)).body);
      expectErrorResponse((await api().post(`/admin/courses/${ids.courseMissing}/control-checks`).set(operatorAuth()).send({ source_type: 'LOCAL_GOVERNMENT', is_controlled: true, checked_at: '2026-12-11T01:00:00Z', official_notice_url: 'https://example.go.kr/n/3' }).expect(404)).body);
    });
  });

  describe('운영 상태 경로 [스키마]', () => {
    it('[스키마] GET /health 200 HealthResponse, GET /ready 200 ReadinessResponse(READY)', async () => {
      // 출처: course-service-api.yaml GET /health · GET /ready
      const health = await api().get('/health').expect(200);
      expectKeys(health.body, ['status', 'checked_at']);
      expect(health.body.status).toBe('UP');
      const ready = await api().get('/ready').expect(200);
      expectKeys(ready.body, ['status', 'checks', 'checked_at']);
      expect(ready.body.status).toBe('READY');
    });

    it('[스키마] 데이터베이스 연결이 끊기면 GET /ready가 503 NOT_READY 반환', async () => {
      // 출처: course-service-api.yaml GET /ready 503 (TC-36)
      await harness.stub('database', 'error');
      const res = await api().get('/ready').expect(503);
      expect(res.body.status).toBe('NOT_READY');
    });

    it('[스키마] GET /admin/control-status 200 ControlStatusOverviewResponse 필드 · 타입 일치, 권한 오류 401 · 403', async () => {
      // 출처: course-service-api.yaml GET /admin/control-status
      const res = await api().get('/admin/control-status').set(operatorAuth()).expect(200);
      expectKeys(res.body, ['sources', 'courses', 'stale_after_hours', 'checked_at']);
      expect(typeof res.body.stale_after_hours).toBe('number');
      for (const s of res.body.sources) expectKeys(s, ['source_type', 'agency_name', 'check_method', 'is_stale']);
      for (const c of res.body.courses) expectKeys(c, ['course_id', 'course_name', 'control_status', 'sources']);
      expectErrorResponse((await api().get('/admin/control-status').expect(401)).body);
      expectErrorResponse((await api().get('/admin/control-status').set(parentAuth()).expect(403)).body);
    });
  });
});

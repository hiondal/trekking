import { api, operatorAuth, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-코스등록.puml
 * 운영자 웹 → API Gateway(운영자 토큰 검증, 역할 '코스 관리'만 통과) → 코스 서비스 운영 창구.
 * 모든 조작은 누가 · 언제 · 무엇을 조작 기록에 남김(AFR-COMM-010, 덧붙이기만).
 * 검사 규칙: 쉴곳 사이 표준 이동시간 41분부터 막음(39 · 40분 통과, NFR-D03), 지도 서비스 자동차 경로 값 0건(NFR-D07).
 */
const validBody = (over: Record<string, unknown> = {}) => ({
  course_name: '시범 숲길',
  region_code: ids.region,
  gpx_file: '<gpx>...</gpx>',
  shelters: [{ type: 'TOILET', name: '입구 화장실', order: 1 }],
  segments: [{ order: 1, rest_interval_minutes: 40, standard_minutes: 40, access_path: '계단 없는 길' }],
  photo_keys: ['photo/key-1'],
  checker: '홍길동', checked_date: '2026-12-10', measured_season: 'WINTER',
  control_sources: [{ source_type: 'FOREST_SERVICE' }],
  ...over,
});

describe('course - 시범 코스 등록 (AFR-CRSE-010, AFR-COMM-010)', () => {
  describe('1. 사진 올리기 열쇠(Valet Key)', () => {
    it('[기본] 운영자 토큰으로 요청하면 200과 파일 수만큼 짧은 기한 올리기 열쇠(사진 키 포함) 반환', async () => {
      // 출처: course-코스등록.puml:35
      const res = await api().post('/admin/photos/upload-keys').set(operatorAuth()).send({ file_count: 2, content_type: 'image/jpeg' }).expect(200);
      expect(res.body.keys).toHaveLength(2);
      for (const k of res.body.keys) expectKeys(k, ['photo_key', 'upload_url', 'expires_at']); // 파일 하나 범위 · 짧은 기한
    });
  });

  describe('2. 코스 등록', () => {
    describe('검사 탈락', () => {
      it('검사 탈락 시 422로 모자란 구간 목록을 알리고, 등록하지 않고 탈락 사유를 조작 기록에 남김', async () => {
        // 출처: course-코스등록.puml:71
        const body = validBody({ segments: [{ order: 1, rest_interval_minutes: 41, standard_minutes: 41, access_path: '' }] });
        const res = await api().post('/admin/courses').set(operatorAuth()).send(body).expect(422);

        expectErrorResponse(res.body);
        expect(Array.isArray(res.body.deficiencies)).toBe(true);
        expect(res.body.deficiencies.map((d: any) => d.reason)).toContain('REST_INTERVAL_OVER_40');
        for (const d of res.body.deficiencies) expectKeys(d, ['field', 'reason']);
        expect(await harness.table('course', { name: '시범 숲길' })).toHaveLength(0);
        const logs = await harness.table('operation_log', { operator_id: ids.operator });
        expect(logs[logs.length - 1].action).toContain('등록 시도');
        expect(await harness.outbox('CourseChanged')).toHaveLength(0);
      });

      it('[기본] 같은 이름 코스는 구별 이름을, 통제 정보 출처 목록이 빈 코스는 등록을 막음', async () => {
        // 출처: course-코스등록.puml:65-66 (검사 규칙 note)
        const dup = await api().post('/admin/courses').set(operatorAuth()).send(validBody({ course_name: '기존 코스' })).expect(422);
        expect(dup.body.deficiencies.map((d: any) => d.reason)).toContain('DUPLICATE_NAME_NEEDS_DISTINCTION');
        const noSrc = await api().post('/admin/courses').set(operatorAuth()).send(validBody({ control_sources: [] })).expect(422);
        expect(noSrc.body.deficiencies.map((d: any) => d.reason)).toContain('CONTROL_SOURCES_EMPTY');
      });

      it('[기본] 쉴곳 사이 표준 이동시간 40분은 통과하고 41분부터 막음(경계)', async () => {
        // 출처: course-코스등록.puml:61 (39 · 40분 통과, 41분 막음)
        await api().post('/admin/courses').set(operatorAuth()).send(validBody()).expect(201);
        const over = validBody({ course_name: '경계 코스', segments: [{ order: 1, rest_interval_minutes: 41, standard_minutes: 41, access_path: '계단 없는 길' }] });
        await api().post('/admin/courses').set(operatorAuth()).send(over).expect(422);
      });
    });

    describe('검사 통과', () => {
      it('검사 통과 시 201 코스가 등록됨, 한 트랜잭션으로 코스 · CourseChanged 사건 · 조작 기록 저장', async () => {
        // 출처: course-코스등록.puml:76
        const res = await api().post('/admin/courses').set(operatorAuth()).send(validBody({ course_name: '통과 코스' })).expect(201);

        expect(res.body.status).toBe('REGISTERED');
        const courseId: string = res.body.course_id;
        const events = await harness.outbox('CourseChanged');
        expect(events.some((e) => e.payload.course_id === courseId && e.payload.reason === 'REGISTERED')).toBe(true);
        const logs = await harness.table('operation_log', { course_id: courseId });
        expect(logs).toHaveLength(1);
        expectKeys(logs[0], ['operator_id', 'occurred_at', 'course_id', 'action']);
        // 확인 안 된 값은 '미확인'으로 남김(지어낸 값 0건, NFR-D05)
        const saved = await harness.table('course', { id: courseId });
        expect(saved[0].unverified_values_filled).toBe(0);
      });
    });
  });

  describe('응답 스키마 [스키마]', () => {
    it('[스키마] 201 CourseRegistrationResponse 필드 · 타입이 API 명세와 일치', async () => {
      // 출처: course-service-api.yaml POST /admin/courses
      const res = await api().post('/admin/courses').set(operatorAuth()).send(validBody({ course_name: '스키마 코스' })).expect(201);
      expectKeys(res.body, ['course_id', 'status']);
      expect(res.body.course_id).toMatch(uuidPattern);
    });

    it('[스키마] 필수 칸 누락 400 · 토큰 없음 401 · 역할 밖 403 · 파일 크기 초과 413 ErrorResponse 반환', async () => {
      // 출처: course-service-api.yaml POST /admin/courses 400 · 401 · 403 · 413
      expectErrorResponse((await api().post('/admin/courses').set(operatorAuth()).send({}).expect(400)).body);
      expectErrorResponse((await api().post('/admin/courses').send(validBody()).expect(401)).body);
      expectErrorResponse((await api().post('/admin/courses').set(operatorAuth('NONE')).send(validBody()).expect(403)).body);
      expectErrorResponse((await api().post('/admin/courses').set(operatorAuth()).send(validBody({ gpx_file: 'x'.repeat(50 * 1024 * 1024) })).expect(413)).body);
      expectErrorResponse((await api().post('/admin/photos/upload-keys').set(parentAuth()).send({ file_count: 1, content_type: 'image/png' }).expect(403)).body);
    });
  });
});

import { api, serviceAuth, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-출발가능여부확인.puml (S-2 응답)
 * 나들이 서비스가 함께 걷기 시작 때 1번만 부름(나들이 쪽 제한 1초). API Gateway에 노출하지 않는 내부 창구.
 * 응답은 저장값만 읽음(바깥 호출 0회) → 1초 안 응답.
 * 이 시퀀스에는 alt/else/opt/loop가 없고 판정 규칙(note)만 있어 아래 시험은 모두 [기본]/[스키마]임.
 */
const path = (id: string, v: number | string = 1) => `/internal/courses/${id}/departure-check?bundleVersion=${v}`;

describe('course - 함께 걷기 출발 가능 여부 확인 (S-2 응답, UFR-WALK-010 · UFR-CRSE-080 · 100)', () => {
  describe('출발 판정(통제 상태)', () => {
    it('[기본] 통제 중이면 200 출발 불가와 막음 사유 CONTROLLED 반환', async () => {
      // 출처: course-출발가능여부확인.puml:35 (note: '통제 중' → 시작 막음)
      await harness.seed('course_control', [{ course_id: ids.courseA, control_status: 'CONTROLLED' }]);
      const res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expect(res.body.departure_allowed).toBe(false);
      expect(res.body.block_reason).toBe('CONTROLLED');
    });

    it('[기본] 확인 불가이거나 통제 정보 확인 시각이 기준(3일) 밖이면 시작 막음(72시간 경계)', async () => {
      // 출처: course-출발가능여부확인.puml:36
      await harness.setClock('2026-12-11T00:00:00Z');
      await harness.seed('course_control', [{ course_id: ids.courseA, control_status: 'UNVERIFIABLE' }]);
      let res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expect(res.body.departure_allowed).toBe(false);
      expect(res.body.block_reason).toBe('CONTROL_UNVERIFIABLE');

      await harness.seed('course_control', [{ course_id: ids.courseA, control_status: 'NOT_CONTROLLED', last_success_at: '2026-12-07T23:59:00Z' }]);
      res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expect(res.body.departure_allowed).toBe(false);
      expect(res.body.block_reason).toBe('CONTROL_INFO_STALE');
    });

    it('[기본] 통제 없음이고 확인 시각이 기준 안이면 출발 가능, 바깥 호출 0회', async () => {
      // 출처: course-출발가능여부확인.puml:38
      await harness.setClock('2026-12-11T00:00:00Z');
      await harness.seed('course_control', [{ course_id: ids.courseA, control_status: 'NOT_CONTROLLED', last_success_at: '2026-12-10T12:00:00Z' }]);
      const res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expect(res.body.departure_allowed).toBe(true);
      expect(res.body.block_reason).toBeUndefined();
      expect(await harness.calls('kma')).toBe(0);
      expect(await harness.calls('public-data')).toBe(0);
    });
  });

  describe('묶음 판 비교 · 특보', () => {
    it('[기본] 휴대폰 묶음 판이 현재 판보다 낮으면 다시 받기 권유 true', async () => {
      // 출처: course-출발가능여부확인.puml:43
      await harness.seed('course', [{ id: ids.courseA, current_bundle_version: 5 }]);
      const old = await api().get(path(ids.courseA, 4)).set(serviceAuth()).expect(200);
      expect(old.body.redownload_recommended).toBe(true);
      expect(old.body.current_bundle_version).toBe(5);
      const same = await api().get(path(ids.courseA, 5)).set(serviceAuth()).expect(200);
      expect(same.body.redownload_recommended).toBe(false);
    });

    it('[기본] 특보가 있어도 시작은 막지 않고 특보 값을 싣고, 저장값이 유효 시간을 넘으면 날씨 확인 불가', async () => {
      // 출처: course-출발가능여부확인.puml:51-52
      await harness.setClock('2026-12-11T12:00:00Z');
      await harness.seed('weather_grid', [{ course_id: ids.courseA, warnings: ['HEAVY_RAIN'], base_time: '2026-12-11T11:00:00Z' }]);
      let res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expect(res.body.has_severe_warning).toBe(true);
      expect(res.body.weather_status).toBe('VALID');

      await harness.seed('weather_grid', [{ course_id: ids.courseA, warnings: ['HEAVY_RAIN'], base_time: '2026-12-11T05:00:00Z' }]);
      res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expect(res.body.weather_status).toBe('UNAVAILABLE');
    });
  });

  describe('응답 스키마 [스키마]', () => {
    it('[스키마] 200 DepartureCheckResponse 필드 · 타입이 API 명세와 일치', async () => {
      // 출처: course-service-api.yaml GET /internal/courses/{course_id}/departure-check
      const res = await api().get(path(ids.courseA)).set(serviceAuth()).expect(200);
      expectKeys(res.body, ['course_id', 'course_name', 'departure_allowed', 'control_status', 'source_check_times', 'current_bundle_version', 'redownload_recommended', 'has_severe_warning', 'weather_status', 'has_overdue_shelter']);
      expect(res.body.course_id).toMatch(uuidPattern);
      expect(typeof res.body.departure_allowed).toBe('boolean');
      expect(typeof res.body.current_bundle_version).toBe('number');
      expect(Array.isArray(res.body.source_check_times)).toBe(true);
      expect(['VALID', 'UNAVAILABLE']).toContain(res.body.weather_status);
    });

    it('[스키마] 판 번호 형식 오류 400 · 서비스 인증 없음 401 · 부모님 토큰 403 · 없는 코스 404 ErrorResponse 반환', async () => {
      // 출처: course-service-api.yaml 같은 경로 400 · 401 · 403 · 404
      expectErrorResponse((await api().get(path(ids.courseA, 'abc')).set(serviceAuth()).expect(400)).body);
      expectErrorResponse((await api().get(path(ids.courseA)).expect(401)).body);
      expectErrorResponse((await api().get(path(ids.courseA)).set(parentAuth()).expect(403)).body); // Gateway 밖 내부 창구
      expectErrorResponse((await api().get(path(ids.courseMissing)).set(serviceAuth()).expect(404)).body);
    });
  });
});

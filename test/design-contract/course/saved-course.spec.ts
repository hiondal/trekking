import { api, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-예정코스관리.puml
 * 담은 길은 부부 단위 저장이라 배우자 메인에도 보임. 같은 코스 두 번 담기 → 한 건, 날짜만 바꿈.
 * 코스 서비스는 나들이 이력을 묻지 않음(서비스 간 동기 호출은 S-1 ~ S-3만).
 */
describe('course - 예정 코스 담기 · 조회 (UFR-CRSE-090 · 050)', () => {
  describe('1. 다음에 갈 길로 담기(UFR-CRSE-090)', () => {
    it('지난 날짜를 고르면 400 오류와 날짜 다시 고르기 안내 반환(저장 없음)', async () => {
      // 출처: course-예정코스관리.puml:23
      await harness.setClock('2026-12-11T00:00:00Z');
      const res = await api().put(`/courses/${ids.courseA}/saved`).set(parentAuth()).send({ planned_date: '2026-12-10' }).expect(400);
      expectErrorResponse(res.body);
      expect(await harness.table('saved_course', { couple_id: ids.couple, course_id: ids.courseA })).toHaveLength(0);
    });

    it('[기본] 오늘 이후 날짜면 200으로 담고, 같은 코스를 다시 담으면 한 건에 날짜만 바뀜', async () => {
      // 출처: course-예정코스관리.puml:33 (note: 같은 코스 두 번 담기 → 한 건)
      const first = await api().put(`/courses/${ids.courseA}/saved`).set(parentAuth()).send({ planned_date: '2026-12-20' }).expect(200);
      const second = await api().put(`/courses/${ids.courseA}/saved`).set(parentAuth()).send({ planned_date: '2026-12-25' }).expect(200);
      expect(second.body.planned_date).toBe('2026-12-25');
      expect(second.body.course_id).toBe(first.body.course_id);
      expect(await harness.table('saved_course', { couple_id: ids.couple, course_id: ids.courseA })).toHaveLength(1);
    });
  });

  describe('2. 메인 예정 코스 조회(UFR-CRSE-050)', () => {
    it('담은 길이 0개면 200 빈 목록(담은 길이 없어요 칸) 반환, 나들이 서비스는 부르지 않음', async () => {
      // 출처: course-예정코스관리.puml:57
      await harness.seed('saved_course', []);
      const res = await api().get('/courses/saved').set(parentAuth()).expect(200);
      expect(res.body.items).toEqual([]);
      expect(await harness.calls('outing')).toBe(0);
    });

    it('담은 길이 있으면 통제 알림 · 저장 문장 · 가까운 날 순으로 정렬해 200 반환', async () => {
      // 출처: course-예정코스관리.puml:64
      await harness.seed('saved_course', [
        { couple_id: ids.couple, course_id: ids.courseA, planned_date: '2026-12-25', saved_at: '2026-12-11T01:00:00Z' },
        { couple_id: ids.couple, course_id: ids.courseB, planned_date: '2026-12-20', saved_at: '2026-12-11T02:00:00Z' },
        { couple_id: ids.couple, course_id: 'course-nodate', planned_date: null, saved_at: '2026-12-11T00:00:00Z' },
      ]);
      await harness.seed('course_control', [{ course_id: ids.courseA, control_status: 'CONTROLLED', status_changed_at: '2026-12-12T00:00:00Z' }]);
      const res = await api().get('/courses/saved').set(parentAuth()).expect(200);

      const order: string[] = res.body.items.map((i: any) => i.course_id);
      expect(order[0]).toBe(ids.courseB); // 가까운 날 → 날짜 없는 코스는 아래
      expect(order[order.length - 1]).toBe('course-nodate');
      const controlled = res.body.items.find((i: any) => i.course_id === ids.courseA);
      expect(controlled.control_alert.has_alert).toBe(true); // 목록에서 지우지 않고 알림 표시
      expect(await harness.calls('llm')).toBe(0); // 추천 이유는 저장 문장(LLM 호출 0회)
    });
  });

  describe('응답 스키마 [스키마]', () => {
    it('[스키마] 200 SaveCourseResponse · SavedCourseListResponse 필드 · 타입이 API 명세와 일치', async () => {
      // 출처: course-service-api.yaml PUT /courses/{course_id}/saved · GET /courses/saved
      const put = await api().put(`/courses/${ids.courseA}/saved`).set(parentAuth()).send({}).expect(200);
      expectKeys(put.body, ['course_id', 'saved_at']);
      expect(put.body.course_id).toMatch(uuidPattern);
      const get = await api().get('/courses/saved').set(parentAuth()).expect(200);
      expect(Array.isArray(get.body.items)).toBe(true);
      for (const i of get.body.items) {
        expectKeys(i, ['course_id', 'course_name', 'saved_at', 'reason_sentence', 'sentence_type', 'like_count', 'control_alert']);
        expectKeys(i.control_alert, ['has_alert', 'control_status']);
      }
    });

    it('[스키마] 없는 코스 404 · 토큰 없음 401 ErrorResponse 반환', async () => {
      // 출처: course-service-api.yaml PUT /courses/{course_id}/saved 401 · 404
      expectErrorResponse((await api().put(`/courses/${ids.courseMissing}/saved`).set(parentAuth()).send({}).expect(404)).body);
      expectErrorResponse((await api().get('/courses/saved').expect(401)).body);
    });
  });
});

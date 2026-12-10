import { api, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-코스상세조회.puml
 * 메인의 추천 · 예정 코스, 추억의 '이 길 다시 가기'에서 들어옴. LLM 호출 0회(UFR-CRSE-030b 시나리오 3).
 * 판단 요약의 예상 시간 = 표준 이동시간 x (1 + 가중치)(UFR-WALK-040과 같은 식), 화면에 누구 기준인지 적지 않음.
 */
const path = (id: string) => `/courses/${id}`;

describe('course - 코스 상세 조회 (UFR-CRSE-060 · 070 · 080, NFR-COMM-080b)', () => {
  describe('부부 걷기 조건 조회(S-1)', () => {
    it('S-1 응답 성공 시 약한 쪽 체력 단계 가중치로 예상 시간을 계산해 200 반환', async () => {
      // 출처: course-코스상세조회.puml:33
      await harness.stub('member', 'ok', { weakest_level: 'LOW', pseudonym_id: ids.pseudonym });
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expect(res.body.summary.expected_walk_minutes).toBeDefined();
      expect(JSON.stringify(res.body)).not.toMatch(/약한 쪽/); // 누구 기준인지 적지 않음
    });

    it('S-1 실패 · 차단기 열림 시 가장 보수적 체력 단계로 계산해 200 반환', async () => {
      // 출처: course-코스상세조회.puml:36
      await harness.stub('member', 'circuit_open');
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expect(res.body.summary.expected_walk_minutes.value).toBeGreaterThan(0);
      expect(await harness.calls('member')).toBe(0); // 차단기 열림 → 호출 시도 없이 즉시 대체
    });
  });

  describe('설정값 조회', () => {
    it('설정 캐시가 만료되면 설정 저장소에서 다시 읽고 만료 전에는 저장소를 부르지 않음', async () => {
      // 출처: course-코스상세조회.puml:54 (opt 캐시 만료)
      await harness.stub('config-store', 'ok', { stamina_weights: { LOW: 0.5 }, shelter_check_months: 6 });
      await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expect(await harness.calls('config-store')).toBe(1);
      await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expect(await harness.calls('config-store')).toBe(1); // 캐시 유효 → 추가 호출 0
    });
  });

  describe('1. 판단 요약(UFR-CRSE-060)', () => {
    it('저장 문장이 없거나 종류가 틀이면 문장 틀(확인된 쉼터 수 · 평균 간격)로 추천 이유를 만듦', async () => {
      // 출처: course-코스상세조회.puml:81
      await harness.seed('reason_sentence', []);
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expect(res.body.summary.sentence_type).not.toBe('AI');
      expect(res.body.summary.reason_sentence).toMatch(/쉼터 \d+곳/);
      expectKeys(res.body.summary.confirmed_facts, ['shelter_count', 'average_shelter_interval_minutes', 'max_shelter_interval_minutes']);
    });
  });

  describe('2. 쉼터 목록 · 확인 날짜(UFR-CRSE-070)', () => {
    it('쉼터마다 확인 기한 6개월을 판정해 확인됨 · 다시 확인 중(6개월 + 1일부터) · 미확인으로 구분', async () => {
      // 출처: course-코스상세조회.puml:88 (loop 쉼터마다)
      await harness.setClock('2026-12-11T00:00:00Z');
      await harness.seed('shelter', [
        { id: 'sh-ok', course_id: ids.courseA, last_checked_date: '2026-06-11', availability: 'AVAILABLE' }, // 6개월 이내
        { id: 'sh-over', course_id: ids.courseA, last_checked_date: '2026-06-10', availability: 'AVAILABLE' }, // 6개월 + 1일
        { id: 'sh-unk', course_id: ids.courseA, last_checked_date: '2026-11-01', availability: 'UNCONFIRMED' },
      ]);
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      const by = (id: string) => res.body.shelters.find((s: any) => s.shelter_id === id);
      expect(by('sh-ok').check_status).toBe('CONFIRMED');
      expect(by('sh-over').check_status).toBe('RECHECKING');
      expect(by('sh-unk').availability).toBe('UNCONFIRMED');
      const orders: number[] = res.body.shelters.map((s: any) => s.order);
      expect(orders).toEqual([...orders].sort((a, b) => a - b)); // 종류 코드와 순서를 응답(NFR-U05)
    });
  });

  describe('3. 통제 안내 · 출처 표시(UFR-CRSE-080) [기본]', () => {
    it('[기본] 출처마다 각자의 마지막 성공 시각 · 공식 사이트 · 공공누리 유형 · 가공 여부를 고정 자리로 반환', async () => {
      // 출처: course-코스상세조회.puml:96
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      for (const s of res.body.control_notice.sources) expectKeys(s, ['source_type', 'agency_name', 'check_method']);
      for (const a of res.body.attributions) expectKeys(a, ['kogl_type', 'agency_name', 'is_modified']);
    });

    it('[기본] 통제 확인 불가면 "공식 사이트에서 확인해 주세요" 안내를 반환', async () => {
      // 출처: course-코스상세조회.puml:98 (note: 확인 불가)
      await harness.seed('course_control', [{ course_id: ids.courseA, control_status: 'UNVERIFIABLE' }]);
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expect(res.body.control_notice.control_status).toBe('UNVERIFIABLE');
      expect(res.body.control_notice.message).toContain('공식 사이트에서 확인');
    });
  });

  describe('4. 측정 기록 [기본]', () => {
    it('[기본] 응답 시 아웃박스에 측정 사건(가명 번호 · 사람 구분 · 본 날짜)이 적재(NFR-COMM-080b 지표 ④)', async () => {
      // 출처: course-코스상세조회.puml:107
      await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      const rows = await harness.outbox('CourseDetailViewed');
      expect(rows.length).toBeGreaterThan(0);
      expectKeys(rows[0].payload, ['pseudonym_id']);
    });
  });

  describe('응답 스키마 [스키마]', () => {
    it('[스키마] 200 CourseDetailResponse 필드 · 타입이 API 명세와 일치(확인 안 된 수치는 미확인 표시)', async () => {
      // 출처: course-service-api.yaml GET /courses/{course_id}
      const res = await api().get(path(ids.courseA)).set(parentAuth()).expect(200);
      expectKeys(res.body, ['course_id', 'course_name', 'summary', 'shelters', 'control_notice', 'attributions', 'pass_feature_guide']);
      expect(res.body.course_id).toMatch(uuidPattern);
      expectKeys(res.body.summary, ['distance_km', 'expected_walk_minutes', 'ascent_level', 'stair_level', 'reason_sentence', 'sentence_type', 'confirmed_facts']);
      expect(Array.isArray(res.body.shelters)).toBe(true);
      for (const s of res.body.shelters) expectKeys(s, ['shelter_id', 'shelter_type', 'name', 'order', 'check_status', 'availability']);
      expectKeys(res.body.control_notice, ['control_status', 'is_fire_caution_period', 'sources', 'message']);
      expectKeys(res.body.pass_feature_guide, ['message', 'features']);
    });

    it('[스키마] 코스ID 형식 오류는 400, 토큰 없음 401, 없는 코스 404 ErrorResponse 반환', async () => {
      // 출처: course-service-api.yaml GET /courses/{course_id} 400 · 401 · 404
      expectErrorResponse((await api().get(path('not-a-uuid')).set(parentAuth()).expect(400)).body);
      expectErrorResponse((await api().get(path(ids.courseA)).expect(401)).body);
      expectErrorResponse((await api().get(path(ids.courseMissing)).set(parentAuth()).expect(404)).body);
    });
  });
});

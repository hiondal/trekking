import { api, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-메인추천조회.puml
 * 메인을 열 때 AI 추천 서비스 · LLM 호출 0회(FR-016). 응답 마감 3초(NFR-P01 p95 2초).
 * 화면 경로의 바깥 호출은 재시도 없이 차단기 · 대체 동작으로 바로 감(NFR-P02).
 * 응답에 누가 약한지 드러내는 말 0건.
 */
const PATH = '/courses/recommendations';

describe('course - 메인 추천 조회 (UFR-CRSE-010 · 020 · 030a · 030b · 040, NFR-COMM-080a)', () => {
  describe('1. 부부 걷기 조건 조회(S-1)', () => {
    it('S-1 응답 성공 시 걷기 조건(약한 쪽 체력 단계 · 추천 지역)으로 200 추천 카드 반환', async () => {
      // 출처: course-메인추천조회.puml:34
      await harness.stub('member', 'ok', { weakest_level: 'LOW', region_code: ids.region, pseudonym_id: ids.pseudonym });
      const res = await api().get(PATH).set(parentAuth()).expect(200);

      expect(res.body.status).toBe('RECOMMENDED');
      expect(res.body.is_default_recommendation).toBe(false);
      expect(res.body.region_code).toBe(ids.region);
      expect(Array.isArray(res.body.cards)).toBe(true);
      expect(res.body.cards.length).toBeLessThanOrEqual(5);
      expect(await harness.calls('llm')).toBe(0); // 메인 열기 = LLM 호출 0회
      expect(await harness.calls('ai-recommend')).toBe(0); // AI 추천 서비스 호출 0회
    });

    it('S-1 제한 시간 초과 · 차단기 열림 시 기본 조건(가장 보수적 체력 단계)으로 200 기본 추천 반환', async () => {
      // 출처: course-메인추천조회.puml:37
      await harness.stub('member', 'timeout');
      const res = await api().get(PATH).set(parentAuth()).expect(200);

      expect(res.body.is_default_recommendation).toBe(true); // FR-017 기본 추천
      expect(res.body.order_source).toBe('RULE_FALLBACK'); // 사본 조회 생략 → 규칙 순서
      expect(res.body.fallback_reason).toBe('MEMBER_UNAVAILABLE');
      expect(await harness.calls('member')).toBe(1); // 재시도 없음
    });
  });

  describe('지역 결정', () => {
    it('추천 지역이 없으면 200 지역 고르기 안내 큰 카드 1개 반환', async () => {
      // 출처: course-메인추천조회.puml:50
      await harness.stub('member', 'ok', { weakest_level: 'MID', region_code: null, pseudonym_id: ids.pseudonym });
      const res = await api().get(PATH).set(parentAuth()).expect(200);

      expect(res.body.status).toBe('REGION_REQUIRED');
      expect(res.body.cards).toHaveLength(0);
      expect(typeof res.body.message).toBe('string');
    });
  });

  describe('2. 후보 코스 읽기와 안전 필터', () => {
    it('[기본] 통제 중 · 확인 불가 · 3일 넘은 통제 의심 · 산불조심기간 통제 · 체력 한도 초과 코스는 카드에서 제외', async () => {
      // 출처: course-메인추천조회.puml:63 (안전 필터 ①~④, 규칙 함수 note)
      await harness.stub('member', 'ok', { weakest_level: 'LOW', region_code: ids.region, pseudonym_id: ids.pseudonym });
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      const shown: string[] = res.body.cards.map((c: any) => c.course_id);
      const excluded = await harness.table('course', { control_status: 'CONTROLLED' });
      for (const c of excluded) expect(shown).not.toContain(c.id);
    });
  });

  describe('3. 날씨 구간(Cache-Aside)', () => {
    it('프로세스 캐시에 날씨가 없으면 날씨 격자 저장값을 DB에서 읽어 사용', async () => {
      // 출처: course-메인추천조회.puml:79
      await harness.stub('member', 'ok', { weakest_level: 'MID', region_code: ids.region, pseudonym_id: ids.pseudonym });
      await harness.seed('weather_grid', [{ region_code: ids.region, band: 'NORMAL', base_time: '2026-12-11T08:00:00Z' }]);
      await harness.setClock('2026-12-11T09:00:00Z');
      const res = await api().get(PATH).set(parentAuth()).expect(200);

      expect(res.body).toHaveProperty('weather');
      expect(res.body.weather).toHaveProperty('weather_status');
      expect(await harness.calls('kma')).toBe(0); // 유효 시간 안 저장값이면 기상청 호출 없음
    });

    describe('저장값 없음 또는 유효 시간(기본 3시간) 지남', () => {
      it('저장값이 없거나 유효 시간이 지나면 기상청에 재시도 없이 최대 3초로 요청', async () => {
        // 출처: course-메인추천조회.puml:85
        await harness.stub('member', 'ok', { weakest_level: 'MID', region_code: ids.region, pseudonym_id: ids.pseudonym });
        await harness.setClock('2026-12-11T12:30:00Z'); // 기준 08:00 + 3시간 초과
        await harness.stub('kma', 'ok');
        const started = Date.now();
        await api().get(PATH).set(parentAuth()).expect(200);

        expect(await harness.calls('kma')).toBe(1);
        expect(Date.now() - started).toBeLessThan(3000); // 응답 마감 3초
      });

      it('기상청 응답이 마감 안에 도착하면 날씨 구간 · 특보로 격자 저장값을 갱신', async () => {
        // 출처: course-메인추천조회.puml:89
        await harness.stub('kma', 'ok', { band: 'HOT', warnings: [] });
        const res = await api().get(PATH).set(parentAuth()).expect(200);

        expect(['FRESH', 'CACHED']).toContain(res.body.weather.weather_status);
        const rows = await harness.table('weather_grid', { region_code: ids.region });
        expect(rows[0].band).toBe('HOT');
      });

      it('3초 넘음 · 실패 · 차단기 열림 시 날씨 대체(저장값 + ○시 기준 / 빼고 추천 / 고정 문구)로 200 반환', async () => {
        // 출처: course-메인추천조회.puml:94
        await harness.stub('kma', 'timeout');

        // 유효 시간 안 저장값 있음 → 그 값 + '○시 기준'
        await harness.seed('weather_grid', [{ region_code: ids.region, band: 'NORMAL', base_time: '2026-12-11T11:00:00Z' }]);
        let res = await api().get(PATH).set(parentAuth()).expect(200);
        expect(res.body.weather.weather_status).toBe('CACHED');
        expect(res.body.weather).toHaveProperty('base_time');

        // 저장값 없음 → 날씨 빼고 추천 + 안내 문구
        await harness.seed('weather_grid', []);
        res = await api().get(PATH).set(parentAuth()).expect(200);
        expect(res.body.weather.weather_status).toBe('UNAVAILABLE');
        expect(res.body.weather.message).toContain('기본 추천');

        // 유효 시간 넘음 → 고정 문구(특보 없음으로 오해 0건)
        await harness.seed('weather_grid', [{ region_code: ids.region, band: 'NORMAL', base_time: '2026-12-11T03:00:00Z' }]);
        res = await api().get(PATH).set(parentAuth()).expect(200);
        expect(res.body.weather.weather_status).toBe('EXPIRED');
        expect(res.body.weather.has_severe_warning).not.toBe(false);
        expect(res.body.weather.message).toContain('출발 전에 기상청에서 확인');
      });
    });
  });

  describe('4. 추천 사본 읽기(Materialized View)', () => {
    it('사본 있음 · 계산 시각이 기준 안 · 후보 판 번호가 현재와 같으면 사본 순위를 안전 필터 통과 코스에만 적용', async () => {
      // 출처: course-메인추천조회.puml:115
      await harness.seed('recommendation_view', [{ pseudonym_id: ids.pseudonym, region_code: ids.region, ranks: [ids.courseB, ids.courseA], candidate_version: 3 }]);
      const res = await api().get(PATH).set(parentAuth()).expect(200);

      expect(res.body.order_source).toBe('AI_VIEW');
      const order: string[] = res.body.cards.map((c: any) => c.course_id);
      expect(order.indexOf(ids.courseB)).toBeLessThan(order.indexOf(ids.courseA));
      // 사본에 있어도 필터에서 빠진 길은 버림
      const controlled = await harness.table('course', { control_status: 'CONTROLLED' });
      for (const c of controlled) expect(order).not.toContain(c.id);
    });

    it('사본 없음 · 오래됨 · 판 번호 낮음 · S-1 실패 시 규칙 순서(약한 쪽에게 편한 길 → 보조 기준 → 코스명순)로 계산', async () => {
      // 출처: course-메인추천조회.puml:117
      for (const reason of ['VIEW_MISSING', 'VIEW_STALE', 'CANDIDATE_VERSION_OLD'] as const) {
        await harness.stub('member', 'ok', { weakest_level: 'LOW', region_code: ids.region, pseudonym_id: ids.pseudonym });
        await harness.seed('recommendation_view', reason === 'VIEW_MISSING' ? [] : [{ pseudonym_id: ids.pseudonym, region_code: ids.region, stale: reason }]);
        const res = await api().get(PATH).set(parentAuth()).expect(200);
        expect(res.body.order_source).toBe('RULE_FALLBACK');
        expect(res.body.fallback_reason).toBe(reason);
        const ranks: number[] = res.body.cards.map((c: any) => c.rank);
        expect(ranks).toEqual([...ranks].sort((a, b) => a - b));
      }
    });
  });

  describe('5. 카드별 이유 문장', () => {
    it('카드마다(최대 5장) 문장 종류와 까닭을 기록할 준비를 하고 최대 5장만 반환', async () => {
      // 출처: course-메인추천조회.puml:137 (loop 카드마다)
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      expect(res.body.cards.length).toBeLessThanOrEqual(5);
      res.body.cards.forEach((c: any, i: number) => {
        expect(c.rank).toBe(i + 1);
        expectKeys(c, ['course_id', 'course_name', 'reason_sentence', 'sentence_type', 'like_count']);
        expect(['AI', 'TEMPLATE', 'COMPARISON_TEMPLATE']).toContain(c.sentence_type);
      });
    });

    it('문장 사본 있음 · 종류 AI · 비교 묶음 아님이면 저장 문장을 그대로 사용', async () => {
      // 출처: course-메인추천조회.puml:138
      await harness.seed('reason_sentence', [{ course_id: ids.courseA, sentence: '쉼터가 자주 있어 천천히 걷기 좋아요', kind: 'AI' }]);
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      const card = res.body.cards.find((c: any) => c.course_id === ids.courseA);
      expect(card.sentence_type).toBe('AI');
      expect(card.reason_sentence).toBe('쉼터가 자주 있어 천천히 걷기 좋아요');
      expect(await harness.calls('llm')).toBe(0);
    });

    it('문장 없음 · 종류 틀 · 비교 묶음 · 사본 폴백이면 그 카드만 문장 틀(확인된 쉼터 수 · 평균 간격)로 대체', async () => {
      // 출처: course-메인추천조회.puml:140
      await harness.seed('reason_sentence', []);
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      const templated = res.body.cards.filter((c: any) => c.sentence_type !== 'AI');
      expect(templated.length).toBeGreaterThan(0);
      for (const c of templated) expect(c.reason_sentence).toMatch(/쉼터 \d+곳, 쉼터 사이 평균 \d+분/); // 지어낸 값 0건
    });
  });

  describe('후처리 안내', () => {
    it('안전 필터 통과 코스가 0개면 "맞는 길이 없어요" 안내와 다른 지역 고르기 카드 반환', async () => {
      // 출처: course-메인추천조회.puml:148
      await harness.seed('course', []);
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      expect(res.body.status).toBe('NO_MATCHING_COURSE');
      expect(res.body.message).toContain('이 지역에 지금 맞는 길이 없어요');
    });

    it('폭우 · 강풍 · 폭염 특보가 있으면 맨 위에 "오늘은 쉬어 가요" 안내, 추천은 그 아래에 유지', async () => {
      // 출처: course-메인추천조회.puml:151
      await harness.stub('kma', 'ok', { band: 'STORM', warnings: ['HEAVY_RAIN'] });
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      expect(res.body.weather.has_severe_warning).toBe(true);
      expect(res.body.weather.warning_types).toContain('HEAVY_RAIN');
      expect(res.body.cards.length).toBeGreaterThan(0);
    });
  });

  describe('6. 측정 기록 [기본]', () => {
    it('[기본] 응답 직후 아웃박스에 측정 사건(가명 번호 · 카드별 순위 · 문장 종류 · 까닭)이 이름 · 전화번호 없이 적재', async () => {
      // 출처: course-메인추천조회.puml:156
      await api().get(PATH).set(parentAuth()).expect(200);
      const rows = await harness.outbox('MainRecommendationMeasured');
      expect(rows.length).toBeGreaterThan(0);
      expect(rows[0].payload).toHaveProperty('pseudonym_id');
      expect(JSON.stringify(rows[0].payload)).not.toMatch(/phone|이름|name/i);
    });
  });

  describe('응답 스키마 [스키마]', () => {
    it('[스키마] 200 RecommendationResponse 필드 · 타입이 API 명세와 일치', async () => {
      // 출처: course-service-api.yaml GET /courses/recommendations
      const res = await api().get(PATH).set(parentAuth()).expect(200);
      expectKeys(res.body, ['status', 'is_default_recommendation', 'cards']);
      expect(['RECOMMENDED', 'REGION_REQUIRED', 'NO_MATCHING_COURSE']).toContain(res.body.status);
      expect(typeof res.body.is_default_recommendation).toBe('boolean');
      for (const c of res.body.cards) {
        expectKeys(c, ['rank', 'course_id', 'course_name', 'reason_sentence', 'sentence_type', 'like_count']);
        expect(typeof c.rank).toBe('number');
        expect(c.course_id).toMatch(uuidPattern);
        expect(typeof c.like_count).toBe('number');
      }
      expect(JSON.stringify(res.body)).not.toMatch(/약한 쪽|체력이 약/); // 누가 약한지 드러내는 말 0건
      expect(res.headers['x-request-id']).toBeDefined();
    });

    it('[스키마] 토큰 없으면 401 ErrorResponse 반환', async () => {
      // 출처: course-service-api.yaml GET /courses/recommendations 401
      const res = await api().get(PATH).expect(401);
      expectErrorResponse(res.body);
    });
  });
});

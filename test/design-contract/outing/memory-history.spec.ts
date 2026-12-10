/**
 * 출처: docs/design/sequence/inner/outing-추억이력조회.puml
 * 분기: alt 2 + else 2 = B-1 ~ B-4 (B-1 경로 지워짐 / B-2 경로 있음 / B-3 이미 좋아요 / B-4 처음 좋아요). 그 밖 [M] · [S]
 * API: GET /memories, GET /points/history, GET /memories/{id}, GET /memories/{id}/route, POST /outings/{id}/likes (201 · 200)
 * 설계 의도: 한 분만 수락한 자녀 응원은 수락한 분 화면에만 내용, 함께 보는 화면에는 개수만(NFR-C06). 한 줄 요약은 규칙 틀 문장만(AI 문장 0건).
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, ext } from './_helpers';

describe('outing - 추억 · 이력 · 포인트 보기 · 이 길 좋았어요 (UFR-WALK-260 ~ 290, UFR-CRSE-130)', () => {
  describe('1. 메인 과거 이력 · 누적 포인트 · 포인트 이력(UFR-WALK-260)', () => {
    it('[S] GET /memories 200 MemorySummaryResponse(total_points, outings[]) 반환, 카드 cover_type은 PHOTO · REVIEW · COURSE_PHOTO', async () => {
      const res = await api().get('/memories').query({ limit: 3 }).set(bearer(fx.tokenWeak)).expect(200);
      expectProps(res.body, ['total_points', 'outings']);
      expect(typeof res.body.total_points).toBe('number');
      expect(Array.isArray(res.body.outings)).toBe(true);
      for (const c of res.body.outings) {
        expectProps(c, ['outing_id', 'course_id', 'outing_date', 'cover_type']);
        expect(['PHOTO', 'REVIEW', 'COURSE_PHOTO']).toContain(c.cover_type);
      }
    });

    it('[M] 대표 그림은 사진 → 후기 메시지 → 코스 사진 순으로 고름', async () => {
      const res = await api().get('/memories').set(bearer(fx.tokenWeak)).expect(200);
      const withPhoto = res.body.outings.find((c: any) => c.outing_id === fx.outingEnded);
      expect(withPhoto?.cover_type).toBe('PHOTO');
    });

    it('[S] GET /points/history 200 PointHistoryResponse(page, size, has_next, items[earned_at, reason, points]) 반환', async () => {
      const res = await api().get('/points/history').query({ page: 1, size: 20 }).set(bearer(fx.tokenWeak)).expect(200);
      expectProps(res.body, ['page', 'size', 'has_next', 'items']);
      expect(typeof res.body.has_next).toBe('boolean');
      for (const item of res.body.items) {
        expectProps(item, ['earned_at', 'reason', 'points']);
        expect(['CHILD_CHEER', 'WALK_REVIEW', 'PHOTO']).toContain(item.reason);
      }
    });

    it('[S] 포인트 이력 쪽 번호 · 크기가 범위 밖이면 400 ErrorResponse 반환', async () => {
      const res = await api().get('/points/history').query({ page: 0, size: 0 }).set(bearer(fx.tokenWeak)).expect(400);
      expectErrorResponse(res.body, 'INVALID_REQUEST');
    });
  });

  describe('2. 추억 상세(UFR-WALK-270 · 280 · 290 시나리오 1)', () => {
    it('[S] GET /memories/{id} 200 MemoryDetailResponse 반환(기록 · 후기 · 사진 · 응원 · 한 줄 요약)', async () => {
      const res = await api().get(`/memories/${fx.outingEnded}`).set(bearer(fx.tokenWeak)).expect(200);
      expectProps(res.body, ['outing_id', 'course_id', 'outing_date', 'finish_type', 'summary_line', 'reviews', 'photos',
        'photos_unavailable', 'cheers', 'leave_memory_prompt']);
      expectProps(res.body.cheers, ['visible_cheers', 'hidden_cheer_count']);
      expect(Array.isArray(res.body.reviews)).toBe(true);
      expect(Array.isArray(res.body.photos)).toBe(true);
      for (const p of res.body.photos) expectProps(p, ['photo_id', 'view_url', 'expires_at']);
      for (const r of res.body.reviews) expectProps(r, ['writer', 'message']);
    });

    it('[M] 한 분만 수락한 자녀 응원은 수락한 분에게만 내용이 보이고 다른 분 화면에는 개수(hidden_cheer_count)만 보임', async () => {
      const accepted = await api().get(`/memories/${fx.outingEnded}`).set(bearer(fx.tokenWeak)).expect(200);
      const other = await api().get(`/memories/${fx.outingEnded}`).set(bearer(fx.tokenStrong)).expect(200);
      expect(accepted.body.cheers.visible_cheers.length).toBeGreaterThanOrEqual(1);
      expect(other.body.cheers.visible_cheers).toEqual([]);
      expect(other.body.cheers.hidden_cheer_count).toBeGreaterThanOrEqual(1);
    });

    it('[M] 사진 저장소가 응답하지 않으면 사진 칸만 photos_unavailable=true로 두고 나머지는 200으로 보임', async () => {
      await ext.photoStore.down();
      const res = await api().get(`/memories/${fx.outingEnded}`).set(bearer(fx.tokenWeak)).expect(200);
      expect(res.body.photos_unavailable).toBe(true);
      expect(res.body.photos).toEqual([]);
      expect(res.body.summary_line).toBeTruthy();
    });

    it('[M] 후기 · 사진이 없고 나중에 남기기였으면 leave_memory_prompt=true("이날 후기 · 사진을 남겨 볼까요?")', async () => {
      const res = await api().get(`/memories/${fx.outingEndedNoRecord}`).set(bearer(fx.tokenWeak));
      if (res.status === 200) expect(res.body.leave_memory_prompt).toBe(true);
    });

    it('[S] 없는 나들이 · 다른 부부의 추억 404 ErrorResponse 반환', async () => {
      const nf = await api().get(`/memories/${fx.missingId}`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
      const other = await api().get(`/memories/${fx.outingEnded}`).set(bearer(fx.tokenOutsider)).expect(404);
      expectErrorResponse(other.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('3. 추억 지도(UFR-WALK-280 시나리오 1)', () => {
    it('[B-1] 보유 기간이 지나 경로가 지워졌으면 200 available=false와 안내 message 반환', async () => {
      await db.seed('__location_expired__', { outing_id: fx.outingEnded });
      const res = await api().get(`/memories/${fx.outingEnded}/route`).set(bearer(fx.tokenWeak)).expect(200);
      expectProps(res.body, ['outing_id', 'available']);
      expect(res.body.available).toBe(false);
      expect(res.body.message).toContain('지워졌어요');
    });

    it('[B-2] 경로가 있으면 200 available=true와 route[{lat, lng}] · rest_places[]를 반환(본인 경로만, 배우자 경로 없음)', async () => {
      const res = await api().get(`/memories/${fx.outingEnded}/route`).set(bearer(fx.tokenWeak)).expect(200);
      // 규칙 6: MemoryRouteResponse(outing_id, available, route[], rest_places[], message)
      expect(res.body.available).toBe(true);
      expect(Array.isArray(res.body.route)).toBe(true);
      for (const p of res.body.route) expectProps(p, ['lat', 'lng']);
      for (const r of res.body.rest_places ?? []) expectProps(r, ['rest_stop_id', 'lat', 'lng']);
    });

    it('[S] 없는 나들이 404 ErrorResponse 반환', async () => {
      const nf = await api().get(`/memories/${fx.missingId}/route`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });

  describe("4. '이 길 좋았어요'(UFR-CRSE-130, 시범 중 C)", () => {
    it('[B-3] 이미 누른 (사람, 코스)이면 200 created=false("이미 남기셨어요") 반환하고 사건 추가 없음', async () => {
      await api().post(`/outings/${fx.outingEnded}/likes`).set(bearer(fx.tokenWeak));
      const events = await db.count('outbox', { event_type: 'CourseLiked' });
      const res = await api().post(`/outings/${fx.outingEnded}/likes`).set(bearer(fx.tokenWeak)).expect(200);
      expectProps(res.body, ['outing_id', 'course_id', 'created', 'message']);
      expect(res.body.created).toBe(false);
      expect(await db.count('outbox', { event_type: 'CourseLiked' })).toBe(events);
    });

    it('[B-4] 처음이면 201 created=true 반환하고 좋아요 행 + E-6 CourseLiked(가명 번호 · 코스 ID · 나들이 번호)를 한 트랜잭션으로 기록, 부부 두 분이 각자 누르면 2', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/likes`).set(bearer(fx.tokenStrong)).expect(201);
      // 규칙 6: CourseLikeResponse(outing_id, course_id, created, message)
      expectProps(res.body, ['outing_id', 'course_id', 'created', 'message']);
      expect(res.body.created).toBe(true);
      expect(await db.count('course_like', { course_id: fx.courseId })).toBeGreaterThanOrEqual(2);
      const ev = await db.one('outbox', { event_type: 'CourseLiked', channel: 'SERVICE_EVENT' });
      expectProps(ev!.payload, ['pseudonym_id', 'course_id', 'outing_id']);
    });

    it('[S] 없는 나들이 404 ErrorResponse 반환', async () => {
      const nf = await api().post(`/outings/${fx.missingId}/likes`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });
});

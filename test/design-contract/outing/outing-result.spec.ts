/**
 * 출처: docs/design/sequence/inner/outing-나들이결과조회.puml
 * 분기: alt 1 + else 1 = B-1 ~ B-2. 그 밖 [M] · [S]
 * API: GET /outings/{outing_id}/result (200 · 202), GET /outings/location-notices, POST /outings/{id}/location-notice/seen,
 *      POST /outings/{id}/memory-map (200 · 409)
 * 설계 의도: 중간에 마친 · 중단된 나들이도 같은 결과 모양, '완주 실패' · '포기' 등 금지어 0건.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db } from './_helpers';

describe('outing - 나들이 결과 보기 · 위치 보임 통보 · 추억 지도 남기기 (UFR-WALK-180 · 240 · 250)', () => {
  describe('1. 결과 보기', () => {
    it('[B-1] 기록 저장 전(WalkEnded 처리 지연)이면 202 SAVING과 retry_after_seconds 반환', async () => {
      const res = await api().get(`/outings/${fx.outingEndedNoRecord}/result`).set(bearer(fx.tokenWeak)).expect(202);
      // 규칙 6: RecordPendingResponse(status, retry_after_seconds, message)
      expectProps(res.body, ['status', 'retry_after_seconds', 'message']);
      expect(res.body.status).toBe('SAVING');
      expect(typeof res.body.retry_after_seconds).toBe('number');
    });

    it('[B-2] 기록이 있으면 200 결과(확보된 값만, 빈 값은 빈칸) 반환', async () => {
      const res = await api().get(`/outings/${fx.outingEnded}/result`).set(bearer(fx.tokenWeak)).expect(200);
      // 규칙 6: OutingResultResponse
      expectProps(res.body, ['outing_id', 'course_id', 'outing_date', 'finish_type', 'completed_to_end']);
      expect(['ARRIVAL', 'MIDWAY', 'NO_RESPONSE']).toContain(res.body.finish_type);
      expect(typeof res.body.completed_to_end).toBe('boolean');
      for (const k of ['walked_minutes', 'distance_meters', 'rest_count']) {
        if (res.body[k] !== undefined && res.body[k] !== null) expect(typeof res.body[k]).toBe('number'); // NFR-D05
      }
      expect(JSON.stringify(res.body)).not.toMatch(/완주 실패|포기/);
    });

    it('[S] 없는 나들이 · 다른 부부의 나들이는 404 ErrorResponse 반환(부부 번호 일치 확인)', async () => {
      const nf = await api().get(`/outings/${fx.missingId}/result`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
      const other = await api().get(`/outings/${fx.outingEnded}/result`).set(bearer(fx.tokenOutsider)).expect(404);
      expectErrorResponse(other.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('2. 배우자 위치 보임 통보(결과 화면 또는 다음 앱 열기)', () => {
    it('[M] 위치 보임이 켜졌던 종료 나들이 중 통보 미표시 건을 200 notices[{outing_id, outing_date, message}]로 반환', async () => {
      const res = await api().get('/outings/location-notices').set(bearer(fx.tokenStrong)).expect(200);
      // 규칙 6: LocationNoticeListResponse
      expectProps(res.body, ['notices']);
      expect(Array.isArray(res.body.notices)).toBe(true);
      for (const n of res.body.notices) expectProps(n, ['outing_id', 'outing_date', 'message']);
    });

    it('[M] 통보 대상이 없으면 200 빈 목록 반환', async () => {
      const res = await api().get('/outings/location-notices').set(bearer(fx.tokenOutsider)).expect(200);
      expect(res.body.notices).toEqual([]);
    });

    it('[M] 통보 보임 기록 시 200 recorded=true 반환하고 참여자 통보 표시함 저장 + 확인자료 "통보 보임" 추가(한 트랜잭션)', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/location-notice/seen`).set(bearer(fx.tokenStrong)).expect(200);
      expectProps(res.body, ['recorded']);
      expect(res.body.recorded).toBe(true);
      expect((await db.one('outing_participant', { outing_id: fx.outingEnded, person_id: fx.personStrong }))?.location_notice_seen).toBeTruthy();
      expect(await db.count('location_audit', { event_kind: 'NOTICE_SEEN', outing_id: fx.outingEnded })).toBeGreaterThanOrEqual(1);
    });

    it('[S] 통보 보임 기록 시 없는 나들이는 404 ErrorResponse 반환', async () => {
      const res = await api().post(`/outings/${fx.missingId}/location-notice/seen`).set(bearer(fx.tokenStrong)).expect(404);
      expectErrorResponse(res.body, 'OUTING_NOT_FOUND');
    });
  });

  describe("3. '추억 지도로 1년 남기기' 켜기(UFR-WALK-240)", () => {
    it('[M] 종료한 나들이에서 켜면 200 retention_until(종료 뒤 1년) 반환하고 켠 분 위치 점 만료일만 1년으로 수정(배우자는 90일)', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/memory-map`).set(bearer(fx.tokenWeak)).expect(200);
      // 규칙 6: MemoryMapEnableResponse(outing_id, retention_until, message)
      expectProps(res.body, ['outing_id', 'retention_until', 'message']);
      expect(typeof res.body.retention_until).toBe('string');
      const mine = await db.one('location_point', { outing_id: fx.outingEnded, person_id: fx.personWeak });
      const partner = await db.one('location_point', { outing_id: fx.outingEnded, person_id: fx.personStrong });
      expect(new Date(mine!.expires_on).getTime()).toBeGreaterThan(new Date(partner!.expires_on).getTime());
    });

    it('[S] 아직 끝나지 않은 나들이이면 409 OUTING_NOT_CLOSED 반환', async () => {
      const res = await api().post(`/outings/${fx.outingInProgress}/memory-map`).set(bearer(fx.tokenWeak)).expect(409);
      expectErrorResponse(res.body, 'OUTING_NOT_CLOSED');
    });

    it('[S] 없는 나들이 404 ErrorResponse 반환', async () => {
      const res = await api().post(`/outings/${fx.missingId}/memory-map`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(res.body, 'OUTING_NOT_FOUND');
    });
  });
});

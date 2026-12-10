/**
 * 출처: docs/design/sequence/inner/outing-쉼시작응원열림.puml
 * 분기: alt 2 + else 2 = B-1 ~ B-4. 그 밖 [S]
 * API: POST /outings/{outing_id}/rests (202), GET /outings/{outing_id}/rests/{rest_id}/cheers (200)
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, worker, uuid } from './_helpers';

const restBody = (restId: string, startedAt = '2026-12-12T03:00:00Z') => ({
  rest_id: restId,
  rest_stop_id: fx.restStopId,
  started_at: startedAt,
});

describe('outing - 쉼 시작 · 자녀 응원 열림 · 응원 포인트 (UFR-WALK-080 · 090)', () => {
  describe('1. 쉼 시작 받기(걷기 묶음)', () => {
    it('[B-1] 처음 받은 쉼이면 202 duplicate=false 반환하고 쉼 기록 + RestStarted 사건을 한 트랜잭션으로 저장', async () => {
      const restId = `rest_${uuid()}`;
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rests`)
        .set(bearer(fx.tokenWeak))
        .send(restBody(restId))
        .expect(202);
      // 규칙 6: RestStartAcceptedResponse(rest_id, duplicate)
      expectProps(res.body, ['rest_id', 'duplicate']);
      expect(res.body.rest_id).toBe(restId);
      expect(res.body.duplicate).toBe(false);
      expect(await db.count('outing_rest', { rest_id: restId })).toBe(1);
      expect(await db.count('outbox', { channel: 'INNER_EVENT', event_type: 'RestStarted' })).toBeGreaterThanOrEqual(1);
    });

    it('[B-2] 같은 쉼이 다시 오면(전파 복구 뒤 다시 보냄) 추가 처리 없이 202 duplicate=true 반환', async () => {
      const restId = `rest_${uuid()}`;
      await api().post(`/outings/${fx.outingInProgress}/rests`).set(bearer(fx.tokenWeak)).send(restBody(restId)).expect(202);
      const events = await db.count('outbox', { event_type: 'RestStarted', rest_id: restId });
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rests`)
        .set(bearer(fx.tokenWeak))
        .send(restBody(restId))
        .expect(202);
      expect(res.body.duplicate).toBe(true);
      expect(await db.count('outing_rest', { rest_id: restId })).toBe(1);
      expect(await db.count('outbox', { event_type: 'RestStarted', rest_id: restId })).toBe(events);
    });

    it('[S] 쉼 번호가 없으면 400, 없는 나들이이면 404 ErrorResponse 반환', async () => {
      const bad = await api().post(`/outings/${fx.outingInProgress}/rests`).set(bearer(fx.tokenWeak))
        .send({ rest_stop_id: fx.restStopId, started_at: '2026-12-12T03:00:00Z' }).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
      const nf = await api().post(`/outings/${fx.missingId}/rests`).set(bearer(fx.tokenWeak))
        .send(restBody(`rest_${uuid()}`)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('2. RestStarted 처리(응원포인트 묶음, 비동기)', () => {
    /**
     * 설계 의도: 직전 응원 열림과 20분 이상(설정값)이면 응원 1개 열림 + 포인트(사유 CHILD_CHEER),
     * 19분 미룸 · 20분 열림 · 21분 열림. 한 분만 수락한 자녀 응원은 수락한 분 쉼에서만 열림. 나들이 포인트 한도 초과 몫 0점.
     */
    it('[B-3] 이미 처리한 사건이면 건너뛰어 같은 쉼이 두 번 와도 포인트 1번만 적립', async () => {
      const restId = `rest_${uuid()}`;
      await api().post(`/outings/${fx.outingInProgress}/rests`).set(bearer(fx.tokenWeak)).send(restBody(restId)).expect(202);
      await worker.outboxRelayOnce();
      await worker.innerEventConsumerOnce();
      const once = await db.count('point_entry', { outing_id: fx.outingInProgress, reason: 'CHILD_CHEER' });

      // 같은 사건 다시 전달(최소 한 번 전달)
      await worker.outboxRelayOnce();
      await worker.innerEventConsumerOnce();
      expect(await db.count('point_entry', { outing_id: fx.outingInProgress, reason: 'CHILD_CHEER' })).toBe(once);
    });

    it('[B-4] 처음 처리하면 응원 열림 + 포인트 적립 + 처리 완료 기록을 한 트랜잭션으로 저장', async () => {
      // 선행: 수락한 자녀의 대기 응원 1개, 직전 열림 시각이 20분 이전
      await db.seed('cheer', { outing_id: fx.outingInProgress, to_person_id: fx.personWeak, status: 'PENDING' });
      const restId = `rest_${uuid()}`;
      await api().post(`/outings/${fx.outingInProgress}/rests`).set(bearer(fx.tokenWeak))
        .send(restBody(restId, '2026-12-12T04:00:00Z')).expect(202);
      await worker.outboxRelayOnce();
      await worker.innerEventConsumerOnce();

      expect((await db.one('cheer', { rest_id: restId }))?.status).toBe('OPENED');
      const ledger = await db.one('point_entry', { outing_id: fx.outingInProgress, ref_rest_id: restId });
      expect(ledger?.reason).toBe('CHILD_CHEER');
      expect(await db.count('processed_event', { consumer: 'RestStartedHandler' })).toBeGreaterThanOrEqual(1);
    });
  });

  describe('3. 쉬는 화면에서 열린 응원 보기', () => {
    it('[S] 열린 응원이 있으면 200 RestCheerResponse(rest_id, cheer{sender_title, message, points}) 반환', async () => {
      const restId = `rest_${uuid()}`;
      await db.seed('cheer', { outing_id: fx.outingInProgress, rest_id: restId, to_person_id: fx.personWeak, status: 'OPENED' });
      const res = await api()
        .get(`/outings/${fx.outingInProgress}/rests/${restId}/cheers`)
        .set(bearer(fx.tokenWeak))
        .expect(200);
      expectProps(res.body, ['rest_id', 'cheer']);
      expectProps(res.body.cheer, ['sender_title', 'message']);
      expect(typeof res.body.cheer.sender_title).toBe('string');
    });

    it('[S] 열린 응원이 없으면 200 빈 값(cheer 없음 또는 null)과 안내 message 반환', async () => {
      const res = await api()
        .get(`/outings/${fx.outingInProgress}/rests/rest_${uuid()}/cheers`)
        .set(bearer(fx.tokenWeak))
        .expect(200);
      expect(res.body).toHaveProperty('rest_id');
      expect(res.body.cheer ?? null).toBeNull();
    });
  });
});

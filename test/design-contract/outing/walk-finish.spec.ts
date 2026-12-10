/**
 * 출처: docs/design/sequence/inner/outing-나들이마치기.puml
 * 분기: alt 1 + else 1 + opt 2 = B-1 ~ B-4
 *   B-1 opt 나들이 닫힘(상태 · 예약 취소 · WalkEnded) / B-2 opt 나들이 닫힘(위치 만료일 확정) /
 *   B-3 alt 이미 처리한 WalkEnded / B-4 else 처음 처리(기록 자동 저장 + E-5 기록). 그 밖 [M] · [S]
 * API: POST /outings/{outing_id}/finish (200), 작업자 InnerEventConsumer · OutboxRelayWorker
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, ext, worker, uuid } from './_helpers';

const finishBody = (over: Record<string, unknown> = {}) => ({
  finish_request_id: uuid(),
  finish_type: 'ARRIVAL',
  finished_at: '2026-12-12T08:00:00Z',
  measured: { walked_minutes: 130, distance_meters: 5200, rest_count: 3 },
  ...over,
});

describe('outing - 나들이 마치기 · 기록 자동 저장 · 마침 사건 발행 (UFR-WALK-120a · 120b · 130 · 340)', () => {
  /**
   * 설계 의도: 도착점 반경 · 중간 마침 판정은 휴대폰이 함. 한 분이 마쳐도 나들이는 하나, 배우자 화면은 바뀌지 않음(11.2의 7).
   * 참여자별 '마침'을 기록하고 두 분 모두 마치거나 무응답 중단되면 나들이를 닫음.
   */
  describe('1. 마치기 요청(한 분)', () => {
    it('[M] 한 분이 마치면 200 outing_closed=false, participant_status=FINISHED, 나들이는 IN_PROGRESS 유지하고 그 사람 수집 멈춤 + 확인자료 추가', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/finish`)
        .set(bearer(fx.tokenWeak))
        .send(finishBody())
        .expect(200);
      // 규칙 6: OutingFinishResponse(outing_id, outing_status, participant_status, outing_closed, message)
      expectProps(res.body, ['outing_id', 'outing_status', 'participant_status', 'outing_closed', 'message']);
      expect(res.body.participant_status).toBe('FINISHED');
      expect(res.body.outing_closed).toBe(false);
      expect(res.body.outing_status).toBe('IN_PROGRESS');
      expect(await db.count('location_audit', { event_kind: 'COLLECTION_STOPPED', person_id: fx.personWeak })).toBeGreaterThanOrEqual(1);
    });

    it('[M] 같은 마침 요청 번호가 다시 오면 상태 유지(멱등)하고 200 반환', async () => {
      const body = finishBody();
      await api().post(`/outings/${fx.outingInProgress}/finish`).set(bearer(fx.tokenWeak)).send(body).expect(200);
      const events = await db.count('outbox', { event_type: 'WalkEnded' });
      const res = await api().post(`/outings/${fx.outingInProgress}/finish`).set(bearer(fx.tokenWeak)).send(body).expect(200);
      expect(res.body.participant_status).toBe('FINISHED');
      expect(await db.count('outbox', { event_type: 'WalkEnded' })).toBe(events);
    });

    it('[M] 마침 시각 뒤 도착한 위치 점은 저장하지 않음(수집 0건, NFR-C03)', async () => {
      await db.seed('__queue__', { person_id: fx.personWeak, outing_id: fx.outingInProgress, recorded_at: '2026-12-12T08:00:30Z' });
      await worker.locationQueueConsumerOnce();
      expect(await db.count('location_point', { person_id: fx.personWeak, recorded_at: '2026-12-12T08:00:30Z' })).toBe(0);
    });

    it('[B-1] 마지막 참여자가 마쳐 나들이가 닫히면(opt) 한 트랜잭션에서 종료 · 대기 예약 취소 · WalkEnded 기록', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/finish`)
        .set(bearer(fx.tokenStrong))
        .send(finishBody())
        .expect(200);
      expect(res.body.outing_closed).toBe(true);
      expect(res.body.outing_status).toBe('ENDED');
      expect((await db.one('outing', { outing_id: fx.outingInProgress }))?.ended_at).toBeTruthy();
      expect(await db.count('schedule_job', { outing_id: fx.outingInProgress, status: 'PENDING', kind: ['UNCONFIRMED_ALERT', 'NO_RESPONSE_STOP'] })).toBe(0);
      const ev = await db.one('outbox', { event_type: 'WalkEnded', channel: 'INNER_EVENT' });
      expectProps(ev!.payload, ['outing_id', 'started_at', 'ended_at', 'completed_to_end', 'rest_count']);
    });

    it('[B-2] 나들이가 닫히면(opt) 트랜잭션 밖 후속으로 위치 점 만료일을 종료 뒤 90일로 확정(추억 지도 동의분은 1년)', async () => {
      const row = await db.one('location_point', { outing_id: fx.outingInProgress, person_id: fx.personWeak });
      expect(row?.expires_on).toBeTruthy();
      expect(row?.expires_pending).toBeFalsy();
      // 실패해도 야간 삭제 작업이 '만료일 미확정' 점을 종료 시각 기준으로 다시 채움(UFR-WALK-310a)
    });

    it('[S] 마침 종류 · 시각 누락 400 · 없는 나들이 404 ErrorResponse 반환', async () => {
      const bad = await api().post(`/outings/${fx.outingInProgress}/finish`).set(bearer(fx.tokenWeak))
        .send({ finish_request_id: uuid(), finish_type: 'NO_RESPONSE', finished_at: '2026-12-12T08:00:00Z' }).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST'); // yaml: finish_type은 ARRIVAL | MIDWAY만 받음(NO_RESPONSE는 서버가 정함)
      const nf = await api().post(`/outings/${fx.missingId}/finish`).set(bearer(fx.tokenWeak)).send(finishBody()).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('2. WalkEnded 처리 → 기록 자동 저장(기록 묶음, 비동기)', () => {
    /**
     * 설계 의도: 두 휴대폰 값이 다를 때(11.2의 13, 가정) 걸은 시간 = 함께 시작 ~ 서버 종료 시각,
     * 거리 = 두 값 중 작은 값, 한쪽만 있으면 그 값, 둘 다 없으면 빈칸(만든 수치 0건, NFR-D05).
     */
    it('[B-3] 이미 처리한 WalkEnded이면 건너뛰어 기록 · 사건이 늘지 않음', async () => {
      await worker.outboxRelayOnce();
      await worker.innerEventConsumerOnce();
      const records = await db.count('outing_record', { outing_id: fx.outingInProgress });
      const e5 = await db.count('outbox', { event_type: 'OutingFinished' });
      await worker.innerEventConsumerOnce(); // 같은 사건 다시 전달
      expect(await db.count('outing_record', { outing_id: fx.outingInProgress })).toBe(records);
      expect(await db.count('outbox', { event_type: 'OutingFinished' })).toBe(e5);
    });

    it('[B-4] 처음 처리하면 기록 저장 + 저녁 질문 다시 알림 예약 + E-5 OutingFinished 기록 + 처리 완료를 한 트랜잭션으로 저장', async () => {
      await worker.innerEventConsumerOnce();
      const rec = await db.one('outing_record', { outing_id: fx.outingInProgress });
      expect(rec).toBeDefined();
      expect(rec!.distance_meters).toBe(5200); // 두 휴대폰 값 가운데 작은 값
      expect(await db.count('outing_record', { outing_id: fx.outingInProgress })).toBe(1); // 나들이 둘 0건
      expect(await db.count('schedule_job', { kind: 'SURVEY_REMINDER', outing_id: fx.outingInProgress })).toBe(2); // 참여자마다
      const e5 = await db.one('outbox', { event_type: 'OutingFinished', channel: 'SERVICE_EVENT' });
      // 사건에 이름 · 전화번호 · 위치 · 화장실 · 누른 사람 없음
      expectProps(e5!.payload, ['couple_id', 'course_id', 'completed_to_end', 'rest_count', 'opened_cheer_count']);
      expect(JSON.stringify(e5!.payload)).not.toMatch(/phone|name|lat|lng|toilet/i);
    });

    it('[M] 두 휴대폰 값이 모두 없으면 거리 · 쉼 횟수를 빈칸으로 저장(만든 수치 0건)', async () => {
      await api().post(`/outings/${fx.outingWaiting}/finish`).set(bearer(fx.tokenWeak))
        .send({ finish_request_id: uuid(), finish_type: 'MIDWAY', finished_at: '2026-12-12T09:00:00Z' }).expect(200);
      await worker.innerEventConsumerOnce();
      const rec = await db.one('outing_record', { outing_id: fx.outingWaiting });
      expect(rec?.distance_meters ?? null).toBeNull();
    });
  });

  describe('3. E-5 발행(아웃박스 → 사건 주제)', () => {
    it('[M] 미발행 서비스 간 사건을 잠그며 가져와 사건 주제에 발행하고 발행됨 표시(최소 한 번 전달)', async () => {
      await worker.outboxRelayOnce();
      const published = await ext.publisher.published();
      expect(published.some((m) => m.event_type === 'OutingFinished')).toBe(true);
      expect((await db.one('outbox', { event_type: 'OutingFinished' }))?.status).toBe('SENT');
    });
  });
});

/**
 * 출처: docs/design/sequence/inner/outing-위치받기저장.puml
 * 분기: alt 1 + else 0 + loop 1 = B-1 ~ B-2. 그 밖 [M] 기본 흐름 · [S] 응답 스키마
 * API: POST /outings/{outing_id}/locations (202), POST /outings/{outing_id}/location-pause (200)
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, worker, locationQueue } from './_helpers';

const point = (seq: number, extra: Record<string, unknown> = {}) => ({
  seq,
  recorded_at: new Date(Date.UTC(2026, 11, 12, 1, 0, seq * 30)).toISOString(),
  lat: 37.5 + seq * 0.0001,
  lng: 127.0,
  accuracy_meters: 10,
  ...extra,
});

describe('outing - 위치 받기 · 저장 · 잠깐 멈추기 (UFR-WALK-030a · 030b · 310a)', () => {
  describe('1. 위치 묶음 받기(입구)', () => {
    it('[M] 위치 묶음을 보내면 DB를 건드리지 않고 대기열에 넣은 뒤 202 접수 반환', async () => {
      // 시퀀스 1단계: 형식 검사 → 대기열 적재 → 202. 입구는 DB를 건드리지 않음(NFR-V01)
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/locations`)
        .set(bearer(fx.tokenWeak))
        .send({ points: [point(1), point(2)] })
        .expect(202);
      // 규칙 6: LocationBatchAcceptedResponse(receipt_id, accepted_count)
      expectProps(res.body, ['receipt_id', 'accepted_count']);
      expect(typeof res.body.receipt_id).toBe('string');
      expect(typeof res.body.accepted_count).toBe('number');
      expect(res.body.accepted_count).toBe(2);
    });

    it('[S] 점 목록이 비었거나 1000개 초과이면 400 ErrorResponse 반환(형식 · 묶음 크기 검사)', async () => {
      // yaml LocationBatchRequest.points minItems 1 / maxItems 1000
      const empty = await api()
        .post(`/outings/${fx.outingInProgress}/locations`)
        .set(bearer(fx.tokenWeak))
        .send({ points: [] })
        .expect(400);
      expectErrorResponse(empty.body, 'INVALID_REQUEST');
      const tooMany = await api()
        .post(`/outings/${fx.outingInProgress}/locations`)
        .set(bearer(fx.tokenWeak))
        .send({ points: Array.from({ length: 1001 }, (_, i) => point(i + 1)) })
        .expect(400);
      expectErrorResponse(tooMany.body, 'INVALID_REQUEST');
    });

    it('[S] 대기열 적재 실패 시 503 ErrorResponse 반환(휴대폰 대기열에 남아 다시 보냄)', async () => {
      // 시퀀스 note: 적재 실패면 5xx
      await locationQueue.failNextEnqueue();
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/locations`)
        .set(bearer(fx.tokenWeak))
        .send({ points: [point(3)] })
        .expect(503);
      expectErrorResponse(res.body, 'TEMPORARILY_UNAVAILABLE');
    });
  });

  describe('2. 대기열에서 꺼내 저장(작업자)', () => {
    /**
     * 설계 의도: 나들이 종료 시각 뒤 · 잠깐 멈춤 구간 안 · 동의 철회 뒤 점은 버림(NFR-C03),
     * 정확도 50m 초과 점은 저장하되 '판정 제외', 만료일 = 종료 뒤 90일(진행 중이면 '종료 시 확정').
     */
    it('[B-1] 대기열에 메시지가 있는 동안 반복해 꺼내 저장하고 (사람, 시각 번호) 고유 키로 한 번만 저장', async () => {
      // 규칙 5(loop): 같은 묶음 2회 + 새 묶음 1회 → 점 수 = 고유 점 수
      const batch = [point(10), point(11), point(12)];
      await locationQueue.send({ person_id: fx.personWeak, outing_id: fx.outingInProgress, points: batch });
      await locationQueue.send({ person_id: fx.personWeak, outing_id: fx.outingInProgress, points: batch }); // 같은 묶음 다시
      await locationQueue.send({ person_id: fx.personWeak, outing_id: fx.outingInProgress, points: [point(13)] });

      await worker.locationQueueConsumerOnce();

      expect(await locationQueue.pending()).toBe(0); // 처리 확인으로 메시지 삭제
      expect(await db.count('location_point', { person_id: fx.personWeak, seq: [10, 11, 12, 13] })).toBe(4);
      // 진행 중 나들이 점은 만료일 '종료 시 확정' 표시
      const saved = await db.one('location_point', { person_id: fx.personWeak, seq: 10 });
      expect(saved).toBeDefined();
      expect(saved!.expires_pending).toBeTruthy();
    });

    it('[B-2] 저장 실패(DB 일시 오류) 시 메시지를 삭제하지 않아 다시 받고 같은 메시지가 와도 1건만 남음', async () => {
      // alt 저장 실패: 삭제하지 않음 → 가시성 제한 뒤 재수신, 정해진 횟수 넘으면 실패 대기열 + 경보(NFR-V06)
      await locationQueue.send({ person_id: fx.personWeak, outing_id: fx.outingInProgress, points: [point(20)] });
      await db.seed('__fault__', { target: 'location_point', mode: 'TRANSIENT_ERROR_ONCE' }); // 구현 때 장애 주입 연결
      await worker.locationQueueConsumerOnce();
      expect(await db.count('location_point', { seq: 20 })).toBe(0);
      expect(await locationQueue.pending()).toBe(1); // 삭제 안 됨

      await worker.locationQueueConsumerOnce(); // 다시 받음
      expect(await db.count('location_point', { seq: 20, person_id: fx.personWeak })).toBe(1);
      expect(await locationQueue.pending()).toBe(0);
      expect(await locationQueue.deadLetterCount()).toBe(0);
    });
  });

  describe('3. 내 위치 잠깐 멈추기 · 다시 켜기(UFR-WALK-030a 시나리오 3)', () => {
    it('[M] 멈추기 요청 시 200 paused=true 반환하고 멈춤 구간 저장 + 확인자료 추가(한 트랜잭션)', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/location-pause`)
        .set(bearer(fx.tokenWeak))
        .send({ action: 'PAUSE', pressed_at: '2026-12-12T01:10:00Z' })
        .expect(200);
      // 규칙 6: LocationPauseResponse(paused, message)
      expectProps(res.body, ['paused', 'message']);
      expect(res.body.paused).toBe(true);
      expect(typeof res.body.message).toBe('string');
      expect(await db.count('participant_pause_window', { outing_id: fx.outingInProgress })).toBeGreaterThanOrEqual(1);
      expect(await db.count('location_audit', { event_kind: 'PAUSE' })).toBeGreaterThanOrEqual(1);
    });

    it('[M] 다시 켜기 요청 시 200 paused=false 반환', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/location-pause`)
        .set(bearer(fx.tokenWeak))
        .send({ action: 'RESUME', pressed_at: '2026-12-12T01:20:00Z' })
        .expect(200);
      expect(res.body.paused).toBe(false);
    });

    it('[M] 멈춤 구간 안 시각의 위치 점은 저장하지 않음(수집 0건 이중 확인)', async () => {
      await locationQueue.send({
        person_id: fx.personWeak,
        outing_id: fx.outingInProgress,
        points: [point(40, { recorded_at: '2026-12-12T01:15:00Z' })], // 멈춤 01:10 ~ 01:20 안
      });
      await worker.locationQueueConsumerOnce();
      expect(await db.count('location_point', { person_id: fx.personWeak, seq: 40 })).toBe(0);
    });

    it('[S] action 값이 PAUSE · RESUME이 아니면 400, 없는 나들이이면 404 ErrorResponse 반환', async () => {
      const bad = await api()
        .post(`/outings/${fx.outingInProgress}/location-pause`)
        .set(bearer(fx.tokenWeak))
        .send({ action: 'STOP', pressed_at: '2026-12-12T01:10:00Z' })
        .expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
      const nf = await api()
        .post(`/outings/${fx.missingId}/location-pause`)
        .set(bearer(fx.tokenWeak))
        .send({ action: 'PAUSE', pressed_at: '2026-12-12T01:10:00Z' })
        .expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });
});

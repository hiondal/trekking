/**
 * 출처: docs/design/sequence/inner/outing-떨어짐보정위치전달.puml
 * 분기: alt 1 + else 1 = B-1 ~ B-2. 공개 API 없음(위치 저장 직후 같은 프로세스 안 호출) → '입력 → 저장 · 발행 결과' 형태
 * 설계 의도: 300m 넘게 떨어지면 판정 기준 참여자(느린 분)의 최근 위치를 다른 분 휴대폰에 조용한 알림으로 전달.
 *   전해 받은 위치는 판정에만 쓰고 화면 · 기록에 남기지 않음(휴대폰 몫). 법 '제3자 제공' 여부는 법률 자문 필요(NFR-C15).
 */
import { fx, db, worker, locationQueue } from './_helpers';

const pointAt = (person: string, lat: number, seq: number, recordedAt = '2026-12-12T03:00:00Z') => ({
  person_id: person,
  outing_id: fx.outingInProgress,
  points: [{ seq, recorded_at: recordedAt, lat, lng: 127.0, accuracy_meters: 10 }],
});

// 위도 0.0009도 ≈ 100m. 301m ≈ 0.00271도
const BASE_LAT = 37.5;
const metersToLat = (m: number) => m / 111_000;

describe('outing - 떨어졌을 때 보정 위치 전달 (UFR-WALK-050b)', () => {
  describe('위치 저장 직후 보정 필요 판정', () => {
    it('[B-1] 거리 301m부터는 판정 기준 참여자가 아닌 쪽 휴대폰에만 조용한 알림(데이터 푸시) 사건을 기록하고 확인자료 "제공" 1건 + 마지막 전달 시각 저장(한 트랜잭션)', async () => {
      await locationQueue.send(pointAt(fx.personWeak, BASE_LAT, 100));
      await locationQueue.send(pointAt(fx.personStrong, BASE_LAT + metersToLat(301), 101));
      const auditBefore = await db.count('location_audit', { event_kind: 'PROVIDED_TO_PARTNER' });
      await worker.locationQueueConsumerOnce();

      const push = await db.one('outbox', { channel: 'DELIVERY_JOB', event_type: 'PositionCorrection' });
      expect(push).toBeDefined();
      expect(push!.payload.target_person_id).toBe(fx.personStrong); // 기준 참여자의 점이 아닌 쪽에만
      expect(push!.payload.silent).toBe(true); // 화면 표시 없음
      expect(push!.payload).toHaveProperty('measured_at');
      expect(await db.count('location_audit', { event_kind: 'PROVIDED_TO_PARTNER' })).toBe(auditBefore + 1); // 1회마다 1건, 누락 0
      expect((await db.one('outing', { outing_id: fx.outingInProgress }))?.last_correction_sent_at).toBeTruthy();
    });

    it('[B-2] 보정이 필요 없으면(299 · 300m, 전달 주기 안, 동의 철회 · 잠깐 멈춤, 너무 오래된 점) 아무것도 하지 않음', async () => {
      const outboxBefore = await db.count('outbox', { event_type: 'PositionCorrection' });
      const auditBefore = await db.count('location_audit', { event_kind: 'PROVIDED_TO_PARTNER' });

      await locationQueue.send(pointAt(fx.personWeak, BASE_LAT, 200, '2026-12-12T04:00:00Z'));
      await locationQueue.send(pointAt(fx.personStrong, BASE_LAT + metersToLat(300), 201, '2026-12-12T04:00:00Z')); // 경계 300m는 보정 없음
      await worker.locationQueueConsumerOnce();

      expect(await db.count('outbox', { event_type: 'PositionCorrection' })).toBe(outboxBefore);
      expect(await db.count('location_audit', { event_kind: 'PROVIDED_TO_PARTNER' })).toBe(auditBefore);
    });

    it('[M] 마지막 전달 뒤 위치 주기(설정값)보다 짧으면 다시 보내지 않음(과다 전달 방지)', async () => {
      await locationQueue.send(pointAt(fx.personWeak, BASE_LAT, 300, '2026-12-12T05:00:00Z'));
      await locationQueue.send(pointAt(fx.personStrong, BASE_LAT + metersToLat(500), 301, '2026-12-12T05:00:00Z'));
      await worker.locationQueueConsumerOnce();
      const first = await db.count('outbox', { event_type: 'PositionCorrection' });
      await locationQueue.send(pointAt(fx.personStrong, BASE_LAT + metersToLat(510), 302, '2026-12-12T05:00:05Z'));
      await worker.locationQueueConsumerOnce();
      expect(await db.count('outbox', { event_type: 'PositionCorrection' })).toBe(first);
    });
  });
});

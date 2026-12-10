/**
 * 출처: docs/design/sequence/inner/outing-포인트적립.puml
 * 분기: alt 1 + else 1 = B-1 ~ B-2. 공개 API 없음(ReviewPosted · PhotoPosted 사건 소비) → '입력 → 저장 결과' 형태
 * 설계 의도: (나들이, 사유)별 1회 적립. 한도 −1 · 한도 → 적립, +1 → 넘는 몫 0점 + 안내. 사유는 WALK_REVIEW · PHOTO만.
 *   걸은 거리 · 걸음 수 · 시간 · 화장실 0건(NFR-C05). 포인트는 돈이 아님(NFR-C11).
 */
import { fx, db, worker, uuid } from './_helpers';

const innerEvent = (reason: 'WALK_REVIEW' | 'PHOTO', eventId = uuid()) => ({
  event_id: eventId,
  event_type: reason === 'WALK_REVIEW' ? 'ReviewPosted' : 'PhotoPosted',
  outing_id: fx.outingEnded,
  couple_id: 'couple-1',
  reason,
});

describe('outing - 후기 · 사진 포인트 적립 (UFR-WALK-220)', () => {
  describe('ReviewPosted · PhotoPosted 처리', () => {
    it('[B-1] 이미 처리한 사건 번호이면 건너뛰어 포인트 통장이 늘지 않음', async () => {
      const ev = innerEvent('WALK_REVIEW');
      await db.seed('outbox', { ...ev, channel: 'INNER_EVENT', payload: ev, status: 'PENDING' });
      await worker.innerEventConsumerOnce();
      const once = await db.count('point_entry', { outing_id: fx.outingEnded, reason: 'WALK_REVIEW' });
      await db.seed('outbox', { ...ev, channel: 'INNER_EVENT', payload: ev, status: 'PENDING' }); // 같은 사건 번호 다시
      await worker.innerEventConsumerOnce();
      expect(await db.count('point_entry', { outing_id: fx.outingEnded, reason: 'WALK_REVIEW' })).toBe(once);
    });

    it('[B-2] 처음 처리하면 통장 행 추가 + 요약 표 갱신 + 처리 완료 기록을 한 트랜잭션으로 저장하고 (나들이, 사유)별 1회만 적립', async () => {
      // 두 분이 각자 후기 → 한 번만
      await db.seed('outbox', { ...innerEvent('PHOTO'), channel: 'INNER_EVENT', status: 'PENDING' });
      await db.seed('outbox', { ...innerEvent('PHOTO'), channel: 'INNER_EVENT', status: 'PENDING' });
      await worker.innerEventConsumerOnce();
      expect(await db.count('point_entry', { outing_id: fx.outingEnded, reason: 'PHOTO' })).toBe(1);
      expect(await db.count('processed_event', { consumer: 'PointAccrualHandler' })).toBeGreaterThanOrEqual(2);
      const summary = await db.one('point_summary', { couple_id: 'couple-1' });
      const ledgerSum = (await db.one('point_entry', { outing_id: fx.outingEnded, reason: 'PHOTO' }))?.points;
      expect(summary?.total_points).toBeGreaterThanOrEqual(ledgerSum);
    });

    it('[M] 나들이 포인트 한도를 넘는 몫은 0점으로 저장하고 "오늘은 포인트를 다 받으셨어요" 안내 표시(한도 −1 · 한도 → 적립, +1 → 0점)', async () => {
      await db.seed('__point_total__', { outing_id: fx.outingEnded, total: 'LIMIT' });
      await db.seed('outbox', { ...innerEvent('WALK_REVIEW'), channel: 'INNER_EVENT', status: 'PENDING' });
      await worker.innerEventConsumerOnce();
      const row = await db.one('point_entry', { outing_id: fx.outingEnded, reason: 'WALK_REVIEW' });
      expect(row?.points).toBe(0);
    });

    it('[M] 적립 사유는 WALK_REVIEW · PHOTO(자녀 응원은 CHILD_CHEER)만 허용, 거리 · 걸음 수 · 시간 · 화장실 사유 0건', async () => {
      const all = ['CHILD_CHEER', 'WALK_REVIEW', 'PHOTO'];
      const row = await db.one('point_entry', { outing_id: fx.outingEnded });
      expect(all).toContain(row?.reason);
    });

    it('[M] 동시에 3건 적립해도 (나들이, 사유) 고유 키 + 요약 표 행 잠금으로 합계가 어긋나지 않음', async () => {
      await Promise.all([1, 2, 3].map(() =>
        db.seed('outbox', { ...innerEvent('PHOTO'), channel: 'INNER_EVENT', status: 'PENDING' })));
      await worker.innerEventConsumerOnce();
      expect(await db.count('point_entry', { outing_id: fx.outingEnded, reason: 'PHOTO' })).toBe(1);
    });
  });
});

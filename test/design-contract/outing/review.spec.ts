/**
 * 출처: docs/design/sequence/inner/outing-후기남기기.puml
 * 분기: alt 1 + else 2 = B-1 ~ B-3 (B-1 검증 실패 / B-2 처음 등록 / B-3 고치기)
 * API: PUT /outings/{outing_id}/reviews/me (201 · 200 · 400 · 404)
 * 설계 의도: 한 줄이 있어야 후기, 별점은 선택(1 ~ 5). 한 사람 후기 1개(두 번째는 고치기). 금지어 검사는 하지 않음.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, uuid } from './_helpers';

describe('outing - 서로에게 쓰는 한줄 후기 · 별점 남기기 (UFR-WALK-190 · 200)', () => {
  describe('후기 남기기 · 고치기', () => {
    it('[B-1] 검증 실패(한 줄 없음)이면 400, 내 나들이가 아니면 404 ErrorResponse 반환', async () => {
      const noText = await api().put(`/outings/${fx.outingEnded}/reviews/me`).set(bearer(fx.tokenWeak))
        .send({ request_id: uuid(), message: '' }).expect(400);
      expectErrorResponse(noText.body, 'INVALID_REQUEST');
      const notMine = await api().put(`/outings/${fx.outingOtherCouple}/reviews/me`).set(bearer(fx.tokenWeak))
        .send({ request_id: uuid(), message: '오늘 고마워요' }).expect(404);
      expectErrorResponse(notMine.body, 'OUTING_NOT_FOUND');
      // 별점 6 이상 입력 불가(yaml rating 1 ~ 5)
      const bigRating = await api().put(`/outings/${fx.outingEnded}/reviews/me`).set(bearer(fx.tokenWeak))
        .send({ request_id: uuid(), message: '좋았어요', rating: 6 }).expect(400);
      expectErrorResponse(bigRating.body, 'INVALID_REQUEST');
    });

    it('[B-2] 처음 등록이면 201 created=true 반환하고 후기 행 + ReviewPosted 사건을 한 트랜잭션으로 저장', async () => {
      const res = await api().put(`/outings/${fx.outingEnded}/reviews/me`).set(bearer(fx.tokenWeak))
        .send({ request_id: uuid(), message: '함께 걸어서 좋았어요', rating: 5 }).expect(201);
      // 규칙 6: ReviewUpsertResponse(review_id, outing_id, created, message)
      expectProps(res.body, ['review_id', 'outing_id', 'created', 'message']);
      expect(res.body.created).toBe(true);
      expect(res.body.outing_id).toBe(fx.outingEnded);
      expect(await db.count('outing_review', { outing_id: fx.outingEnded, writer_person_id: fx.personWeak })).toBe(1);
      const ev = await db.one('outbox', { event_type: 'ReviewPosted', channel: 'INNER_EVENT' });
      expect(ev?.payload.reason).toBe('WALK_REVIEW');
    });

    it('[B-3] 이미 내 후기가 있으면 200 created=false로 고치고 포인트 사건을 다시 내지 않음', async () => {
      const events = await db.count('outbox', { event_type: 'ReviewPosted' });
      const res = await api().put(`/outings/${fx.outingEnded}/reviews/me`).set(bearer(fx.tokenWeak))
        .send({ request_id: uuid(), message: '고쳐 쓴 한 줄' }).expect(200);
      expect(res.body.created).toBe(false);
      expect(await db.count('outing_review', { outing_id: fx.outingEnded, writer_person_id: fx.personWeak })).toBe(1);
      expect(await db.count('outbox', { event_type: 'ReviewPosted' })).toBe(events);
    });

    it('[M] 두 휴대폰에서 동시에 써도 각자 1개씩 저장(받는 사람 = 배우자)', async () => {
      await Promise.all([
        api().put(`/outings/${fx.outingEnded}/reviews/me`).set(bearer(fx.tokenWeak)).send({ request_id: uuid(), message: 'A' }),
        api().put(`/outings/${fx.outingEnded}/reviews/me`).set(bearer(fx.tokenStrong)).send({ request_id: uuid(), message: 'B' }),
      ]);
      expect(await db.count('outing_review', { outing_id: fx.outingEnded })).toBe(2);
    });
  });
});

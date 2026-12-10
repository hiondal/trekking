/**
 * 출처: docs/design/sequence/inner/outing-세가지질문답하기.puml
 * 분기: alt 0 + else 0 + opt 1 + loop 1 = B-1 ~ B-2 (B-1 loop 예약마다 / B-2 opt 답 없음일 때만 푸시). 그 밖 [M] · [S]
 * API: POST /outings/{outing_id}/survey-answers (201), 작업자 ScheduleWorker(저녁 다시 알림)
 * 설계 의도: 두 분 각자 따로 답함, [건너뛰기] 가능(포인트 없음 · 불이익 0건). 답은 배우자 · 자녀 화면에 보이지 않음(NFR-C16):
 *   답 조회 창구가 없어야 함. 측정 사건에는 이름 · 전화번호 없이 가명 번호만(NFR-COMM-080b).
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, worker } from './_helpers';

describe('outing - 나들이 뒤 세 가지 질문 답하기 · 저녁 다시 알림 (UFR-WALK-230)', () => {
  describe('1. 답하기 · 건너뛰기', () => {
    it('[M] 답하면 201로 답 저장 + 저녁 다시 알림 예약 취소 + 측정 사건(가명 번호만)을 한 트랜잭션으로 기록', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/survey-answers`).set(bearer(fx.tokenWeak))
        .send({ skipped: false, walked_together_to_end: true, held_back: true, held_back_reason: '다리가 아팠어요', satisfaction: 4 })
        .expect(201);
      // 규칙 6: SurveyAnswerResponse(first_answer_kept, message)
      expectProps(res.body, ['first_answer_kept', 'message']);
      expect(res.body.first_answer_kept).toBe(false);
      expect(await db.count('survey_answer', { outing_id: fx.outingEnded, person_id: fx.personWeak })).toBe(1);
      expect((await db.one('schedule_job', { kind: 'SURVEY_REMINDER', person_id: fx.personWeak, outing_id: fx.outingEnded }))?.status).toBe('CANCELLED');
      const metric = await db.one('outbox', { event_type: 'SurveyMeasured' });
      expect(JSON.stringify(metric?.payload)).not.toMatch(/phone|name/i); // 이름 · 전화번호 없음
    });

    it('[M] 같은 사람이 다시 답하면 덮어쓰지 않고 첫 답 유지(201, first_answer_kept=true)', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/survey-answers`).set(bearer(fx.tokenWeak))
        .send({ skipped: false, walked_together_to_end: false, held_back: false, satisfaction: 1 }).expect(201);
      expect(res.body.first_answer_kept).toBe(true);
      expect((await db.one('survey_answer', { outing_id: fx.outingEnded, person_id: fx.personWeak }))?.satisfaction).toBe(4);
    });

    it('[M] 건너뛰기(skipped=true)도 답함으로 보아 저녁 다시 알림을 하지 않음', async () => {
      await api().post(`/outings/${fx.outingEnded}/survey-answers`).set(bearer(fx.tokenStrong)).send({ skipped: true }).expect(201);
      expect((await db.one('schedule_job', { kind: 'SURVEY_REMINDER', person_id: fx.personStrong, outing_id: fx.outingEnded }))?.status).toBe('CANCELLED');
    });

    it('[S] 만족도 1 ~ 5 밖이면 400, ②가 "있었음"이 아닌데 까닭을 보내면 400, 없는 나들이 404 ErrorResponse 반환', async () => {
      const r1 = await api().post(`/outings/${fx.outingEnded}/survey-answers`).set(bearer(fx.tokenWeak))
        .send({ skipped: false, satisfaction: 6 }).expect(400);
      expectErrorResponse(r1.body, 'INVALID_REQUEST');
      const r2 = await api().post(`/outings/${fx.outingEnded}/survey-answers`).set(bearer(fx.tokenWeak))
        .send({ skipped: false, held_back: false, held_back_reason: '까닭' }).expect(400);
      expectErrorResponse(r2.body, 'INVALID_REQUEST');
      const nf = await api().post(`/outings/${fx.missingId}/survey-answers`).set(bearer(fx.tokenWeak)).send({ skipped: true }).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });

    it('[M] 답 조회 창구가 없음(GET survey-answers는 404 또는 405, NFR-C16)', async () => {
      const res = await api().get(`/outings/${fx.outingEnded}/survey-answers`).set(bearer(fx.tokenStrong));
      expect([404, 405]).toContain(res.status);
    });
  });

  describe('2. 저녁 다시 알림(한 번만)', () => {
    it('[B-1] 만기 예약마다 반복해 그 사람 답 여부를 보고 예약을 처리됨으로 바꿈(다음 예약 만들지 않음)', async () => {
      // 규칙 5(loop): 예약 2건(답 없는 사람 1 · 답한 사람 1) → 모두 DONE
      await worker.scheduleWorkerOnce({ now: '2026-12-12T20:00:00Z' });
      expect(await db.count('schedule_job', { kind: 'SURVEY_REMINDER', status: 'PENDING', outing_id: fx.outingEnded })).toBe(0);
      expect(await db.count('schedule_job', { kind: 'SURVEY_REMINDER', status: 'DONE', outing_id: fx.outingEnded })).toBeGreaterThanOrEqual(1);
    });

    it('[B-2] 답이 없는 사람에게만(opt) 질문 다시 알림 푸시 사건을 기록하고 2회째는 없음(0회 · 1회 · 2회째 없음)', async () => {
      const before = await db.count('outbox', { channel: 'DELIVERY_JOB', event_type: 'SurveyReminder' });
      await worker.scheduleWorkerOnce({ now: '2026-12-12T20:00:00Z' });
      const after = await db.count('outbox', { channel: 'DELIVERY_JOB', event_type: 'SurveyReminder' });
      expect(after - before).toBe(1); // 답 없는 1명분만
      await worker.scheduleWorkerOnce({ now: '2026-12-12T21:00:00Z' });
      expect(await db.count('outbox', { channel: 'DELIVERY_JOB', event_type: 'SurveyReminder' })).toBe(after);
    });
  });
});

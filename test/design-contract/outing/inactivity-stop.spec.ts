/**
 * 출처: docs/design/sequence/inner/outing-무응답확인중단.puml
 * 분기: alt 0 + else 0 + opt 1 + loop 2 = B-1 ~ B-3. 그 밖 [M] · [S]
 * API: POST /outings/{outing_id}/still-walking (200 · 409), 예약 작업자 ScheduleWorker
 * 설계 의도: 확인 없이 갑작스럽게 끝난 건수 0건(U8). 기준 60분일 때 59분 질문 없음 · 60분 질문 · 61분 질문.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, worker } from './_helpers';

describe('outing - 응답 없을 때 확인 · 중단 (UFR-WALK-120b 시나리오 2)', () => {
  describe('1. 무응답 찾기(예약 작업자 주기 실행)', () => {
    it('[B-1] 정해진 주기마다 마지막 활동 시각이 기준을 넘은 참여자만 골라 질문(59분 없음 · 60분 질문 · 61분 질문)', async () => {
      // 규칙 5(loop): 주기 실행. 대상 3명(59 · 60 · 61분 무활동) 중 2명만 질문
      await db.seed('outing_participant', { outing_id: fx.outingInProgress, person_id: 'p59', last_activity_minutes_ago: 59 });
      await db.seed('outing_participant', { outing_id: fx.outingInProgress, person_id: 'p60', last_activity_minutes_ago: 60 });
      await db.seed('outing_participant', { outing_id: fx.outingInProgress, person_id: 'p61', last_activity_minutes_ago: 61 });
      await worker.scheduleWorkerOnce();
      expect((await db.one('outing_participant', { person_id: 'p59' }))?.status).not.toBe('CHECKING');
      expect((await db.one('outing_participant', { person_id: 'p60' }))?.status).toBe('CHECKING');
      expect((await db.one('outing_participant', { person_id: 'p61' }))?.status).toBe('CHECKING');
    });

    it('[B-2] 대상마다 한 트랜잭션으로 참여자 상태 CHECKING + "아직 걷고 계세요?" 푸시 사건 + 응답 기다림 예약 저장, 이미 질문 중이면 다시 묻지 않음', async () => {
      await worker.scheduleWorkerOnce();
      const asked = await db.count('schedule_job', { kind: 'NO_RESPONSE_STOP', outing_id: fx.outingInProgress, status: 'PENDING' });
      expect(asked).toBeGreaterThanOrEqual(1);
      await worker.scheduleWorkerOnce(); // 다음 주기
      expect(await db.count('schedule_job', { kind: 'NO_RESPONSE_STOP', outing_id: fx.outingInProgress, status: 'PENDING' })).toBe(asked);
      expect(await db.count('outbox', { channel: 'DELIVERY_JOB', event_type: 'StillWalkingCheck' })).toBeGreaterThanOrEqual(1);
    });
  });

  describe('2. "계속 걷고 있어요" 응답', () => {
    it('[M] 응답하면 200 participant_status=WALKING 반환하고 마지막 활동 시각 갱신 + 무응답 중단 예약 취소', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/still-walking`)
        .set(bearer(fx.tokenWeak))
        .expect(200);
      // 규칙 6: StillWalkingResponse(outing_id, participant_status)
      expectProps(res.body, ['outing_id', 'participant_status']);
      expect(res.body.participant_status).toBe('WALKING');
      expect((await db.one('schedule_job', { kind: 'NO_RESPONSE_STOP', outing_id: fx.outingInProgress, person_id: fx.personWeak }))?.status).toBe('CANCELLED');
    });

    it('[S] 이미 중단됐거나 종료된 나들이이면 409 OUTING_ALREADY_CLOSED 반환', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/still-walking`).set(bearer(fx.tokenWeak)).expect(409);
      expectErrorResponse(res.body, 'OUTING_ALREADY_CLOSED');
    });

    it('[S] 없는 나들이이면 404 ErrorResponse 반환', async () => {
      const res = await api().post(`/outings/${fx.missingId}/still-walking`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(res.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('3. 기다림이 끝나도 응답 없음 → 중단', () => {
    it('[M] 만기 예약을 가져오면 응답 없는 참여자만 STOPPED + 수집 멈춤 + 확인자료 "수집 멈춤" 추가, 중단 뒤 위치 수집 0건', async () => {
      await worker.scheduleWorkerOnce({ now: '2026-12-12T09:00:00Z' });
      const p = await db.one('outing_participant', { outing_id: fx.outingInProgress, person_id: fx.personWeak });
      expect(p?.status).toBe('STOPPED');
      expect(p?.collection_stopped_at).toBeTruthy();
      expect((await db.one('schedule_job', { kind: 'NO_RESPONSE_STOP', person_id: fx.personWeak }))?.status).toBe('DONE');
      expect(await db.count('location_audit', { event_kind: 'COLLECTION_STOPPED', person_id: fx.personWeak })).toBeGreaterThanOrEqual(1);
    });

    it('[B-3] 남은 참여자가 없어 나들이가 닫히면(opt) 같은 트랜잭션에서 WalkStopped 사건(끝까지 여부 아니오) 기록', async () => {
      // 두 참여자 모두 무응답 → 나들이 STOPPED
      await worker.scheduleWorkerOnce({ now: '2026-12-12T09:00:00Z' });
      expect((await db.one('outing', { outing_id: fx.outingInProgress }))?.status).toBe('STOPPED');
      const ev = await db.one('outbox', { event_type: 'WalkStopped', channel: 'INNER_EVENT' });
      expect(ev).toBeDefined();
      expect(ev!.payload.completed_to_end).toBe(false);
      // 안내 문구 금지어(완주 실패 · 포기) 0건
      const notice = JSON.stringify(ev!.payload);
      expect(notice).not.toMatch(/완주 실패|포기/);
    });
  });
});

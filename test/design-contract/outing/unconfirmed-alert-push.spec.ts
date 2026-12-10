/**
 * 출처: docs/design/sequence/inner/outing-미확인재알림.puml
 * 분기: alt 1 + else 1 + opt 1 + loop 4 = B-1 ~ B-7
 *   B-1 loop 5초마다 만기 예약 처리 / B-2 loop 예약마다 / B-3 opt 재알림 필요 /
 *   B-4 loop 푸시 발송 짧은 주기 / B-5 loop 사건마다 / B-6 alt 푸시 접수 성공 / B-7 else 푸시 실패 → 알림 대체
 * API: POST /notifications/{notification_id}/receipt (200), 알림 조회 GET /outings/{outing_id}/notifications(웹 피드 G-2),
 *      작업자 ScheduleWorker · OutboxRelayWorker
 * 설계 의도: 예약 표 · 아웃박스는 DB 표라 재기동해도 사라지지 않음(NFR-V03). 작업자가 여러 개여도 잠그며 가져오고 잠긴 행은 건너뜀.
 *   재알림은 예약 시각 뒤 30초 안(NFR-P04). 4분 59초 확인 → 재알림 없음, 5분 1초 → 재알림.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, ext, worker, uuid } from './_helpers';

const seedAlert = async (status: 'SENT' | 'ACKNOWLEDGED', outingId = fx.outingInProgress) => {
  const alertId = `alt_${uuid()}_REST_SOON`;
  await db.seed('rest_alert', { alert_id: alertId, outing_id: outingId, status });
  await db.seed('schedule_job', { job_id: `job_${alertId}`, kind: 'UNCONFIRMED_ALERT', outing_id: outingId, ref_id: alertId, status: 'PENDING', due_at: 'PAST' });
  return alertId;
};

describe('outing - 5분 미확인 재알림 · 푸시 발송 · 알림 대체 (UFR-WALK-060)', () => {
  describe('1. 만기 예약 가져오기(5초 주기)', () => {
    it('[B-1] 5초 주기마다 예약 시각이 지난 PENDING 예약을 잠그며 가져오고, 두 작업자가 동시에 돌아도 같은 예약을 한 번만 처리', async () => {
      const alertId = await seedAlert('SENT');
      await Promise.all([worker.scheduleWorkerOnce(), worker.scheduleWorkerOnce()]);
      expect((await db.one('schedule_job', { ref_id: alertId }))?.status).toBe('DONE');
      expect(await db.count('outbox', { channel: 'DELIVERY_JOB', event_type: 'RestAlertReminder', ref_id: alertId })).toBe(2 * 1); // 두 휴대폰 1회씩, 중복 알림 0
    });

    it('[B-2] 예약마다 반복해 원래 알림 상태를 조회하고 재알림 필요 여부를 판정(이미 확인 · 나들이 종료 · 중단이면 예약만 닫음)', async () => {
      const acked = await seedAlert('ACKNOWLEDGED');
      const ended = await seedAlert('SENT', fx.outingEnded);
      await worker.scheduleWorkerOnce();
      for (const id of [acked, ended]) {
        expect((await db.one('schedule_job', { ref_id: id }))?.status).toBe('DONE');
        expect(await db.count('outbox', { event_type: 'RestAlertReminder', ref_id: id })).toBe(0);
      }
    });

    it('[B-3] 재알림이 필요하면(opt) 한 트랜잭션에서 예약 처리됨 + 알림 상태 RESENT + 두 휴대폰 재알림 푸시 사건 기록, 같은 알림의 재알림은 1회', async () => {
      const alertId = await seedAlert('SENT');
      await worker.scheduleWorkerOnce();
      expect((await db.one('rest_alert', { alert_id: alertId }))?.status).toBe('RESENT');
      await worker.scheduleWorkerOnce(); // 다음 주기에 다시 만기여도
      expect(await db.count('outbox', { event_type: 'RestAlertReminder', ref_id: alertId })).toBe(2);
    });
  });

  describe('2. 푸시 발송 작업자(아웃박스 중계, 모든 나들이 푸시 공통)', () => {
    it('[B-4] 짧은 주기마다 보내지 않은 푸시 사건을 잠그며 가져옴(PENDING → SENT)', async () => {
      await db.seed('outbox', { event_id: uuid(), channel: 'DELIVERY_JOB', event_type: 'RestAlert', status: 'PENDING' });
      await worker.outboxRelayOnce();
      expect(await db.count('outbox', { channel: 'DELIVERY_JOB', status: 'PENDING', event_type: 'RestAlert' })).toBe(0);
    });

    it('[B-5] 사건마다 반복해 기기 알림 주소 · 문구 키 · 높은 중요도 · 알림 번호를 실어 푸시 어댑터로 보냄', async () => {
      await db.seed('outbox', { event_id: uuid(), channel: 'DELIVERY_JOB', event_type: 'RestAlert', status: 'PENDING' });
      await db.seed('outbox', { event_id: uuid(), channel: 'DELIVERY_JOB', event_type: 'RestAlert', status: 'PENDING' });
      await worker.outboxRelayOnce();
      const sent = await ext.push.sent();
      expect(sent.length).toBeGreaterThanOrEqual(2);
      for (const m of sent) expectProps(m, ['device_token', 'message_key', 'priority', 'notification_id']);
      expect(sent[0].priority).toBe('HIGH');
    });

    it('[B-6] 푸시 업체 접수가 성공하면 사건을 "보냄"(SENT)으로 표시', async () => {
      const id = uuid();
      await db.seed('outbox', { event_id: id, channel: 'DELIVERY_JOB', event_type: 'RestAlert', status: 'PENDING' });
      await worker.outboxRelayOnce();
      expect((await db.one('outbox', { event_id: id }))?.status).toBe('SENT');
    });

    it('[B-7] 푸시가 실패하면(기기 꺼짐 · 주소 만료 · 제한 시간 · 차단기 열림) 원래 사건 FAILED + 대체 푸시 사건을 한 트랜잭션으로 기록', async () => {
      const id = uuid();
      await ext.push.failNext('DEVICE_OFF', 'device-weak');
      await db.seed('outbox', { event_id: id, channel: 'DELIVERY_JOB', event_type: 'RestAlert', status: 'PENDING', target_person_id: fx.personWeak });
      await worker.outboxRelayOnce();
      expect((await db.one('outbox', { event_id: id }))?.status).toBe('FAILED');
      // 받을 휴대폰이 꺼졌으면 켜진 다른 휴대폰으로 바로 다시 보냄. 약한 쪽이 꺼졌으면 센 쪽에 "상대 휴대폰을 확인할 수 없어요"
      const alt = await db.one('outbox', { channel: 'DELIVERY_JOB', event_type: 'PushFallback' });
      expect(alt).toBeDefined();
      expect(alt!.payload.target_person_id).toBe(fx.personStrong);
      expect(alt!.payload.message_key).toBe('PARTNER_DEVICE_UNREACHABLE');
    });
  });

  describe("3. '받았어요' 신호(휴대폰 → 서버, 감시용)", () => {
    it('[S] POST /notifications/{id}/receipt 200 recorded=true 반환하고 알림 행에 받은 시각 기록', async () => {
      const notificationId = `alt_${uuid()}`;
      await db.seed('outbox', { event_id: uuid(), channel: 'DELIVERY_JOB', status: 'SENT', payload: { notification_id: notificationId } });
      const res = await api().post(`/notifications/${notificationId}/receipt`).set(bearer(fx.tokenWeak))
        .send({ received_at: '2026-12-12T02:00:05Z' }).expect(200);
      // 규칙 6: RecordedResponse(recorded)
      expectProps(res.body, ['recorded']);
      expect(res.body.recorded).toBe(true);
      expect((await db.one('outbox', { notification_id: notificationId }))?.received_at).toBeTruthy();
    });

    it('[S] received_at 누락이면 400 ErrorResponse 반환', async () => {
      const res = await api().post(`/notifications/${uuid()}/receipt`).set(bearer(fx.tokenWeak)).send({}).expect(400);
      expectErrorResponse(res.body, 'INVALID_REQUEST');
    });
  });

  describe('보완: 알림 조회 창구(웹 피드 G-2, 개발 계획서 보완 엔드포인트)', () => {
    it('[S] GET /outings/{id}/notifications 200 OutingNotificationListResponse(items[], next_cursor, poll_interval_seconds) 반환', async () => {
      const res = await api().get(`/outings/${fx.outingInProgress}/notifications`).query({ limit: 20 }).set(bearer(fx.tokenStrong)).expect(200);
      expectProps(res.body, ['items', 'poll_interval_seconds']);
      expect(typeof res.body.poll_interval_seconds).toBe('number');
      const types = ['PARTNER_JOINED', 'OUTING_STARTED', 'REST_ALERT', 'REST_ALERT_REMINDER', 'REST_SIGNAL', 'REST_CHEER_OPENED',
        'POSITION_CORRECTED', 'STILL_WALKING_CHECK', 'OUTING_FINISHED'];
      for (const n of res.body.items) {
        expectProps(n, ['notification_id', 'notification_type', 'occurred_at', 'message']);
        expect(types).toContain(n.notification_type);
      }
    });

    it('[S] 없는 나들이 404 · limit 범위 밖 400 ErrorResponse 반환', async () => {
      const nf = await api().get(`/outings/${fx.missingId}/notifications`).set(bearer(fx.tokenStrong)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
      const bad = await api().get(`/outings/${fx.outingInProgress}/notifications`).query({ limit: 0 }).set(bearer(fx.tokenStrong)).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
    });
  });
});

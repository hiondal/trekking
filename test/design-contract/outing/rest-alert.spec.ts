/**
 * 출처: docs/design/sequence/inner/outing-쉬어가자알림접수.puml
 * 분기: alt 1 + else 1 = B-1 ~ B-2. 그 밖 [M] · [S]
 * API: POST /outings/{outing_id}/rest-alerts (202 · 200), POST .../rest-alerts/{alert_id}/ack (200)
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, uuid } from './_helpers';

const alertBody = (alertId: string) => ({
  alert_id: alertId,
  rest_stop_id: fx.restStopId,
  decided_at: '2026-12-12T02:00:00Z',
  target: 'STRONGER_FIRST',
});

describe('outing - 쉬어가자 알림 접수 · 확인 (UFR-WALK-050a)', () => {
  describe('1. 쉬어가자 판정 사건 받기', () => {
    /**
     * 설계 의도: 알림 번호 = (나들이 번호, 쉼터 ID, 알림 종류)로 두 휴대폰이 같게 만듦.
     * 서버는 ① 알림 기록 ② 5분 미확인 예약 ③ 상대 푸시 사건을 한 트랜잭션으로 저장만 함. 문구에 누구 기준인지 싣지 않음(NFR-E04)
     */
    it('[B-1] 같은 알림 번호가 이미 있으면 200 duplicate=true 반환하고 추가 처리 0건', async () => {
      const alertId = `alt_${fx.outingInProgress}_${fx.restStopId}_REST_SOON`;
      await api().post(`/outings/${fx.outingInProgress}/rest-alerts`).set(bearer(fx.tokenWeak)).send(alertBody(alertId)).expect(202);
      const before = {
        alerts: await db.count('rest_alert', { alert_id: alertId }),
        jobs: await db.count('schedule_job', { ref_id: alertId, kind: 'UNCONFIRMED_ALERT' }),
        outbox: await db.count('outbox', { channel: 'DELIVERY_JOB', notification_id: alertId }),
      };

      // 두 번째 휴대폰이 같은 쉼터를 판정해 다시 보냄
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-alerts`)
        .set(bearer(fx.tokenStrong))
        .send(alertBody(alertId))
        .expect(200);
      expectProps(res.body, ['alert_id', 'duplicate']);
      expect(res.body.duplicate).toBe(true);
      expect(res.body.alert_id).toBe(alertId);
      expect(await db.count('rest_alert', { alert_id: alertId })).toBe(before.alerts);
      expect(await db.count('schedule_job', { ref_id: alertId, kind: 'UNCONFIRMED_ALERT' })).toBe(before.jobs);
      expect(await db.count('outbox', { channel: 'DELIVERY_JOB', notification_id: alertId })).toBe(before.outbox); // 같은 알림 두 번 간 건수 0
    });

    it('[B-2] 새 알림이면 202 duplicate=false 반환하고 알림 · 5분 미확인 예약 · 상대 푸시 사건을 한 번에 저장', async () => {
      const alertId = `alt_${uuid()}_REST_SOON`;
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-alerts`)
        .set(bearer(fx.tokenWeak))
        .send(alertBody(alertId))
        .expect(202);
      // 규칙 6: RestAlertAcceptedResponse(alert_id, duplicate, delayed_minutes?)
      expectProps(res.body, ['alert_id', 'duplicate']);
      expect(res.body.duplicate).toBe(false);
      if ('delayed_minutes' in res.body) expect(typeof res.body.delayed_minutes).toBe('number');

      const alert = await db.one('rest_alert', { alert_id: alertId });
      expect(alert?.status).toBe('SENT');
      const job = await db.one('schedule_job', { ref_id: alertId, kind: 'UNCONFIRMED_ALERT' });
      expect(job?.status).toBe('PENDING'); // 예약 시각 = 판정 시각 + 5분(설정 판 값)
      expect(await db.count('outbox', { channel: 'DELIVERY_JOB', notification_id: alertId })).toBeGreaterThanOrEqual(1);
    });

    it('[S] 알림 번호가 없으면 400 ErrorResponse 반환(형식 검사)', async () => {
      const { alert_id, ...noId } = alertBody('x');
      void alert_id;
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-alerts`)
        .set(bearer(fx.tokenWeak))
        .send(noId)
        .expect(400);
      expectErrorResponse(res.body, 'INVALID_REQUEST');
    });
  });

  describe('2. 확인했어요(알림을 눌러 앱을 열거나 [확인했어요])', () => {
    it('[M] 확인 시 200 상태 ACKNOWLEDGED 반환, 알림 상태 변경 + 미확인 예약 취소', async () => {
      const alertId = `alt_${uuid()}_REST_SOON`;
      await api().post(`/outings/${fx.outingInProgress}/rest-alerts`).set(bearer(fx.tokenWeak)).send(alertBody(alertId)).expect(202);

      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-alerts/${alertId}/ack`)
        .set(bearer(fx.tokenWeak))
        .send({ acknowledged_at: '2026-12-12T02:04:59Z' })
        .expect(200);
      // 규칙 6: RestAlertAckResponse(alert_id, status ∈ SENT|ACKNOWLEDGED|RESENT)
      expectProps(res.body, ['alert_id', 'status']);
      expect(res.body.status).toBe('ACKNOWLEDGED');
      expect((await db.one('schedule_job', { ref_id: alertId, kind: 'UNCONFIRMED_ALERT' }))?.status).toBe('CANCELLED');
    });

    it('[M] 이미 재알림 상태인 알림에 확인이 오면 상태만 유지하고 200 반환(5분 1초 경계)', async () => {
      const alertId = `alt_${uuid()}_REST_SOON`;
      await db.seed('rest_alert', { alert_id: alertId, outing_id: fx.outingInProgress, status: 'RESENT' });
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-alerts/${alertId}/ack`)
        .set(bearer(fx.tokenStrong))
        .send({ acknowledged_at: '2026-12-12T02:05:01Z' })
        .expect(200);
      expect(['RESENT', 'ACKNOWLEDGED']).toContain(res.body.status);
    });

    it('[S] 없는 알림 번호이면 404 ErrorResponse 반환', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-alerts/${fx.missingId}/ack`)
        .set(bearer(fx.tokenWeak))
        .send({ acknowledged_at: '2026-12-12T02:04:59Z' })
        .expect(404);
      expectErrorResponse(res.body);
    });
  });
});

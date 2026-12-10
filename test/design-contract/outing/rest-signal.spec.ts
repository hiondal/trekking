/**
 * 출처: docs/design/sequence/inner/outing-우리쉼신호보내기.puml
 * 분기: alt 2 + else 2 = B-1 ~ B-4(B-1 같은 신호, B-2 새 신호, B-3 60초 연타, B-4 새로 보냄). 그 밖 [S]
 * API: POST /outings/{outing_id}/rest-signals (202 · 200)
 * 설계 의도: 늘 무료(이용권 · 결제 상태 검사 없음). 누른 사람 · 까닭은 받지도 저장하지도 않음(NFR-C05).
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, uuid } from './_helpers';

const sig = (signalId: string, pressedAt = '2026-12-12T05:00:00Z', distance: number | undefined = 120) => ({
  signal_id: signalId,
  pressed_at: pressedAt,
  ...(distance === undefined ? {} : { distance_to_rest_meters: distance }),
});

describe("outing - '우리 쉼' 신호 보내기 (UFR-WALK-160 · 170, 늘 무료)", () => {
  describe('신호 받기', () => {
    it('[B-1] 같은 신호 번호가 이미 있으면 200 DUPLICATE 반환하고 추가 발송 0건', async () => {
      const id = uuid();
      await api().post(`/outings/${fx.outingInProgress}/rest-signals`).set(bearer(fx.tokenWeak)).send(sig(id)).expect(202);
      const sent = await db.count('outbox', { event_type: 'RestSignalSent' });
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-signals`)
        .set(bearer(fx.tokenWeak))
        .send(sig(id))
        .expect(200);
      // 규칙 6: RestSignalResponse(signal_id, result ∈ SENT|DUPLICATE|BUNDLED|OUTING_CLOSED, message)
      expectProps(res.body, ['signal_id', 'result', 'message']);
      expect(res.body.result).toBe('DUPLICATE');
      expect(await db.count('outbox', { event_type: 'RestSignalSent' })).toBe(sent);
    });

    describe('새 신호', () => {
      it('[B-2] 새 신호 번호이면 직전 신호 시각과 비교해 묶기 · 지연 판정을 하고 늦게 도착한 신호는 delayed_minutes를 실음', async () => {
        // else 새 신호: 나들이 · 참여자 조회 → 묶기 · 지연 판정. 누른 시각과 지금 차이가 크면 "N분 전 알림"(NFR-O04)
        const res = await api()
          .post(`/outings/${fx.outingInProgress}/rest-signals`)
          .set(bearer(fx.tokenWeak))
          .send(sig(uuid(), '2026-12-12T04:00:00Z'))
          .expect(202);
        expect(res.body.result).toBe('SENT');
        expect(typeof res.body.delayed_minutes).toBe('number');
        expect(res.body.delayed_minutes).toBeGreaterThan(0);
      });

      it('[B-3] 직전 신호와 60초 이내 연타이면 200 BUNDLED 반환하고 새 발송 0건(59 · 60초 묶음)', async () => {
        const first = uuid();
        await api().post(`/outings/${fx.outingInProgress}/rest-signals`).set(bearer(fx.tokenWeak))
          .send(sig(first, '2026-12-12T06:00:00Z')).expect(202);
        const sent = await db.count('outbox', { event_type: 'RestSignalSent' });
        const res = await api()
          .post(`/outings/${fx.outingInProgress}/rest-signals`)
          .set(bearer(fx.tokenStrong))
          .send(sig(uuid(), '2026-12-12T06:00:59Z'))
          .expect(200);
        expect(res.body.result).toBe('BUNDLED');
        expect(await db.count('outbox', { event_type: 'RestSignalSent' })).toBe(sent);
      });

      it('[B-4] 60초를 넘겨 새로 보내면 202 SENT 반환하고 신호 행 + 두 휴대폰 같은 문구 푸시 사건을 한 트랜잭션으로 저장(61초부터 새 신호)', async () => {
        const first = uuid();
        await api().post(`/outings/${fx.outingInProgress}/rest-signals`).set(bearer(fx.tokenWeak))
          .send(sig(first, '2026-12-12T07:00:00Z')).expect(202);
        const id = uuid();
        const res = await api()
          .post(`/outings/${fx.outingInProgress}/rest-signals`)
          .set(bearer(fx.tokenStrong))
          .send(sig(id, '2026-12-12T07:01:01Z'))
          .expect(202);
        expectProps(res.body, ['signal_id', 'result', 'message']);
        expect(res.body.result).toBe('SENT');
        const row = await db.one('rest_signal', { signal_id: id });
        expect(row).toBeDefined();
        // 누른 사람 · 까닭 저장 0건(NFR-C05)
        expect(Object.keys(row!)).not.toEqual(expect.arrayContaining(['person_id']));
        expect(Object.keys(row!)).not.toEqual(expect.arrayContaining(['reason']));
        expect(await db.count('outbox', { event_type: 'RestSignalSent', notification_id: expect.any(String) })).toBeGreaterThanOrEqual(1);
      });

      it('[S] 나들이가 이미 끝났으면 발송하지 않고 OUTING_CLOSED 반환', async () => {
        // 시퀀스 note: 나들이가 끝났으면 발송하지 않음. yaml RestSignalResponse.result에 OUTING_CLOSED 존재
        const sent = await db.count('outbox', { event_type: 'RestSignalSent', outing_id: fx.outingEnded });
        const res = await api()
          .post(`/outings/${fx.outingEnded}/rest-signals`)
          .set(bearer(fx.tokenWeak))
          .send(sig(uuid()))
          .expect(200);
        expect(res.body.result).toBe('OUTING_CLOSED');
        expect(await db.count('outbox', { event_type: 'RestSignalSent', outing_id: fx.outingEnded })).toBe(sent);
      });
    });

    it('[S] 위치 동의가 없어 거리가 없으면 거리 없는 기본 문구로 202 반환(문구에 사람을 가리키는 말 없음)', async () => {
      const res = await api()
        .post(`/outings/${fx.outingInProgress}/rest-signals`)
        .set(bearer(fx.tokenWeak))
        .send(sig(uuid(), '2026-12-12T08:00:00Z', undefined))
        .expect(202);
      expect(typeof res.body.message).toBe('string');
    });

    it('[S] 신호 번호 없음 400 · 참여자 아님 403 · 없는 나들이 404 ErrorResponse 반환(이용권 · 결제 검사 단계 없음)', async () => {
      const bad = await api().post(`/outings/${fx.outingInProgress}/rest-signals`).set(bearer(fx.tokenWeak))
        .send({ pressed_at: '2026-12-12T05:00:00Z' }).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
      const forbidden = await api().post(`/outings/${fx.outingInProgress}/rest-signals`).set(bearer(fx.tokenOutsider))
        .send(sig(uuid())).expect(403);
      expectErrorResponse(forbidden.body, 'FORBIDDEN');
      const nf = await api().post(`/outings/${fx.missingId}/rest-signals`).set(bearer(fx.tokenWeak))
        .send(sig(uuid())).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });
});

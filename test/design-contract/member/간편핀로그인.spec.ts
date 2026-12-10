/**
 * member - 간편 핀 설정 · 로그인 (UFR-MEMB-070 시나리오 2, UFR-MEMB-050)
 * 시퀀스: docs/design/sequence/inner/member-간편핀로그인.puml
 * API: POST /auth/pin, POST /auth/pin-login (member-service-api.yaml)
 */
import { api, bearer, expectErrorShape, expectTokenShape, harness } from './_support';

describe('member - 간편 핀 설정 · 로그인', () => {
  describe('1. 간편 핀 정하기(첫 로그인 완료)', () => {
    it('입력이 숫자 6자리가 아니면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-간편핀로그인.puml:22 (main) - 라우터 입력 검증(숫자 6자리)
      const { setupToken } = await harness.seed('device.awaitingPin');
      const res = await api().post('/auth/pin').set('Authorization', bearer(setupToken)).send({ pin: '12ab' }).expect(400);
      expectErrorShape(res, 'INVALID_INPUT');
    });

    it('기기 상태가 동의 전이면 409 CONSENT_REQUIRED 반환', async () => {
      // 출처: member-간편핀로그인.puml:31 (alt) - 동의 전 상태
      const { setupToken } = await harness.seed('device.awaitingConsent');
      const res = await api().post('/auth/pin').set('Authorization', bearer(setupToken)).send({ pin: '123456' }).expect(409);
      expectErrorShape(res, 'CONSENT_REQUIRED');
    });

    it("기기 상태가 '핀 설정 대기'면 200과 토큰 2종 · first_login_completed 반환, 기기 '연결됨' · 핀 해시 저장", async () => {
      // 출처: member-간편핀로그인.puml:35 (else) - '핀 설정 대기'
      const { setupToken, deviceId, personId } = await harness.seed('device.awaitingPin');
      const res = await api().post('/auth/pin').set('Authorization', bearer(setupToken)).send({ pin: '123456' }).expect(200);

      // 응답 스키마(PinSetupResponse = 토큰 + first_login_completed)
      expectTokenShape(res.body);
      expect(res.body.first_login_completed).toBe(true);

      // 사건 기록: 기기 연결됨 · 핀 · 갱신 토큰은 해시로만 저장(원문 금지)
      const [device] = await harness.find('device', { device_id: deviceId });
      expect(device.status).toBe('CONNECTED');
      expect(device.pin_hash).toBeTruthy();
      expect(device.pin_hash).not.toBe('123456');
      expect(device.refresh_token_hash).toBeTruthy();
      expect(device.refresh_token_hash).not.toBe(res.body.refresh_token);

      // 첫 시작 완료 시각 기록(미동의 정리 대상에서 빠짐)
      const [person] = await harness.find('person', { person_id: personId });
      expect(person.first_started_at).not.toBeNull();

      // 측정 사건 '첫 로그인 완료'(NFR-U07) 아웃박스 적재
      const measured = await harness.outbox({ event_type: 'FirstLoginCompleted' });
      expect(measured.length).toBeGreaterThanOrEqual(1);
    });

    it('연결 수락과 시작 알림 공개를 모두 허용한 자녀가 있으면 시작 알림 문자 작업 적재', async () => {
      // 출처: member-간편핀로그인.puml:62 (opt) - UFR-MEMB-050
      // 판단 시점은 핀 설정 완료 때 1회(가정, API 설계에서 확정)
      const { setupToken } = await harness.seed('device.awaitingPin', {
        acceptedChild: { visibility: ['OUTING_FINISHED'], startNoticeOpen: true },
      });
      await api().post('/auth/pin').set('Authorization', bearer(setupToken)).send({ pin: '123456' }).expect(200);

      const jobs = await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'ParentStartedSms' });
      // 두 분 중 허용한 분 소식만 나감 - 허용한 자녀 1명에게 1건
      expect(jobs).toHaveLength(1);
    });
  });

  describe('2. 다음 실행부터 간편 핀 로그인', () => {
    it('끊긴 기기로 로그인하면 401 DEVICE_DISCONNECTED 반환', async () => {
      // 출처: member-간편핀로그인.puml:97 (alt) - 끊긴 기기
      const { deviceId } = await harness.seed('device.disconnected');
      const res = await api().post('/auth/pin-login').send({ device_id: deviceId, pin: '123456' }).expect(401);
      expectErrorShape(res, 'DEVICE_DISCONNECTED');
    });

    it('잠김 중이면 423 LOCKED와 unlock_at 반환', async () => {
      // 출처: member-간편핀로그인.puml:101 (else) - 잠김 중
      const { deviceId } = await harness.seed('device.connected', { pinLockedUntil: '2026-12-11T09:40:00+09:00' });
      const res = await api().post('/auth/pin-login').send({ device_id: deviceId, pin: '123456' }).expect(423);
      expectErrorShape(res, 'LOCKED');
      expect(typeof res.body.unlock_at).toBe('string');
    });

    it('핀이 틀리면 400 CODE_MISMATCH와 남은 횟수 반환, 틀린 횟수 증가', async () => {
      // 출처: member-간편핀로그인.puml:105 (else) - 핀 불일치
      // 연속 5회 → 10분, 누적 10회 · 15회 → 더 길게 잠김(NFR-S03, domain 규칙)
      const { deviceId } = await harness.seed('device.connected', { pin: '123456' });
      const res = await api().post('/auth/pin-login').send({ device_id: deviceId, pin: '000000' }).expect(400);
      expectErrorShape(res, 'CODE_MISMATCH');
      expect(typeof res.body.remaining_attempts).toBe('number');

      const [device] = await harness.find('device', { device_id: deviceId });
      expect(device.consecutive_failures).toBe(1);
      expect(device.total_failures).toBe(1);
    });

    it('핀이 맞으면 200과 토큰 2종 반환, 연속 틀린 횟수 초기화 · 갱신 토큰 해시 교체', async () => {
      // 출처: member-간편핀로그인.puml:114 (else) - 핀 일치
      const { deviceId, refreshToken } = await harness.seed('device.connected', { pin: '123456', consecutiveFailures: 3 });
      const res = await api().post('/auth/pin-login').send({ device_id: deviceId, pin: '123456' }).expect(200);
      expectTokenShape(res.body);
      // 앞 갱신 토큰 폐기: 새 갱신 토큰은 이전 값과 다름
      expect(res.body.refresh_token).not.toBe(refreshToken);

      const [device] = await harness.find('device', { device_id: deviceId });
      expect(device.consecutive_failures).toBe(0);
    });

    it('핀 설정 없이 앱을 닫은 기기는 핀 로그인 대신 핀 설정 단계로 이어짐', async () => {
      // 출처: member-간편핀로그인.puml:127 (main) - note: 기기 상태 '핀 설정 대기'면 다음 실행 때 핀 설정부터
      const { deviceId } = await harness.seed('device.awaitingPin');
      const res = await api().post('/auth/pin-login').send({ device_id: deviceId, pin: '123456' });
      // 로그인 토큰이 나가면 안 됨(핀이 아직 없음)
      expect(res.status).not.toBe(200);
    });
  });
});

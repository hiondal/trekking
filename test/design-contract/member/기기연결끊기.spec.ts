/**
 * member - 기기 연결 끊기 (UFR-MEMB-090)
 * 시퀀스: docs/design/sequence/inner/member-기기연결끊기.puml
 * API: GET /devices/disconnectable, POST /devices/{device_id}/disconnect
 *      (배우자 부모님 앱 = 부모님 토큰, 자녀 문자 링크 웹 = 자녀 링크 열쇠)
 *
 * 설계 의도: 폐기 목록은 1분 안 반영(NFR-S08). 이후 그 기기 접근 토큰은 API Gateway에서 막히고, 걷는 중이면 위치 묶음도
 * Gateway에서 막혀 수집이 멈춤(나들이 서비스 호출 없음). 끊긴 휴대폰은 다음 요청에서 401 연결 끊김을 받음.
 */
import { api, bearer, expectErrorShape, harness } from './_support';

describe('member - 기기 연결 끊기', () => {
  describe('1. 끊을 수 있는 휴대폰 보기', () => {
    it('부모님(배우자)이 조회하면 같은 부부의 배우자 기기 목록을 200으로 반환', async () => {
      // 출처: member-기기연결끊기.puml:29 (alt) - 부모님(배우자)
      const { parentToken, spouseDeviceId } = await harness.seed('couple.bothConsented', { withDevices: true });
      const res = await api().get('/devices/disconnectable').set('Authorization', bearer(parentToken)).expect(200);

      // 응답 스키마(DisconnectableDeviceListResponse > ConnectedDevice)
      expect(Array.isArray(res.body.devices)).toBe(true);
      const ids = res.body.devices.map((d: { device_id: string }) => d.device_id);
      expect(ids).toContain(spouseDeviceId);
      for (const d of res.body.devices) {
        for (const field of ['device_id', 'owner_appellation', 'connected_at']) {
          expect(d).toHaveProperty(field);
        }
      }
    });

    it('자녀가 조회하면 연결을 수락한 부모님의 기기만 200으로 반환', async () => {
      // 출처: member-기기연결끊기.puml:36 (else) - 자녀
      const { childLinkKey, acceptedParentDeviceId, otherParentDeviceId } = await harness.seed('child.accepted', { withDevices: true });
      const res = await api().get('/devices/disconnectable').set('Authorization', bearer(childLinkKey)).expect(200);
      const ids = res.body.devices.map((d: { device_id: string }) => d.device_id);
      expect(ids).toContain(acceptedParentDeviceId);
      expect(ids).not.toContain(otherParentDeviceId);
    });
  });

  describe('2. 연결 끊기', () => {
    it('권한이 없으면 403 FORBIDDEN 반환하고 기기 상태를 바꾸지 않음', async () => {
      // 출처: member-기기연결끊기.puml:65 (alt) - 권한 없음(자녀는 수락받은 부모님 기기만, 배우자는 같은 부부 기기만)
      const { parentToken, strangerDeviceId } = await harness.seed('couple.bothConsented', { withStrangerDevice: true });
      const res = await api().post(`/devices/${strangerDeviceId}/disconnect`).set('Authorization', bearer(parentToken)).expect(403);
      expectErrorShape(res, 'FORBIDDEN');
      const [device] = await harness.find('device', { device_id: strangerDeviceId });
      expect(device.status).toBe('CONNECTED');
    });

    it("권한이 있으면 200과 '끊김' 반환, 갱신 토큰 폐기 · 폐기 목록 등록 · 끊기 감사 기록 남음", async () => {
      // 출처: member-기기연결끊기.puml:69 (else) - 권한 있음
      const { parentToken, spouseDeviceId } = await harness.seed('couple.bothConsented', { withDevices: true });
      const res = await api().post(`/devices/${spouseDeviceId}/disconnect`).set('Authorization', bearer(parentToken)).expect(200);

      // 응답 스키마(DeviceDisconnectResponse)
      expect(res.body.device_id).toBe(spouseDeviceId);
      expect(res.body.status).toBe('DISCONNECTED');
      expect(typeof res.body.revoked_at).toBe('string');

      const [device] = await harness.find('device', { device_id: spouseDeviceId });
      expect(device.status).toBe('DISCONNECTED');
      expect(device.refresh_token_hash).toBeNull();
      // 1분 안 반영(NFR-S08) - 폐기 목록에 기기 번호 등록
      expect(await harness.revokedDeviceIds()).toContain(spouseDeviceId);
      // 끊기 기록(요청한 사람 · 끊긴 기기 · 시각)
      const audits = await harness.audit({ target_id: spouseDeviceId });
      expect(audits.length).toBeGreaterThanOrEqual(1);
    });

    it('끊긴 휴대폰이 다시 요청하면 401 DEVICE_DISCONNECTED 반환', async () => {
      // 출처: member-기기연결끊기.puml:92 (main) - note: 끊긴 휴대폰은 다음 요청에서 401 연결 끊김
      const { deviceId } = await harness.seed('device.disconnected');
      const res = await api().post('/auth/pin-login').send({ device_id: deviceId, pin: '123456' }).expect(401);
      expectErrorShape(res, 'DEVICE_DISCONNECTED');
    });

    it('없는 기기 번호면 404 반환', async () => {
      // 출처: member-기기연결끊기.puml:62 (main) - API 명세 404
      const { parentToken } = await harness.seed('couple.bothConsented');
      const res = await api().post('/devices/00000000-0000-0000-0000-000000000000/disconnect').set('Authorization', bearer(parentToken)).expect(404);
      expectErrorShape(res, 'NOT_FOUND');
    });
  });
});

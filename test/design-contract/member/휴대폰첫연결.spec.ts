/**
 * member - 휴대폰 첫 연결 (UFR-MEMB-070 시나리오 1)
 * 시퀀스: docs/design/sequence/inner/member-휴대폰첫연결.puml
 * API: POST /auth/first-connection (공개 경로, API Gateway는 요청 횟수 제한만)
 *
 * 설계 의도: 앱 소개(UFR-MEMB-060)는 휴대폰 안 표시만 하고 서버 호출 없음. 동의 화면에서 뒤로 가도 연결은 유지되고
 * 다음 실행 때 기기 상태를 보고 동의 또는 핀 설정부터 이어감. 폐기 목록 반영은 1분 안(NFR-S08).
 */
import { api, expectErrorShape, harness } from './_support';

const device = { platform: 'ANDROID', model: 'SM-S911N', app_version: '1.0.0', push_token: 'push-token-abc' };
const connect = (phone: string, startCode: string) =>
  api().post('/auth/first-connection').send({ phone_number: phone, start_code: startCode, device });

describe('member - 휴대폰 첫 연결', () => {
  it('번호 11자리 · 시작번호 숫자 자릿수가 틀리면 400 INVALID_INPUT 반환', async () => {
    // 출처: member-휴대폰첫연결.puml:26 (main) - 입력 검증(번호 11자리, 시작번호 숫자 자릿수)
    const res = await connect('0101234', 'abc').expect(400);
    expectErrorShape(res, 'INVALID_INPUT');
  });

  it('잠김 중이면 423 LOCKED와 unlock_at 반환', async () => {
    // 출처: member-휴대폰첫연결.puml:40 (alt) - 잠김 중
    const { phone, startCode } = await harness.seed('verification.locked', { kind: 'START_CODE' });
    const res = await connect(phone, startCode).expect(423);
    expectErrorShape(res, 'LOCKED');
    expect(typeof res.body.unlock_at).toBe('string');
  });

  it('시작번호가 만료되었거나 이미 사용했으면 410 START_CODE_EXPIRED 반환', async () => {
    // 출처: member-휴대폰첫연결.puml:44 (else) - 만료 또는 이미 사용
    const expired = await harness.seed('verification.expired', { kind: 'START_CODE' });
    const res = await connect(expired.phone, expired.startCode).expect(410);
    expectErrorShape(res, 'START_CODE_EXPIRED');
    const used = await harness.seed('verification.used', { kind: 'START_CODE' });
    await connect(used.phone, used.startCode).expect(410);
  });

  it('시작번호가 틀리면 400 CODE_MISMATCH 반환, 틀린 횟수 증가, 5회째면 10분 잠김 기록', async () => {
    // 출처: member-휴대폰첫연결.puml:48 (else) - 번호 불일치
    const { phone } = await harness.seed('parent.proxyRegistered', { startCode: '123456' });
    const res = await connect(phone, '000000').expect(400);
    expectErrorShape(res, 'CODE_MISMATCH');
    for (let i = 0; i < 4; i += 1) {
      await connect(phone, '000000');
    }
    const [code] = await harness.find('verification_code', { phone_hash: phone, kind: 'START_CODE' });
    expect(code.locked_until).not.toBeNull();
    // 잠긴 뒤에는 맞는 번호로도 423
    await connect(phone, '123456').expect(423);
  });

  it('시작번호가 맞으면 200과 device_id · 연결 단계 토큰 · 다음 단계 반환, 시작번호 한 번만 씀, 새 기기 상태 동의 대기', async () => {
    // 출처: member-휴대폰첫연결.puml:56 (else) - 일치
    const { phone, startCode } = await harness.seed('parent.proxyRegistered', { startCode: '123456' });
    const res = await connect(phone, startCode).expect(200);

    // 응답 스키마(FirstConnectionResponse)
    expect(typeof res.body.device_id).toBe('string');
    expect(typeof res.body.setup_token).toBe('string');
    expect(typeof res.body.setup_token_expires_in).toBe('number');
    expect(res.body.next_step).toBe('CONSENT');

    // 새 기기: 상태 '동의 대기', 알림 주소 저장
    const [saved] = await harness.find('device', { device_id: res.body.device_id });
    expect(saved.status).toBe('AWAITING_CONSENT');
    expect(saved.push_token).toBe(device.push_token);
    // 시작번호는 한 번만 씀
    await connect(phone, startCode).expect(410);
  });

  it('기존에 연결된 기기가 있으면(재설치 · 다른 휴대폰) 앞 기기를 끊고 폐기 목록에 등록', async () => {
    // 출처: member-휴대폰첫연결.puml:67 (opt) - 기존 기기 있음
    const { phone, startCode, existingDeviceId } = await harness.seed('parent.proxyRegistered', { startCode: '123456', existingDevice: true });
    await connect(phone, startCode).expect(200);
    const [old] = await harness.find('device', { device_id: existingDeviceId });
    expect(old.status).toBe('DISCONNECTED');
    expect(old.refresh_token_hash).toBeNull();
    expect(await harness.revokedDeviceIds()).toContain(existingDeviceId);
  });

  it('연결 단계 토큰은 동의 · 핀 설정 창구만 부를 수 있는 범위라 다른 창구는 거부', async () => {
    // 출처: member-휴대폰첫연결.puml:81 (main) - 연결 단계 토큰 발급(동의 · 핀 설정만 가능한 범위, 짧은 기한)
    const { phone, startCode } = await harness.seed('parent.proxyRegistered', { startCode: '123456' });
    const res = await connect(phone, startCode).expect(200);
    const denied = await api().get('/me/info').set('Authorization', `Bearer ${res.body.setup_token}`);
    expect([401, 403]).toContain(denied.status);
  });
});

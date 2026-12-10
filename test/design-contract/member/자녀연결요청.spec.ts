/**
 * member - 자녀 연결 요청 (UFR-MEMB-100 시나리오 2)
 * 시퀀스: docs/design/sequence/inner/member-자녀연결요청.puml
 * API: GET /child-link, POST /child-link/device-verification, POST /child-link/connection-requests,
 *      POST /child-link/reissue (자녀 링크 열쇠, 새 링크 요청만 공개 경로)
 *
 * 설계 의도: 만료 열쇠는 API Gateway에서 401 → 화면에 '새 링크를 문자로 받기'만 보임(NFR-S04).
 * 대리등록을 도운 자녀도 자동 연결 0건 - 수락 전에는 응원 · 부모님 정보 창구가 이 자녀에게 열리지 않음.
 */
import { api, bearer, expectErrorShape, harness } from './_support';

const MARKER = { 'X-Device-Marker': 'dm_7f3a91c2e8b4' };

describe('member - 자녀 연결 요청', () => {
  describe('1. 링크 화면 열기', () => {
    it('링크 열쇠를 처음 연 기기와 다른 휴대폰이면 401과 함께 자녀 번호 확인번호 문자 작업 적재', async () => {
      // 출처: member-자녀연결요청.puml:32 (alt) - 처음 연 기기와 다른 휴대폰
      const { childLinkKey } = await harness.seed('child.linkKeyIssued', { firstOpenedDeviceMarker: 'dm_other_device' });
      const res = await api().get('/child-link').set('Authorization', bearer(childLinkKey)).set(MARKER).expect(401);
      expectErrorShape(res);
      // 자녀 번호 재확인용 확인번호 저장 + 문자 작업 적재
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'VerificationCodeSms' })).toHaveLength(1);
    });

    it('같은 기기이거나 확인 완료면 200과 연결할 수 있는 부모님 호칭 · 요청 상태 반환, 부모님 정보는 없음', async () => {
      // 출처: member-자녀연결요청.puml:44 (else) - 같은 기기 또는 확인 완료
      const { childLinkKey } = await harness.seed('child.linkKeyIssued', { firstOpenedDeviceMarker: MARKER['X-Device-Marker'] });
      const res = await api().get('/child-link').set('Authorization', bearer(childLinkKey)).set(MARKER).expect(200);

      // 응답 스키마(ChildLinkViewResponse > ChildLinkParent)
      expect(Array.isArray(res.body.parents)).toBe(true);
      for (const p of res.body.parents) {
        expect(typeof p.parent_id).toBe('string');
        expect(typeof p.appellation).toBe('string');
        expect(['NONE', 'PENDING', 'ACCEPTED', 'REJECTED']).toContain(p.request_status);
        expect(p).not.toHaveProperty('phone_number');
        expect(p).not.toHaveProperty('walking_pace');
      }
    });

    it('자녀 번호 재확인 확인번호가 틀리면 400, 연속으로 틀려 잠기면 423 반환', async () => {
      // 출처: member-자녀연결요청.puml:43 (main) - 확인 방식은 member-부모님번호확인 3번과 같음(device-verification)
      const { childLinkKey } = await harness.seed('child.linkKeyIssued', { firstOpenedDeviceMarker: 'dm_other_device', verificationLocked: false });
      const bad = await api()
        .post('/child-link/device-verification')
        .set('Authorization', bearer(childLinkKey))
        .set(MARKER)
        .send({ verification_code: '000000' })
        .expect(400);
      expectErrorShape(bad, 'CODE_MISMATCH');
      const locked = await harness.seed('verification.locked', { forChildDevice: true });
      await api()
        .post('/child-link/device-verification')
        .set('Authorization', bearer(locked.childLinkKey))
        .set(MARKER)
        .send({ verification_code: '000000' })
        .expect(423);
    });
  });

  describe('2. 연결 요청', () => {
    const body = (parentIds: string[]) => ({ parent_ids: parentIds, child_name: '김하늘', child_appellation: '큰딸' });

    it('고른 부모님이 없거나 이름 · 호칭 길이를 넘으면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-자녀연결요청.puml:64 (main) - 입력 검증(이름 · 호칭 길이, 고른 부모님 1명 이상)
      const { childLinkKey } = await harness.seed('child.linkKeyIssued');
      const res = await api().post('/child-link/connection-requests').set('Authorization', bearer(childLinkKey)).send(body([])).expect(400);
      expectErrorShape(res, 'INVALID_INPUT');
    });

    it('고른 부모님마다 요청을 처리하고 201과 부모님별 요청 1건씩 반환', async () => {
      // 출처: member-자녀연결요청.puml:67 (loop) - 고른 부모님마다
      const { childLinkKey, parentIds } = await harness.seed('child.linkKeyIssued', { parentCount: 2 });
      const res = await api().post('/child-link/connection-requests').set('Authorization', bearer(childLinkKey)).send(body(parentIds)).expect(201);

      // 응답 스키마(ChildConnectionRequestResponse > ChildConnectionRequestItem)
      expect(res.body.requests).toHaveLength(parentIds.length);
      for (const r of res.body.requests) {
        expect(typeof r.request_id).toBe('string');
        expect(parentIds).toContain(r.parent_id);
        expect(r.status).toBe('PENDING');
      }
    });

    it('같은 자녀 → 같은 부모님의 진행 중 요청이 있으면 한 건으로 묶고 요청 시각만 갱신', async () => {
      // 출처: member-자녀연결요청.puml:74 (alt) - 진행 중 요청 있음
      const { childLinkKey, parentIds } = await harness.seed('child.pendingRequest', { asChildLink: true });
      await api().post('/child-link/connection-requests').set('Authorization', bearer(childLinkKey)).send(body(parentIds)).expect(201);
      const rows = await harness.find('child_connection', { parent_id: parentIds[0], status: 'PENDING' });
      expect(rows).toHaveLength(1);
    });

    it("진행 중 요청이 없거나 거절된 뒤 다시 요청하면 새 요청 저장(상태 '대기', 부모님별 1건)", async () => {
      // 출처: member-자녀연결요청.puml:76 (else) - 없음 또는 거절된 뒤 다시 요청
      const { childLinkKey, parentIds } = await harness.seed('child.rejectedRequest', { asChildLink: true });
      await api().post('/child-link/connection-requests').set('Authorization', bearer(childLinkKey)).send(body(parentIds)).expect(201);
      const rows = await harness.find('child_connection', { parent_id: parentIds[0], status: 'PENDING' });
      expect(rows).toHaveLength(1);
    });

    it('요청만으로는 연결되지 않고 응원 · 부모님 정보 창구가 열리지 않음(자동 연결 0건)', async () => {
      // 출처: member-자녀연결요청.puml:83 (main) - note: 대리등록을 도운 자녀도 자동 연결 0건
      const { childLinkKey, parentIds } = await harness.seed('child.linkKeyIssued', { parentCount: 1 });
      await api().post('/child-link/connection-requests').set('Authorization', bearer(childLinkKey)).send(body(parentIds)).expect(201);
      expect(await harness.find('child_connection', { status: 'ACCEPTED' })).toHaveLength(0);
      const devices = await api().get('/devices/disconnectable').set('Authorization', bearer(childLinkKey)).expect(200);
      expect(devices.body.devices).toEqual([]);
    });
  });

  describe('3. 새 링크를 문자로 받기', () => {
    it('등록된 자녀 번호면 앞 링크 열쇠 폐기 · 새 열쇠 발급 · 새 링크 문자 작업 적재 후 202 반환', async () => {
      // 출처: member-자녀연결요청.puml:107 (opt) - 등록된 자녀
      const { childPhone, oldLinkKeyId } = await harness.seed('child.linkKeyIssued', { withChildPhone: true });
      const res = await api().post('/child-link/reissue').send({ child_phone_number: childPhone }).expect(202);

      // 응답 스키마(AcceptedResponse)
      expect(res.body.accepted).toBe(true);
      const [oldKey] = await harness.find('child_link_key', { key_id: oldLinkKeyId });
      expect(oldKey.revoked).toBeTruthy();
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'LinkReissueSms' })).toHaveLength(1);
    });

    it('등록되지 않은 번호여도 등록된 번호와 같은 202 응답을 주고 문자 작업은 만들지 않음', async () => {
      // 출처: member-자녀연결요청.puml:117 (main) - 접수(등록 여부와 관계없이 같은 응답)
      const res = await api().post('/child-link/reissue').send({ child_phone_number: '01099998888' }).expect(202);
      expect(res.body.accepted).toBe(true);
      expect(await harness.outbox({ event_type: 'LinkReissueSms' })).toHaveLength(0);
    });
  });
});

/**
 * member - 내 정보 조회 · 요청 (UFR-MEMB-130)
 * 시퀀스: docs/design/sequence/inner/member-내정보요청.puml
 * API: GET /me/info, POST /me/rights-requests (부모님 토큰)
 *
 * 설계 의도: 본인 것만 다루고 배우자 정보 · 체력은 다루지 않음. 처리 · 결과 알림은 운영자 절차(member-권리요청처리).
 * 앱 안 즉시 철회 처리는 사용자 확인 U-5 대기(지금은 접수만). 이 시퀀스에는 alt/else/opt/loop 분기가 없어 정상 흐름 + 스키마 케이스로 변환함.
 */
import { api, bearer, expectErrorShape, expectNoRawPhone, harness } from './_support';

describe('member - 내 정보 조회 · 요청', () => {
  describe('1. 내 정보 보기', () => {
    it('내 정보 조회 시 200과 호칭 · 연령대 · 걸음 빠르기 표현 · 연결된 휴대폰 · 동의 내역 반환', async () => {
      // 출처: member-내정보요청.puml:21 (main) - 내 정보 조회
      const { parentToken } = await harness.seed('parent.consented', { withDevices: true });
      const res = await api().get('/me/info').set('Authorization', bearer(parentToken)).expect(200);

      // 응답 스키마(MyInfoResponse)
      expect(typeof res.body.appellation).toBe('string');
      expect(['FIFTIES_EARLY', 'FIFTIES_MID', 'FIFTIES_LATE', 'SIXTIES_EARLY', 'SIXTIES_MID', 'SIXTIES_LATE']).toContain(res.body.age_band);
      expect(typeof res.body.walking_pace_description).toBe('string');
      expect(Array.isArray(res.body.devices)).toBe(true);
      expect(Array.isArray(res.body.consents)).toBe(true);
      for (const c of res.body.consents) {
        expect(['AGREED', 'WITHDRAWN']).toContain(c.status);
        for (const field of ['consent_type', 'version', 'changed_at']) {
          expect(c).toHaveProperty(field);
        }
      }
    });

    it('걸음 빠르기는 상 · 중 · 하 코드 대신 생활 표현으로 반환', async () => {
      // 출처: member-내정보요청.puml:49 (main) - 걸음 빠르기를 생활 표현으로 바꿈(domain 규칙)
      const { parentToken } = await harness.seed('parent.consented');
      const res = await api().get('/me/info').set('Authorization', bearer(parentToken)).expect(200);
      expect(res.body.walking_pace_description).not.toMatch(/^(LOW|MEDIUM|HIGH|상|중|하)$/);
    });

    it('배우자 정보 · 체력 · 전화번호 원문은 응답에 없음', async () => {
      // 출처: member-내정보요청.puml:17 (main) - note: 본인 것만 다루고 배우자 정보 · 체력은 다루지 않음
      const { parentToken } = await harness.seed('couple.bothConsented');
      const res = await api().get('/me/info').set('Authorization', bearer(parentToken)).expect(200);
      expectNoRawPhone(res.body);
      for (const forbidden of ['spouse', 'fitness_level', 'weaker_fitness_level', 'phone_number']) {
        expect(res.body).not.toHaveProperty(forbidden);
      }
    });

    it('토큰이 없으면 401 반환', async () => {
      // 출처: member-내정보요청.puml:23 (main) - API 명세 401(부모님 토큰 필요)
      const res = await api().get('/me/info').expect(401);
      expectErrorShape(res);
    });

    it('내 정보를 열면 본인 정보 열람 기록이 감사 기록에 남음', async () => {
      // 출처: member-내정보요청.puml:45 (main) - 본인 정보 열람 기록(NFR-S07)
      const { parentToken, personId } = await harness.seed('parent.consented');
      await api().get('/me/info').set('Authorization', bearer(parentToken)).expect(200);
      const audits = await harness.audit({ actor_id: personId });
      expect(audits.length).toBeGreaterThanOrEqual(1);
    });
  });

  describe('2. 전화로 요청하기 · 탈퇴하기', () => {
    it('정해진 요청 종류를 접수하면 201과 접수 번호 · 받은 날 · 기한(받은 날 + 10일) 반환', async () => {
      // 출처: member-내정보요청.puml:58 (main) - 권리 요청 접수
      const { parentToken } = await harness.seed('parent.consented');
      const res = await api()
        .post('/me/rights-requests')
        .set('Authorization', bearer(parentToken))
        .send({ request_type: 'WITHDRAWAL', memo: '전화로 탈퇴 요청' })
        .expect(201);

      // 응답 스키마(RightsRequestSubmitResponse)
      expect(typeof res.body.request_id).toBe('string');
      expect(typeof res.body.received_at).toBe('string');
      expect(typeof res.body.due_date).toBe('string');
      const diffDays = (Date.parse(res.body.due_date) - Date.parse(res.body.received_at)) / 86_400_000;
      expect(Math.round(diffDays)).toBe(10);

      // 요청 저장(상태 '접수') + 접수 감사 기록
      const [row] = await harness.find('rights_request', { request_id: res.body.request_id });
      expect(row.status).toBe('RECEIVED');
      expect((await harness.audit({ target_id: res.body.request_id })).length).toBeGreaterThanOrEqual(1);
    });

    it('정해진 종류 외 요청이면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-내정보요청.puml:62 (main) - 입력 검증(정해진 요청 종류만)
      const { parentToken } = await harness.seed('parent.consented');
      const res = await api()
        .post('/me/rights-requests')
        .set('Authorization', bearer(parentToken))
        .send({ request_type: 'SOMETHING_ELSE' })
        .expect(400);
      expectErrorShape(res, 'INVALID_INPUT');
    });

    it('접수 즉시 철회 처리하지 않음(U-5 대기) - 접수만 되고 사람 정보는 그대로', async () => {
      // 출처: member-내정보요청.puml:84 (main) - note: 앱 안 즉시 철회 처리 안은 사용자 확인 U-5 대기(지금은 접수만)
      const { parentToken, personId } = await harness.seed('parent.consented');
      await api().post('/me/rights-requests').set('Authorization', bearer(parentToken)).send({ request_type: 'WITHDRAWAL' }).expect(201);
      expect(await harness.find('person', { person_id: personId })).toHaveLength(1);
    });
  });
});

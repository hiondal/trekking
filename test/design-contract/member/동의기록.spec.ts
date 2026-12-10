/**
 * member - 동의 기록 (UFR-MEMB-080, NFR-COMM-100)
 * 시퀀스: docs/design/sequence/inner/member-동의기록.puml
 * API: GET /consents/form, POST /consents (연결 단계 토큰 setupAuth)
 *
 * 설계 의도: 자녀가 대신 동의한 기록 0건(NFR-C01) - 부모님 기기 토큰으로만 부를 수 있음. 위치 동의는 여기서 받지 않음(함께 시작 직전).
 * 동의 완료 뒤에만 E-1 발행(NFR-C07), 이름 · 전화번호는 싣지 않음. 한 트랜잭션, 사건은 아웃박스 중계 작업자가 발행.
 */
import { api, bearer, expectErrorShape, harness } from './_support';

const agreeBoth = (v1 = '1', v2 = '1') => ({
  decision: 'AGREE',
  consents: [
    { consent_type: 'PERSONAL_INFO', version: v1, agreed: true },
    { consent_type: 'FITNESS_INFO', version: v2, agreed: true },
  ],
  profile_confirmation: 'CONFIRMED',
});

describe('member - 동의 기록', () => {
  describe('1. 동의 화면 열기 · 본인 정보 보기', () => {
    it('동의 화면 정보 요청 시 200과 동의 판 2종 + 본인 정보 반환, 배우자 정보 없음', async () => {
      // 출처: member-동의기록.puml:22 (main) - 동의 화면 정보 조회
      const { setupToken } = await harness.seed('device.awaitingConsent');
      const res = await api().get('/consents/form').set('Authorization', bearer(setupToken)).expect(200);

      // 응답 스키마(ConsentFormResponse)
      expect(res.body.consent_documents).toHaveLength(2);
      const types = res.body.consent_documents.map((d: { consent_type: string }) => d.consent_type).sort();
      expect(types).toEqual(['FITNESS_INFO', 'PERSONAL_INFO']);
      for (const doc of res.body.consent_documents) {
        for (const field of ['version', 'title', 'summary']) {
          expect(doc).toHaveProperty(field);
        }
      }
      const me = res.body.my_profile;
      for (const field of ['appellation', 'couple_nickname', 'age_band', 'walking_pace', 'walking_pace_description']) {
        expect(me).toHaveProperty(field);
      }
      expect(res.body).not.toHaveProperty('spouse_profile');
    });

    it('체력 코드를 생활 표현으로 바꿔 내보내고 동의 전 체력 값 열람 기록을 남김', async () => {
      // 출처: member-동의기록.puml:40 (main) - 동의 전 체력 값 열람 기록 + 상 · 중 · 하 글자는 내보내지 않음
      const { setupToken, personId } = await harness.seed('device.awaitingConsent');
      const res = await api().get('/consents/form').set('Authorization', bearer(setupToken)).expect(200);
      expect(res.body.my_profile.walking_pace_description).not.toMatch(/^(LOW|MEDIUM|HIGH|상|중|하)$/);
      expect((await harness.audit({ actor_id: personId })).length).toBeGreaterThanOrEqual(1);
    });

    it('부모님 접근 토큰이 아닌 자녀 링크 열쇠로 부르면 401 반환', async () => {
      // 출처: member-동의기록.puml:17 (main) - note: 부모님 기기 토큰으로만 부를 수 있음(자녀 대신 동의 0건, NFR-C01)
      const { childLinkKey } = await harness.seed('child.linkKeyIssued');
      const res = await api().get('/consents/form').set('Authorization', bearer(childLinkKey)).expect(401);
      expectErrorShape(res);
    });
  });

  describe('2. 동의 · 본인 정보 확인 제출', () => {
    it('고칠 닉네임이 10자 · 한글 영어 숫자 규칙을 어기면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-동의기록.puml:57 (main) - 입력 검증(고칠 닉네임 규칙 다시 적용)
      const { setupToken } = await harness.seed('device.awaitingConsent');
      const res = await api()
        .post('/consents')
        .set('Authorization', bearer(setupToken))
        .send({ ...agreeBoth(), profile_confirmation: 'CORRECT', corrections: { couple_nickname: '이모지😀너무너무긴닉네임입니다' } })
        .expect(400);
      expectErrorShape(res, 'INVALID_INPUT');
    });

    it("'동의하지 않음'을 고르면 200 DELETED와 START_OVER 반환, 임시 정보 즉시 삭제 · 기기 연결 해제 · 삭제 기록 1건", async () => {
      // 출처: member-동의기록.puml:61 (alt) - '동의하지 않음'을 고름(7일을 기다리지 않고 바로 지움)
      const { setupToken, personId, deviceId } = await harness.seed('device.awaitingConsent');
      const res = await api().post('/consents').set('Authorization', bearer(setupToken)).send({ decision: 'DECLINE' }).expect(200);

      // 응답 스키마(ConsentSubmitResponse)
      expect(res.body.result).toBe('DELETED');
      expect(res.body.next_step).toBe('START_OVER');
      expect(await harness.find('person', { person_id: personId })).toHaveLength(0);
      expect(await harness.find('device', { device_id: deviceId })).toHaveLength(0);
      const audits = await harness.audit({ reason: '동의 거부' });
      expect(audits).toHaveLength(1);
      // 자녀에게 거부 사실 · 이유를 알리는 문자 작업은 만들지 않음
      expect(await harness.outbox({ channel: 'DELIVERY_JOB' })).toHaveLength(0);
    });

    it('필수 동의 2건 중 빠진 것이 있으면 400 반환하고 동의 기록을 남기지 않음', async () => {
      // 출처: member-동의기록.puml:82 (else) - 필수 동의 2건 중 빠진 것 있음
      const { setupToken, personId } = await harness.seed('device.awaitingConsent');
      const res = await api()
        .post('/consents')
        .set('Authorization', bearer(setupToken))
        .send({
          decision: 'AGREE',
          consents: [{ consent_type: 'PERSONAL_INFO', version: '1', agreed: true }],
          profile_confirmation: 'CONFIRMED',
        })
        .expect(400);
      expectErrorShape(res);
      expect(await harness.find('consent_record', { person_id: personId })).toHaveLength(0);
    });

    it('두 동의 모두 하면 200 CONSENTED와 PIN_SETUP 반환, 동의 기록 2건 · 기기 핀 설정 대기 · E-1 적재', async () => {
      // 출처: member-동의기록.puml:86 (else) - 두 동의 모두 함
      const { setupToken, personId, deviceId } = await harness.seed('device.awaitingConsent', { spouseConsented: false });
      const res = await api().post('/consents').set('Authorization', bearer(setupToken)).send(agreeBoth()).expect(200);

      expect(res.body.result).toBe('CONSENTED');
      expect(res.body.next_step).toBe('PIN_SETUP');

      // 동의 기록: 개인정보 · 체력 정보 따로 2건, 동의한 사람은 본인(자녀 대신 동의 0건)
      const records = await harness.find('consent_record', { person_id: personId });
      expect(records).toHaveLength(2);
      expect(records.every((r) => r.given_by_person_id === personId || r.person_id === personId)).toBe(true);
      // 사람 상태 '동의 완료', 임시 보관 삭제 예정일 해제
      const [person] = await harness.find('person', { person_id: personId });
      expect(person.status).toBe('CONSENTED');
      expect(person.delete_scheduled_at).toBeNull();
      // 기기 상태 '핀 설정 대기'
      const [device] = await harness.find('device', { device_id: deviceId });
      expect(device.status).toBe('AWAITING_PIN');

      // CoupleProfileChanged(E-1): 배우자 미동의여도 본인 몫으로 발행, 가장 보수적인 단계
      const events = await harness.outbox({ event_type: 'CoupleProfileChanged', channel: 'SERVICE_EVENT' });
      expect(events).toHaveLength(1);
      for (const field of ['pseudonym_id', 'weaker_fitness_level', 'age_band', 'region_code', 'consent_version', 'profile_version']) {
        expect(events[0].payload).toHaveProperty(field);
      }
      // 이름 · 전화번호는 싣지 않음
      for (const forbidden of ['name', 'phone_number', 'appellation']) {
        expect(events[0].payload).not.toHaveProperty(forbidden);
      }
    });

    it("'고칠게요' 항목이 있으면 고친 항목만 수정하고 반영함", async () => {
      // 출처: member-동의기록.puml:96 (opt) - '고칠게요' 항목 있음(걸음 빠르기 · 연령대 · 부부 닉네임)
      const { setupToken, personId } = await harness.seed('device.awaitingConsent');
      await api()
        .post('/consents')
        .set('Authorization', bearer(setupToken))
        .send({ ...agreeBoth(), profile_confirmation: 'CORRECT', corrections: { age_band: 'SIXTIES_EARLY' } })
        .expect(200);
      const info = await api().get('/me/info').set('Authorization', bearer(harness.token('parent', { person_id: personId }))).expect(200);
      expect(info.body.age_band).toBe('SIXTIES_EARLY');
    });
  });

  describe('3. 사건 발행 중계(비동기, 회원 서비스의 모든 사건 공통)', () => {
    it('미발행 사건 여러 건을 사건마다 발행하고 발행 완료로 표시, 발행 실패 건은 다음 주기에 다시 보냄', async () => {
      // 출처: member-동의기록.puml:146 (loop) - 사건마다(최소 한 번 전달, 받는 쪽은 사건 번호로 한 번만 반영)
      await harness.seed('outbox.pendingEvents', { count: 3, failSecond: true });
      const first = await harness.runRelayOnce('event');
      expect(first.processed).toBe(2);
      // 발행 실패 1건은 미발행으로 남고 다음 주기에 다시 시도
      expect(await harness.outbox({ channel: 'SERVICE_EVENT', status: 'PENDING' })).toHaveLength(1);
      const second = await harness.runRelayOnce('event');
      expect(second.processed).toBe(1);
      for (const e of harness.publishedEvents()) {
        // 봉투 규약(EventEnvelope)
        for (const field of ['event_id', 'event_type', 'schema_version', 'occurred_at']) {
          expect(e).toHaveProperty(field);
        }
      }
    });
  });
});

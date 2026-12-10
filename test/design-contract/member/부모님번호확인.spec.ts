/**
 * member - 부모님 번호 확인 (UFR-MEMB-010)
 * 시퀀스: docs/design/sequence/inner/member-부모님번호확인.puml
 * API: POST /signup/registrations, POST /signup/verifications/resend, POST /signup/verifications/confirm
 *
 * 설계 의도: 1번은 로그인 전 공개 경로(API Gateway는 요청 횟수 제한만), 2 · 3번은 1번에서 받은 자녀 링크 열쇠를 Gateway가 검증.
 * 자녀 동의 기록은 부모님 동의와 다른 기록이며 부모님 동의(UFR-MEMB-080)를 대신하지 않음.
 * 문구에 '본인확인 완료'를 쓰지 않음(법적 본인확인이 아닌 문자 수신 확인).
 */
import { api, bearer, expectErrorShape, expectNoRawPhone, harness } from './_support';

const registration = (overrides: Record<string, unknown> = {}) => ({
  parents: [
    { phone_number: '01011112222', appellation: '아버지' },
    { phone_number: '01033334444', appellation: '어머니' },
  ],
  child_phone_number: '01055556666',
  child_phone_consent: true,
  parents_notified: true,
  ...overrides,
});

describe('member - 부모님 번호 확인', () => {
  describe('1. 두 분 번호 등록', () => {
    it('두 번호가 모두 새 번호이면 201과 번호별 CODE_SENT · 자녀 링크 열쇠(72시간) 반환, 확인번호 문자 작업 적재', async () => {
      // 출처: member-부모님번호확인.puml:25 (main) - 번호 등록 요청(대리등록 시작)
      const res = await api().post('/signup/registrations').send(registration()).expect(201);

      // 응답 스키마(ParentRegistrationResponse)
      expect(typeof res.body.child_link_key).toBe('string');
      expect(typeof res.body.child_link_key_expires_at).toBe('string');
      expect(res.body.results).toHaveLength(2);
      for (const r of res.body.results) {
        expect(['CODE_SENT', 'ALREADY_REGISTERED']).toContain(r.status);
        expect(r.phone_number_masked).toMatch(/\*/);
        expect(typeof r.appellation).toBe('string');
      }
      expect(res.body.results.every((r: { status: string }) => r.status === 'CODE_SENT')).toBe(true);
      expectNoRawPhone(res.body);

      // 링크 열쇠 유효기간 = 72시간
      const hours = (Date.parse(res.body.child_link_key_expires_at) - Date.now()) / 3_600_000;
      expect(hours).toBeGreaterThan(71);
      expect(hours).toBeLessThanOrEqual(72.1);

      // 한 트랜잭션: 번호별 확인번호 문자 작업 2건, 사람은 '문자 확인 대기' 상태, 자녀 동의 기록은 부모님 동의와 별개
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'VerificationCodeSms' })).toHaveLength(2);
      const people = await harness.find('person', { status: 'AWAITING_SMS_CONFIRM' });
      expect(people.length).toBeGreaterThanOrEqual(2);
      expect(await harness.find('consent_record', { given_by: 'PARENT' })).toHaveLength(0);
    });

    it('이미 가입한 번호는 그 번호 대리등록만 멈추고 ALREADY_REGISTERED 반환', async () => {
      // 출처: member-부모님번호확인.puml:45 (main) - 번호별 진행 판단(domain 규칙): 이미 가입은 멈춤, 새 번호는 확인번호 단계
      await harness.seed('parent.consented', { phone: '01011112222' });
      const res = await api().post('/signup/registrations').send(registration()).expect(201);
      const statuses = res.body.results.map((r: { status: string }) => r.status).sort();
      expect(statuses).toEqual(['ALREADY_REGISTERED', 'CODE_SENT']);
    });

    it('010으로 시작하는 11자리가 아니거나 같은 번호 두 칸이거나 동의 · 확인 체크가 빠지면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-부모님번호확인.puml:29 (main) - 입력 검증
      const bad = [
        registration({ parents: [{ phone_number: '0211112222', appellation: '아버지' }, { phone_number: '01033334444', appellation: '어머니' }] }),
        registration({ parents: [{ phone_number: '01011112222', appellation: '아버지' }, { phone_number: '01011112222', appellation: '어머니' }] }),
        registration({ child_phone_consent: false }),
        registration({ parents_notified: false }),
      ];
      for (const body of bad) {
        const res = await api().post('/signup/registrations').send(body).expect(400);
        expectErrorShape(res, 'INVALID_INPUT');
        expect(Array.isArray(res.body.details)).toBe(true);
      }
    });
  });

  describe('2. 확인번호 다시 보내기', () => {
    it('같은 번호 하루 3회를 넘긴 4회째 요청이면 429 DAILY_LIMIT_EXCEEDED 반환', async () => {
      // 출처: member-부모님번호확인.puml:96 (alt) - 4회째 요청
      const { childLinkKey, phone } = await harness.seed('parent.awaitingSmsConfirm', { resendsToday: 3 });
      const res = await api()
        .post('/signup/verifications/resend')
        .set('Authorization', bearer(childLinkKey))
        .send({ phone_number: phone })
        .expect(429);
      expectErrorShape(res, 'DAILY_LIMIT_EXCEEDED');
      expect(res.headers['retry-after']).toBeDefined();
    });

    it('3회 이내이면 202와 remaining_today 반환, 앞 확인번호 폐기 · 새 확인번호 저장 · 문자 작업 적재', async () => {
      // 출처: member-부모님번호확인.puml:100 (else) - 3회 이내
      const { childLinkKey, phone } = await harness.seed('parent.awaitingSmsConfirm', { resendsToday: 1 });
      const res = await api()
        .post('/signup/verifications/resend')
        .set('Authorization', bearer(childLinkKey))
        .send({ phone_number: phone })
        .expect(202);

      // 응답 스키마(ResendAcceptedResponse)
      expect(res.body.accepted).toBe(true);
      expect(typeof res.body.remaining_today).toBe('number');
      expect(res.body.remaining_today).toBe(1);
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'VerificationCodeSms', status: 'PENDING' })).toHaveLength(1);
    });
  });

  describe('3. 확인번호 넣기', () => {
    const confirm = (key: string, phone: string, code: string) =>
      api().post('/signup/verifications/confirm').set('Authorization', bearer(key)).send({ phone_number: phone, verification_code: code });

    it('잠김 중이면 423 LOCKED와 unlock_at 반환', async () => {
      // 출처: member-부모님번호확인.puml:130 (alt) - 잠김 중
      const { childLinkKey, phone } = await harness.seed('verification.locked');
      const res = await confirm(childLinkKey, phone, '123456').expect(423);
      expectErrorShape(res, 'LOCKED');
      expect(typeof res.body.unlock_at).toBe('string');
    });

    it('확인번호가 틀리면 400 CODE_MISMATCH와 남은 횟수 반환, 3회째면 10분 잠김 기록', async () => {
      // 출처: member-부모님번호확인.puml:134 (else) - 확인번호 불일치
      const { childLinkKey, phone } = await harness.seed('parent.awaitingSmsConfirm', { wrongCount: 0 });
      const first = await confirm(childLinkKey, phone, '000000').expect(400);
      expectErrorShape(first, 'CODE_MISMATCH');
      expect(first.body.remaining_attempts).toBe(2);
      await confirm(childLinkKey, phone, '000000').expect(400);
      // 3회째 틀리면 잠김 시각이 기록됨
      const third = await confirm(childLinkKey, phone, '000000');
      expect([400, 423]).toContain(third.status);
      const [code] = await harness.find('verification_code', { phone_hash: phone });
      expect(code.locked_until).not.toBeNull();
    });

    it('확인번호가 맞고 두 분 모두 확인되면 200 PROFILE_SETUP 반환, 사람 상태 변경 · 확인번호 폐기', async () => {
      // 출처: member-부모님번호확인.puml:142 (else) - 일치
      const { childLinkKey, phone, personId, code } = await harness.seed('parent.awaitingSmsConfirm', { otherParentConfirmed: true });
      const res = await confirm(childLinkKey, phone, code).expect(200);

      // 응답 스키마(VerificationConfirmResponse)
      expect(res.body.confirmed).toBe(true);
      expect(res.body.next_step).toBe('PROFILE_SETUP');
      const [person] = await harness.find('person', { person_id: personId });
      expect(person.status).toBe('SMS_CONFIRMED');
      // 확인번호는 한 번만 씀
      const reuse = await confirm(childLinkKey, phone, code);
      expect(reuse.status).not.toBe(200);
    });

    it('한 분만 확인되면 WAIT_OTHER와 미확인 번호(마스킹)를 반환해 다음 단계로 가지 않음', async () => {
      // 출처: member-부모님번호확인.puml:154 (main) - 다음 단계 판단(domain 규칙): 두 분 모두 완료일 때만 '정보 준비'로
      const { childLinkKey, phone, code } = await harness.seed('parent.awaitingSmsConfirm', { otherParentConfirmed: false });
      const res = await confirm(childLinkKey, phone, code).expect(200);
      expect(res.body.next_step).toBe('WAIT_OTHER');
      expect(Array.isArray(res.body.unconfirmed_numbers)).toBe(true);
      expect(res.body.unconfirmed_numbers[0]).toMatch(/\*/);
    });

    it("응답 문구에 '본인확인 완료'를 쓰지 않음", async () => {
      // 출처: member-부모님번호확인.puml:159 (main) - note: 법적 본인확인이 아닌 문자 수신 확인
      const { childLinkKey, phone, code } = await harness.seed('parent.awaitingSmsConfirm', { otherParentConfirmed: true });
      const res = await confirm(childLinkKey, phone, code);
      expect(JSON.stringify(res.body)).not.toMatch(/본인확인 완료/);
    });
  });
});

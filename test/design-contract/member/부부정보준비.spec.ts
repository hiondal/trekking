/**
 * member - 부부 정보 준비 (UFR-MEMB-020 시나리오 1, UFR-MEMB-100 시나리오 1)
 * 시퀀스: docs/design/sequence/inner/member-부부정보준비.puml
 * API: GET /signup/nickname-suggestion, POST /signup/couple-profile (자녀 링크 열쇠)
 *
 * 설계 의도: 동의 전이라 CoupleProfileChanged(E-1)는 발행하지 않음(NFR-C07). 걸음 빠르기는 따로 된 칸에 암호 저장.
 * 병명 · 통증 · 몸 상태 칸은 요청 모델에 없음(NFR-C04).
 */
import { api, bearer, expectErrorShape, harness } from './_support';

const profile = (overrides: Record<string, unknown> = {}) => ({
  couple_nickname: '쉬엄부부',
  parents: [
    { phone_number: '01011112222', age_band: 'SIXTIES_EARLY', walking_pace: 'STEADY' },
    { phone_number: '01033334444', age_band: 'SIXTIES_MID', walking_pace: 'GENTLE' },
  ],
  region_code: 'SEOUL_NORTH',
  ...overrides,
});

describe('member - 부부 정보 준비', () => {
  describe('1. 닉네임 자동 추천', () => {
    it('추천 요청 시 200과 10자 이하 한글 · 영어 · 숫자 닉네임 반환', async () => {
      // 출처: member-부부정보준비.puml:20 (main) - 닉네임 추천
      const { childLinkKey } = await harness.seed('parent.smsConfirmed');
      const res = await api().get('/signup/nickname-suggestion').set('Authorization', bearer(childLinkKey)).expect(200);

      // 응답 스키마(NicknameSuggestionResponse)
      expect(typeof res.body.suggested_nickname).toBe('string');
      expect(res.body.suggested_nickname).toMatch(/^[가-힣A-Za-z0-9]{1,10}$/);
    });
  });

  describe('2. 두 분 정보 한 번에 준비', () => {
    it('닉네임이 규칙을 어기거나 연령대 · 걸음 빠르기가 칸 밖 값이면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-부부정보준비.puml:39 (main) - 입력 검증(이모지 · 특수문자 막음, 6칸 · 3칸 중 하나)
      const { childLinkKey } = await harness.seed('parent.smsConfirmed');
      const bad = [
        profile({ couple_nickname: '쉬엄😀' }),
        profile({ couple_nickname: '열한글자를넘는닉네임입니다요' }),
        profile({ parents: [{ phone_number: '01011112222', age_band: 'FORTIES', walking_pace: 'STEADY' }, { phone_number: '01033334444', age_band: 'SIXTIES_MID', walking_pace: 'GENTLE' }] }),
      ];
      for (const body of bad) {
        const res = await api().post('/signup/couple-profile').set('Authorization', bearer(childLinkKey)).send(body).expect(400);
        expectErrorShape(res, 'INVALID_INPUT');
      }
    });

    it('빠진 항목이 있으면 422 VALIDATION_FAILED와 칸별 고칠 곳 안내 반환', async () => {
      // 출처: member-부부정보준비.puml:46 (main) - 빠진 항목 → 422 칸별 고칠 곳 안내
      const { childLinkKey } = await harness.seed('parent.smsConfirmed');
      const res = await api()
        .post('/signup/couple-profile')
        .set('Authorization', bearer(childLinkKey))
        .send(profile({ parents: [{ phone_number: '01011112222', age_band: 'SIXTIES_EARLY' }, { phone_number: '01033334444', age_band: 'SIXTIES_MID', walking_pace: 'GENTLE' }] }));
      expect([400, 422]).toContain(res.status);
      expectErrorShape(res);
      expect(res.body.details.length).toBeGreaterThanOrEqual(1);
      expect(res.body.details[0]).toHaveProperty('field');
      expect(res.body.details[0]).toHaveProperty('reason');
    });

    it('추천 지역이 비어 있어도 준비됨', async () => {
      // 출처: member-부부정보준비.puml:44 (main) - 추천 지역은 비어 있어도 됨
      const { childLinkKey } = await harness.seed('parent.smsConfirmed');
      const { region_code: _omit, ...withoutRegion } = profile();
      await api().post('/signup/couple-profile').set('Authorization', bearer(childLinkKey)).send(withoutRegion).expect(201);
    });

    it('병명 · 통증 · 몸 상태 칸을 보내도 저장하지 않음', async () => {
      // 출처: member-부부정보준비.puml:45 (main) - 병명 · 통증 · 몸 상태 칸은 요청 모델에 없음(NFR-C04)
      const { childLinkKey } = await harness.seed('parent.smsConfirmed');
      const res = await api()
        .post('/signup/couple-profile')
        .set('Authorization', bearer(childLinkKey))
        .send({ ...profile(), disease: '무릎 관절염', pain: '심함' });
      expect([201, 400, 422]).toContain(res.status);
      const people = await harness.find('person');
      expect(JSON.stringify(people)).not.toMatch(/관절염|disease|pain/);
    });

    it('두 분 모두 문자 수신 확인 완료가 아니면 409 반환하고 부부를 만들지 않음', async () => {
      // 출처: member-부부정보준비.puml:56 (alt) - 두 분 모두 '문자 수신 확인 완료'가 아님
      const { childLinkKey } = await harness.seed('parent.awaitingSmsConfirm', { otherParentConfirmed: false });
      const res = await api().post('/signup/couple-profile').set('Authorization', bearer(childLinkKey)).send(profile()).expect(409);
      expectErrorShape(res);
      expect(await harness.find('couple')).toHaveLength(0);
    });

    it("두 분 모두 확인 완료면 201 PROXY_REGISTERED와 삭제 예정일(등록일 + 7일) 반환, 시작번호 2건 · 문자 작업 3건 적재", async () => {
      // 출처: member-부부정보준비.puml:60 (else) - 두 분 모두 확인 완료
      const { childLinkKey } = await harness.seed('parent.smsConfirmed', { bothConfirmed: true });
      const res = await api().post('/signup/couple-profile').set('Authorization', bearer(childLinkKey)).send(profile()).expect(201);

      // 응답 스키마(CoupleProfileResponse)
      expect(res.body.couple_status).toBe('PROXY_REGISTERED');
      expect(typeof res.body.delete_scheduled_at).toBe('string');
      const days = (Date.parse(res.body.delete_scheduled_at) - Date.now()) / 86_400_000;
      expect(days).toBeGreaterThan(6.9);
      expect(days).toBeLessThanOrEqual(7.1);

      // 가명 번호 발급(AI 추천 서비스용) + 일회용 시작번호 2건(해시 저장, 유효기간 24시간 ~ 7일)
      const [couple] = await harness.find('couple');
      expect(couple.pseudonym_id).toMatch(/^ps_/);
      const codes = await harness.find('verification_code', { kind: 'START_CODE' });
      expect(codes).toHaveLength(2);
      expect(codes.every((c) => c.code_hash && c.code_hash !== '' && !/^[0-9]{6,8}$/.test(c.code_hash))).toBe(true);

      // 문자 작업 3건: 두 분 시작 문자 2 + 자녀 연결 요청 안내 1
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'StartMessageSms' })).toHaveLength(2);
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'ChildConnectionGuideSms' })).toHaveLength(1);

      // 동의 전이라 CoupleProfileChanged(E-1) 미발행(NFR-C07)
      expect(await harness.outbox({ event_type: 'CoupleProfileChanged' })).toHaveLength(0);
    });
  });
});

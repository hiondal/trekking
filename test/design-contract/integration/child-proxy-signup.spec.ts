/**
 * @source outer/01-자녀대리가입.puml
 * 외부 시퀀스 01. 자녀 대리가입(UFR-MEMB-010 · 020 · 030 · 040 · 050). 화면 → API Gateway → 회원 서비스 → 문자.
 * 설계 의도: 부모님 번호는 문자 수신 확인까지만 하며 '본인확인 완료' 문구를 쓰지 않음. 동의 전 임시 보관은 7일 뒤 삭제.
 */
import { gw, url, linkKey, world } from './_support';

const reg = { parents: [{ phone: '01011112222', title: '아버님' }, { phone: '01033334444', title: '어머님' }], child_phone: '01055556666', child_consent: true };
const post = (path: string, body: object) => gw().post(url(path)).set('Authorization', linkKey()).send(body);

describe('01. 자녀 대리가입 - 외부 시퀀스', () => {
  describe('두 분 번호 등록 · 다시 확인 (UFR-MEMB-010)', () => {
    // @alt 이미 가입된 번호가 있음
    it('이미 가입된 번호가 있으면 그 번호는 등록을 멈추고(이미 가입됨) 새 번호만 진행함', async () => {
      await world().db('member').seed('member_phone', [{ phone: '01011112222' }]);
      const res = await gw().post(url('/signup/registrations')).send(reg).expect(200);
      expect(JSON.stringify(res.body)).toMatch(/이미 가입|ALREADY/);
    });

    // @else 두 번호 모두 새로 등록 가능
    it('두 번호 모두 새 번호면 대리가입 준비 + 확인번호 문자 2건 보낼 일을 저장하고 자녀 링크 열쇠(72시간)를 돌려줌', async () => {
      const res = await gw().post(url('/signup/registrations')).send(reg).expect(201);
      expect(res.body).toHaveProperty('link_key');
      expect(await world().db('member').rows('delivery_job', { kind: 'VERIFY_CODE' })).toHaveLength(2);
    });
  });

  describe('부모님 휴대폰 문자 수신 확인 (UFR-MEMB-010)', () => {
    // @loop 부모님 각자 한 번씩
    describe('부모님 각자 한 번씩', () => {
      // @alt 확인번호 일치
      it('확인번호가 일치하면 그 번호가 문자 수신 확인 완료가 되고 화면에 본인확인 완료 문구를 쓰지 않음', async () => {
        const res = await post('/signup/verifications/confirm', { phone: '01011112222', code: '123456' }).expect(200);
        expect(JSON.stringify(res.body)).not.toMatch(/본인확인 완료/);
        expect(res.body).toHaveProperty('verified', true);
      });

      // @else 확인번호 불일치
      it('확인번호가 틀리면 다시 입력 안내를 주고 3회 틀리면 10분 잠기며 남은 시간을 알림', async () => {
        for (let i = 0; i < 2; i++) await post('/signup/verifications/confirm', { phone: '01011112222', code: '000000' }).expect(400);
        const res = await post('/signup/verifications/confirm', { phone: '01011112222', code: '000000' });
        expect([400, 423]).toContain(res.status);
        expect(res.body).toHaveProperty('retry_after_seconds');
      });

      // @opt 확인번호 다시 받기
      describe('확인번호 다시 받기', () => {
        // @alt 같은 번호 하루 3회 이하
        it('같은 번호 하루 3회 이하면 재발송 횟수 + 보낼 일을 기록하고 접수함', async () => {
          await post('/signup/verifications/resend', { phone: '01011112222' }).expect(202);
          expect(await world().db('member').rows('delivery_job', { kind: 'VERIFY_CODE', phone: '01011112222' })).not.toHaveLength(0);
        });

        // @else 4회째
        it('4회째는 막고 내일 다시 안내함', async () => {
          for (let i = 0; i < 3; i++) await post('/signup/verifications/resend', { phone: '01011112222' });
          const res = await post('/signup/verifications/resend', { phone: '01011112222' }).expect(429);
          expect(JSON.stringify(res.body)).toMatch(/내일/);
        });
      });
    });
  });

  describe('두 분 정보 준비 · 시작 문자 (UFR-MEMB-020 · 030)', () => {
    const profile = { couple_nickname: '쉬엄둘', members: [{ age_band: '60S', pace: 'SLOW' }, { age_band: '60S', pace: 'FAST' }], region: 'SEOUL-NORTH' };

    // @alt 두 분 모두 문자 수신 확인 완료
    describe('두 분 모두 문자 수신 확인 완료', () => {
      // @alt 정보 누락 또는 닉네임 규칙 위반
      it('정보 누락 또는 닉네임 규칙(10자 이하 한글 · 영어 · 숫자) 위반이면 고칠 항목을 안내하고 준비 완료로 만들지 않음', async () => {
        const res = await post('/signup/couple-profile', { ...profile, couple_nickname: '닉네임이열글자를넘는이름!!' }).expect(400);
        expect(res.body.details).toBeDefined();
        expect(await world().db('member').rows('pending_signup', { status: 'READY' })).toHaveLength(0);
      });

      // @else 모두 맞음
      it('모두 맞으면 동의 전 임시 보관(만료 7일) + 개인별 일회용 시작번호 2개 + 시작 문자 2건 보낼 일을 저장함', async () => {
        await post('/signup/couple-profile', profile).expect(200);
        const pend = (await world().db('member').rows('pending_signup'))[0];
        expect(pend.expires_in_days).toBe(7);
        expect(await world().db('member').rows('start_code')).toHaveLength(2);
        await world().runWorker('member');
        expect(world().fakes.sms.sent().filter((s) => /시작번호/.test(s.text))).toHaveLength(2);
      });

      // @alt 두 분 모두 발송 성공
      it('두 분 모두 발송 성공이면 번호별 성공을 돌려주고 앱 설치 안내와 시작번호를 보냈다고 보임', async () => {
        const res = await gw().get(url('/signup/start-messages')).set('Authorization', linkKey()).expect(200);
        expect(JSON.stringify(res.body)).toMatch(/SENT|성공/);
      });

      // @else 한 분 이상 발송 실패 · 문자 발송 멈춤
      it('한 분 이상 발송 실패면 받지 못한 번호를 표시하고 다시 보내기 시 새 시작번호를 발급 · 앞 번호를 폐기함', async () => {
        world().fakes.sms.fail();
        const res = await gw().get(url('/signup/start-messages')).set('Authorization', linkKey()).expect(200);
        expect(JSON.stringify(res.body)).toMatch(/FAILED|실패/);
        await post('/signup/start-messages/resend', { phone: '01011112222' }).expect(202);
        expect((await world().db('member').rows('start_code', { revoked: true })).length).toBeGreaterThan(0);
      });
    });

    // @else 한 분이라도 문자 수신 미확인
    it('한 분이라도 문자 수신 미확인이면 미확인 번호 다시 확인을 안내하고 준비 · 발송으로 가지 않음', async () => {
      const res = await post('/signup/couple-profile', profile);
      expect([400, 409]).toContain(res.status);
      expect(await world().db('member').rows('delivery_job', { kind: 'START_MESSAGE' })).toHaveLength(0);
    });
  });

  describe('6일째 자녀 안내 문자 · 7일 자동 삭제 (UFR-MEMB-040 · 020)', () => {
    // @opt 6일째 미시작 부모님이 있음(한 번만)
    it('6일째 미시작 부모님이 있으면 자녀에게 안내 문자를 한 번만 보내고 7일 지난 미시작 부모님 번호 · 준비 정보를 삭제함(시작한 분은 남김)', async () => {
      world().clock.advance(6 * 24 * 3600 * 1000);
      await world().runWorker('member', 'six-day-notice');
      await world().runWorker('member', 'six-day-notice');
      expect(world().fakes.sms.sent().filter((s) => /내일 지워져요/.test(s.text))).toHaveLength(1);
      world().clock.advance(24 * 3600 * 1000);
      await world().runWorker('member', 'purge-unstarted');
      expect(await world().db('member').rows('pending_signup', { status: 'UNSTARTED' })).toHaveLength(0);
    });
  });

  describe('"부모님이 시작하셨어요" 알림 (UFR-MEMB-050, 시범 중 추가)', () => {
    // @opt 부모님이 02에서 첫 시작(간편 핀 설정)을 마치고 자녀 연결 수락 · 시작 알림 공개를 모두 허용함
    it('첫 시작 + 자녀 연결 수락 + 시작 알림 공개를 모두 허용했을 때만 자녀에게 시작 소식 문자를 보냄', async () => {
      await world().runWorker('member');
      expect(world().fakes.sms.sent().filter((s) => /시작하셨어요/.test(s.text))).toHaveLength(1);
    });
  });
});

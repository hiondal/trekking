/**
 * @source outer/10-자녀응원보내기.puml
 * 외부 시퀀스 10. 자녀 응원 미리 보내기 · 나들이 마침 안내(UFR-WALK-330 · 340). 앱 설치 없음, 돈 · 선물 보내기 칸 0개.
 * 설계 의도: 저장된 응원은 05의 쉼 시작에서 받는 부모님 휴대폰에 열림. 걷는 중 자녀 쪽 실시간 안내 0건.
 * 마침 안내 문자는 회원 서비스가 부모님별 공개 설정으로 거름(실시간 위치 · 경로 · 쉬는 중 · 화장실 · 체력 0건).
 */
import { gw, url, linkKey, world, phone } from './_support';

const linkInfo = (key = linkKey()) => gw().get(url('/child-link')).set('Authorization', key);
const sendCheer = (to: string) => gw().post(url('/child-link/cheers')).set('Authorization', linkKey())
  .send({ to_parent: to, phrase: '천천히 쉬엄쉬엄', sender_title: '딸' });

describe('10. 자녀 응원 미리 보내기 · 나들이 마침 안내 - 외부 시퀀스', () => {
  describe('응원 화면 열기 (UFR-WALK-330 시나리오 1)', () => {
    // @alt 링크 만료(72시간 지남)
    it('링크가 72시간 지나면 401 만료로 새 링크를 문자로 받기만 보이고 요청하면 202 접수 + 문자 아웃박스 → 새 링크 문자가 도착함', async () => {
      await linkInfo('Bearer expired-link').expect(401);
      await gw().get(url('/child-link/reissue')).set('Authorization', 'Bearer expired-link').expect(202);
      await world().runWorker('member');
      expect(world().fakes.sms.sent().filter((s) => /링크/.test(s.text))).toHaveLength(1);
    });

    // @else 처음과 다른 휴대폰에서 열림
    it('처음과 다른 휴대폰에서 열면 내 휴대폰 번호 확인이 필요하고 자녀 번호 대조가 확인되면 이어서 조회함', async () => {
      const first = await linkInfo('Bearer other-device-link');
      expect(first.body.code).toMatch(/PHONE_VERIFICATION_REQUIRED/);
      await gw().post(url('/child-link/device-verification')).set('Authorization', 'Bearer other-device-link').send({ child_phone: '01055556666' }).expect(200);
      await linkInfo('Bearer other-device-link').expect(200);
    });

    // @else 유효한 링크
    describe('유효한 링크', () => {
      it('링크 열쇠(범위 · 72시간)를 검증하고 자녀와 부모님별 연결 수락 상태(수락한 분 · 아직 안 한 분)를 돌려줌', async () => {
        const res = await linkInfo().expect(200);
        expect(res.body.parents[0]).toHaveProperty('accepted');
      });

      // @alt 수락한 부모님이 없음
      it('수락한 부모님이 없으면 먼저 부모님 연결 요청(→ 11)을 안내하고 응원 · 부모님 정보에 접근할 수 없음', async () => {
        const res = await sendCheer('parent-not-accepted');
        expect(res.status).toBe(403);
        expect(JSON.stringify((await linkInfo().expect(200)).body)).not.toMatch(/위치|체력/);
      });

      // @else 수락한 부모님이 있음
      it('수락한 부모님이 있으면 수락한 분과 아직 안 한 분을 나눠 보여 줌', async () => {
        const res = await linkInfo().expect(200);
        expect(res.body.parents.some((p: any) => p.accepted)).toBe(true);
      });
    });
  });

  describe('응원 미리 보내기 (UFR-WALK-330 시나리오 2)', () => {
    // @alt 한도 안
    it('받는 부모님이 수락한 분이고 다음 나들이에 열릴 응원 한도 안이면 201 응원이 저장됨(다음 나들이 쉼에서 열림)', async () => {
      const res = await sendCheer('parent-a').expect(201);
      expect(res.body).toHaveProperty('cheer_id');
      expect(await world().db('outing').rows('cheer', { status: 'WAITING' })).toHaveLength(1);
    });

    // @else 한도 넘음
    it('다음 나들이에 열릴 응원 한도(설정값)를 넘으면 409 가득 참을 돌려줌', async () => {
      for (let i = 0; i < 10; i++) await sendCheer('parent-a');
      await sendCheer('parent-a').expect(409);
    });

    // @else 수락하지 않은 부모님
    it('수락하지 않은 부모님께는 403 보낼 수 없음(수락한 분께만 보낼 수 있음 안내)', async () => {
      const res = await sendCheer('parent-b').expect(403);
      expect(res.body).toHaveProperty('message');
    });

    it('응원 화면에는 돈 · 선물 보내기 칸이 없고 걷는 중 자녀 쪽 실시간 안내가 0건임', async () => {
      await phone('child').tap('응원 화면 열기');
      expect(phone('child').screen()).not.toMatch(/송금|선물|결제/);
      expect(world().fakes.sms.sent().filter((s) => /걷는 중|실시간/.test(s.text))).toHaveLength(0);
    });
  });

  describe('나들이 마침 안내 (UFR-WALK-340, C)', () => {
    const e5 = { type: 'OutingFinished', payload: { event_id: 'e5-1', outing_id: 'o-1', pseudonym_id: 'ps_a', course_id: 'c-1', completed: true, rest_count: 3, opened_cheer_count: 2 } };

    it('E-5는 회원 구독 대기열로 전달되어 나들이 번호로 중복 제거하고 부모님별 공개 설정에서 켠 항목만 안내 문자에 담음', async () => {
      await world().db('member').seed('visibility', [{ parent: 'parent-a', finished: true, rest_count: false, opened_cheers: true }]);
      await world().bus.deliver('member', e5);
      await world().bus.deliver('member', e5);
      await world().runWorker('member');
      const sms = world().fakes.sms.sent().filter((s) => /나들이를 마치셨어요/.test(s.text));
      expect(sms).toHaveLength(1);
      expect(sms[0].text).toMatch(/응원 2/);
      expect(sms[0].text).not.toMatch(/쉼 3|3회/);
    });

    it('안내 문자와 화면에는 실시간 위치 · 경로 · 쉬는 중 · 화장실 · 체력 · 우리 쉼 누른 사람 구분이 0건임', async () => {
      world().fakes.sms.sent().forEach((s) => expect(s.text).not.toMatch(/위치|경로|쉬는 중|화장실|체력|누른 사람/));
    });
  });
});

/**
 * @source outer/11-자녀연결요청수락.puml
 * 외부 시퀀스 11. 자녀 연결 요청 · 부모님 수락(UFR-MEMB-100 · 110 · 120).
 * 설계 의도: 대리등록을 도운 자녀도 자동 연결 0건. 연결 수락과 정보 공개 동의는 따로 기록하며 공개 설정은 모두 꺼짐으로 시작.
 * 공개 설정은 함께 걷기 시작 때 S-3로 한 번 받아 나들이에 고정함(05). 마침 안내 문자(10)는 이 설정으로 거름.
 */
import { gw, url, auth, linkKey, world, phone } from './_support';

const linkScreen = (key = linkKey()) => gw().get(url('/child-link')).set('Authorization', key);
const requestConnect = () => gw().post(url('/child-link/connection-requests')).set('Authorization', linkKey())
  .send({ parent: 'parent-a', child_name: '김딸', child_title: '딸' });
const respond = (id: string, accept: boolean) => gw().get(url(`/me/connection-requests/${id}/response`)).set('Authorization', auth('parentA')).query({ accept });

describe('11. 자녀 연결 요청 · 부모님 수락 - 외부 시퀀스', () => {
  describe('대리등록 자녀에게 안내 문자 (UFR-MEMB-100 시나리오 1)', () => {
    it('01 대리가입을 마치면 연결 요청 화면 링크 문자(링크 열쇠 72시간)를 아웃박스에 적고 작업자가 보내 부모님 수락 후 응원 가능 안내가 도착함', async () => {
      await world().runWorker('member');
      expect(world().fakes.sms.sent().filter((s) => /수락 후 응원/.test(s.text))).toHaveLength(1);
    });
  });

  describe('연결 요청 (UFR-MEMB-100 시나리오 2)', () => {
    // @alt 링크 만료
    it('링크가 만료되면 401을 돌려주고 새 링크를 문자로 받기만 보임(새 링크 문자는 10과 같은 흐름)', async () => {
      await linkScreen('Bearer expired-link').expect(401);
    });

    // @else 처음과 다른 휴대폰
    it('처음과 다른 휴대폰이면 내 휴대폰 번호 확인 후 이어서 진행함', async () => {
      const res = await linkScreen('Bearer other-device-link');
      expect(res.body.code).toMatch(/PHONE_VERIFICATION_REQUIRED/);
    });

    // @else 유효한 링크
    it('유효한 링크면 요청 가능한 부모님 호칭 목록만 돌려주고 부모님 정보는 보이지 않음', async () => {
      const res = await linkScreen().expect(200);
      res.body.parents.forEach((p: any) => expect(Object.keys(p).sort()).toEqual(expect.arrayContaining(['title']))); 
      expect(JSON.stringify(res.body)).not.toMatch(/phone|age_band|pace/);
    });

    it('연결 요청은 부모님별로 기록하고 같은 자녀가 같은 부모님께 다시 요청하면 한 건으로 묶으며 201 수락 대기를 돌려줌(연결 전 응원 · 부모님 정보 접근 불가)', async () => {
      await requestConnect().expect(201);
      await requestConnect().expect(201);
      expect(await world().db('member').rows('connection_request', { parent: 'parent-a' })).toHaveLength(1);
    });
  });

  describe('부모님별 수락 · 거절 (UFR-MEMB-110)', () => {
    it('메인 병렬 요청으로 이 부모님 앞으로 온 대기 중 요청(자녀 이름 · 호칭)만 받고 메인 위쪽 띠에 딸이 연결을 요청했어요를 보임', async () => {
      const res = await gw().get(url('/me/connection-requests')).set('Authorization', auth('parentA')).expect(200);
      expect(res.body.items).toHaveLength(1);
      await phone('parentA').tap('메인 열기', { pending_child_requests: 1 });
      expect(phone('parentA').screen()).toMatch(/딸이 연결을 요청했어요/);
    });

    // @alt 수락
    it('수락하면 이 부모님과 자녀만 연결 기록하고(배우자 자동 연결 0건) 공개 설정은 모두 꺼짐으로 시작함', async () => {
      await respond('req-1', true).expect(200);
      expect(await world().db('member').rows('child_connection', { parent: 'parent-a' })).toHaveLength(1);
      expect(await world().db('member').rows('child_connection', { parent: 'parent-b' })).toHaveLength(0);
      const vis = (await world().db('member').rows('visibility', { parent: 'parent-a' }))[0];
      expect(Object.values(vis).filter((v) => v === true)).toHaveLength(0);
    });

    // @else 거절
    it('거절하면 거절을 기록하고 결과 문자를 아웃박스에 적어 200 거절됨을 돌려줌(연결하지 않음)', async () => {
      await respond('req-2', false).expect(200);
      expect(await world().db('member').rows('child_connection')).toHaveLength(0);
      expect(await world().db('member').rows('delivery_job', { kind: 'CONNECTION_RESULT' })).toHaveLength(1);
    });

    describe('결과 문자', () => {
      // @alt 문자 발송 성공
      it('문자 발송 성공이면 자녀에게 엄마와 연결됐어요 또는 연결되지 않았어요 결과 문자가 도착함', async () => {
        await world().runWorker('member');
        expect(world().fakes.sms.sent().filter((s) => /연결됐어요|연결되지 않았어요/.test(s.text))).toHaveLength(1);
      });

      // @else 문자 발송 실패
      it('문자 발송이 재시도 · 차단기 뒤에도 실패하면 발송 완료로 처리하지 않고 자녀는 같은 링크 화면에서 결과를 확인함', async () => {
        world().fakes.sms.fail();
        await world().runWorker('member');
        expect((await world().db('member').rows('delivery_job', { kind: 'CONNECTION_RESULT' }))[0].status).not.toBe('SENT');
        await linkScreen().expect(200);
      });
    });
  });

  describe('자녀가 링크 화면에서 결과 확인', () => {
    // @alt 수락한 부모님 있음
    it('수락한 부모님이 있으면 엄마 연결됨 + 응원 보내기(→ 10)를 보임', async () => {
      const res = await linkScreen().expect(200);
      expect(res.body.parents.find((p: any) => p.accepted)).toBeDefined();
    });

    // @else 거절
    it('거절이면 연결되지 않았어요를 보이고 다시 요청할 수 있음', async () => {
      const res = await linkScreen().expect(200);
      expect(res.body.parents.find((p: any) => p.status === 'REJECTED')?.can_request_again).toBe(true);
    });
  });

  describe('자녀에게 보이는 범위 설정 (UFR-MEMB-120)', () => {
    it('공개 설정 조회는 이 부모님의 그 자녀 항목별 켬 · 끔(처음엔 모두 꺼짐)을 돌려주고 실시간 위치 등은 늘 안 보임으로 표시함', async () => {
      const res = await gw().get(url('/me/visibility-settings')).set('Authorization', auth('parentA')).expect(200);
      expect(res.body.items.filter((i: any) => i.on)).toHaveLength(0);
      expect(res.body.always_hidden).toEqual(expect.arrayContaining(['live_location']));
    });

    it('항목별 켬 · 끔을 연결 수락과 따로 기록하고 엄마 켬 · 아빠 끔이면 엄마 것만 자녀에게 보임', async () => {
      await gw().patch(url('/me/visibility-settings')).set('Authorization', auth('parentA')).send({ child_id: 'child-1', items: { finished: true } }).expect(200);
      expect(await world().db('member').rows('visibility', { parent: 'parent-a', finished: true })).toHaveLength(1);
      expect(await world().db('member').rows('visibility', { parent: 'parent-b', finished: true })).toHaveLength(0);
    });
  });
});

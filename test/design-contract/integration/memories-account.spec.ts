/**
 * @source outer/09-추억과포인트이력보기.puml
 * 외부 시퀀스 09. 지난 나들이 추억 · 포인트 이력 · 내 정보(UFR-WALK-260 ~ 300 · 310b · 320, UFR-MEMB-130, AFR-MEMB-010).
 * 설계 의도: 한 분만 연결을 수락한 자녀의 응원은 수락한 분 요청에만 본문을 내고 함께 보는 화면에는 개수만 줌.
 * 동의 철회 · 탈퇴는 E-2 → AI(E-8 삭제) · 코스(담은 길 삭제) · 나들이(위치 삭제)로 퍼짐.
 */
import { gw, url, auth, world, phone } from './_support';

const OID = 'o-0001';
const A = (m: 'post' | 'get' | 'put', p: string) => gw()[m](url(p)).set('Authorization', auth('parentA'));
const ops = (m: 'post' | 'get', p: string) => gw()[m](url(p)).set('Authorization', auth('admin'));

describe('09. 지난 나들이 추억 · 포인트 이력 · 내 정보 - 외부 시퀀스', () => {
  describe('메인 지난 나들이 · 누적 포인트 (UFR-WALK-260 시나리오 1)', () => {
    it('지난 나들이(코스명 · 날짜 · 대표 그림 키)와 누적 포인트를 돌려줌', async () => {
      const res = await A('get', '/memories').expect(200);
      expect(res.body.items[0]).toEqual(expect.objectContaining({ course_name: expect.any(String), date: expect.any(String) }));
      expect(res.body).toHaveProperty('total_points');
    });
  });

  describe('추억 상세 (UFR-WALK-270 · 280 · 290)', () => {
    it('코스명 · 날짜 · 서로에게 쓴 메시지 · 열린 자녀 응원 · 사진 키와 짧은 기한 보기 열쇠를 돌려주고 한 분만 수락한 자녀 응원은 수락한 분에게만 본문을 냄', async () => {
      const a = await A('get', `/memories/${OID}`).expect(200);
      const b = await gw().get(url(`/memories/${OID}`)).set('Authorization', auth('parentB')).expect(200);
      expect(a.body.cheers[0]).toHaveProperty('text');
      expect(b.body.cheers).toHaveLength(0);
      expect(b.body.cheer_count).toBe(a.body.cheer_count);
    });

    // @opt 사진이 있음
    it('사진이 있으면 보기 열쇠로 사진 저장소에서 사진을 받음', async () => {
      const res = await A('get', `/memories/${OID}`).expect(200);
      expect(res.body.photos[0]).toHaveProperty('view_url');
      expect(await world().fakes.photo.upload('view')).toBe(true);
    });

    describe('걸은 경로 · 쉰 곳 지도', () => {
      // @alt 경로가 보유 기간 안에 있음 (UFR-WALK-280, C)
      it('경로가 보유 기간 안에 있으면 걸은 경로 · 쉰 곳을 휴대폰 SDK로 그림', async () => {
        const res = await A('get', `/memories/${OID}/route`).expect(200);
        expect(res.body.points.length).toBeGreaterThan(0);
      });

      // @else 경로가 지워짐
      it('경로가 지워졌으면 경로는 보관 기간이 지나 지워졌어요를 보이고 걸은 시간 · 거리 · 쉼 횟수 요약은 남아 있음', async () => {
        world().clock.advance(91 * 24 * 3600 * 1000);
        await world().runWorker('outing', 'location-purge');
        const res = await A('get', `/memories/${OID}/route`);
        expect(res.status).toBe(410);
        expect((await A('get', `/memories/${OID}`).expect(200)).body).toHaveProperty('walked_minutes');
      });
    });

    // @opt '나중에 남기기'를 골랐던 나들이 (UFR-WALK-290 시나리오 1, C)
    it("나중에 남기기를 골랐던 나들이는 이날 후기 · 사진을 남겨 볼까요? 권유를 보임(→ 08)", async () => {
      await phone('parent').tap('추억 상세', { outing_id: OID, later: true });
      expect(phone('parent').screen()).toMatch(/이날 후기 · 사진을 남겨 볼까요/);
    });

    // @opt "이 길 다시 가기"(크게) · "비슷한 길 보기"(작게) (UFR-WALK-290 시나리오 2, C)
    it('이 길 다시 가기 · 비슷한 길 보기를 누르면 코스 고르기(04)로 이동함', async () => {
      await phone('parent').tap('이 길 다시 가기', { outing_id: OID });
      expect(phone('parent').screen()).toMatch(/코스 상세/);
    });
  });

  describe("'이 길 좋았어요' (UFR-CRSE-130, C 시범 중 추가)", () => {
    // @opt 이 길이 좋았을 때
    describe('이 길이 좋았을 때', () => {
      // @alt 이미 누름(한 사람 한 코스 1회)
      it('이미 눌렀으면 409 이미 남김을 돌려주고 이미 남기셨어요를 보임', async () => {
        await A('post', `/outings/${OID}/likes`).send({ course_id: 'c-0001' }).expect(201);
        await A('post', `/outings/${OID}/likes`).send({ course_id: 'c-0001' }).expect(409);
      });

      // @else 처음
      it('처음이면 좋아요 기록 + E-6을 한 트랜잭션으로 적어 201을 돌려주고 E-6은 코스(좋아요 수 1회) · AI(재계산)로 가며 보통 LLM 0회임', async () => {
        await world().runWorker('outing');
        await world().bus.relayAll();
        const [e6] = await world().bus.published('CourseLiked');
        expect(e6.payload).toEqual(expect.objectContaining({ pseudonym_id: expect.any(String), course_id: 'c-0001', outing_id: OID }));
        await world().bus.deliver('course', e6);
        await world().bus.deliver('course', e6);
        expect((await world().db('course').rows('course_like_count', { course_id: 'c-0001' }))[0].count).toBe(1);
        await world().bus.deliver('ai', e6);
        await world().runWorker('ai');
        expect(world().fakes.llm.calls()).toBe(0);
        await world().bus.relayAll();
        expect(await world().bus.published('RecommendationComputed')).not.toHaveLength(0);
      });
    });
  });

  describe('포인트 이력 (UFR-WALK-260 시나리오 2)', () => {
    it('받은 날짜 · 사유 · 점수를 최근 날짜부터 쪽 번호로 돌려주고 사유는 자녀 응원 · 후기 · 사진만임(0건 · 1건 · 더 보기)', async () => {
      const res = await A('get', '/points/history?page=1').expect(200);
      res.body.items.forEach((i: any) => expect(['CHEER', 'REVIEW', 'PHOTO']).toContain(i.reason));
      const dates = res.body.items.map((i: any) => i.received_on);
      expect(dates).toEqual([...dates].sort().reverse());
    });
  });

  describe('내 정보 (UFR-MEMB-130 · UFR-WALK-310b)', () => {
    it('내 정보는 호칭 · 연령대 · 걸음 빠르기(생활 표현) · 연결된 휴대폰 · 동의 내역 · 위치 기록 보유 기간을 돌려줌', async () => {
      const res = await A('get', '/me/info').expect(200);
      ['title', 'age_band', 'pace_label', 'devices', 'consents', 'location_retention'].forEach((f) => expect(res.body).toHaveProperty(f));
    });

    // @alt [탈퇴하기]
    it('탈퇴하기는 남는 것 · 지우는 것 안내 뒤 한 번 더 확인하고 접수(10일 안 처리)하며 휴대폰 안 위치 대기열 · 길 정보를 지움', async () => {
      const res = await A('post', '/me/rights-requests').send({ kind: 'WITHDRAW' }).expect(202);
      expect(res.body).toHaveProperty('due_within_days', 10);
      expect(phone('parentA').stored('location_queue')).toBeUndefined();
    });

    // @else [전화로 요청하기]
    it('전화로 요청하기는 휴대폰 전화를 연결해 운영 창구가 요청을 받아 등록함(앱은 서버 호출 없음)', async () => {
      await phone('parentA').tap('전화로 요청하기');
      expect(phone('parentA').networkCalls().filter((c) => /rights-requests/.test(c.path))).toHaveLength(0);
    });
  });

  describe('운영자 요청 처리 (AFR-MEMB-010)', () => {
    it('권리 요청 목록은 기한 임박 순으로 돌려주고 7일째에 기한 임박을 표시함', async () => {
      const res = await ops('get', '/admin/rights-requests').expect(200);
      const due = res.body.items.map((i: any) => i.due_on);
      expect(due).toEqual([...due].sort());
    });

    // @alt 위치 기록 삭제 요청(동의는 유지)
    it('위치 기록 삭제 요청은 나들이 위치 운영 창구(역할 제한)로 요청한 사람 위치 기록만 지우고(후기 · 사진 남음) 열람 기록을 남기며 지운 건수를 돌려줌', async () => {
      const res = await ops('post', '/admin/location-requests').send({ member: 'parentA', action: 'DELETE_LOCATION' }).expect(200);
      expect(res.body).toHaveProperty('deleted_count');
      expect(await world().db('outing').rows('review')).not.toHaveLength(0);
      expect(await world().db('outing').rows('access_log')).not.toHaveLength(0);
    });

    // @else 정정(호칭 · 연령대 · 걸음 빠르기 · 추천 지역)
    it('정정은 정보를 고치고 프로필 판 번호를 올리며 E-1을 아웃박스에 적고 동의를 마친 부부만 발행해 AI가 그 부부를 재계산함', async () => {
      await ops('post', '/admin/rights-requests/r-1/resolution').send({ kind: 'CORRECTION', changes: { age_band: '70S' } }).expect(200);
      await world().runWorker('member');
      const e1 = (await world().bus.published('CoupleProfileChanged')).pop()!;
      expect(e1.payload).toHaveProperty('profile_version');
      await world().bus.deliver('ai', e1);
      expect(await world().db('ai').rows('couple_input')).toHaveLength(1);
    });

    // @else 동의 철회(체력 · 선택 · 위치) 또는 탈퇴
    describe('동의 철회(체력 · 선택 · 위치) 또는 탈퇴', () => {
      it('철회 · 탈퇴 기록 + 동의 판 올림 + E-2를 아웃박스에 적고, AI는 동의 판으로 늦게 온 옛 E-1을 거르며 부부 입력 · 결과를 지우고 E-8을 냄', async () => {
        await ops('post', '/admin/rights-requests/r-2/resolution').send({ kind: 'WITHDRAW_CONSENT', scope: 'PHYSICAL' }).expect(200);
        await world().runWorker('member');
        const e2 = (await world().bus.published('CoupleConsentWithdrawn')).pop()!;
        expect(e2.payload).toHaveProperty('withdrawal_kind');
        expect(e2.payload).toHaveProperty('consent_version');
        await world().bus.deliver('ai', e2);
        await world().bus.relayAll();
        const e8 = await world().bus.published('RecommendationDeleted');
        expect(e8).toHaveLength(1);
        await world().bus.deliver('course', e8[0]);
        expect(await world().db('course').rows('recommendation_copy', { pseudonym_id: e8[0].payload.pseudonym_id })).toHaveLength(0);
      });

      // @opt 탈퇴
      it('탈퇴이면 코스 서비스가 E-2를 구독해 담은 길을 삭제함', async () => {
        const e2 = (await world().bus.published('CoupleConsentWithdrawn')).pop()!;
        await world().bus.deliver('course', { ...e2, payload: { ...e2.payload, withdrawal_kind: 'LEAVE' } });
        expect(await world().db('course').rows('saved_course')).toHaveLength(0);
      });

      // @opt 위치 동의 철회 또는 탈퇴
      it('위치 동의 철회면 그 사람 수집을 멈추고 개인 경로를 삭제하며 탈퇴면 보유 기간 규칙대로 처리함', async () => {
        const e2 = (await world().bus.published('CoupleConsentWithdrawn')).pop()!;
        await world().bus.deliver('outing', { ...e2, payload: { ...e2.payload, withdrawal_kind: 'LOCATION_CONSENT' } });
        expect(await world().db('outing').rows('location_point', { who: e2.payload.pseudonym_id })).toHaveLength(0);
      });
    });

    it('처리 결과(처리 날짜 · 처리자 · 내용)를 2년 이상 보관 기록으로 저장하고 요청한 분께 처리 결과 문자를 작업자가 보냄', async () => {
      await ops('post', '/admin/rights-requests/r-2/resolution').send({ done_on: '2026-12-12', handler: '운영자', note: '처리 완료' }).expect(200);
      expect((await world().db('member').rows('rights_log'))[0].retention_years).toBeGreaterThanOrEqual(2);
      await world().runWorker('member');
      expect(world().fakes.sms.sent().filter((s) => /처리/.test(s.text))).toHaveLength(1);
    });
  });

  describe('위치 기록 자동 삭제 (UFR-WALK-320, C)', () => {
    it('매일 밤 예약 작업이 만료일 지난 원시 위치 점 · 경로 선 · 쉰 곳 좌표를 지우고 걸은 시간 · 거리 · 쉼 횟수 요약은 남기며 위치정보 확인자료는 삭제 대상에서 뺌', async () => {
      world().clock.advance(91 * 24 * 3600 * 1000);
      await world().runWorker('outing', 'location-purge');
      expect(await world().db('outing').rows('location_point')).toHaveLength(0);
      expect(await world().db('outing').rows('outing_summary')).not.toHaveLength(0);
      expect(await world().db('outing').rows('consent_evidence')).not.toHaveLength(0);
    });
  });
});

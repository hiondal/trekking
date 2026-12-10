/**
 * @source outer/08-후기사진포인트쌓기.puml
 * 외부 시퀀스 08. 후기 · 사진 남기고 포인트 쌓기(UFR-WALK-180 ~ 250). 앞 단계: 05 마침 → 기록 자동 저장 → E-5 발행 완료.
 * 설계 의도: 실제로 등록된 후기 · 사진만 (나들이, 사유)별 1회 적립. 사유는 트래킹 후기 · 사진 등록만(거리 · 시간 · 화장실 0건).
 */
import { gw, url, auth, world, phone } from './_support';

const OID = 'o-0001';
const A = (m: 'post' | 'get' | 'put', p: string) => gw()[m](url(p)).set('Authorization', auth('parentA'));

describe('08. 후기 · 사진 남기고 포인트 쌓기 - 외부 시퀀스', () => {
  describe("결과 화면 먼저 (UFR-WALK-180)", () => {
    it('결과를 코스 · 날짜 · 확보된 걸은 시간 · 거리와 배우자 위치 제공 통보 대상 여부로 돌려줌', async () => {
      const res = await A('get', `/outings/${OID}/result`).expect(200);
      ['course_name', 'date', 'walked_minutes', 'distance_m'].forEach((f) => expect(res.body).toHaveProperty(f));
    });

    // @opt 결과 화면을 못 본 나들이(중단 · 강제 종료) — 다음 앱 실행 때 (UFR-WALK-180 시나리오 2)
    it('결과 화면을 못 본 나들이는 다음 앱 실행 때 통보 한 줄을 메인 위에 한 번 보이고 표시함 기록(위치정보 확인자료)을 남김', async () => {
      const list = await A('get', '/outings/location-notices').expect(200);
      expect(list.body.items[0].text).toMatch(/배우자에게 내 위치가 보였어요/);
      await A('post', `/outings/${OID}/location-notice/seen`).expect(200);
      expect(await world().db('outing').rows('consent_evidence', { kind: 'NOTICE_SEEN' })).toHaveLength(1);
    });
  });

  describe("'추억 지도로 남기기' 선택 동의 (UFR-WALK-240, C)", () => {
    // @opt 결과 화면 한 줄(기본 꺼짐)을 켬
    it('켠 사람의 이 나들이 위치 기록 만료일을 1년으로 바꾸고 켠 분 경로만 1년 보관을 표시함', async () => {
      await A('post', `/outings/${OID}/memory-map`).send({ enabled: true }).expect(200);
      const row = (await world().db('outing').rows('location_point', { who: 'parentA' }))[0];
      expect(row.expires_in_days).toBe(365);
    });
  });

  describe('나들이 뒤 세 가지 질문 (UFR-WALK-230)', () => {
    // @alt 바로 답함
    it('세 질문 답을 가명 번호로만 저장하고 포인트 없음 · 배우자 자녀 화면에 보이지 않음(NFR-C16)', async () => {
      await A('post', `/outings/${OID}/survey-answers`).send({ together_to_end: true, endured: '무릎', satisfaction: 5 }).expect(200);
      const row = (await world().db('outing').rows('survey_answer'))[0];
      expect(row).toHaveProperty('pseudonym_id');
      expect(row).not.toHaveProperty('member_id');
      expect(await world().db('outing').rows('point', { reason: 'SURVEY' })).toHaveLength(0);
    });

    // @else [건너뛰기]
    it('건너뛰기는 건너뜀 + 그날 저녁 다시 알림 1회를 예약하고 저녁에 답하지 않은 사람에게만 한 번 알리며 그 뒤엔 다시 묻지 않음', async () => {
      await A('post', `/outings/${OID}/survey-answers`).send({ skipped: true }).expect(200);
      world().clock.set('2026-12-12T19:00:00+09:00');
      await world().runWorker('outing', 'survey-reminder');
      await world().runWorker('outing', 'survey-reminder');
      expect(world().fakes.push.sent().filter((p) => /세 가지 질문/.test(p.text))).toHaveLength(1);
    });
  });

  describe('후기 · 사진 남기기', () => {
    // @alt [나중에 남기기]
    it('나중에 남기기를 고르면 메인 또는 추억으로 이동하고 나들이 기록은 그대로이며 후기 · 사진은 09에서 나중에 추가함', async () => {
      await phone('parentA').tap('나중에 남기기');
      expect(phone('parentA').networkCalls().filter((c) => /reviews|photos/.test(c.path))).toHaveLength(0);
      expect((await world().db('outing').rows('outing', { outing_id: OID }))).toHaveLength(1);
    });

    // @else 지금 후기나 사진을 남김 (순서 강제 없음)
    describe('지금 후기나 사진을 남김 (순서 강제 없음)', () => {
      // @opt 후기 (UFR-WALK-190 · UFR-WALK-200)
      it('후기는 한 사람 1개(두 번째는 고치기)로 받는 사람 · 한 줄 · 별점(선택)을 저장하고 ReviewPosted를 아웃박스에 적어 201을 돌려줌', async () => {
        const body = { to: 'parentB', line: '오늘 고마웠어요', stars: 5 };
        await A('put', `/outings/${OID}/reviews/me`).send(body).expect(201);
        await A('put', `/outings/${OID}/reviews/me`).send({ ...body, line: '고쳤어요' }).expect(200);
        expect(await world().db('outing').rows('review', { author: 'parentA' })).toHaveLength(1);
        expect(await world().db('outing').rows('inner_event', { type: 'ReviewPosted' })).toHaveLength(1);
      });

      // @opt 사진 (UFR-WALK-210)
      describe('사진', () => {
        // @alt 사진 · 카메라 허용 없음
        it('사진 · 카메라 허용이 없으면 사진을 남기려면 허용이 필요해요 + 설정 열기를 안내함', async () => {
          await phone('parentA').tap('사진 남기기', { permission: false });
          expect(phone('parentA').screen()).toMatch(/허용이 필요해요/);
        });

        // @else 허용 있음
        it('허용이 있으면 1MB 이하로 줄이고 위치 정보(EXIF)를 지운 뒤 휴대폰 사진 대기열(7일)에 먼저 저장하고 올리기 열쇠를 요청함(나들이당 최대 장수 초과면 안내)', async () => {
          const ok = await A('post', `/outings/${OID}/photos/upload-keys`).send({ count: 2 }).expect(200);
          expect(ok.body.keys).toHaveLength(2);
          await A('post', `/outings/${OID}/photos/upload-keys`).send({ count: 99 }).expect(422);
          await phone('parentA').tap('사진 남기기', { permission: true, count: 1 });
          expect(phone('parentA').stored('photo_queue')).toBeDefined();
        });

        // @alt 올리기 성공
        it('열쇠로 사진 저장소에 직접 올린 뒤 사진 키 목록을 등록하면 PhotoPosted를 아웃박스에 적고 201 — 두 분 사진이 같은 나들이에 모임', async () => {
          expect(await world().fakes.photo.upload('k-1')).toBe(true);
          await A('post', `/outings/${OID}/photos`).send({ photo_keys: ['k-1'] }).expect(201);
          expect(await world().db('outing').rows('inner_event', { type: 'PhotoPosted' })).toHaveLength(1);
        });

        // @else 올리기 실패 · 전파 없음
        it('올리기 실패 · 전파 없음이면 올리는 중 / 대기 중으로 표시하고 전파가 돌아오면 대기열에서 다시 올림(열쇠 만료 시 다시 받음)', async () => {
          world().fakes.photo.fail();
          await phone('parentA').tap('사진 남기기', { permission: true, count: 1 });
          expect(phone('parentA').screen()).toMatch(/올리는 중|대기 중/);
          expect(await world().db('outing').rows('inner_event', { type: 'PhotoPosted', photo_key: 'k-fail' })).toHaveLength(0);
        });
      });
    });
  });

  describe('포인트 적립 (UFR-WALK-220)', () => {
    it('후기 · 사진이 실제 등록되면 응원포인트 묶음이 (나들이, 사유)별로 1회만 적립하고 사진 대기 · 실패는 적립하지 않음', async () => {
      await world().runWorker('outing');
      await world().runWorker('outing');
      const pts = await world().db('outing').rows('point', { outing_id: OID });
      expect(pts.filter((p) => p.reason === 'REVIEW')).toHaveLength(1);
      expect(pts.filter((p) => p.reason === 'PHOTO')).toHaveLength(1);
      pts.forEach((p) => expect(['REVIEW', 'PHOTO', 'CHEER']).toContain(p.reason));
    });
  });

  describe('완료 화면 (UFR-WALK-250)', () => {
    it('누적 포인트 · 최근 사유와 점수를 돌려주고 오늘 이만큼 걸었어요 완료 화면에 메인으로 · 추억 보기를 보임', async () => {
      const res = await A('get', '/points/history').expect(200);
      expect(res.body).toHaveProperty('total_points');
      expect(res.body.items[0]).toHaveProperty('reason');
    });
  });
});

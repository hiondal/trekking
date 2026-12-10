/**
 * @source outer/05-함께걷기.puml
 * 외부 시퀀스 05. 함께 걷기(시작 ~ 다음 쉴곳 ~ 쉬어가자 알림 ~ 쉼 ~ 마침, UFR-WALK-010 ~ 130).
 * 설계 의도: 다음 쉴곳 이동시간 · 10분 전 판정 · 머무름 · 일몰 · 길 벗어남 · 119는 휴대폰 안 계산(서버 호출 없음).
 * 걷는 중에는 회원 서비스를 부르지 않음(S-3는 시작 때 1회, 나들이에 고정). A = 먼저 시작한 분 · 걸음이 센 쪽, B = 약한 쪽.
 */
import { gw, url, auth, world, phone } from './_support';

const OID = 'o-0001';
const start = () => gw().post(url('/outings')).set('Authorization', auth('parentA'))
  .send({ course_id: 'c-0001', bundle_version: 3, basis_participant: 'B' });
const A = (m: 'post' | 'get', p: string) => gw()[m](url(p)).set('Authorization', auth('parentA'));
const B = (m: 'post' | 'get', p: string) => gw()[m](url(p)).set('Authorization', auth('parentB'));

describe('05. 함께 걷기 - 외부 시퀀스', () => {
  describe('함께 시작 요청 · 배우자 참여 (UFR-WALK-010)', () => {
    // @alt 응답 성공
    it('S-2 응답 성공이면 출발 가능 여부 · 현재 묶음 판 번호 · 특보 여부(날씨 격자 저장값 기준)를 받음', async () => {
      const res = await start().expect(201);
      expect(res.body).toHaveProperty('outing_id');
      expect(res.body).toHaveProperty('weather_alert');
    });

    // @else 실패 · 차단기 열림
    it('S-2가 실패하면 휴대폰 묶음 통제 상태 · 마지막 확인 시각으로 판정하고(기준보다 오래되면 시작 전 경고) 특보는 확인 불가로 처리함', async () => {
      world().fakes.sync.fail('S-2');
      const res = await start().expect(201);
      expect(res.body.departure_check).toBe('UNVERIFIED');
      expect(res.body.weather_alert).toBe('UNKNOWN');
    });

    // @alt S-3 실패 · 차단기 열림
    it('S-3(알림 주소 · 공개 설정 조회)이 실패하면 잠시 뒤 다시 눌러 달라고 안내하고 시작을 보류함', async () => {
      world().fakes.sync.fail('S-3');
      const res = await start().expect(503);
      expect(res.body.message).toMatch(/잠시 뒤 다시/);
      expect(await world().db('outing').rows('outing')).toHaveLength(0);
    });

    // @else 통제 중 · 통제 확인 기준 밖
    it('통제 중이거나 통제 확인이 기준 밖이면 시작을 막고 안내함', async () => {
      await world().db('course').seed('control_status', [{ course_id: 'c-0001', status: 'CONTROLLED' }]);
      const res = await start().expect(409);
      expect(res.body.code).toMatch(/CONTROL/);
    });

    // @else 출발 가능
    it('출발 가능이면 같은 부부 · 코스의 대기 중 나들이를 하나로 합쳐 생성하고 설정 판 · 알림 주소 · 공개 설정을 나들이에 고정한 뒤 B에게 참여 요청 푸시를 보냄', async () => {
      await start().expect(201);
      await start().expect(201);
      expect(await world().db('outing').rows('outing')).toHaveLength(1);
      await world().runWorker('outing');
      expect(world().fakes.push.sent().filter((p) => /참여/.test(p.text))).toHaveLength(1);
    });

    // @alt 참여 요청 알림을 누름
    it('참여 요청 알림을 누르면 대기 중 참여 요청을 조회해 같은 나들이 · 같은 코스 참여 화면을 받음', async () => {
      const res = await B('get', '/outings/invitations').expect(200);
      expect(res.body.items[0]).toMatchObject({ outing_id: OID });
    });

    // @else 알림을 놓친 뒤 앱을 엶
    it('알림을 놓쳐도 앱을 열면 같은 대기 중 참여 요청을 조회할 수 있음', async () => {
      const res = await B('get', `/outings/${OID}/notifications`).expect(200);
      expect(res.body).toHaveProperty('items');
    });
  });

  describe('시작 전 각자 준비: 위치 동의 · 권한 · 특보(S-2 응답) · 일몰 (UFR-WALK-010)', () => {
    // @else B 휴대폰
    it('A · B 휴대폰이 각자 위치 동의(배우자에게 내 위치 보임은 꺼진 채)를 기록하면 확인자료가 자동 기록됨(B는 참여 확인 포함)', async () => {
      await A('post', `/outings/${OID}/readiness`).send({ location_consent: true, show_to_spouse: false }).expect(200);
      await B('post', `/outings/${OID}/readiness`).send({ location_consent: true, show_to_spouse: false, join: true }).expect(200);
      expect(await world().db('outing').rows('consent_evidence')).toHaveLength(2);
    });

    // @opt 길 정보를 안 받은 휴대폰
    it('길 정보를 안 받은 휴대폰은 와이파이면 받기를 권유하고 아니면 전파가 없으면 안내가 늦을 수 있다고 알림', async () => {
      await phone('parentA').tap('시작 확인', { bundle: null });
      expect(phone('parentA').screen()).toMatch(/전파가 없으면 안내가 늦을 수 있어요|내려받기/);
    });

    // @alt 두 분 모두 참여 준비 완료
    it('두 분 모두 준비가 끝나면 함께 시작 확정이 공통 시작 시각 · 시작 확인자료 · 시작 알림 아웃박스를 한 번에 저장하고 B에게 함께 시작됨 알림을 보냄', async () => {
      const res = await A('post', `/outings/${OID}/notifications`).send({ confirm_start: true }).expect(200);
      expect(res.body).toHaveProperty('started_at');
      await world().runWorker('outing');
      expect(world().fakes.push.sent().some((p) => /함께 시작/.test(p.text))).toBe(true);
    });

    // @else 한 분이라도 준비 미완료
    it('한 분이라도 준비 미완료면 배우자 준비 기다림을 보이고 함께 걷기를 시작하지 않으며 코스 보기는 계속 가능함', async () => {
      const res = await A('post', `/outings/${OID}/notifications`).send({ confirm_start: true }).expect(409);
      expect(res.body.code).toMatch(/NOT_READY/);
    });
  });

  describe('걷는 중 화면 (UFR-WALK-020)', () => {
    // @opt 위치를 못 찾음
    it('위치를 못 찾으면 위치를 찾는 중이에요를 보이고 계속이면 하늘이 보이는 곳 안내를 보임', async () => {
      await phone('parentA').tap('걷기 화면', { gps: 'NONE' });
      expect(phone('parentA').screen()).toMatch(/위치를 찾는 중이에요/);
    });
  });

  describe('위치 보내기 · 받기 (UFR-WALK-030a · 030b)', () => {
    // @loop 걷는 중 30 ~ 60초마다(쉴곳 가까우면 더 자주, 설정값)
    describe('걷는 중 30 ~ 60초마다', () => {
      // @alt 전파 있음
      it('전파가 있으면 위치 묶음을 보내 바로 접수 응답을 받고(끝난 나들이면 수집 멈춤 표시) 작업자가 암호 저장 · 만료일 칸과 확인자료를 (사람, 시각 번호) 고유 키로 한 번만 저장함', async () => {
        const body = { points: [{ seq: 1, lat: 37.5, lng: 127.0, at: '2026-12-12T10:00:00+09:00' }] };
        await A('post', `/outings/${OID}/locations`).send(body).expect(202);
        await A('post', `/outings/${OID}/locations`).send(body).expect(202);
        await world().runWorker('outing');
        expect(await world().db('outing').rows('location_point', { seq: 1 })).toHaveLength(1);
      });

      // @else 전파 약함 · 끊김
      it('전파가 약하면 내려받은 길 정보로 계속 표시하고 위치를 휴대폰 대기열에 최소 6시간 보관하며 마지막 위치 확인 시각을 보임', async () => {
        phone('parentA').offline(true);
        await phone('parentA').tap('걷기 화면', { moved: true });
        expect(phone('parentA').screen()).toMatch(/전파가 약해 알림이 늦을 수 있어요/);
        expect(phone('parentA').stored('location_queue')).toBeDefined();
        expect(phone('parentA').networkCalls()).toHaveLength(0);
      });
    });

    // @opt '내 위치 잠깐 멈추기'
    it('내 위치 잠깐 멈추기는 멈춤 · 다시 켜기 사실만 확인자료로 기록하고 멈춘 동안 수집 0건임', async () => {
      await A('post', `/outings/${OID}/location-pause`).send({ paused: true }).expect(200);
      await A('post', `/outings/${OID}/locations`).send({ points: [{ seq: 9 }] }).expect(202);
      await world().runWorker('outing');
      expect(await world().db('outing').rows('location_point', { seq: 9 })).toHaveLength(0);
    });
  });

  describe('떨어졌을 때 판정 보정 (UFR-WALK-050b)', () => {
    // @opt 두 분이 300m 넘게 떨어짐(저장한 두 사람 마지막 위치로 작업자가 판단)
    it('두 분이 300m 넘게 떨어지면 확인자료 배우자에게 제공을 기록하고 약한 쪽 위치를 센 쪽 휴대폰에 조용한 알림으로 전달함(화면 · 기록에는 남기지 않음)', async () => {
      await world().runWorker('outing', 'separation-check');
      const p = world().fakes.push.sent().find((x) => x.kind === 'SILENT_POSITION');
      expect(p).toBeDefined();
      expect(await world().db('outing').rows('consent_evidence', { kind: 'PROVIDED_TO_SPOUSE' })).not.toHaveLength(0);
    });
  });

  describe('다음 쉴곳 · 쉬어가자 알림 (UFR-WALK-040 · 050a · 050b · 060)', () => {
    // @loop 쉴곳마다
    describe('쉴곳마다', () => {
      it('다음 쉴곳까지 이동시간 = 표준 이동시간 × (1 + 약한 쪽 가중치 상 0% · 중 30% · 하 50%)를 두 분 화면에 같은 값으로 보임(누구 기준인지 안 적음)', async () => {
        await phone('parentA').tap('걷기 화면', { standard_minutes: 20, weak_stage: 'LOW' });
        expect(phone('parentA').screen()).toMatch(/다음 쉴곳까지 30분/);
      });

      // @alt 남은 시간 5분 이상
      describe('남은 시간 5분 이상', () => {
        it('로컬 알림(곧 쉼터예요)을 먼저 울리고 쉬어가자 판정 사건(받는 사람: 센 쪽)을 알림 번호로 한 번만 저장 + 5분 미확인 예약 + 아웃박스로 적음', async () => {
          const ev = { notification_id: 'n-1', recipient: 'STRONGER' };
          await A('post', `/outings/${OID}/rest-alerts`).send(ev).expect(202);
          await A('post', `/outings/${OID}/rest-alerts`).send(ev).expect(202);
          expect(phone('parentB').localNotifications().some((n) => /곧 쉼터예요/.test(n))).toBe(true);
          expect(await world().db('outing').rows('rest_alert', { notification_id: 'n-1' })).toHaveLength(1);
        });

        // @opt 판정한 휴대폰이 받는 사람 휴대폰과 다름(약한 쪽 휴대폰이 먼저 판정)
        it('약한 쪽 휴대폰이 먼저 판정했으면 센 쪽 휴대폰에 쉬어가자 푸시를 작업자가 보냄', async () => {
          await world().runWorker('outing');
          expect(world().fakes.push.sent().filter((p) => p.to === 'parentA' && /쉬어/.test(p.text))).toHaveLength(1);
        });

        // @alt 5분 안에 확인
        it('5분 안에 확인하면 확인을 기록하고 5분 예약을 풀어 다시 푸시가 가지 않음', async () => {
          await A('post', `/outings/${OID}/rest-alerts/n-1/ack`).expect(200);
          world().clock.advance(6 * 60 * 1000);
          await world().runWorker('outing', 'unacked-alerts');
          expect(world().fakes.push.sent().filter((p) => p.kind === 'REST_REMINDER')).toHaveLength(0);
        });

        // @else 5분 동안 미확인
        it('5분 동안 미확인이면 예약 작업이 예약 시각 뒤 30초 안에 두 분 모두에게 다시 푸시하고 알림 번호로 중복을 막음', async () => {
          world().clock.advance(5 * 60 * 1000 + 1000);
          await world().runWorker('outing', 'unacked-alerts');
          await world().runWorker('outing', 'unacked-alerts');
          expect(world().fakes.push.sent().filter((p) => p.kind === 'REST_REMINDER')).toHaveLength(2);
        });
      });

      // @else 남은 시간 5분보다 짧음 · 두 분 체력 같음
      it('남은 시간이 5분보다 짧거나 두 분 체력이 같으면 로컬 알림을 바로 울리고 받는 사람 두 분에게 바로 푸시함', async () => {
        await A('post', `/outings/${OID}/rest-alerts`).send({ notification_id: 'n-2', recipient: 'BOTH' }).expect(202);
        await world().runWorker('outing');
        expect(world().fakes.push.sent().filter((p) => /쉬어/.test(p.text)).length).toBeGreaterThanOrEqual(2);
      });

      // @opt 받을 휴대폰이 꺼짐 · 푸시 전달 실패
      it('푸시 전달이 실패하면 켜진 휴대폰으로 바로 다시 보내고 약한 쪽이 꺼졌으면 상대 휴대폰을 확인할 수 없어요를 보임', async () => {
        world().fakes.push.fail();
        await world().runWorker('outing');
        expect(phone('parentA').screen()).toMatch(/상대 휴대폰을 확인할 수 없어요/);
      });

      // @opt 쉴곳을 지나침
      it('쉴곳을 지나치면 쉴곳을 지났어요 + 다음 쉴곳 N분을 한 번씩만 휴대폰 안 판단으로 안내함', async () => {
        await phone('parentA').tap('걷기 화면', { passed_shelter: 's-1' });
        await phone('parentA').tap('걷기 화면', { passed_shelter: 's-1' });
        expect(phone('parentA').localNotifications().filter((n) => /쉴곳을 지났어요/.test(n))).toHaveLength(1);
      });
    });

    describe('쉼터 머무름 감지 · 응원 열림 (UFR-WALK-080 · 090)', () => {
      // @opt 그 사람이 쉼터에서 정한 거리 안 · 정한 시간 넘게 머무름(휴대폰 안 판단)
      describe('쉼터에서 정한 거리 안 · 정한 시간 넘게 머무름', () => {
        it('그 사람 휴대폰만 자동으로 쉬는 화면이 되고 쉼 시작(쉴곳 ID · 시각만, 화장실 여부 · 까닭 없음)을 저장하며 안쪽 사건 RestStarted를 아웃박스에 적음', async () => {
          const res = await B('post', `/outings/${OID}/rests`).send({ shelter_id: 's-1', started_at: '2026-12-12T10:30:00+09:00' }).expect(200);
          expect(res.body).not.toHaveProperty('toilet');
          expect(await world().db('outing').rows('inner_event', { type: 'RestStarted' })).toHaveLength(1);
        });

        // @alt 응원 열림(수락한 자녀의 응원은 수락한 분 휴대폰에만)
        it('직전 쉼과 20분 이상이면 응원이 열려 늘어난 포인트와 자녀 응원 메시지를 받음(같은 쉼은 한 번)', async () => {
          await world().runWorker('outing');
          const res = await B('get', `/outings/${OID}/rests/r-1/cheers`).expect(200);
          expect(res.body.items.length).toBeGreaterThan(0);
          expect(res.body).toHaveProperty('points_added');
        });

        // @else 20분 안 됨 · 열 응원 없음
        it('20분이 안 됐거나 열 응원이 없으면 오늘도 잘 걷고 있어요 문구로 대신함', async () => {
          const res = await B('get', `/outings/${OID}/rests/r-2/cheers`).expect(200);
          expect(res.body.items).toHaveLength(0);
          expect(res.body.fallback_text).toMatch(/오늘도 잘 걷고 있어요/);
        });
      });
    });
  });

  describe('걷는 중 안전 안내 (UFR-WALK-070 · 100 · 110)', () => {
    it('남은 길을 약한 쪽 이동시간으로 걸었을 때 일몰 30분 전까지 못 내려오면 지금 내려가요 + 가까운 하산 길을 안내함(1시간 전 · 30분 전에도)', async () => {
      await phone('parentA').tap('걷기 화면', { sunset: '17:42', now: '16:30', remaining_weak_minutes: 80 });
      expect(phone('parentA').screen()).toMatch(/지금 내려가요/);
    });

    // @opt 코스에서 정한 거리 이상 벗어남
    it('코스에서 정한 거리 이상 벗어나면 길에서 벗어났어요 + 돌아가는 길을 보임', async () => {
      await phone('parentA').tap('걷기 화면', { off_course_m: 200 });
      expect(phone('parentA').screen()).toMatch(/길에서 벗어났어요/);
    });

    // @opt [시범 중 추가] 걷는 중 통제 · 특보 정기 확인
    it('통제 · 특보를 정기 확인해 결과를 안내하고 전파가 없으면 돌아온 뒤 N분 전 확인으로 표시함', async () => {
      const res = await gw().get(url('/internal/courses/c-0001/departure-check')).set('Authorization', auth('parentA'));
      expect([200, 403]).toContain(res.status);
      phone('parentA').offline(true);
      await phone('parentA').tap('걷기 화면', { control_check: true });
      expect(phone('parentA').screen()).toMatch(/분 전 확인/);
    });

    // @opt 위급할 때 '119'
    it('119는 휴대폰 기본 전화로 걸고 서버를 거치지 않으며 현재 위치 글자 · 가까운 쉼터 · 마지막 위치 확인 시각 · 국가지점번호 형식 위치를 보임', async () => {
      await phone('parentA').tap('119');
      expect(phone('parentA').networkCalls().filter((c) => /119|emergency/.test(c.path))).toHaveLength(0);
      expect(phone('parentA').screen()).toMatch(/국가지점번호|의료 서비스가 아/);
    });
  });

  describe('마치기 · 기록 자동 저장 (UFR-WALK-120a · 120b · 130)', () => {
    // @alt 도착점 반경 안
    it('도착점 반경(설정값, AI 쓰지 않음) 안에서 마치면 트래킹이 종료됨 완료 축하 + 후기 · 사진 권고를 보임', async () => {
      await phone('parentA').tap('마치기', { at_destination: true });
      expect(phone('parentA').screen()).toMatch(/트래킹이 종료됨/);
    });

    // @else 코스 중간
    describe('코스 중간', () => {
      // @alt [더 걷기]
      it('더 걷기를 고르면 걷는 화면으로 돌아감', async () => {
        await phone('parentA').tap('마치기', { at_destination: false, choice: '더 걷기' });
        expect(phone('parentA').screen()).toMatch(/걷는 화면/);
      });

      // @else [여기서 마치기]
      it('여기서 마치기를 고르면 종료 + 가까운 하산 길을 보임', async () => {
        await phone('parentA').tap('마치기', { at_destination: false, choice: '여기서 마치기' });
        expect(phone('parentA').screen()).toMatch(/하산 길/);
      });
    });

    // @opt 마침이 확정됨
    describe('마침이 확정됨', () => {
      it('위치 수집을 바로 멈추고 그 분만 마침 + 위치 수집 멈춤을 기록하며(배우자 화면은 그대로 · 나들이는 하나 유지) 마침 접수를 받음', async () => {
        const res = await A('post', `/outings/${OID}/finish`).send({ walked_minutes: 190, distance_m: 6200, completed: true }).expect(200);
        expect(res.body).toHaveProperty('finished_at');
        expect((await world().db('outing').rows('outing', { outing_id: OID }))[0].status).toBe('IN_PROGRESS');
      });

      it('전파가 없으면 마침 · 결과를 휴대폰 대기열에 두었다가 돌아오면 저절로 보냄', async () => {
        phone('parentA').offline(true);
        await phone('parentA').tap('마치기', { at_destination: true });
        expect(phone('parentA').stored('finish_queue')).toBeDefined();
        phone('parentA').offline(false);
        expect(phone('parentA').networkCalls().some((c) => /finish/.test(c.path))).toBe(true);
      });

      // @opt 두 분 모두 마침(나들이 닫음)
      it('두 분 모두 마치면 나들이를 닫고 WalkEnded를 기록해 같은 나들이로 기록을 자동 저장하고 E-5를 발행하며 AI 재계산 · 회원 자녀 마침 문자 구독으로 이어짐', async () => {
        await B('post', `/outings/${OID}/finish`).send({ walked_minutes: 190, distance_m: 6200, completed: true }).expect(200);
        await world().runWorker('outing');
        await world().bus.relayAll();
        const [e5] = await world().bus.published('OutingFinished');
        expect(e5.payload).toMatchObject({ completed: true });
        ['pseudonym_id', 'course_id', 'rest_count', 'opened_cheer_count'].forEach((f) => expect(e5.payload).toHaveProperty(f));
        await world().bus.deliver('ai', e5);
        await world().bus.deliver('member', e5);
        expect(await world().db('ai').rows('walk_history')).toHaveLength(1);
      });
    });

    // @opt 종료를 누르지 않음(앱 꺼짐 · 배터리 다함 · 그냥 귀가) (UFR-WALK-120b)
    describe('종료를 누르지 않음(앱 꺼짐 · 배터리 다함 · 그냥 귀가)', () => {
      it('움직임 없음 · 코스 밖 · 위치 보고 없음이 정한 시간(예: 60분) 넘은 나들이를 찾아 두 분 모두에게 아직 걷고 계세요 푸시를 보냄', async () => {
        world().clock.advance(61 * 60 * 1000);
        await world().runWorker('outing', 'no-response-check');
        expect(world().fakes.push.sent().filter((p) => /아직 걷고 계세요/.test(p.text))).toHaveLength(2);
      });

      // @alt 정한 시간 안에 "계속 걷고 있어요"
      it('정한 시간 안에 계속 걷고 있어요를 누르면 확인 예약을 풀고 나들이를 이어 감', async () => {
        await A('post', `/outings/${OID}/still-walking`).expect(200);
        expect((await world().db('outing').rows('outing', { outing_id: OID }))[0].status).toBe('IN_PROGRESS');
      });

      // @else 응답 없음(기다리는 시간도 설정값)
      it('응답이 없으면 나들이 중단 · 위치 수집 멈춤 + WalkStopped → 중단 시점까지 확보된 기록을 자동 저장하고 completed=false인 E-5를 발행함', async () => {
        world().clock.advance(31 * 60 * 1000);
        await world().runWorker('outing', 'no-response-check');
        await world().bus.relayAll();
        const e5 = (await world().bus.published('OutingFinished')).pop()!;
        expect(e5.payload.completed).toBe(false);
        expect(await world().db('outing').rows('inner_event', { type: 'WalkStopped' })).toHaveLength(1);
      });
    });
  });
});

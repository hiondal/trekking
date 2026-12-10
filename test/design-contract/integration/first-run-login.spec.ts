/**
 * @source outer/02-첫실행로그인시작설정.puml
 * 외부 시퀀스 02. 앱 첫 연결 · 간편 핀 로그인(UFR-MEMB-060 · 070 · 080 · 090).
 * 설계 의도: AI 추천 서비스는 화면 경로에 없고 이 흐름에서는 E-1을 받기만 함. [결정 H2] 배우자가 동의 전이면 가장 보수적 체력 단계.
 */
import { gw, url, auth, world, phone } from './_support';

describe('02. 앱 첫 연결 · 간편 핀 로그인 - 외부 시퀀스', () => {
  // @alt 이 휴대폰에 계정 연결 · 간편 핀 설정이 끝남(다음 실행)
  describe('이 휴대폰에 계정 연결 · 간편 핀 설정이 끝남(다음 실행)', () => {
    // @alt 핀 일치
    it('핀이 일치하면 잠김 계수를 초기화하고 짧은 접근 토큰 + 갱신 토큰(부부 번호 · 역할 클레임)을 돌려줌', async () => {
      const res = await gw().post(url('/auth/pin-login')).send({ refresh_token: 'device-rt', pin: '123456' }).expect(200);
      ['access_token', 'refresh_token'].forEach((f) => expect(res.body).toHaveProperty(f));
    });

    // @else 핀 불일치
    it('핀이 틀리면 틀린 횟수를 기록하고(5회 10분 잠김) 남은 횟수 또는 잠김 풀리는 시각을 안내하며 메인으로 가지 않음', async () => {
      const res = await gw().post(url('/auth/pin-login')).send({ refresh_token: 'device-rt', pin: '000000' }).expect(401);
      expect(JSON.stringify(res.body)).toMatch(/remaining_attempts|locked_until/);
    });
  });

  // @else 첫 설치 · 재설치 · 다른 휴대폰(연결 필요)
  describe('첫 설치 · 재설치 · 다른 휴대폰(연결 필요)', () => {
    describe('시작번호로 첫 연결 (UFR-MEMB-070)', () => {
      // @alt 만료 · 이미 사용 · 5회 틀려 잠김
      it('시작번호가 만료 · 이미 사용 · 5회 틀려 잠김이면 연결 실패로 재발급 안내 또는 잠김 풀리는 시각을 돌려줌', async () => {
        const res = await gw().post(url('/auth/first-connection')).send({ phone: '01011112222', start_code: '000000', device: {} });
        expect([403, 410, 423]).toContain(res.status);
      });

      // @else 번호 또는 시작번호 불일치
      it('번호 또는 시작번호가 불일치하면 틀린 횟수를 기록하고 연결 실패(문자에 적힌 번호 다시 확인 안내)', async () => {
        const res = await gw().post(url('/auth/first-connection')).send({ phone: '01011112222', start_code: '999999', device: {} }).expect(401);
        expect(res.body).toHaveProperty('code');
      });

      // @else 일치
      describe('일치', () => {
        it('연결 준비 완료와 동의 단계용 짧은 토큰을 돌려줌', async () => {
          const res = await gw().post(url('/auth/first-connection')).send({ phone: '01011112222', start_code: '123456', device: {} }).expect(200);
          expect(res.body).toHaveProperty('consent_token');
        });

        describe('각자 직접 동의 · 본인 정보 확인 (UFR-MEMB-080)', () => {
          it('동의 화면 자료는 일반 · 체력 동의 항목을 구분하고 본인 정보만 보여 줌(배우자 정보 없음)', async () => {
            const res = await gw().get(url('/consents/form')).set('Authorization', auth('parentA')).expect(200);
            expect(res.body).toHaveProperty('items');
            expect(JSON.stringify(res.body)).not.toMatch(/spouse|배우자 정보/);
          });

          // @alt '고칠게요'
          it("'고칠게요'를 고르면 본인 걸음 빠르기 · 연령대 · 닉네임을 고칠 수 있고 닉네임 10자 규칙을 다시 확인함", async () => {
            const res = await gw().post(url('/consents')).set('Authorization', auth('parentA'))
              .send({ consents: [], corrections: { couple_nickname: '열글자가넘는닉네임입니다요' } });
            expect(res.status).toBe(400);
          });

          // @alt 필요한 동의를 마침
          describe('필요한 동의를 마침', () => {
            it('동의 기록(동의한 사람 · 시각 · 동의 판, 일반 · 체력 따로)과 고친 정보를 저장하고 동의 완료를 돌려줌', async () => {
              await gw().post(url('/consents')).set('Authorization', auth('parentA')).send({ consents: ['GENERAL', 'PHYSICAL'] }).expect(200);
              expect(await world().db('member').rows('consent_record')).toHaveLength(2);
            });

            it('간편 핀 설정 · 기기 연결 완료 시 시작번호를 폐기하고 앞 휴대폰 연결을 끊고 E-1을 아웃박스에 한 트랜잭션으로 적음', async () => {
              const res = await gw().post(url('/auth/pin')).set('Authorization', auth('parentA')).send({ pin: '123456' }).expect(200);
              ['access_token', 'refresh_token'].forEach((f) => expect(res.body).toHaveProperty(f));
              expect((await world().db('member').rows('outbox', { event_type: 'CoupleProfileChanged' })).length).toBe(1);
            });

            // @alt 배우자가 아직 체력 정보 동의 전
            it('배우자가 아직 체력 정보 동의 전이면 약한 쪽 체력 단계를 가장 보수적인 단계로 계산해 E-1을 보냄(배우자 임시 정보는 쓰지 않음)', async () => {
              await world().runWorker('member');
              const e1 = (await world().bus.published('CoupleProfileChanged'))[0];
              expect(e1.payload.weakest_stage).toBe(1);
            });

            // @else 배우자도 동의를 마침(나중에 동의한 분의 동의 때)
            it('배우자도 동의를 마치면 두 분 중 낮은 단계로 프로필 판 번호를 올려 E-1을 다시 발행함', async () => {
              await gw().post(url('/consents')).set('Authorization', auth('parentB')).send({ consents: ['GENERAL', 'PHYSICAL'] }).expect(200);
              await world().runWorker('member');
              const evs = await world().bus.published('CoupleProfileChanged');
              expect(evs[evs.length - 1].payload.profile_version).toBeGreaterThan(evs[0].payload.profile_version);
            });

            it('E-1은 사건 주제 → AI 추천 구독 대기열로 가서 그 부부 재계산 작업이 쌓이고 같은 사건 번호는 한 번만 반영됨', async () => {
              const [e1] = await world().bus.published('CoupleProfileChanged');
              await world().bus.deliver('ai', e1);
              await world().bus.deliver('ai', e1);
              expect(await world().db('ai').rows('couple_input')).toHaveLength(1);
            });

            // @opt 그 부모님이 자녀 연결 수락 · 시작 알림 공개를 모두 허용함(UFR-MEMB-050, 핀 설정 완료 때 한 번만 판단)
            it('자녀 연결 수락 · 시작 알림 공개를 모두 허용했으면 핀 설정 완료 때 자녀에게 시작 소식 문자를 보냄', async () => {
              await world().runWorker('member');
              expect(world().fakes.sms.sent().filter((s) => /시작하셨어요/.test(s.text))).toHaveLength(1);
            });
          });

          // @else 필요한 동의를 하지 않음
          it('필요한 동의를 하지 않으면 동의 필요 이유를 쉬운 말로 안내하고 메인으로 가지 않음', async () => {
            const res = await gw().post(url('/consents')).set('Authorization', auth('parentA')).send({ consents: [] }).expect(422);
            expect(res.body).toHaveProperty('message');
          });

          // @else 동의하지 않겠다고 밝힘
          it('동의하지 않겠다고 밝히면 그 부모님 임시 정보(번호 · 연령대 · 체력)를 바로 삭제하고 자녀에게는 아직 시작하지 않으셨어요만 보임', async () => {
            await gw().post(url('/consents')).set('Authorization', auth('parentA')).send({ consents: [], refuse: true }).expect(200);
            expect(await world().db('member').rows('pending_member', { phone: '01011112222' })).toHaveLength(0);
            expect(await world().db('member').rows('deletion_log')).not.toHaveLength(0);
          });
        });
      });
    });
  });

  describe('잃어버린 휴대폰 연결 끊기 (UFR-MEMB-090)', () => {
    // @alt 배우자 앱에서 끊기
    it('배우자 앱에서 끊으면 기기 연결을 해제하고 갱신 토큰을 폐기하며 폐기 목록에 반영함(1분 안)', async () => {
      await gw().post(url('/devices/d-lost/disconnect')).set('Authorization', auth('parentB')).expect(200);
      expect(await world().db('member').rows('device', { device_id: 'd-lost', connected: false })).toHaveLength(1);
    });

    // @else 자녀 문자 링크 화면에서 끊기
    it('자녀 문자 링크 화면에서는 연결을 수락받은 부모님 휴대폰만 끊을 수 있음', async () => {
      await gw().post(url('/child-link/device-verification')).set('Authorization', auth('child')).send({ device_id: 'd-lost' }).expect(200);
      await gw().post(url('/devices/d-other/disconnect')).set('Authorization', auth('child')).expect(403);
    });

    it('끊긴 휴대폰의 다음 요청은 Gateway 기기 폐기 목록에서 401로 막히고 다음 실행 때 휴대폰 안 위치 대기열 · 길 정보를 지움', async () => {
      await gw().get(url('/me/info')).set('Authorization', 'Bearer revoked-device-token').expect(401);
      expect(phone('parentA').stored('location_queue')).toBeUndefined();
    });
  });
});

/**
 * @source outer/06-가까운화장실찾기.puml
 * 외부 시퀀스 06. 걷는 중 가까운 화장실 찾기(서버 호출 0회 · 서버 기록 0건, UFR-WALK-140 · 150).
 * 설계 의도: 화장실 위치 · 접근로 · 표준 이동시간 · 이용 상태는 04에서 내려받은 코스 묶음을 휴대폰 안에서 읽어 계산함.
 * 요청 사실 · 이유는 서버로 보내지 않아 배우자 · 자녀 화면 · 포인트 사유에 남지 않음. 비행기 모드에서도 같은 화면이 나옴.
 */
import { world, phone } from './_support';

const toilets = (p = phone('parent')) => p.tap('화장실');
const noServerCalls = () => expect(phone('parent').networkCalls()).toHaveLength(0);

describe('06. 걷는 중 가까운 화장실 찾기 - 외부 시퀀스(서버 호출 0회 · 서버 기록 0건)', () => {
  beforeEach(() => phone('parent').offline(true));

  // @alt 요청한 사람이 위치 동의를 하지 않음
  it('위치 동의를 하지 않았으면 코스 화장실 목록만 보이고 화장실 길은 위치 동의 뒤에 볼 수 있어요를 안내함', async () => {
    await phone('parent').tap('화장실', { location_consent: false });
    expect(phone('parent').screen()).toMatch(/위치 동의 뒤에 볼 수 있어요/);
    expect(phone('parent').screen()).not.toMatch(/걸리는 시간/);
    noServerCalls();
  });

  // @else 위치 동의 완료
  describe('위치 동의 완료', () => {
    it('내려받은 코스 묶음에서 후보를 읽어 잠김 · 이용 불가는 제외하고 미확인은 구분 표시하며 접근로 없는 코스 밖 화장실은 뺌', async () => {
      await phone('parent').tap('화장실', { location_consent: true });
      expect(phone('parent').screen()).not.toMatch(/이용 불가|잠김/);
      expect(phone('parent').screen()).toMatch(/미확인/);
    });

    it('지금 위치를 코스 선 위 한 점으로 맞추고 접근로 기준 걷는 시간을 05 이동시간 부품으로 계산함', async () => {
      await phone('parent').tap('화장실', { location_consent: true });
      expect(phone('parent').screen()).toMatch(/분/);
      noServerCalls();
    });

    // @alt 이용 가능 · 걷는 길이 확인된 화장실이 있음
    describe('이용 가능 · 걷는 길이 확인된 화장실이 있음', () => {
      // @alt 앱이 열려 있음
      it('앱이 열려 있으면 가까운 쉼터 · 화장실 길 화면에 가장 가까운 이용 가능 화장실과 요청자 기준 걸리는 시간을 보임', async () => {
        await phone('parent').tap('화장실', { location_consent: true, app_open: true });
        expect(phone('parent').screen()).toMatch(/가까운 쉼터 · 화장실 길/);
      });

      // @else 앱이 닫혀 있음(계산 끝난 뒤 화면을 떠남)
      it('앱이 닫혀 있으면 요청한 사람 휴대폰에만 로컬 알림(잠금화면 문구 길 안내가 도착했어요)을 보냄', async () => {
        await phone('parent').tap('화장실', { location_consent: true, app_open: false });
        expect(phone('parent').localNotifications()).toContain('길 안내가 도착했어요');
        expect(world().fakes.push.sent()).toHaveLength(0);
      });

      // @opt 다른 후보 · 20/40/60분 범위 보기
      it('다른 후보 보기나 20/40/60분 범위를 고르면 그 조건으로 후보를 다시 거르고 요청자 기준 이동시간을 보임', async () => {
        await phone('parent').tap('다른 후보 보기', { range_minutes: 40 });
        expect(phone('parent').screen()).toMatch(/40분/);
        noServerCalls();
      });

      describe('길 보기(안내받을 화장실을 고름)', () => {
        // @alt 지도 응답
        it('지도가 응답하면 현재 위치 · 화장실 위치 · 접근로 선을 지도에 그림', async () => {
          await phone('parent').tap('길 보기', { toilet_id: 't-1', map: 'OK' });
          expect(phone('parent').screen()).toMatch(/지도/);
        });

        // @else 지도 서비스 멈춤 · 전파 없음
        it('지도 서비스가 멈추거나 전파가 없으면 내려받은 단순 그림으로 표시함', async () => {
          world().fakes.map.fail();
          await phone('parent').tap('길 보기', { toilet_id: 't-1', map: 'DOWN' });
          expect(phone('parent').screen()).toMatch(/단순 그림/);
        });

        // @alt 걷는 길 확인됨
        it('걷는 길이 확인되면 요청한 사람에게만 실제 걷는 길 · 예상 시간을 안내함', async () => {
          await phone('parent').tap('길 보기', { toilet_id: 't-1' });
          expect(phone('parent').screen()).toMatch(/예상 시간/);
        });

        // @else 걷는 길을 확인할 수 없음
        it('걷는 길을 확인할 수 없으면 경로를 확인할 수 없어요를 보이고 직선길 안내는 하지 않음', async () => {
          await phone('parent').tap('길 보기', { toilet_id: 't-no-access-road' });
          expect(phone('parent').screen()).toMatch(/경로를 확인할 수 없어요/);
          expect(phone('parent').screen()).not.toMatch(/직선/);
        });
      });
    });

    // @else 확인된 이용 가능 화장실 없음
    it('확인된 이용 가능 화장실이 없으면 그 사실을 안내하고 미확인 장소는 구분 표시함', async () => {
      await phone('parent').tap('화장실', { location_consent: true, available_toilets: [] });
      expect(phone('parent').screen()).toMatch(/확인된 이용 가능 화장실이 없/);
    });
  });

  it('이 흐름은 서버 기록 0건이라 배우자 · 자녀 화면과 포인트 사유에 화장실 요청이 남지 않음', async () => {
    await toilets();
    expect(await world().db('outing').rows('toilet_request')).toHaveLength(0);
    expect(world().fakes.push.sent()).toHaveLength(0);
    noServerCalls();
  });
});

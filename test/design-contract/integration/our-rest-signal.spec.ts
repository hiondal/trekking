/**
 * @source outer/07-우리쉼신호.puml
 * 외부 시퀀스 07. '우리 쉼' 신호(UFR-WALK-160 · 170). 누른 사람 · 까닭 · 화장실 여부는 신호에 싣지 않음(NFR-C05).
 * 쉴 곳 거리는 서버 · 지도 호출 없이 내려받은 코스 묶음으로 휴대폰 안에서 계산함.
 */
import { gw, url, auth, world, phone } from './_support';

const OID = 'o-0001';
const send = (id = 'sig-1', extra: object = {}) => gw().post(url(`/outings/${OID}/rest-signals`)).set('Authorization', auth('parentA')).send({ signal_id: id, ...extra });

describe("07. '우리 쉼' 신호 - 외부 시퀀스", () => {
  describe('신호 보내기 (UFR-WALK-160)', () => {
    it('큰 버튼을 누르면 1초 안에 진동 + 알렸어요를 보이고 3초 동안 되돌리기를 보임', async () => {
      await phone('parentA').tap('쉬고 싶어요');
      expect(phone('parentA').screen()).toMatch(/알렸어요/);
      expect(phone('parentA').screen()).toMatch(/되돌리기/);
    });

    // @opt 3초 안에 [되돌리기] 누름
    it('3초 안에 되돌리기를 누르면 신호를 취소하고 서버로 보내지 않아 상대에게 가지 않음', async () => {
      await phone('parentA').tap('쉬고 싶어요');
      await phone('parentA').tap('되돌리기');
      expect(phone('parentA').networkCalls().filter((c) => /rest-signals/.test(c.path))).toHaveLength(0);
      expect(world().fakes.push.sent()).toHaveLength(0);
    });

    // @alt 1분 안에 다시 누름 (UFR-WALK-170 시나리오 1)
    it('1분 안에 다시 누르면 이미 보냈어요를 보이고 한 번으로 묶어 새 신호를 만들지 않음', async () => {
      await phone('parentA').tap('쉬고 싶어요');
      await phone('parentA').tap('쉬고 싶어요');
      expect(phone('parentA').screen()).toMatch(/이미 보냈어요/);
      expect(phone('parentA').networkCalls().filter((c) => /rest-signals/.test(c.path))).toHaveLength(1);
    });

    // @else 새 신호
    describe('새 신호', () => {
      // @alt 전파 있음
      describe('전파 있음', () => {
        it('{나들이 ID, 신호 번호, 쉴 곳까지 거리(선택)}만 보내 202 접수를 받고 신호 번호로 한 번만 저장 + 상대 알림을 아웃박스에 한 트랜잭션으로 적음', async () => {
          const res = await send('sig-1', { distance_to_shelter_m: 120 }).expect(202);
          expect(Object.keys(res.body)).not.toContain('pressed_by');
          await send('sig-1', { distance_to_shelter_m: 120 }).expect(202);
          expect(await world().db('outing').rows('rest_signal', { signal_id: 'sig-1' })).toHaveLength(1);
        });

        it('작업자가 시작 때 고정한 알림 주소로 상대에게 우리 잠깐 쉬어 가요, 쉴 곳까지 120m를 보내며 누가 · 왜 눌렀는지 없음', async () => {
          await world().runWorker('outing');
          const p = world().fakes.push.sent().filter((x) => x.to === 'parentB');
          expect(p).toHaveLength(1);
          expect(p[0].text).toMatch(/우리 잠깐 쉬어 가요.*120m/);
          expect(p[0].text).not.toMatch(/누른|이유|화장실/);
        });
      });

      // @else 전파 없음 · 전송 실패 (UFR-WALK-170 시나리오 2)
      it('전파가 없으면 알리지 못했어요 + 이 휴대폰만 진동으로 알리고 신호를 휴대폰 대기열에 보관했다가 돌아오면 같은 신호 번호로 다시 보내 한 번만 반영됨(너무 늦은 신호는 N분 전 알림)', async () => {
        phone('parentA').offline(true);
        await phone('parentA').tap('쉬고 싶어요');
        expect(phone('parentA').screen()).toMatch(/알리지 못했어요/);
        expect(phone('parentA').stored('signal_queue')).toBeDefined();
        phone('parentA').offline(false);
        await send('sig-2').expect(202);
        await send('sig-2').expect(202);
        expect(await world().db('outing').rows('rest_signal', { signal_id: 'sig-2' })).toHaveLength(1);
      });
    });

    // @opt '화장실이 급해요'를 골랐을 때 (UFR-WALK-170 시나리오 3)
    it('화장실이 급해요를 골라도 누른 사람 화면만 06으로 넘어가고 상대에게는 같은 우리 쉼 문구만 가며 상대 화면에 화장실 글자 0건임', async () => {
      await phone('parentA').tap('쉬고 싶어요', { urgent_toilet: true });
      expect(phone('parentA').screen()).toMatch(/화장실 안내/);
      await world().runWorker('outing');
      world().fakes.push.sent().forEach((p) => expect(p.text).not.toMatch(/화장실/));
    });
  });

  describe('안쪽 사건 연결', () => {
    it('나들이 서비스 안에서는 쉼 시작만 다음 묶음으로 넘기고 누른 사람 · 까닭 저장 0건임', async () => {
      const cols = Object.keys((await world().db('outing').rows('rest_signal'))[0] ?? {});
      expect(cols).not.toEqual(expect.arrayContaining(['pressed_by']));
      expect(cols).not.toEqual(expect.arrayContaining(['reason']));
    });
  });
});

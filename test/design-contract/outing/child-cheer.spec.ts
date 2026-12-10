/**
 * 출처: docs/design/sequence/inner/outing-자녀응원미리보내기.puml
 * 분기: alt 2 + else 3 = B-1 ~ B-5
 *   B-1 미수락 부모님 / B-2 수락한 부모님 / B-3 같은 요청 번호 / B-4 한도 초과 / B-5 저장 가능
 * API: POST /child-link/cheers (201 · 200 · 400 · 403 · 409). 인증 = 링크 열쇠 클레임(자녀 번호 · 부부 번호 · 수락한 부모님 목록)
 * 설계 의도: 앱 설치 없이 문자 링크 화면에서 보냄. 나들이는 회원 DB를 읽지 않고 클레임만 씀. 돈 · 선물 칸 없음.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, uuid } from './_helpers';

const cheer = (over: Record<string, unknown> = {}) => ({
  request_id: uuid(),
  recipient_parent_id: fx.personWeak,
  preset_phrase_id: 'phrase_01',
  sender_title: '큰딸',
  ...over,
});
const send = (body: Record<string, unknown>) =>
  api().post('/child-link/cheers').set(bearer(fx.childLinkKey)).send(body);

describe('outing - 자녀 응원 미리 보내기 (UFR-WALK-330)', () => {
  describe('응원 미리 보내기', () => {
    it('[B-1] 받을 부모님이 수락한 부모님 목록에 없으면 403 PARENT_NOT_ACCEPTED 반환하고 저장하지 않음', async () => {
      const before = await db.count('cheer', {});
      const res = await send(cheer({ recipient_parent_id: 'parent-not-accepted' })).expect(403);
      expectErrorResponse(res.body, 'PARENT_NOT_ACCEPTED');
      expect(await db.count('cheer', {})).toBe(before);
    });

    describe('수락한 부모님', () => {
      it('[B-2] 수락한 부모님이면 그 앞 대기 응원 수와 같은 요청 번호 여부를 조회해 한도 판정을 함', async () => {
        const res = await send(cheer()).expect(201);
        expect(res.body.status).toBe('PENDING');
        // 한도 −1 · 딱 → 저장
        expect(await db.count('cheer', { to_person_id: fx.personWeak, status: 'PENDING' })).toBeGreaterThanOrEqual(1);
      });

      it('[B-3] 같은 요청 번호가 이미 있으면 200으로 이미 저장됨을 반환하고 중복 저장 0건', async () => {
        const body = cheer();
        await send(body).expect(201);
        const count = await db.count('cheer', { request_id: body.request_id });
        const res = await send(body).expect(200);
        expectProps(res.body, ['cheer_id', 'status', 'message']);
        expect(await db.count('cheer', { request_id: body.request_id })).toBe(count);
      });

      it('[B-4] 대기 응원이 한도(설정값)에 차 있으면 409 CHEER_LIMIT_EXCEEDED 반환(한도 +1)', async () => {
        await db.seed('__cheer_pending__', { to_person_id: fx.personWeak, count: 'LIMIT' });
        const res = await send(cheer()).expect(409);
        expectErrorResponse(res.body, 'CHEER_LIMIT_EXCEEDED');
      });

      it('[B-5] 저장 가능하면 201로 응원 행(보낸 자녀 · 호칭 · 받을 부모님 · 문구, 상태 대기) 추가', async () => {
        await db.seed('__cheer_pending__', { to_person_id: fx.personWeak, count: 'LIMIT_MINUS_1' });
        const body = cheer({ message: '오늘도 천천히 걸으세요' });
        const res = await send(body).expect(201);
        // 규칙 6: CheerSendResponse(cheer_id, status=PENDING, message)
        expectProps(res.body, ['cheer_id', 'status', 'message']);
        expect(res.body.status).toBe('PENDING');
        const row = await db.one('cheer', { request_id: body.request_id });
        expect(row?.status).toBe('PENDING');
        expect(row?.sender_title).toBe('큰딸');
      });
    });

    it('[S] 호칭 없음 · 호칭 10자 초과 · 문구 60자 초과이면 400 ErrorResponse 반환(돈 · 선물 칸 없음)', async () => {
      const noTitle = await send({ request_id: uuid(), recipient_parent_id: fx.personWeak }).expect(400);
      expectErrorResponse(noTitle.body, 'INVALID_REQUEST');
      const longTitle = await send(cheer({ sender_title: '가'.repeat(11) })).expect(400);
      expectErrorResponse(longTitle.body, 'INVALID_REQUEST');
      const longMsg = await send(cheer({ message: '가'.repeat(61) })).expect(400);
      expectErrorResponse(longMsg.body, 'INVALID_REQUEST');
    });

    it('[S] 응답에 부모님 위치 · 화장실 · 체력 정보 0건(NFR-C06)', async () => {
      const res = await send(cheer()).expect(201);
      expect(JSON.stringify(res.body)).not.toMatch(/lat|lng|toilet|화장실|체력/);
    });
  });
});

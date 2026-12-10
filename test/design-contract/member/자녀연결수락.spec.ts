/**
 * member - 자녀 연결 수락 (UFR-MEMB-110)
 * 시퀀스: docs/design/sequence/inner/member-자녀연결수락.puml
 * API: GET /me/connection-requests, POST /me/connection-requests/{request_id}/response (부모님 토큰),
 *      GET /child-link/connection-requests (자녀 링크 열쇠)
 *
 * 설계 의도: 수락 · 거절은 부모님 각자 본인 앞 요청만 처리. 한 분 수락으로 배우자가 연결된 건수 0건(두 분 모두 수락을 조건으로 두지 않음).
 * 수락해도 배우자 정보 · 부부 전체 정보는 열리지 않음. 수락 때 공개 항목은 모두 끈 상태로 시작(가정).
 */
import { api, bearer, expectErrorShape, harness } from './_support';

const respond = (token: string, requestId: string, accept: boolean) =>
  api().post(`/me/connection-requests/${requestId}/response`).set('Authorization', bearer(token)).send({ accept });

describe('member - 자녀 연결 수락', () => {
  describe('1. 메인의 연결 요청 띠', () => {
    it("내 앞 '대기' 요청이 있으면 200과 요청 목록 반환, 없으면 빈 목록(띠 없음)", async () => {
      // 출처: member-자녀연결수락.puml:20 (main) - 연결 요청 목록 조회
      const { parentToken } = await harness.seed('child.pendingRequest');
      const res = await api().get('/me/connection-requests').set('Authorization', bearer(parentToken)).expect(200);

      // 응답 스키마(ConnectionRequestListResponse > ConnectionRequestItem)
      expect(res.body.requests).toHaveLength(1);
      for (const field of ['request_id', 'child_name', 'child_appellation', 'requested_at']) {
        expect(res.body.requests[0]).toHaveProperty(field);
      }

      const none = await harness.seed('parent.consented');
      const empty = await api().get('/me/connection-requests').set('Authorization', bearer(none.parentToken)).expect(200);
      expect(empty.body.requests).toEqual([]);
    });
  });

  describe('2. 수락 또는 거절', () => {
    it('다른 부모님 앞 요청이거나 이미 처리된 요청이면 409 반환', async () => {
      // 출처: member-자녀연결수락.puml:57 (alt) - 권한 없음 또는 이미 처리됨
      const { requestId, otherParentToken, parentToken } = await harness.seed('child.pendingRequest', { bothParents: true });
      const wrongOwner = await respond(otherParentToken, requestId, true).expect(409);
      expectErrorShape(wrongOwner);

      await respond(parentToken, requestId, true).expect(200);
      const again = await respond(parentToken, requestId, true).expect(409);
      expectErrorShape(again);
    });

    it("수락하면 200 ACCEPTED, 그 부모님 ↔ 그 자녀만 연결하고 공개 항목은 모두 끈 상태, 수락 기록 + 결과 문자 작업 적재", async () => {
      // 출처: member-자녀연결수락.puml:61 (else) - 수락
      const { requestId, parentToken, personId, childId, spouseId } = await harness.seed('child.pendingRequest', { bothParents: true });
      const res = await respond(parentToken, requestId, true).expect(200);

      // 응답 스키마(ConnectionResponseResult)
      expect(res.body.request_id).toBe(requestId);
      expect(res.body.status).toBe('ACCEPTED');
      expect(res.body.visibility_all_off).toBe(true);

      // 한 분 수락으로 배우자가 연결된 건수 0건
      const links = await harness.find('child_connection', { child_id: childId, status: 'ACCEPTED' });
      expect(links.map((l) => l.person_id)).toEqual([personId]);
      expect(links.map((l) => l.person_id)).not.toContain(spouseId);
      // 공개 설정 표는 항목 모두 꺼짐
      const settings = await harness.find('visibility_setting', { person_id: personId, child_id: childId });
      expect(settings.every((s) => s.enabled === false || s.enabled === 0)).toBe(true);
      // 연결 수락 기록은 공개 동의와 따로, 자녀에게 결과 문자 작업
      expect((await harness.find('consent_record', { person_id: personId })).length).toBeGreaterThanOrEqual(1);
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'ConnectionResultSms' })).toHaveLength(1);
    });

    it("거절하면 200 REJECTED, 상태 '거절'(다시 요청 가능) + 결과 문자 작업 적재, 수락 기록은 만들지 않음", async () => {
      // 출처: member-자녀연결수락.puml:77 (else) - 거절
      const { requestId, parentToken, personId } = await harness.seed('child.pendingRequest');
      const res = await respond(parentToken, requestId, false).expect(200);
      expect(res.body.status).toBe('REJECTED');
      const [row] = await harness.find('child_connection', { request_id: requestId });
      expect(row.status).toBe('REJECTED');
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'ConnectionResultSms' })).toHaveLength(1);
      expect(await harness.find('visibility_setting', { person_id: personId })).toHaveLength(0);
    });

    it('수락해도 배우자 정보 · 부부 전체 정보는 열리지 않음', async () => {
      // 출처: member-자녀연결수락.puml:90 (main) - note: 수락해도 배우자 정보 · 부부 전체 정보는 열리지 않음
      const { requestId, parentToken } = await harness.seed('child.pendingRequest', { bothParents: true });
      const res = await respond(parentToken, requestId, true).expect(200);
      for (const forbidden of ['spouse', 'couple', 'walking_pace', 'age_band']) {
        expect(res.body).not.toHaveProperty(forbidden);
      }
    });

    it('없는 요청 번호면 404 반환', async () => {
      // 출처: member-자녀연결수락.puml:50 (main) - 요청 조회(API 명세 404)
      const { parentToken } = await harness.seed('parent.consented');
      const res = await respond(parentToken, '00000000-0000-0000-0000-000000000000', true).expect(404);
      expectErrorShape(res, 'NOT_FOUND');
    });
  });

  describe('3. 자녀 링크 화면에서 결과 보기', () => {
    it("부모님별 '연결됨' · '연결되지 않았어요' · '기다리는 중' 상태를 200으로 반환, 문자가 실패해도 조회 가능", async () => {
      // 출처: member-자녀연결수락.puml:98 (main) - 요청 결과 조회
      const { childLinkKey } = await harness.seed('child.accepted', { mixedResults: ['ACCEPTED', 'REJECTED', 'PENDING'], smsFailed: true });
      const res = await api().get('/child-link/connection-requests').set('Authorization', bearer(childLinkKey)).expect(200);

      // 응답 스키마(ChildConnectionResultResponse > ChildConnectionResultItem)
      expect(Array.isArray(res.body.results)).toBe(true);
      for (const r of res.body.results) {
        expect(['CONNECTED', 'NOT_CONNECTED', 'WAITING']).toContain(r.status);
        expect(typeof r.parent_appellation).toBe('string');
      }
      const statuses = res.body.results.map((r: { status: string }) => r.status).sort();
      expect(statuses).toEqual(['CONNECTED', 'NOT_CONNECTED', 'WAITING']);
    });
  });
});

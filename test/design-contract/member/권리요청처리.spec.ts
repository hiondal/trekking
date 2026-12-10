/**
 * member - 권리 요청 처리 (AFR-MEMB-010)
 * 시퀀스: docs/design/sequence/inner/member-권리요청처리.puml
 * API: GET /admin/rights-requests, POST /admin/rights-requests/{request_id}/resolution (운영자 토큰 + 역할 RIGHTS_HANDLER)
 *
 * 설계 의도: 권리 요청 처리 역할을 가진 운영자만 통과(NFR-S06). 처리 · 감사 기록 · 결과 문자 적재는 한 트랜잭션,
 * 사건 · 문자는 작업자가 나중에 보냄. 탈퇴뿐 아니라 동의 철회(체력 · 선택 · 위치)도 모두 E-2 발행(NFR-C03 · C07).
 */
import { api, bearer, expectErrorShape, harness } from './_support';

const adminToken = () => harness.token('admin', { roles: ['RIGHTS_HANDLER'], operator_id: 'op-1' });
const resolvePath = (id: string) => `/admin/rights-requests/${id}/resolution`;
const resolveBody = { identity_verified: true, resolution_note: '본인 확인 후 처리함' };

describe('member - 권리 요청 처리', () => {
  describe('1. 요청 목록 보기', () => {
    it('운영자가 목록을 열면 200과 요청 목록 · 기한 표시 반환, 운영자 열람 기록 남음', async () => {
      // 출처: member-권리요청처리.puml:25 (main) - 목록 조회 + 기한 표시 계산 + 감사 기록
      await harness.seed('rights.received', { type: 'CORRECTION' });
      const res = await api().get('/admin/rights-requests').set('Authorization', bearer(adminToken())).expect(200);

      // 응답 스키마(RightsRequestListResponse > RightsRequestSummary)
      expect(Array.isArray(res.body.requests)).toBe(true);
      const item = res.body.requests[0];
      for (const field of ['request_id', 'request_type', 'requester_appellation', 'requester_phone_masked', 'received_at', 'due_date']) {
        expect(item).toHaveProperty(field);
      }
      // 받은 날 + 7일 '기한 임박', + 10일 넘김 경고(domain 규칙)
      expect(['NORMAL', 'IMMINENT', 'OVERDUE']).toContain(item.deadline_flag);
      expect(['RECEIVED', 'COMPLETED']).toContain(item.status);
      // 전화번호는 마스킹 값만
      expect(item.requester_phone_masked).toMatch(/\*/);

      // 감사 기록(2년 이상 보관, NFR-S07)
      const audits = await harness.audit({ actor_id: 'op-1' });
      expect(audits.length).toBeGreaterThanOrEqual(1);
    });

    it('권리 요청 처리 역할이 없는 운영자는 403 반환', async () => {
      // 출처: member-권리요청처리.puml:19 (main) - note: 권리 요청 처리 역할을 가진 운영자만 통과(NFR-S06)
      const token = harness.token('admin', { roles: ['COURSE_MANAGER'], operator_id: 'op-2' });
      const res = await api().get('/admin/rights-requests').set('Authorization', bearer(token)).expect(403);
      expectErrorShape(res, 'FORBIDDEN');
    });
  });

  describe('2. 처리 결과 등록', () => {
    describe('요청 종류별 처리', () => {
      it('정정 요청이면 요청한 항목 수정 + 부부 프로필 판 번호 1 올림', async () => {
        // 출처: member-권리요청처리.puml:63 (alt) - 정정
        const { requestId, coupleId } = await harness.seed('rights.received', { type: 'CORRECTION' });
        const [before] = await harness.find('couple', { couple_id: coupleId });
        await api()
          .post(resolvePath(requestId))
          .set('Authorization', bearer(adminToken()))
          .send({ ...resolveBody, corrections: { walking_pace: 'GENTLE' } })
          .expect(200);
        const [after] = await harness.find('couple', { couple_id: coupleId });
        expect(after.profile_version).toBe(before.profile_version + 1);
      });

      it('걷기 조건이 바뀌고 동의 완료 부부면 CoupleProfileChanged(E-1) 사건 적재', async () => {
        // 출처: member-권리요청처리.puml:68 (opt) - 걷기 조건이 바뀌고 동의 완료 부부
        // 실림: 가명 번호, 약한 쪽 체력 단계, 연령대, 추천 지역, 동의 판, 프로필 판 번호
        const { requestId } = await harness.seed('rights.received', { type: 'CORRECTION', coupleConsent: 'BOTH' });
        await api()
          .post(resolvePath(requestId))
          .set('Authorization', bearer(adminToken()))
          .send({ ...resolveBody, corrections: { walking_pace: 'GENTLE' } })
          .expect(200);
        const events = await harness.outbox({ event_type: 'CoupleProfileChanged', channel: 'SERVICE_EVENT' });
        expect(events).toHaveLength(1);
        for (const field of ['pseudonym_id', 'weaker_fitness_level', 'age_band', 'region_code', 'consent_version', 'profile_version']) {
          expect(events[0].payload).toHaveProperty(field);
        }
        // 이름 · 전화번호는 싣지 않음
        expect(events[0].payload).not.toHaveProperty('phone_number');
      });

      it('탈퇴 · 삭제 · 처리정지 · 동의 철회면 철회 기록 추가 + CoupleConsentWithdrawn(E-2) 적재', async () => {
        // 출처: member-권리요청처리.puml:75 (else) - 탈퇴 · 삭제 · 처리정지 · 동의 철회(체력 · 선택 · 위치)
        const { requestId } = await harness.seed('rights.received', { type: 'LOCATION_CONSENT_WITHDRAWAL' });
        await api().post(resolvePath(requestId)).set('Authorization', bearer(adminToken())).send(resolveBody).expect(200);

        const records = await harness.find('consent_record', { status: 'WITHDRAWN' });
        expect(records.length).toBeGreaterThanOrEqual(1);
        const events = await harness.outbox({ event_type: 'CoupleConsentWithdrawn' });
        expect(events).toHaveLength(1);
        for (const field of ['couple_id', 'pseudonym_id', 'withdrawal_type', 'consent_version']) {
          expect(events[0].payload).toHaveProperty(field);
        }
        expect(events[0].payload.withdrawal_type).toBe('LOCATION_CONSENT_WITHDRAWAL');
      });

      it('탈퇴 · 삭제면 그 사람 정보 삭제 + 기기 모두 끊기 + 폐기 목록 등록', async () => {
        // 출처: member-권리요청처리.puml:80 (opt) - 탈퇴 · 삭제
        const { requestId, personId, deviceId } = await harness.seed('rights.received', { type: 'WITHDRAWAL' });
        await api().post(resolvePath(requestId)).set('Authorization', bearer(adminToken())).send(resolveBody).expect(200);

        // 전화번호 · 이름 · 체력 삭제
        expect(await harness.find('person', { person_id: personId })).toHaveLength(0);
        // 기기 끊김 · 폐기 목록에 등록(1분 안 반영)
        expect(await harness.revokedDeviceIds()).toContain(deviceId);
        const events = await harness.outbox({ event_type: 'CoupleConsentWithdrawn' });
        expect(events[0].payload.withdrawal_type).toMatch(/WITHDRAWAL|DELETION/);
      });

      it('위치 기록 삭제 · 내 위치 이용 · 제공 기록 보기 · 추억 지도 끄기는 처리 결과만 기록하고 회원 정보는 건드리지 않음', async () => {
        // 출처: member-권리요청처리.puml:104 (else) - 위치 · 확인자료는 나들이 서비스가 가짐
        const { requestId, personId } = await harness.seed('rights.received', { type: 'LOCATION_RECORD_DELETION' });
        await api().post(resolvePath(requestId)).set('Authorization', bearer(adminToken())).send(resolveBody).expect(200);

        // 회원 서비스는 사건을 내지 않고, 사람 정보도 그대로
        expect(await harness.outbox({ event_type: 'CoupleConsentWithdrawn' })).toHaveLength(0);
        expect(await harness.find('person', { person_id: personId })).toHaveLength(1);
      });
    });

    describe('처리 완료 공통', () => {
      it("처리 날짜 · 처리자 · 내용 저장, 상태 '처리 완료', 감사 기록 + 결과 문자 작업 적재 후 200 반환", async () => {
        // 출처: member-권리요청처리.puml:112 (main) - 위 저장은 한 트랜잭션, 사건 · 문자는 작업자가 보냄
        const { requestId } = await harness.seed('rights.received', { type: 'CORRECTION' });
        const res = await api().post(resolvePath(requestId)).set('Authorization', bearer(adminToken())).send(resolveBody).expect(200);

        // 응답 스키마(RightsResolutionResponse)
        expect(res.body.request_id).toBe(requestId);
        expect(res.body.status).toBe('COMPLETED');
        expect(typeof res.body.completed_at).toBe('string');

        const [row] = await harness.find('rights_request', { request_id: requestId });
        expect(row.status).toBe('COMPLETED');
        expect((await harness.audit({ target_id: requestId })).length).toBeGreaterThanOrEqual(1);
        expect(await harness.outbox({ event_type: 'RightsResultSms', channel: 'DELIVERY_JOB' })).toHaveLength(1);
      });

      it('이미 처리된 요청이면 409, 없는 요청이면 404, 입력이 틀리면 400 반환', async () => {
        // 출처: member-권리요청처리.puml:56 (main) - 요청 조회(API 명세 404 · 409 · 400)
        const done = await harness.seed('rights.received', { type: 'CORRECTION', status: 'COMPLETED' });
        await api().post(resolvePath(done.requestId)).set('Authorization', bearer(adminToken())).send(resolveBody).expect(409);
        await api().post(resolvePath('00000000-0000-0000-0000-000000000000')).set('Authorization', bearer(adminToken())).send(resolveBody).expect(404);
        const fresh = await harness.seed('rights.received', { type: 'CORRECTION' });
        const res = await api().post(resolvePath(fresh.requestId)).set('Authorization', bearer(adminToken())).send({}).expect(400);
        expectErrorShape(res, 'INVALID_INPUT');
      });
    });
  });
});

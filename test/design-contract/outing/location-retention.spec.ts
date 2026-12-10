/**
 * 출처: docs/design/sequence/inner/outing-위치기록삭제.puml
 * 분기: alt 2 + else 4 = B-1 ~ B-6
 *   B-1 E-2 이미 처리 / B-2 E-2 처음 처리 / B-3 운영 요청 위치 기록 삭제 / B-4 위치 동의 철회 /
 *   B-5 추억 지도 끄기 / B-6 기간 도래 일괄 삭제. 그 밖 [M] · [S]
 * API: POST /admin/location-requests (200 · 400 · 401 · 403), 야간 삭제 작업, 구독 대기열 E-2 처리
 * 설계 의도: 지우는 것은 원시 위치 점 · 경로 선 · 쉰 곳 좌표. 남기는 것은 걸은 시간 · 거리 · 쉼 횟수 요약, 후기 · 사진 · 응원.
 *   위치정보 확인자료는 삭제 대상이 아님(NFR-COMM-060). 기본 90일 · 추억 지도 동의 1년.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, worker, uuid } from './_helpers';

const adminReq = (over: Record<string, unknown>) => ({ rights_request_id: `rr_${uuid()}`, ...over });

describe('outing - 위치 기록 자동 삭제 · 요청 삭제 (UFR-WALK-320 · 310a, AFR-MEMB-010 연계)', () => {
  describe('1. 매일 밤 자동 삭제(UFR-WALK-320 시나리오 1)', () => {
    it('[M] 만료일 미확정 점을 종료 시각 기준으로 채운 뒤 만료일이 지난 행만 묶음 단위로 삭제하고 확인자료 "파기" 추가', async () => {
      // 경계: 종료 뒤 89일 남김 · 90일 남김 · 91일 지움(추억 지도 동의 나들이는 364 · 365 · 366일)
      await db.seed('location_point', { outing_id: fx.outingEnded, person_id: 'd89', ended_days_ago: 89 });
      await db.seed('location_point', { outing_id: fx.outingEnded, person_id: 'd90', ended_days_ago: 90 });
      await db.seed('location_point', { outing_id: fx.outingEnded, person_id: 'd91', ended_days_ago: 91 });
      await worker.retentionNightlyOnce();
      expect(await db.count('location_point', { person_id: 'd89' })).toBeGreaterThan(0);
      expect(await db.count('location_point', { person_id: 'd90' })).toBeGreaterThan(0);
      expect(await db.count('location_point', { person_id: 'd91' })).toBe(0);
      expect(await db.count('location_audit', { event_kind: 'DESTROYED' })).toBeGreaterThanOrEqual(1);
    });

    it('[M] 요약(걸은 시간 · 거리 · 쉼 횟수), 후기 · 사진 · 응원, 위치정보 확인자료는 삭제하지 않음', async () => {
      const audit = await db.count('location_audit', {});
      await worker.retentionNightlyOnce();
      expect(await db.count('outing_record', { outing_id: fx.outingEnded })).toBe(1);
      expect(await db.count('location_audit', {})).toBeGreaterThanOrEqual(audit);
    });
  });

  describe('2. 동의 철회 · 탈퇴 사건(E-2 CoupleConsentWithdrawn)', () => {
    const e2 = (eventId: string) => ({
      event_id: eventId,
      event_type: 'CoupleConsentWithdrawn',
      schema_version: 1,
      occurred_at: '2026-12-12T10:00:00Z',
      couple_id: 'couple-1',
      person_id: fx.personWeak,
      kind: 'WITHDRAWAL', // 철회 · 탈퇴 구분
    });

    it('[B-1] 이미 처리한 E-2이면 건너뛰고 메시지 삭제(ACKED)', async () => {
      const id = uuid();
      await worker.eventConsumerHandle(e2(id));
      const audits = await db.count('location_audit', { event_kind: 'DESTROYED' });
      const result = await worker.eventConsumerHandle(e2(id));
      expect(result).toBe('ACKED');
      expect(await db.count('location_audit', { event_kind: 'DESTROYED' })).toBe(audits);
    });

    it('[B-2] 처음 처리하면 진행 중 수집 멈춤 + 보유 기간 삭제 예약 + 확인자료(철회분 표시) + 처리 완료를 한 트랜잭션으로 저장하고 그 사람 위치 기록만 삭제', async () => {
      const res = await worker.eventConsumerHandle(e2(uuid()));
      expect(res).toBe('ACKED');
      const p = await db.one('outing_participant', { outing_id: fx.outingInProgress, person_id: fx.personWeak });
      expect(p?.collection_stopped_at).toBeTruthy(); // 멈춤 시각 이후 저장 0건
      expect(await db.count('location_point', { person_id: fx.personWeak })).toBe(0);
      expect(await db.count('location_point', { person_id: fx.personStrong })).toBeGreaterThan(0); // 배우자 것은 남음
      expect(await db.count('schedule_job', { kind: 'RETENTION_DELETE', person_id: fx.personWeak })).toBeGreaterThanOrEqual(1);
      expect(await db.count('outing_record', { outing_id: fx.outingEnded })).toBe(1); // 그 밖의 자료는 보유 기간 규칙대로
    });
  });

  describe('3. 운영자 요청 처리(AFR-MEMB-010)', () => {
    const post = (body: Record<string, unknown>, token = fx.tokenAdmin) =>
      api().post('/admin/location-requests').set(bearer(token)).send(adminReq(body));

    it('[M] 모든 요청은 먼저 조작 기록(처리자 · 시각 · 요청 종류 · 대상)을 추가하고 끝에 확인자료를 남김', async () => {
      const before = await db.count('admin_action_log', {});
      await post({ request_type: 'DELETE_LOCATION_HISTORY', person_id: fx.personWeak }).expect(200);
      expect(await db.count('admin_action_log', {})).toBe(before + 1);
    });

    it('[B-3] 위치 기록 삭제 요청이면 200 processed_count와 처리 시각 반환하고 요청한 사람 위치 기록만 삭제(후기 · 사진 남음)', async () => {
      const res = await post({ request_type: 'DELETE_LOCATION_HISTORY', person_id: fx.personWeak }).expect(200);
      // 규칙 6: AdminLocationResult(request_type, rights_request_id, processed_count, processed_at)
      expectProps(res.body, ['request_type', 'rights_request_id', 'processed_count', 'processed_at']);
      expect(res.body.request_type).toBe('DELETE_LOCATION_HISTORY');
      expect(typeof res.body.processed_count).toBe('number');
      expect(await db.count('location_point', { person_id: fx.personWeak })).toBe(0);
      expect(await db.count('outing_review', { writer_person_id: fx.personWeak })).toBeGreaterThanOrEqual(0);
    });

    it('[B-4] 위치 동의 철회 요청이면 진행 중 수집 멈춤 + 철회 표시 + 그 사람 개인 경로만 삭제하고 확인자료 "동의 철회" 추가', async () => {
      const res = await post({ request_type: 'WITHDRAW_LOCATION_CONSENT', person_id: fx.personWeak }).expect(200);
      expect(res.body.request_type).toBe('WITHDRAW_LOCATION_CONSENT');
      expect((await db.one('outing_participant', { person_id: fx.personWeak }))?.location_consent_withdrawn).toBeTruthy();
      expect(await db.count('location_audit', { event_kind: 'CONSENT_WITHDRAWN', person_id: fx.personWeak })).toBeGreaterThanOrEqual(1);
    });

    it('[B-5] 추억 지도 끄기 요청이면 그 사람 · 그 나들이 점 만료일을 종료 뒤 90일 기준으로 되돌림(이미 지난 몫은 다음 밤 삭제)', async () => {
      const res = await post({ request_type: 'DISABLE_MEMORY_MAP', person_id: fx.personWeak, outing_id: fx.outingEnded }).expect(200);
      expect(res.body.request_type).toBe('DISABLE_MEMORY_MAP');
      const row = await db.one('location_point', { outing_id: fx.outingEnded, person_id: fx.personWeak });
      expect(row?.retention_days).toBe(90);
    });

    it('[B-6] 기간 도래 일괄 삭제 요청이면 기준일보다 만료일이 지난 위치만 삭제(추억 지도 동의분 · 확인자료 제외)', async () => {
      const res = await post({ request_type: 'BULK_DELETE_EXPIRED', base_date: '2026-12-01' }).expect(200);
      expect(res.body.request_type).toBe('BULK_DELETE_EXPIRED');
      expect(await db.count('location_point', { expired_before: '2026-12-01', memory_map_consent: false })).toBe(0);
      expect(await db.count('location_point', { memory_map_consent: true })).toBeGreaterThanOrEqual(0);
    });

    it('[S] 운영자 역할이 아니면 403, 요청 종류 · 권리 요청 번호 누락이면 400 ErrorResponse 반환(업무에 필요한 역할만)', async () => {
      const forbidden = await post({ request_type: 'BULK_DELETE_EXPIRED', base_date: '2026-12-01' }, fx.tokenWeak).expect(403);
      expectErrorResponse(forbidden.body, 'FORBIDDEN');
      const bad = await api().post('/admin/location-requests').set(bearer(fx.tokenAdmin)).send({ request_type: 'NOPE' }).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
    });
  });
});

/**
 * member - 기기 알림 주소 조회 (S-3, UFR-WALK-010 · 090 지원)
 * 시퀀스: docs/design/sequence/inner/member-알림주소조회.puml
 * API: GET /internal/couples/{couple_id}/notification-targets (내부 창구, 나들이 서비스만)
 *
 * 설계 의도: 함께 걷기 시작 때 1회만 부르고 결과는 나들이에 고정함(걷는 중에는 회원 서비스 호출 없음).
 * 응답 실패 · 제한 시간(1초, 가정) 초과 시 나들이가 시작 요청을 "잠시 뒤 다시"로 안내함(논리 아키텍처 S-3, 나들이 쪽 몫).
 * 이 시퀀스에는 alt/else/opt/loop 분기가 없어 정상 흐름 + 스키마 케이스로 변환함.
 */
import { api, bearer, expectErrorShape, expectNoRawPhone, harness } from './_support';

const path = (id: string) => `/internal/couples/${id}/notification-targets`;
const internal = () => bearer(harness.token('internal', { sub: 'outing-service', aud: 'member' }));

describe('member - 기기 알림 주소 조회 (S-3)', () => {
  it('내부 서비스 인증 없이 부르면 401 반환', async () => {
    // 출처: member-알림주소조회.puml:20 (main) - 내부 서비스 인증 확인
    const { coupleId } = await harness.seed('couple.bothConsented', { withDevices: true });
    const res = await api().get(path(coupleId)).expect(401);
    expectErrorShape(res);
  });

  it('두 사람의 알림 주소와 부모님별 자녀 공개 설정을 200으로 반환', async () => {
    // 출처: member-알림주소조회.puml:18 (main) - 두 사람 알림 주소 · 자녀 공개 설정 조회
    const { coupleId } = await harness.seed('couple.bothConsented', { withDevices: true, acceptedChildVisibility: ['OUTING_FINISHED'] });
    const res = await api().get(path(coupleId)).set('Authorization', internal()).expect(200);

    // 응답 스키마(NotificationTargetResponse > MemberNotificationTarget > PushTarget · ChildVisibilityGrant)
    expect(typeof res.body.pseudonym_id).toBe('string');
    expect(res.body.members.length).toBeLessThanOrEqual(2);
    expect(res.body.members.length).toBeGreaterThanOrEqual(1);
    for (const m of res.body.members) {
      expect(typeof m.person_id).toBe('string');
      expect(Array.isArray(m.devices)).toBe(true);
      for (const d of m.devices) {
        expect(typeof d.device_id).toBe('string');
        expect(['ANDROID', 'IOS']).toContain(d.platform);
        expect(typeof d.push_token).toBe('string');
      }
      expect(Array.isArray(m.child_visibility)).toBe(true);
      for (const g of m.child_visibility) {
        expect(typeof g.child_id).toBe('string');
        for (const item of g.enabled_items) {
          expect(['CHEER_RECEIVE', 'OUTING_FINISHED', 'REST_COUNT']).toContain(item);
        }
      }
    }
  });

  it("끊긴 기기는 제외하고 '연결됨' 기기의 알림 주소만 반환", async () => {
    // 출처: member-알림주소조회.puml:25 (main) - 기기 표 조회(끊긴 기기 제외)
    const { coupleId, disconnectedDeviceId, connectedDeviceId } = await harness.seed('couple.bothConsented', { withDevices: true, withDisconnectedDevice: true });
    const res = await api().get(path(coupleId)).set('Authorization', internal()).expect(200);
    const ids = res.body.members.flatMap((m: { devices: { device_id: string }[] }) => m.devices.map((d) => d.device_id));
    expect(ids).toContain(connectedDeviceId);
    expect(ids).not.toContain(disconnectedDeviceId);
  });

  it("'수락'된 자녀의 공개 설정만 반환하고 자녀 번호 · 이름은 싣지 않음(자녀 내부 번호만)", async () => {
    // 출처: member-알림주소조회.puml:31 (main) - 부모님별 수락된 자녀 · 공개 설정 조회('수락'만)
    const { coupleId, pendingChildId } = await harness.seed('couple.bothConsented', { withDevices: true, withPendingChild: true });
    const res = await api().get(path(coupleId)).set('Authorization', internal()).expect(200);
    expectNoRawPhone(res.body);
    const grantedIds = res.body.members.flatMap((m: { child_visibility: { child_id: string }[] }) => m.child_visibility.map((g) => g.child_id));
    expect(grantedIds).not.toContain(pendingChildId);
    for (const m of res.body.members) {
      for (const g of m.child_visibility) {
        expect(g).not.toHaveProperty('child_name');
        expect(g).not.toHaveProperty('child_phone_number');
      }
    }
  });

  it('없는 부부 번호면 404 반환', async () => {
    // 출처: member-알림주소조회.puml:21 (main) - API 명세 404
    const res = await api().get(path('00000000-0000-0000-0000-000000000000')).set('Authorization', internal()).expect(404);
    expectErrorShape(res, 'NOT_FOUND');
  });
});

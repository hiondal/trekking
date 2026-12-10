/**
 * member - 미동의 정보 정리 (UFR-MEMB-020 시나리오 2, UFR-MEMB-040)
 * 시퀀스: docs/design/sequence/inner/member-미동의정보정리.puml
 * 진입: HTTP 아님 - 회원 서비스 작업자 예약 작업(PendingCleanupJob), 하루 1회(Scheduler Agent Supervisor).
 *
 * 설계 의도: 6일째 안내는 한 번 원칙(문자 실패여도 다음 날 다시 보내지 않음). 하루 1회 실행이라 8일째 안에 삭제(NFR-C07).
 * 한 분만 시작 · 동의했으면 시작한 분 정보는 남고 안 한 분 것만 지움. 삭제 누락은 다음 실행에서 다시 잡힘.
 */
import { harness } from './_support';

describe('member - 미동의 정보 정리', () => {
  describe('1. 미동의 6일째 자녀 안내 문자(UFR-MEMB-040)', () => {
    it("등록 6일째 · 첫 시작 안 함 · 안내 안 보낸 사람마다 자녀 안내 문자 작업 1건 적재하고 '6일째 안내 보냄' 표시", async () => {
      // 출처: member-미동의정보정리.puml:30 (loop) - 대상 사람마다
      const { personIds } = await harness.seed('parent.proxyRegistered', { count: 2, registeredDaysAgo: 6 });
      harness.clock.set('2026-12-17T03:00:00+09:00');
      const result = await harness.runJob('PendingCleanupJob', { today: '2026-12-17' });
      expect(result.noticed).toBe(2);

      // 호칭별 1건 문자 작업, 표시는 같은 트랜잭션
      const jobs = await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'Day6NoticeSms' });
      expect(jobs).toHaveLength(2);
      for (const id of personIds as string[]) {
        const [person] = await harness.find('person', { person_id: id });
        expect(person.day6_notice_sent_at).not.toBeNull();
      }
      // 문구는 지워지기 전날 안내(호칭 + 시작을 도와 달라는 말)
      expect(JSON.stringify(jobs[0].payload)).toMatch(/내일 지워져요/);
    });

    it('이미 안내를 보냈거나 이미 시작한 사람은 다음 실행에서 다시 보내지 않음', async () => {
      // 출처: member-미동의정보정리.puml:41 (main) - note: 한 번 원칙, 이미 시작한 분 몫은 대상에서 빠짐
      await harness.seed('parent.proxyRegistered', { registeredDaysAgo: 6, day6NoticeSent: true });
      await harness.seed('parent.consented', { registeredDaysAgo: 6, firstStarted: true });
      harness.clock.set('2026-12-18T03:00:00+09:00');
      const result = await harness.runJob('PendingCleanupJob', { today: '2026-12-18' });
      expect(result.noticed).toBe(0);
    });
  });

  describe('2. 7일 지난 미동의 정보 자동 삭제(UFR-MEMB-020)', () => {
    it('삭제 예정일이 지났고 첫 시작 · 동의를 안 한 사람마다 등록 번호 · 준비 정보 · 시작번호를 삭제하고 감사 기록 남김', async () => {
      // 출처: member-미동의정보정리.puml:54 (loop) - 대상 사람마다
      const { personIds } = await harness.seed('parent.proxyRegistered', { count: 2, registeredDaysAgo: 8 });
      harness.clock.set('2026-12-19T03:00:00+09:00');
      const result = await harness.runJob('PendingCleanupJob', { today: '2026-12-19' });
      expect(result.deleted).toBe(2);

      for (const id of personIds as string[]) {
        expect(await harness.find('person', { person_id: id })).toHaveLength(0);
        expect(await harness.find('verification_code', { person_id: id })).toHaveLength(0);
      }
      // 삭제 기록: 전화번호 대신 내부 번호, 사유 '7일 미동의', 추가 전용
      const audits = await harness.audit({ reason: '7일 미동의' });
      expect(audits).toHaveLength(2);
      expect(JSON.stringify(audits)).not.toMatch(/010[0-9]{8}/);
    });

    it('한 분만 시작 · 동의했으면 시작한 분 정보는 남고 안 한 분 것만 지움', async () => {
      // 출처: member-미동의정보정리.puml:68 (main) - note: 한 분만 시작 · 동의했으면 시작한 분 정보는 남음
      const { startedPersonId, pendingPersonId } = await harness.seed('couple.oneConsented', { registeredDaysAgo: 8 });
      harness.clock.set('2026-12-19T03:00:00+09:00');
      await harness.runJob('PendingCleanupJob', { today: '2026-12-19' });
      expect(await harness.find('person', { person_id: startedPersonId })).toHaveLength(1);
      expect(await harness.find('person', { person_id: pendingPersonId })).toHaveLength(0);
    });

    it('삭제를 놓친 사람은 다음 실행에서 다시 잡혀 삭제됨', async () => {
      // 출처: member-미동의정보정리.puml:70 (main) - note: 삭제 누락은 다음 실행에서 다시 잡힘
      const { personIds } = await harness.seed('parent.proxyRegistered', { count: 1, registeredDaysAgo: 8 });
      harness.clock.set('2026-12-20T03:00:00+09:00');
      const second = await harness.runJob('PendingCleanupJob', { today: '2026-12-20' });
      expect(second.deleted).toBe(1);
      expect(await harness.find('person', { person_id: (personIds as string[])[0] })).toHaveLength(0);
    });
  });
});

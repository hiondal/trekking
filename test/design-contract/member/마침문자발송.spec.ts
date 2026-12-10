/**
 * member - 나들이 마침 문자 발송 (UFR-WALK-340)
 * 시퀀스: docs/design/sequence/inner/member-마침문자발송.puml
 * 진입: HTTP 아님 - 회원 구독 대기열이 받는 OutingFinished(E-5). 최소 한 번 전달 · 순서 보장 없음 전제.
 * 사건 실림: outing-service-api.yaml OutingFinishedEvent
 *   (couple_id, completed_to_end, rest_count, opened_cheer_count, outing_date + 봉투 event_id)
 *
 * 설계 의도: 문자 작업 적재와 사건 번호 기록은 한 트랜잭션. 걷는 중 실시간 안내 0건(마침 사건을 받은 뒤에만 보냄).
 * 정해진 횟수 넘게 실패하면 실패 대기열로 옮기고 경보(NFR-V06).
 */
import { harness, Row } from './_support';

const finished = (overrides: Row = {}): Row => ({
  event_id: '11111111-1111-4111-8111-111111111111',
  event_type: 'OutingFinished',
  schema_version: 1,
  occurred_at: '2027-04-17T17:30:00+09:00',
  outing_id: '3f6c1a2e-8b4d-4e7a-9c21-5d0b7e4a9f10',
  couple_id: 'c4e8b2a1-6d3f-4b9e-8a70-2f5c1e9d4b63',
  pseudonym_id: 'ps_9c1f7a',
  course_id: '7a2d9e41-3c5b-4f86-b0e2-1d4c8a6f3b27',
  completed_to_end: true,
  rest_count: 3,
  opened_cheer_count: 2,
  outing_date: '2027-04-17',
  ...overrides,
});

describe('member - 나들이 마침 문자 발송', () => {
  it('이미 처리한 사건이면 건너뛰고 문자 작업을 새로 만들지 않음', async () => {
    // 출처: member-마침문자발송.puml:29 (alt) - 이미 처리한 사건
    const { coupleId } = await harness.seed('child.accepted', { visibility: ['OUTING_FINISHED'], processedEventId: finished().event_id });
    const before = (await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' })).length;
    const result = await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId }));
    expect(result.acked).toBe(true);
    const after = (await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' })).length;
    expect(after).toBe(before);
  });

  describe('처음 받은 사건', () => {
    it('수락된 자녀 · 공개 설정을 조회해 문자 작업을 적재하고 사건 번호를 함께 기록, 받음 확인(삭제)', async () => {
      // 출처: member-마침문자발송.puml:31 (else) - 처음 받은 사건
      const { coupleId } = await harness.seed('child.accepted', { visibility: ['OUTING_FINISHED'] });
      const result = await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId }));
      expect(result.acked).toBe(true);
      expect(result.deadLettered).toBe(false);

      // 처리한 사건 번호 기록(멱등 키)
      expect(await harness.find('processed_event', { event_id: finished().event_id })).toHaveLength(1);
      // 같은 사건을 다시 받으면 문자 작업이 늘지 않음(최소 한 번 전달)
      const count = (await harness.outbox({ channel: 'DELIVERY_JOB' })).length;
      await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId }));
      expect((await harness.outbox({ channel: 'DELIVERY_JOB' })).length).toBe(count);
    });

    it('켠 항목이 하나 이상인 자녀마다 안내 문자 작업 1건씩 적재, 켠 항목이 없는 자녀는 제외', async () => {
      // 출처: member-마침문자발송.puml:38 (loop) - 켠 항목이 하나 이상인 자녀마다
      const { coupleId } = await harness.seed('child.accepted', { childrenWithItems: [['OUTING_FINISHED'], ['REST_COUNT'], []] });
      await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId }));
      const jobs = await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' });
      expect(jobs).toHaveLength(2);
    });

    it('안내 문구는 켠 항목만 담고 위치 · 경로 · 체력 문구와 쉼을 누른 사람 구분이 없음', async () => {
      // 출처: member-마침문자발송.puml:40 (main) - note: 켠 항목만, 쉼 횟수 합계만, 위치 · 경로 · 체력 문구 0건(NFR-C05 · C06)
      const { coupleId } = await harness.seed('child.accepted', { visibility: ['OUTING_FINISHED', 'REST_COUNT'] });
      await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId, rest_count: 3 }));
      const [job] = await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' });
      const text = JSON.stringify(job.payload);
      expect(text).not.toMatch(/위치|경로|체력|화장실/);
      expect(text).toMatch(/3/); // 쉼 횟수는 합계만
    });

    it('엄마만 공개를 허용했으면 엄마 정보만 안내 문구에 담음', async () => {
      // 출처: member-마침문자발송.puml:44 (main) - 엄마만 공개 허용 → 엄마 정보만
      const { coupleId } = await harness.seed('child.accepted', { bothParentsAccepted: true, visibleParents: ['mother'] });
      await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId }));
      const [job] = await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' });
      expect(JSON.stringify(job.payload)).toMatch(/어머니|엄마/);
      expect(JSON.stringify(job.payload)).not.toMatch(/아버지|아빠/);
    });
  });

  it('걷는 중에는 문자를 보내지 않고 마침 사건을 받은 뒤에만 문자 작업이 생김', async () => {
    // 출처: member-마침문자발송.puml:61 (main) - note: 걷는 중 실시간 안내 0건
    const { coupleId } = await harness.seed('child.accepted', { visibility: ['OUTING_FINISHED'] });
    expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' })).toHaveLength(0);
    await harness.deliverToQueue('member-subscription', finished({ couple_id: coupleId }));
    expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'FinishNoticeSms' })).toHaveLength(1);
  });
});

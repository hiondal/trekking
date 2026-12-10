import { ids, harness } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-좋아요반영.puml (E-6 CourseLiked 구독, Could · 시범 중)
 * '한 사람 한 코스 한 번' 판정은 나들이 서비스 몫. 코스는 좋아요 수만 반영.
 * 좋아요 수는 규칙 순서 ④ 보조 기준과 메인 · 예정 카드 숫자에 쓰임.
 */
const QUEUE = 'course-subscription';
const e6 = (eventId: string) => ({
  event_id: eventId, event_type: 'CourseLiked', schema_version: 1, occurred_at: '2026-12-11T00:00:00Z',
  pseudonym_id: ids.pseudonym, course_id: ids.courseA, outing_id: 'outing-1',
});

describe("course - '이 길 좋았어요' 수 반영 (E-6 구독, UFR-CRSE-130)", () => {
  it('처음 받은 사건이면 좋아요 수를 1 더하고 처리한 사건 번호를 한 트랜잭션으로 기록', async () => {
    // 출처: course-좋아요반영.puml:29
    const before = (await harness.table('course', { id: ids.courseA }))[0].like_count as number;
    const r = await harness.consume(QUEUE, e6('evt-e6-1'));
    expect(r.acked).toBe(true);
    expect((await harness.table('course', { id: ids.courseA }))[0].like_count).toBe(before + 1);
    expect(await harness.table('processed_event', { event_id: 'evt-e6-1' })).toHaveLength(1);
  });

  it('[기본] 부부 두 분이 각자 누르면 사건 2건 → 좋아요 수 2 증가', async () => {
    // 출처: course-좋아요반영.puml:35 (note: 사건 2건 → 2)
    const before = (await harness.table('course', { id: ids.courseA }))[0].like_count as number;
    await harness.consume(QUEUE, e6('evt-e6-2'));
    await harness.consume(QUEUE, e6('evt-e6-3'));
    expect((await harness.table('course', { id: ids.courseA }))[0].like_count).toBe(before + 2);
  });

  it('이미 처리한 사건 번호면 건너뛰어 증가 0이고 확인 응답(삭제)은 함', async () => {
    // 출처: course-좋아요반영.puml:36
    await harness.consume(QUEUE, e6('evt-e6-4'));
    const mid = (await harness.table('course', { id: ids.courseA }))[0].like_count as number;
    const r = await harness.consume(QUEUE, e6('evt-e6-4')); // 같은 사건 재전달
    expect(r.acked).toBe(true);
    expect((await harness.table('course', { id: ids.courseA }))[0].like_count).toBe(mid);
  });
});

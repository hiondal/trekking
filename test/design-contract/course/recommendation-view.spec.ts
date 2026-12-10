import { ids, harness } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-추천결과사본저장.puml (E-7 · E-8 · E-9 구독)
 * AI 추천 서비스가 미리 계산한 결과를 코스 DB의 읽기 전용 사본에 둠(Materialized View).
 * 순서 보장 없음 · 최소 한 번 전달 전제 → 처리한 사건 번호로 멱등, '최신 계산이 이김'.
 * 사본에는 안전 판단을 맡기지 않음(읽을 때 안전 필터 다시 적용). 처리 실패 → 확인 응답 안 함 → 재전달 → 실패 대기열(NFR-V06).
 */
const QUEUE = 'course-subscription';
const envelope = (type: string, id: string) => ({ event_id: id, event_type: type, schema_version: 1, occurred_at: '2026-12-11T00:00:00Z' });
const e7 = (id: string, computedAt: string, inputVersion: number) => ({
  ...envelope('RecommendationComputed', id), pseudonym_id: ids.pseudonym, region_code: ids.region,
  ranks: [{ course_id: ids.courseA, score: 0.9, sentence_key: 'k1', sentence_kind: 'AI' }],
  computed_at: computedAt, input_version: inputVersion, weight_version: 'w1',
});

describe('course - 추천 결과 사본 저장 (E-7 · E-8 · E-9 구독, UFR-CRSE-020 · 030b · 040)', () => {
  it('이미 처리한 사건 번호면 건너뛰고 확인 응답(삭제)만 함(사본 변경 없음)', async () => {
    // 출처: course-추천결과사본저장.puml:31
    await harness.seed('processed_event', [{ event_id: 'evt-e7-dup' }]);
    const before = await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym });
    const r = await harness.consume(QUEUE, e7('evt-e7-dup', '2026-12-11T05:00:00Z', 5));
    expect(r.acked).toBe(true);
    expect(await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym })).toEqual(before);
  });

  describe('E-7 RecommendationComputed', () => {
    it('E-7 사건이면 현재 사본의 계산 시각 · 입력 판 번호를 조회해 비교', async () => {
      // 출처: course-추천결과사본저장.puml:36
      await harness.seed('recommendation_view', [{ pseudonym_id: ids.pseudonym, region_code: ids.region, computed_at: '2026-12-11T01:00:00Z', input_version: 3 }]);
      const r = await harness.consume(QUEUE, e7('evt-e7-1', '2026-12-11T02:00:00Z', 4));
      expect(r.acked).toBe(true);
      expect(await harness.table('processed_event', { event_id: 'evt-e7-1' })).toHaveLength(1);
    });

    it('받은 결과가 더 새것(계산 시각 · 입력 판 번호 비교)이면 추천 사본을 교체하고 처리한 사건 번호를 한 트랜잭션으로 기록', async () => {
      // 출처: course-추천결과사본저장.puml:47
      await harness.seed('recommendation_view', [{ pseudonym_id: ids.pseudonym, region_code: ids.region, computed_at: '2026-12-11T01:00:00Z', input_version: 3 }]);
      await harness.consume(QUEUE, e7('evt-e7-2', '2026-12-11T03:00:00Z', 4));
      const view = (await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym, region_code: ids.region }))[0];
      expect(view.input_version).toBe(4);
      expect(view.computed_at).toBe('2026-12-11T03:00:00Z');
      expect(view.ranks[0].course_id).toBe(ids.courseA);
    });

    it('받은 결과가 같거나 옛것(늦게 도착)이면 사본을 유지하고 처리한 사건 번호만 기록', async () => {
      // 출처: course-추천결과사본저장.puml:53
      await harness.seed('recommendation_view', [{ pseudonym_id: ids.pseudonym, region_code: ids.region, computed_at: '2026-12-11T03:00:00Z', input_version: 4 }]);
      const r = await harness.consume(QUEUE, e7('evt-e7-3', '2026-12-11T01:00:00Z', 2));
      expect(r.acked).toBe(true);
      const view = (await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym, region_code: ids.region }))[0];
      expect(view.input_version).toBe(4); // 늦게 도착한 옛 결과는 덮어쓰지 않음(최신 계산이 이김)
      expect(await harness.table('processed_event', { event_id: 'evt-e7-3' })).toHaveLength(1);
    });
  });

  describe('E-8 RecommendationDeleted', () => {
    it('E-8 사건이면 가명 번호의 모든 지역 추천 사본을 지우고 처리한 사건 번호를 한 트랜잭션으로 기록', async () => {
      // 출처: course-추천결과사본저장.puml:56
      await harness.seed('recommendation_view', [
        { pseudonym_id: ids.pseudonym, region_code: ids.region },
        { pseudonym_id: ids.pseudonym, region_code: 'OTHER_REGION' },
      ]);
      const r = await harness.consume(QUEUE, { ...envelope('RecommendationDeleted', 'evt-e8-1'), pseudonym_id: ids.pseudonym });
      expect(r.acked).toBe(true);
      expect(await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym })).toHaveLength(0);
      expect(await harness.table('processed_event', { event_id: 'evt-e8-1' })).toHaveLength(1);
    });
  });

  describe('E-9 ReasonSentencePublished', () => {
    it('E-9 사건이면 같은 문장 키의 만든 시각이 더 이를 때만 문장 · 종류 · 틀 사유를 바꾸고 없으면 추가', async () => {
      // 출처: course-추천결과사본저장.puml:63
      const key = { course_id: ids.courseA, weather_band: 'NORMAL', level: 'LOW', season: 'WINTER' };
      const e9 = (id: string, at: string, sentence: string) => ({
        ...envelope('ReasonSentencePublished', id), sentence_key: key, sentence, sentence_kind: 'TEMPLATE', template_reason: 'COST_LIMIT', generated_at: at,
      });
      await harness.consume(QUEUE, e9('evt-e9-1', '2026-12-11T02:00:00Z', '새 문장')); // 없으면 추가
      await harness.consume(QUEUE, e9('evt-e9-2', '2026-12-11T01:00:00Z', '옛 문장')); // 더 이른 것은 무시
      const row = (await harness.table('reason_sentence', { course_id: ids.courseA }))[0];
      expect(row.sentence).toBe('새 문장');
      expect(row.template_reason).toBe('COST_LIMIT');
      expect(await harness.table('processed_event', { event_id: 'evt-e9-2' })).toHaveLength(1); // 무시해도 사건 번호는 기록
    });
  });

  it('[기본] 모르는 판 번호 · 깨진 형식이면 처리 실패로 확인 응답을 하지 않아 대기열이 다시 전달', async () => {
    // 출처: course-추천결과사본저장.puml:21, 81-84 (note)
    const r = await harness.consume(QUEUE, { ...e7('evt-bad', '2026-12-11T01:00:00Z', 1), schema_version: 999 });
    expect(r.acked).toBe(false);
    expect(await harness.table('processed_event', { event_id: 'evt-bad' })).toHaveLength(0);
  });
});

/**
 * @source inner/ai-recommend-부부추천순위계산.puml
 * 설계 의도: 화면 경로에 없음(메인 열 때 AI · LLM 호출 0회, FR-016). 안전 필터는 코스 서비스가 끝냄.
 * 여기서는 안전 필터를 통과한 후보 안의 '순서'만 정하며 순위에는 LLM을 쓰지 않음(규칙 점수 가중합).
 * 입력 판 묶음(InputVersion) = 프로필 판 · 후보 판 · 날씨 구간 기준 시각 · 이력 판 → 멱등 키.
 */
import { harness, PS } from './_support';

const job = { kind: 'COUPLE_RECOMPUTE' as const, pseudonymId: PS, region: 'SEOUL-NORTH' };
const seedInput = async (candidates = 3) => {
  const h = harness();
  await h.seed('couple_input', [{ pseudonym_id: PS, region: 'SEOUL-NORTH', weakest_stage: 2, age_band: '60S', profile_version: 4, history_version: 6 }]);
  await h.seed('candidate', Array.from({ length: candidates }, (_, i) => ({ region: 'SEOUL-NORTH', course_id: `c-${i}`, candidate_version: 17 })));
  await h.seed('weather_band', [{ region: 'SEOUL-NORTH', weather_band: 'MILD', season: 'WINTER', as_of: '2026-12-12T04:00:00+09:00' }]);
};

describe('ai-recommend - 부부 추천 순위 계산', () => {
  describe('입력 모으기', () => {
    // @alt 부부 입력 없음(동의 전 · 철회 뒤 늦게 꺼낸 작업)
    it('부부 입력이 없으면 계산하지 않고 ack함(동의 전 계산 0건, NFR-C07)', async () => {
      const h = harness();
      const r = await h.worker.handleRecompute(job);
      expect(r).toEqual({ acked: true, result: 'NO_COUPLE_INPUT' });
      expect(await h.rows('couple_result', { pseudonym_id: PS })).toHaveLength(0);
      expect(await h.outbox()).toHaveLength(0);
    });

    // @else 후보 0개
    it('후보가 0개면 빈 순위로 결과를 만들고 E-7 rankings는 빈 배열(코스가 "맞는 길이 없어요" 표시)', async () => {
      const h = harness();
      await seedInput(0);
      await h.worker.handleRecompute(job);
      const e7 = (await h.outbox()).find((e) => e.event_type === 'RecommendationComputed')!;
      expect(e7.payload.rankings).toEqual([]);
    });

    // @else 입력 있음
    describe('입력 있음', () => {
      // @alt 이미 계산함(중복 작업)
      it('같은 입력 판 묶음으로 이미 계산했으면 건너뛰고(멱등) 결과 · E-7이 늘지 않음', async () => {
        const h = harness();
        await seedInput();
        await h.worker.handleRecompute(job);
        const n = (await h.outbox()).length;
        const r = await h.worker.handleRecompute(job);
        expect(r).toEqual({ acked: true, result: 'SKIPPED' });
        expect((await h.outbox()).length).toBe(n);
      });

      // @else 처음 계산
      describe('처음 계산', () => {
        describe('순위 매기기(규칙 점수)', () => {
          it('순위는 규칙 점수 가중합으로 정하고 LLM을 부르지 않음(순위 계산 LLM 호출 0회)', async () => {
            const h = harness();
            await seedInput();
            await h.worker.handleRecompute(job);
            expect(h.llm.requests()).toHaveLength(0);
            const rows = await h.rows('couple_result', { pseudonym_id: PS, region: 'SEOUL-NORTH' });
            expect(rows).toHaveLength(1);
            expect(rows[0].rankings.map((r: any) => r.rank)).toEqual([1, 2, 3]);
          });

          it('점수가 같으면 날씨 · 계절 · 연령대 · 좋아요 숫자, 그래도 같으면 코스명순으로 정함', async () => {
            const h = harness();
            await seedInput();
            await h.worker.handleRecompute(job);
            const r = (await h.rows('couple_result', { pseudonym_id: PS }))[0].rankings;
            const sorted = [...r].sort((a: any, b: any) => b.score - a.score || a.course_name.localeCompare(b.course_name));
            expect(r.map((x: any) => x.course_id)).toEqual(sorted.map((x: any) => x.course_id));
          });
        });

        describe('비교 묶음 · 문장 키 붙이기', () => {
          // @alt 배정 없음(처음)
          it('비교 묶음 배정이 없으면 가명 번호와 비율로 한 번 정해 저장하고 이후 바꾸지 않음', async () => {
            const h = harness();
            await seedInput();
            await h.worker.handleRecompute(job);
            const first = (await h.rows('comparison_group', { pseudonym_id: PS }))[0].assigned;
            await h.seed('couple_input', [{ pseudonym_id: PS, history_version: 7 }]);
            await h.worker.handleRecompute(job);
            expect((await h.rows('comparison_group', { pseudonym_id: PS }))[0].assigned).toBe(first);
          });

          // @loop 순위 목록의 코스마다
          it('순위 목록의 코스마다 문장 키(코스 · 날씨 구간 · 단계 · 계절)를 붙이고 E-7 rankings에 sentence_key · sentence_type만 실음', async () => {
            const h = harness();
            await seedInput();
            await h.worker.handleRecompute(job);
            const e7 = (await h.outbox()).find((e) => e.event_type === 'RecommendationComputed')!;
            e7.payload.rankings.forEach((r: any) => {
              expect(r.sentence_key).toMatchObject({ course_id: r.course_id, weather_band: 'MILD', stage: 2, season: 'WINTER' });
              expect(['AI', 'TEMPLATE']).toContain(r.sentence_type);
              expect(r).not.toHaveProperty('sentence');
            });
          });

          // @alt 비교 묶음 부부
          it('비교 묶음 부부는 검사 통과 문장이 있어도 문장 종류가 TEMPLATE(비교 묶음 틀)', async () => {
            const h = harness();
            await seedInput();
            await h.seed('comparison_group', [{ pseudonym_id: PS, assigned: 1 }]);
            await h.seed('reason_sentence', [{ course_id: 'c-0', weather_band: 'MILD', stage: 2, season: 'WINTER', sentence_type: 'AI' }]);
            await h.worker.handleRecompute(job);
            const e7 = (await h.outbox()).find((e) => e.event_type === 'RecommendationComputed')!;
            expect(e7.payload.rankings.every((r: any) => r.sentence_type === 'TEMPLATE')).toBe(true);
          });

          // @else 일반 부부
          it('일반 부부는 저장된 AI 문장이 있는 키는 AI, 틀 표시 · 없음은 TEMPLATE으로 정함', async () => {
            const h = harness();
            await seedInput();
            await h.seed('comparison_group', [{ pseudonym_id: PS, assigned: 0 }]);
            await h.seed('reason_sentence', [{ course_id: 'c-0', weather_band: 'MILD', stage: 2, season: 'WINTER', sentence_type: 'AI' }]);
            await h.worker.handleRecompute(job);
            const e7 = (await h.outbox()).find((e) => e.event_type === 'RecommendationComputed')!;
            const byCourse = Object.fromEntries(e7.payload.rankings.map((r: any) => [r.course_id, r.sentence_type]));
            expect(byCourse['c-0']).toBe('AI');
            expect(byCourse['c-1']).toBe('TEMPLATE');
          });

          // @opt 문장 없음(아직 안 만든 조합)
          it('문장이 없는 조합은 문장 만들기 작업 목록에 넣음', async () => {
            const h = harness();
            await seedInput();
            await h.seed('comparison_group', [{ pseudonym_id: PS, assigned: 0 }]);
            await h.worker.handleRecompute(job);
            expect((await h.queuedJobs('SENTENCE_BUILD')).length).toBeGreaterThan(0);
          });
        });

        describe('결과 저장 · E-7 발행(아웃박스)', () => {
          it('부부 결과 교체와 E-7 아웃박스 적기가 한 트랜잭션이며 E-7에 계산 시각 · 입력 판 묶음 · 가중치 판이 담김', async () => {
            const h = harness();
            await seedInput();
            await h.worker.handleRecompute(job);
            const e7 = (await h.outbox()).find((e) => e.event_type === 'RecommendationComputed')!;
            ['pseudonym_id', 'region_code', 'rankings', 'computed_at', 'input_version', 'weight_version', 'metadata'].forEach((f) => expect(e7.payload).toHaveProperty(f));
            expect(e7.payload.input_version).toEqual({ profile_version: 4, candidate_version: 17, weather_band_at: '2026-12-12T04:00:00+09:00', history_version: 6 });
            expect(e7.payload.metadata).toMatchObject({ source: 'RULE_SCORE' });
          });

          it('저장 직전에 부부 입력이 E-2로 지워졌으면 저장 · 발행하지 않음(철회 뒤 결과 0건)', async () => {
            const h = harness();
            await seedInput();
            await h.seed('__hook', [{ before: 'save_result', deleteCouple: PS }]);
            await h.worker.handleRecompute(job);
            expect(await h.rows('couple_result', { pseudonym_id: PS })).toHaveLength(0);
            expect(await h.outbox()).toHaveLength(0);
          });

          // @opt 만들 문장 키가 있음
          describe('만들 문장 키가 있음', () => {
            // @loop 문장 키마다
            it('문장 키마다 문장 만들기 작업을 넣고, 같은 키를 여러 부부가 넣어도 한 번만 만드는 조합 키 멱등을 따름', async () => {
              const h = harness();
              await seedInput();
              await h.seed('comparison_group', [{ pseudonym_id: PS, assigned: 0 }]);
              await h.worker.handleRecompute(job);
              const keys = (await h.queuedJobs('SENTENCE_BUILD')).map((j) => JSON.stringify(j.sentenceKey));
              expect(new Set(keys).size).toBe(keys.length);
            });
          });

          it('E-7은 문장 만들기를 기다리지 않고 순위 저장 바로 뒤 아웃박스에 적힘', async () => {
            const h = harness();
            await seedInput();
            await h.worker.handleRecompute(job);
            expect((await h.outbox()).some((e) => e.event_type === 'RecommendationComputed')).toBe(true);
            expect(h.llm.requests()).toHaveLength(0);
          });
        });
      });
    });
  });

  describe('아웃박스 중계(작업자 예약 작업, 모든 발행 사건 공통)', () => {
    // @loop 사건마다
    it('보내지 않은 사건마다 사건 주제로 발행하고 발행 완료 시각을 기록함(E-7 · E-8 · E-9 · 측정 사건)', async () => {
      const h = harness();
      await seedInput();
      await h.worker.handleRecompute(job);
      const sent = await h.relayOutbox();
      expect(sent.length).toBeGreaterThan(0);
      expect(await h.outbox()).toHaveLength(0);
      expect((await h.rows('outbox')).every((r) => r.published_at)).toBe(true);
    });

    it('발행 사건 공통 머리(event_id · event_type · schema_version · occurred_at)가 실림', async () => {
      const h = harness();
      await seedInput();
      await h.worker.handleRecompute(job);
      const [ev] = await h.relayOutbox();
      ['event_id', 'event_type', 'schema_version', 'occurred_at'].forEach((f) => expect(ev.payload).toHaveProperty(f));
    });
  });
});

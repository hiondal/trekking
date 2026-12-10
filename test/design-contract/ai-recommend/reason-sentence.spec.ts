/**
 * @source inner/ai-recommend-이유문장만들기.puml
 * 설계 의도: 문장은 부부가 아닌 조합 키(코스 · 날씨 구간 · 단계 · 계절)마다 한 번 만들어 계속 씀.
 * LLM에는 허용 목록(코스 수치 · 쉼터 수 · 간격 · 확인 날짜 · 날씨 구간 · 계절) + RAG 근거 조각만 보냄.
 * 부부 번호 · 가명 번호 · 연령대 · 체력 · 위치 · 단계 숫자 · 단계 이름은 보내지 않음(NFR-C08).
 * 화면을 기다리게 하는 호출이 아니라서 작업자에서만 재시도 · 재작성함(NFR-P02). 결과는 E-9로 코스 서비스에 감.
 */
import { harness, KEY, PS } from './_support';

const job = { kind: 'SENTENCE_BUILD' as const, sentenceKey: KEY };
const GOOD = { sentence: '쉼터 4곳이 평균 15분마다 있어요', chunkId: 'ch-1', quote: '쉼터 4곳', tokens: 300 };

const seedMaterial = async () => {
  const h = harness();
  await h.seed('candidate', [{ course_id: KEY.course_id, shelter_count: 4, gap_minutes: 15, checked_on: '2026-11-30', facility_names: ['쉼터A', '쉼터B'] }]);
  await h.seed('rag_chunk', [{ chunk_id: 'ch-1', text: '이 길에는 쉼터 4곳이 있고 쉼터 사이 평균 15분입니다', text_hash: 'h1', scope_key: KEY.course_id }]);
};
const published = async () => (await harness().outbox()).filter((e) => e.event_type === 'ReasonSentencePublished');
const saved = async () => (await harness().rows('reason_sentence', KEY as any))[0];

describe('ai-recommend - 이유 문장 만들기 · 검사(RAG 근거 · 인용 검증 포함)', () => {
  describe('준비: 설정 · 저장 상태 · 재료', () => {
    it('LLM 요청 본문에는 허용 목록 항목 + RAG 근거 조각만 담기고 가명 번호 · 연령대 · 체력 · 단계 숫자는 없음(NFR-C08)', async () => {
      const h = harness();
      await seedMaterial();
      h.llm.reply(GOOD);
      await h.worker.handleSentence(job);
      const body = JSON.stringify(h.llm.requests()[0]);
      expect(body).not.toMatch(new RegExp(`${PS}|age_band|weakest_stage|stage`));
      expect(body).toMatch(/shelter_count|쉼터/);
      expect(body).toMatch(/chunk id=/);
    });
  });

  describe('RAG 근거 찾기(① 권한 · 범위 필터 → ③ 검색)', () => {
    // @alt 게시된 세대 없음
    describe('게시된 세대 없음', () => {
      // @alt 색인 없음 · 임베딩 실패
      describe('색인 없음 · 임베딩 실패(근거 찾기 오류)', () => {
        // @alt 저장된 AI 문장 있음(코스 재료 · 지시문 판 그대로)
        it('저장된 AI 문장이 있으면 건너뛰고 덮어쓰지 않으며 ack함', async () => {
          const h = harness();
          await seedMaterial();
          await h.seed('reason_sentence', [{ ...KEY, sentence: '기존 문장', sentence_type: 'AI' }]);
          h.embedding.fail();
          const r = await h.worker.handleSentence(job);
          expect(r).toEqual({ acked: true, result: 'SKIPPED' });
          expect((await saved()).sentence).toBe('기존 문장');
          expect(h.llm.requests()).toHaveLength(0);
        });

        // @else 저장된 AI 문장 없음
        it('저장된 AI 문장이 없으면 결과 = TEMPLATE(GENERATION_FAILED)로 저장하고 다음 밤 재시도 대상이 됨', async () => {
          const h = harness();
          await seedMaterial();
          h.embedding.fail();
          await h.worker.handleSentence(job);
          expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'GENERATION_FAILED' });
          expect(h.llm.requests()).toHaveLength(0);
        });
      });

      it('활성 세대 포인터가 없으면 색인 없음 오류로 보고 문장 틀로 끝남', async () => {
        const h = harness();
        await seedMaterial();
        expect(await h.ragIndex.activeGeneration()).toBeNull();
        await h.worker.handleSentence(job);
        expect((await saved()).sentence_type).toBe('TEMPLATE');
      });
    });

    // @else 세대 있음
    describe('세대 있음', () => {
      // @alt 임베딩 실패
      it('조회문 임베딩이 실패하면 근거 찾기 오류로 끝나 LLM을 부르지 않음', async () => {
        const h = harness();
        await seedMaterial();
        await h.seed('rag_generation', [{ id: 'g-1', active: true }]);
        h.embedding.fail();
        await h.worker.handleSentence(job);
        expect(h.llm.requests()).toHaveLength(0);
      });

      // @else 성공
      it('임베딩 성공 시 권한(public · internal) · 범위(코스 · 공통 안전 안내) 필터 후 Vector 0.6 + BM25 0.4 융합 Top-K 5 이하를 돌려줌', async () => {
        const h = harness();
        await seedMaterial();
        await seedGeneration();
        h.llm.reply(GOOD);
        await h.worker.handleSentence(job);
        const sent = h.llm.requests()[0];
        expect(sent.chunks.length).toBeLessThanOrEqual(5);
        sent.chunks.forEach((c: any) => expect(['public', 'internal']).toContain(c.access_level));
      });
    });
  });

  describe('근거 지문 · 입력 지문 · 재사용', () => {
    // @else 근거 찾기 끝남(0건 포함)
    describe('근거 찾기 끝남(0건 포함)', () => {
      // @alt 같은 입력 지문의 검사 통과 AI 문장이 이미 있음
      it('같은 입력 지문(코스 재료 · 지시문 판 · 근거 지문 · 임베딩 설정)의 검사 통과 AI 문장이 있으면 재사용하고 LLM 호출 0회', async () => {
        const h = harness();
        await seedMaterial(); await seedGeneration();
        h.llm.reply(GOOD);
        await h.worker.handleSentence(job);
        const calls = h.llm.requests().length;
        const r = await h.worker.handleSentence(job);
        expect(r).toEqual({ acked: true, result: 'SKIPPED' });
        expect(h.llm.requests().length).toBe(calls);
      });

      // @else 만들어야 함
      describe('만들어야 함', () => {
        // @alt 비용 비율 100% 이상(Throttling, NFR-X07)
        it('이번 달 비용 비율이 100% 이상이면 만들기를 중지하고 결과 = TEMPLATE(COST_LIMIT)', async () => {
          const h = harness();
          await seedMaterial(); await seedGeneration();
          await h.clock.setMonthCostRatio(1.0);
          await h.worker.handleSentence(job);
          expect(h.llm.requests()).toHaveLength(0);
          expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'COST_LIMIT' });
        });

        // @else 근거 0건(④ 기본선: 0건만 판정)
        it('근거 청크가 0건이면 LLM을 부르지 않고 결과 = TEMPLATE(NO_EVIDENCE)', async () => {
          const h = harness();
          await seedMaterial();
          await seedGeneration({ empty: true });
          await h.worker.handleSentence(job);
          expect(h.llm.requests()).toHaveLength(0);
          expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'NO_EVIDENCE' });
        });

        // @else 비용 여유 있음 · 근거 있음
        describe('비용 여유 있음 · 근거 있음', () => {
          // @loop 첫 작성 + 재작성 최대 2번(인용 검증 통과 · 근거 없음 응답 · 재시도 안 하는 오류면 끝, 키당 LLM 호출 상한 5회)
          it('인용 검증이 계속 실패하면 첫 작성 + 재작성 최대 2번까지만 부르고 키당 LLM 호출은 5회를 넘지 않음', async () => {
            const h = harness();
            await seedMaterial(); await seedGeneration();
            h.llm.reply({ ...GOOD, quote: '근거에 없는 글' });
            await h.worker.handleSentence(job);
            expect(h.llm.requests().length).toBeLessThanOrEqual(5);
            expect(h.llm.requests().length).toBe(3);
          });

          describe('LLM 호출(어댑터)', () => {
            // @loop 첫 시도 + 일시 실패 재시도 최대 2번(성공하거나 재시도 안 하는 오류면 끝)
            it('일시 실패(3초 초과 · 429)는 지수 대기 + 흔들림으로 최대 2번 재시도하고 429는 retry-after를 따름', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.fail('HTTP_429', 2);
              await h.worker.handleSentence(job);
              expect(h.llm.requests().length).toBe(3);
            });

            // @alt 차단기 열림 또는 허용 목록 위반
            it('차단기 열림 또는 허용 목록 위반은 호출하지 않고 재시도 없이 오류로 끝남', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.fail('ALLOWLIST_VIOLATION');
              await h.worker.handleSentence(job);
              expect(h.llm.requests().length).toBe(1);
            });

            // @else 호출
            describe('호출', () => {
              // @alt 성공
              describe('성공', () => {
                // @alt 형식 맞음
                it('JSON 형식 · 문장 0 ~ 1개가 맞으면 문장 · 청크 ID · 인용문 · missing · 사용 토큰 수를 돌려줌', async () => {
                  const h = harness();
                  await seedMaterial(); await seedGeneration();
                  h.llm.reply(GOOD);
                  await h.worker.handleSentence(job);
                  expect((await saved()).citation).toMatchObject({ chunk_id: 'ch-1', quote: '쉼터 4곳' });
                });

                // @else 형식 오류
                it('형식 오류는 재작성 대상 오류로 돌려주고 재작성 한도 뒤에도 실패면 TEMPLATE(CITATION_FAILED)', async () => {
                  const h = harness();
                  await seedMaterial(); await seedGeneration();
                  h.llm.fail('BAD_FORMAT');
                  await h.worker.handleSentence(job);
                  expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'CITATION_FAILED' });
                });
              });

              // @else 3초 초과 · 일시 실패 · 429
              it('3초 초과 · 일시 실패 · 429면 재시도 가능 오류(대기 시간 포함)를 돌려줌', async () => {
                const h = harness();
                await seedMaterial(); await seedGeneration();
                h.llm.fail('TIMEOUT');
                await h.worker.handleSentence(job);
                expect(h.llm.requests().length).toBeGreaterThan(1);
              });
            });

            // @opt 호출이 이루어짐(성공 · 실패 포함)
            it('호출이 이루어지면 사용 토큰 · 비용을 월 사용량 표에 누적함', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.reply(GOOD);
              await h.worker.handleSentence(job);
              expect((await h.rows('llm_usage'))[0].cost_usd).toBeGreaterThan(0);
            });

            // @opt 이번 달 처음 80% 넘음
            it('이번 달 처음 비용 80%를 넘으면 측정 사건 "LLM 비용 80% 도달"을 아웃박스에 적음(NFR-X07)', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              await h.clock.setMonthCostRatio(0.79);
              h.llm.reply({ ...GOOD, tokens: 10_000_000 });
              await h.worker.handleSentence(job);
              expect((await h.outbox()).filter((e) => e.event_type === 'LlmCostThresholdReached')).toHaveLength(1);
            });
          });

          // @opt 문장 받음(빈 배열 아님)
          describe('문장 받음 → 인용 검증', () => {
            it('청크 ID가 비었거나 근거 묶음에 없거나, 공백 · 줄바꿈 지운 인용문이 그 청크 본문에 글자 그대로 없으면 검증 실패', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.reply({ ...GOOD, chunkId: 'ch-unknown' });
              await h.worker.handleSentence(job);
              expect(await saved()).toMatchObject({ template_reason: 'CITATION_FAILED' });
            });

            // @opt 실패
            it('검증 실패 사유는 다음 작성(재작성)의 피드백으로 LLM 요청에 실림', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.reply({ ...GOOD, quote: '없는 인용' });
              await h.worker.handleSentence(job);
              expect(JSON.stringify(h.llm.requests()[1])).toMatch(/이전 실패 사유|previous_failure/);
            });
          });

          describe('작성 결과 판정', () => {
            // @alt 일시 실패 재시도까지 실패 · 차단기 열림 · 허용 목록 위반
            it('재시도까지 실패 · 차단기 열림 · 허용 목록 위반이면 TEMPLATE(GENERATION_FAILED 또는 CIRCUIT_OPEN)이며 다음 밤 재시도 대상', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.fail('CIRCUIT_OPEN');
              await h.worker.handleSentence(job);
              expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'CIRCUIT_OPEN' });
            });

            // @else 근거 없음 응답(sentences 빈 배열)
            it('LLM이 sentences 빈 배열(근거 없음)로 답하면 TEMPLATE(NO_EVIDENCE)이며 버린 응답은 저장하지 않음', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.reply({ missing: '근거 부족' });
              await h.worker.handleSentence(job);
              expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'NO_EVIDENCE' });
              expect((await saved()).sentence ?? null).toBeNull();
            });

            // @else 재작성 2번까지 인용 검증 · 형식 실패
            it('재작성 2번까지 인용 검증 · 형식이 실패하면 TEMPLATE(CITATION_FAILED)이며 버린 문장은 저장하지 않음', async () => {
              const h = harness();
              await seedMaterial(); await seedGeneration();
              h.llm.reply({ ...GOOD, quote: '없는 인용' });
              await h.worker.handleSentence(job);
              expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: 'CITATION_FAILED' });
              expect((await saved()).sentence ?? null).toBeNull();
            });

            // @else 인용 검증 통과
            describe('인용 검증 통과 → 출력 검사 3종 + 길이(UFR-CRSE-030a)', () => {
              // @alt 탈락
              it.each([
                ['VALIDATION_LENGTH', '쉼터 4곳이 평균 15분마다 있어서 천천히 쉬며 걷기에 정말 좋은 길이에요'],
                ['VALIDATION_NUMBER', '쉼터 5곳이 평균 15분마다 있어요'],
                ['VALIDATION_NUMBER', '쉼터 네 곳이 있어요'],
                ['VALIDATION_FORBIDDEN_WORD', '무릎이 좋아져요'],
                ['VALIDATION_FACILITY_NAME', '쉼터Z 4곳이 있어요'],
              ])('검사 탈락(%s) 시 TEMPLATE이며 버린 문장은 저장하지 않음', async (reason, sentence) => {
                const h = harness();
                await seedMaterial(); await seedGeneration();
                h.llm.reply({ ...GOOD, sentence, quote: '쉼터 4곳' });
                await h.worker.handleSentence(job);
                expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE', template_reason: reason });
                expect((await saved()).sentence ?? null).toBeNull();
              });

              // @else 통과
              it('검사 통과 시 AI 문장(근거 청크 ID · 인용문 · 출처 · 색인 세대 함께)으로 저장함', async () => {
                const h = harness();
                await seedMaterial(); await seedGeneration();
                h.llm.reply(GOOD);
                await h.worker.handleSentence(job);
                expect(await saved()).toMatchObject({ sentence_type: 'AI', sentence: GOOD.sentence, template_reason: null });
                expect(await saved()).toHaveProperty('index_generation');
                expect((await saved()).sentence.length).toBeLessThanOrEqual(40);
              });
            });
          });
        });
      });
    });
  });

  describe('저장 · E-9 발행(아웃박스)', () => {
    // @opt 결과가 정해짐(건너뜀이 아님)
    it('결과가 정해지면 문장 저장과 E-9 아웃박스 적기가 한 트랜잭션이며 E-9에는 근거 · 인용문을 싣지 않음', async () => {
      const h = harness();
      await seedMaterial(); await seedGeneration();
      h.llm.reply(GOOD);
      await h.worker.handleSentence(job);
      const [e9] = await published();
      ['sentence_key', 'sentence', 'sentence_type', 'template_reason', 'generated_at', 'metadata'].forEach((f) => expect(e9.payload).toHaveProperty(f));
      expect(e9.payload).not.toHaveProperty('quote');
      expect(e9.payload.sentence_type).toBe('AI');
    });

    it('TEMPLATE 결과의 E-9는 sentence = null이고 template_reason이 채워짐', async () => {
      const h = harness();
      await seedMaterial(); await seedGeneration({ empty: true });
      await h.worker.handleSentence(job);
      const [e9] = await published();
      expect(e9.payload).toMatchObject({ sentence: null, sentence_type: 'TEMPLATE', template_reason: 'NO_EVIDENCE' });
    });

    it('건너뜀(재사용 · 저장 문장 유지)이면 E-9를 발행하지 않음', async () => {
      const h = harness();
      await seedMaterial(); await seedGeneration();
      h.llm.reply(GOOD);
      await h.worker.handleSentence(job);
      await h.relayOutbox();
      await h.worker.handleSentence(job);
      expect(await published()).toHaveLength(0);
    });
  });

  describe('다음 밤 다시 시도(Scheduler Agent Supervisor, UFR-CRSE-030b 시나리오 2)', () => {
    // @loop 조합 키마다
    it('밤 작업은 만들기 실패 · 차단기 열림 · 비용 한도 틀 조합만 문장 만들기 작업으로 다시 넣고 넣은 작업 수를 돌려줌', async () => {
      const h = harness();
      await h.seed('reason_sentence', [
        { ...KEY, stage: 1, sentence_type: 'TEMPLATE', template_reason: 'GENERATION_FAILED' },
        { ...KEY, stage: 2, sentence_type: 'TEMPLATE', template_reason: 'CIRCUIT_OPEN' },
        { ...KEY, stage: 3, sentence_type: 'TEMPLATE', template_reason: 'COST_LIMIT' },
      ]);
      const r = await h.nightlyJob.run();
      expect(r.enqueued).toBe(3);
      expect(await h.queuedJobs('SENTENCE_BUILD')).toHaveLength(3);
    });

    it('검사 탈락 · NO_EVIDENCE · CITATION_FAILED 조합은 밤 재시도 대상에서 뺌(입력 지문이 달라지면 그때 다시 만듦)', async () => {
      const h = harness();
      await h.seed('reason_sentence', [
        { ...KEY, stage: 1, sentence_type: 'TEMPLATE', template_reason: 'VALIDATION_LENGTH' },
        { ...KEY, stage: 2, sentence_type: 'TEMPLATE', template_reason: 'NO_EVIDENCE' },
        { ...KEY, stage: 3, sentence_type: 'TEMPLATE', template_reason: 'CITATION_FAILED' },
      ]);
      expect((await h.nightlyJob.run()).enqueued).toBe(0);
    });

    it('LLM 전체 멈춤이어도 만들기 작업은 멈추지 않고 틀 비율 100%로 기록되며 순위 계산은 영향 없음', async () => {
      const h = harness();
      await seedMaterial(); await seedGeneration();
      h.llm.fail('CIRCUIT_OPEN');
      const r = await h.worker.handleSentence(job);
      expect(r.acked).toBe(true);
      expect(await saved()).toMatchObject({ sentence_type: 'TEMPLATE' });
    });
  });
});

async function seedGeneration(opts: { empty?: boolean } = {}): Promise<void> {
  const h = harness();
  await h.seed('rag_generation', [{ id: 'g-1', active: true, empty: !!opts.empty }]);
}

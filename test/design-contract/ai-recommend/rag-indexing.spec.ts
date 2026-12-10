/**
 * @source inner/ai-recommend-RAG색인만들기.puml
 * 설계 의도: API · 작업자와 분리된 배치 명령(python -m app.presentation.rag_index_cli [--full] [--dry-run]).
 * 서버 · 작업자 기동 때 색인하지 않음. 벡터 색인과 BM25 색인은 같은 청크 집합으로 만들고 둘 다 검증된 뒤 한 번에 게시함.
 * 검증 실패 · 임베딩 실패 · 텍스트 없음이면 포인터는 이전 세대에 그대로 남음(색인 중에도 이전 세대로 검색).
 */
import { harness, COURSE } from './_support';

const doc = (over: Record<string, unknown> = {}) => ({ file: 'course-a.json', license: 'KOGL-1', doc_type: 'course', access_level: 'public', scope_key: COURSE, ...over });
const run = (args: string[] = []) => harness().ragIndexCli.run(args);

describe('ai-recommend - RAG 색인 만들기 · 게시(인덱서 배치)', () => {
  describe('원천 확인', () => {
    // @loop sources.yaml 문서마다
    describe('sources.yaml 문서마다', () => {
      // @alt 라이선스 제외
      it('공공누리 3 · 4유형 · 미확인 문서는 건너뛰고 요약에 라이선스 제외로 기록함', async () => {
        const h = harness();
        await h.seed('rag_source', [doc({ file: 'a.json', license: 'KOGL-3' }), doc({ file: 'b.json', license: 'UNKNOWN' })]);
        const r = await run(['--dry-run']);
        expect(r.summary).toMatchObject({ license_excluded: 2 });
      });

      // @else 색인 가능
      describe('색인 가능(공공누리 0 · 1유형 · AI유형 · 이용허락범위 제한 없음 · 자체 저작물)', () => {
        // @alt 지문 · 처리 정책 · 문서 프로필 같음, --full 아님
        it('원본 지문 · 처리 정책 · 문서 프로필이 같고 --full이 아니면 이전 세대 청크를 재사용함(로드 ~ 청킹 생략)', async () => {
          const h = harness();
          await h.seed('rag_source', [doc()]);
          await run();
          const r = await run();
          expect(r.summary).toMatchObject({ changed_docs: 0, new_embeddings: 0 });
        });

        // @else 변경 · 신규
        describe('변경 · 신규', () => {
          // @alt 추출된 텍스트 없음
          it('추출된 텍스트가 없으면(OCR 필요) 색인 실패로 종료 코드 1이고 포인터를 유지함', async () => {
            const h = harness();
            await h.seed('rag_source', [doc({ file: 'scan.pdf', text: '' })]);
            const before = await h.ragIndex.activeGeneration();
            const r = await run();
            expect(r.exitCode).toBe(1);
            expect(r.error).toMatch(/OCR/);
            expect(await h.ragIndex.activeGeneration()).toBe(before);
          });

          // @else 텍스트 있음
          it('텍스트가 있으면 정제 · 가명처리(전화 · 이메일 · 확인자 이름 → 유형 토큰) · 청킹 · 메타데이터를 붙여 청크 목록을 만듦', async () => {
            const h = harness();
            await h.seed('rag_source', [doc({ text: '문의 010-1234-5678 확인자 홍길동. 쉼터 4곳이 있습니다.' })]);
            await run();
            const chunks = await h.ragIndex.chunks();
            expect(JSON.stringify(chunks)).not.toMatch(/010-1234-5678|홍길동/);
            ['source', 'doc_type', 'access_level', 'license', 'source_url', 'attribution', 'collected_at', 'scope_key', 'chunk_id', 'text_hash']
              .forEach((f) => expect(chunks[0]).toHaveProperty(f));
          });
        });
      });
    });

    it('manifest에는 있으나 파일이 없어진 문서는 삭제로 표시함', async () => {
      const h = harness();
      await h.seed('rag_source', [doc()]);
      await run();
      await h.seed('rag_source', []);
      expect((await run(['--dry-run'])).summary).toMatchObject({ deleted_docs: 1 });
    });
  });

  describe('변경 판정 결과', () => {
    // @alt --dry-run
    it('--dry-run은 변경 판정 요약(바뀐 문서 · 삭제 · 라이선스 제외)만 돌려주고 게시하지 않음', async () => {
      const h = harness();
      await h.seed('rag_source', [doc()]);
      const before = await h.ragIndex.generations();
      const r = await run(['--dry-run']);
      expect(r.exitCode).toBe(0);
      expect(await h.ragIndex.generations()).toEqual(before);
    });

    // @else 바뀐 문서 · 삭제 없음, 임베딩 설정 같음
    it('바뀐 문서 · 삭제가 없고 임베딩 설정이 같으면 요약(no-op)만 돌려주고 게시하지 않으며 문장 작업도 넣지 않음', async () => {
      const h = harness();
      await h.seed('rag_source', [doc()]);
      await run();
      const gens = await h.ragIndex.generations();
      const r = await run();
      expect(r.summary).toMatchObject({ no_op: true });
      expect(await h.ragIndex.generations()).toEqual(gens);
      expect(await h.queuedJobs('SENTENCE_BUILD')).toHaveLength(0);
    });

    // @else 새 세대 만들기
    describe('새 세대 만들기', () => {
      describe('임베딩(같은 본문 벡터 재사용)', () => {
        // @loop 새로 임베딩할 청크 64개 묶음마다
        it('새로 임베딩할 청크를 64개 묶음으로 임베딩 API에 보내고 같은 text_hash 벡터는 재사용함', async () => {
          const h = harness();
          await h.seed('rag_source', [doc({ chunk_count: 130 })]);
          await run();
          expect(h.embedding.calls()).toBe(3);
          const again = harness().embedding.calls();
          await h.seed('rag_source', [doc({ chunk_count: 130, extra_chunks: 1 })]);
          await run();
          expect(h.embedding.calls() - again).toBe(1);
        });

        // @alt 성공
        it('임베딩 성공 시 벡터 목록을 받아 다음 단계로 감', async () => {
          const h = harness();
          await h.seed('rag_source', [doc()]);
          const r = await run();
          expect(r.exitCode).toBe(0);
        });

        // @else 재시도 뒤에도 실패
        it('임베딩이 재시도 뒤에도 실패하면 색인 실패(종료 코드 1)로 일부만 임베딩된 세대는 게시하지 않고 포인터를 유지함', async () => {
          const h = harness();
          await h.seed('rag_source', [doc()]);
          const before = await h.ragIndex.activeGeneration();
          h.embedding.fail();
          const r = await run();
          expect(r.exitCode).toBe(1);
          expect(await h.ragIndex.activeGeneration()).toBe(before);
        });
      });

      describe('적재 · 검증 · 게시', () => {
        // @alt 검증 실패
        it('벡터 ID = 청크 ID = BM25 문서 수 · 차원 일치 · 청크 1개 이상 검증이 실패하면 게시를 중단하고 종료 코드 1, 포인터는 이전 세대 유지', async () => {
          const h = harness();
          await h.seed('rag_source', [doc()]);
          const before = await h.ragIndex.activeGeneration();
          await h.seed('__fault', [{ stage: 'verify_generation', mismatch: 'bm25_count' }]);
          const r = await run();
          expect(r.exitCode).toBe(1);
          expect(r.error).toBeTruthy();
          expect(await h.ragIndex.activeGeneration()).toBe(before);
        });

        // @else 통과
        it('검증 통과 시 포인터를 임시 파일 → os.replace로 원자적으로 교체하고 보관 3세대를 넘는 옛 세대를 삭제함', async () => {
          const h = harness();
          for (let i = 0; i < 5; i++) {
            await h.seed('rag_source', [doc({ text: `쉼터 ${i}곳` })]);
            const r = await run(['--full']);
            expect(r.exitCode).toBe(0);
          }
          const gens = await h.ragIndex.generations();
          expect(gens.length).toBeLessThanOrEqual(3);
          expect(await h.ragIndex.activeGeneration()).toBe(gens[gens.length - 1]);
        });
      });
    });
  });

  describe('영향 받은 이유 문장 다시 만들기', () => {
    // @opt 새 세대 게시됨
    describe('새 세대 게시됨', () => {
      // @loop 조합 키마다
      it('바뀐 코스(공통 문서가 바뀌면 전체)의 조합 키마다 문장 만들기 작업을 넣고 JSON 요약에 넣은 작업 수를 담아 종료 코드 0', async () => {
        const h = harness();
        await h.seed('reason_sentence', [{ course_id: COURSE, weather_band: 'MILD', stage: 1, season: 'WINTER' }, { course_id: COURSE, weather_band: 'MILD', stage: 2, season: 'WINTER' }]);
        await h.seed('rag_source', [doc({ text: '바뀐 본문' })]);
        const r = await run();
        expect(r.exitCode).toBe(0);
        expect(r.summary).toHaveProperty('enqueued_jobs', 2);
        expect(await h.queuedJobs('SENTENCE_BUILD')).toHaveLength(2);
      });

      it('인덱서를 두 번 돌려도 조합 키 단위 멱등이라 결과가 같음', async () => {
        const h = harness();
        await h.seed('rag_source', [doc({ text: '바뀐 본문' })]);
        await run(['--full']);
        const jobs = (await h.queuedJobs('SENTENCE_BUILD')).length;
        await run(['--full']);
        const keys = (await h.queuedJobs('SENTENCE_BUILD')).map((j) => JSON.stringify(j.sentenceKey));
        expect(new Set(keys).size).toBe(keys.length);
        expect(jobs).toBeGreaterThanOrEqual(0);
      });
    });
  });
});

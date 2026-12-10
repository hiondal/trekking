/**
 * @source inner/ai-recommend-운영상태확인.puml
 * 설계 의도: 내부 창구만 있음(API Gateway 미노출). LLM 상태는 준비 확인에 넣지 않음(LLM이 멈춰도 순위 · 문장 틀은 정상).
 * 부부 가명 번호 · 문장 본문은 지표에 싣지 않음. 근거 명세: ai-recommend-service-api.yaml
 */
import { api, serviceToken, harness } from './_support';

describe('ai-recommend - 운영 상태 확인(내부 창구)', () => {
  describe('살아 있음 확인(GET /health)', () => {
    it('프로세스만 확인해 200과 HealthResponse(status · service · version · checked_at)를 돌려주고 DB · 대기열 · LLM을 확인하지 않음', async () => {
      const res = await api().get('/health').expect(200);
      expect(res.body).toMatchObject({ status: 'UP', service: 'ai-recommend' });
      ['version', 'checked_at'].forEach((f) => expect(res.body).toHaveProperty(f));
      expect(res.headers).toHaveProperty('x-request-id');
    });
  });

  describe('준비 확인(GET /ready, 자기 DB · 대기열만)', () => {
    // @alt 둘 다 정상
    it('DB · 재계산 대기열이 모두 정상이면 200 READY와 checks(database · recompute_queue = UP)', async () => {
      const res = await api().get('/ready').expect(200);
      expect(res.body.status).toBe('READY');
      expect(res.body.checks).toMatchObject({ database: 'UP', recompute_queue: 'UP' });
    });

    // @else 하나라도 실패
    it('DB 또는 대기열 연결 하나라도 실패하면 503 NOT_READY(실패한 칸이 DOWN)', async () => {
      const res = await api().get('/ready').set('X-Test-Fault', 'recompute_queue').expect(503);
      expect(res.body.status).toBe('NOT_READY');
      expect(res.body.checks.recompute_queue).toBe('DOWN');
    });

    it('LLM이 멈춰(차단기 열림) 있어도 준비 확인은 200이라 서비스를 빼지 않음', async () => {
      harness().llm.fail('CIRCUIT_OPEN');
      await api().get('/ready').expect(200);
    });
  });

  describe('운영 지표(GET /internal/metrics)', () => {
    it('LLM을 부르지 않고 llm_usage · circuit_breaker · sentence_stats · recompute_queue를 담은 200을 돌려줌', async () => {
      const before = harness().llm.requests().length;
      const res = await api().get('/internal/metrics').set('Authorization', serviceToken('ai.metrics.read')).expect(200);
      ['generated_at', 'llm_usage', 'circuit_breaker', 'sentence_stats', 'recompute_queue'].forEach((f) => expect(res.body).toHaveProperty(f));
      expect(harness().llm.requests().length).toBe(before);
    });

    it('응답 스키마: 비용 비율 · 상한 · 차단기 상태 · 폴백 비율 · 틀 사유별 건수 · 대기 작업 수 타입이 명세와 일치', async () => {
      const res = await api().get('/internal/metrics').set('Authorization', serviceToken('ai.metrics.read')).expect(200);
      expect(typeof res.body.llm_usage.cost_ratio).toBe('number');
      expect(typeof res.body.llm_usage.monthly_cap_usd).toBe('number');
      expect(['CLOSED', 'OPEN', 'HALF_OPEN']).toContain(res.body.circuit_breaker.state);
      expect(typeof res.body.sentence_stats.fallback_ratio).toBe('number');
      expect(typeof res.body.sentence_stats.template_reason_counts).toBe('object');
      expect(typeof res.body.recompute_queue.pending_job_count).toBe('number');
      expect(typeof res.body.recompute_queue.oldest_job_age_seconds).toBe('number');
    });

    it('부부 가명 번호 · 문장 본문은 지표에 싣지 않음', async () => {
      const res = await api().get('/internal/metrics').set('Authorization', serviceToken('ai.metrics.read')).expect(200);
      expect(JSON.stringify(res.body)).not.toMatch(/ps_[0-9a-f]+/);
      expect(res.body.sentence_stats).not.toHaveProperty('sentences');
    });

    it('토큰이 없으면 401, scope가 모자라면 403', async () => {
      await api().get('/internal/metrics').expect(401);
      await api().get('/internal/metrics').set('Authorization', serviceToken('ai.recompute')).expect(403);
    });
  });
});

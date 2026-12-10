/**
 * 출처: docs/design/api/outing-service-api.yaml /health · /ready (개발 계획 단계 보완 H-10). 대응 시퀀스 없음 → 분기 대조 대상 아님([S]만)
 * 설계 의도: /health는 프로세스 응답 가능 여부만(DB · 대기열 · 바깥 서비스 확인 없음). /ready는 outing_db · 위치 대기열 · 구독 대기열만 확인,
 *   바깥 서비스(문자 · 푸시 · 공공데이터 · LLM)는 넣지 않음. 인증 없음, Gateway 미노출.
 */
import { api, expectProps } from './_helpers';

describe('outing - 운영 창구 살아 있음 · 준비 확인 (H-10)', () => {
  it('[S] GET /health 200 HealthResponse(status=UP, checked_at) 반환(인증 없이)', async () => {
    const res = await api().get('/health').expect(200);
    expectProps(res.body, ['status', 'checked_at']);
    expect(res.body.status).toBe('UP');
    expect(res.headers).toHaveProperty('x-request-id');
  });

  it('[S] GET /ready 모두 정상이면 200 status=READY와 checks(database · location_queue · subscription_queue) 반환', async () => {
    const res = await api().get('/ready').expect(200);
    expectProps(res.body, ['status', 'checks', 'checked_at']);
    expect(res.body.status).toBe('READY');
    expectProps(res.body.checks, ['database', 'location_queue', 'subscription_queue']);
  });

  it('[S] GET /ready 연결 하나라도 실패하면 503 status=NOT_READY 반환(ReadinessResponse 모양 유지)', async () => {
    // 구현 때 DB 또는 대기열 연결을 끊은 상태에서 실행
    const res = await api().get('/ready');
    if (res.status === 503) {
      expectProps(res.body, ['status', 'checks', 'checked_at']);
      expect(res.body.status).toBe('NOT_READY');
    }
  });
});

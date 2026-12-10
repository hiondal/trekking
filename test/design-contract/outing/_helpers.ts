/**
 * 나들이 서비스(outing) 행위 계약 테스트 공통 도우미.
 * 실행하지 않는 참고 자료. 구현 단계에서 worker / db / ext 연결부만 채우면 같은 시나리오를 쓸 수 있음.
 * 근거: docs/design/api/outing-service-api.yaml, docs/design/database/outing-schema.md
 */
import request from 'supertest';

export const BASE_URL = process.env.OUTING_SERVICE_URL || 'http://localhost:8083';

export const api = () => request(BASE_URL);

/** 게이트웨이가 토큰을 검증하고 클레임을 넘기는 구조. 시험에서는 사람별 시험 토큰을 씀 */
export const bearer = (token: string): { Authorization: string } => ({ Authorization: `Bearer ${token}` });

/** 시험 자료(Fixture). 값은 시험 환경 시드에서 만들어 환경변수로 주입 */
export const fx = {
  tokenWeak: process.env.FX_TOKEN_WEAK || 'token-weak', // 걸음이 느린 쪽(판정 기준 참여자)
  tokenStrong: process.env.FX_TOKEN_STRONG || 'token-strong',
  tokenOutsider: process.env.FX_TOKEN_OUTSIDER || 'token-outsider', // 다른 부부
  tokenAdmin: process.env.FX_TOKEN_ADMIN || 'token-admin',
  childLinkKey: process.env.FX_CHILD_LINK_KEY || 'child-link-key',
  personWeak: 'person-weak',
  personStrong: 'person-strong',
  courseId: '7a2d9e41-3c5b-4f86-b0e2-1d4c8a6f3b27',
  bundleVersion: 1,
  outingWaiting: '00000000-0000-4000-8000-000000000001', // 참여 대기
  outingInProgress: '00000000-0000-4000-8000-000000000002', // 진행 중
  outingEnded: '00000000-0000-4000-8000-000000000003', // 종료 + 기록 저장됨
  outingEndedNoRecord: '00000000-0000-4000-8000-000000000004', // 종료, 기록 저장 전
  outingOtherCouple: '00000000-0000-4000-8000-000000000009',
  missingId: '00000000-0000-4000-8000-0000000000ff',
  restStopId: 'rs_0042',
};

export function uuid(): string {
  // 시험용 임의 번호(멱등 키 생성용)
  return 'xxxxxxxx-xxxx-4xxx-8xxx-xxxxxxxxxxxx'.replace(/x/g, () => Math.floor(Math.random() * 16).toString(16));
}

export function expectProps(body: Record<string, unknown>, keys: string[]): void {
  for (const k of keys) {
    expect(body).toHaveProperty(k);
  }
}

/** ErrorResponse 규약: code · message 필수, details · trace_id 선택 */
export function expectErrorResponse(body: any, code?: string): void {
  expect(body).toHaveProperty('code');
  expect(body).toHaveProperty('message');
  expect(typeof body.code).toBe('string');
  expect(typeof body.message).toBe('string');
  if (code) {
    expect(body.code).toBe(code);
  }
}

const notWired = (name: string): never => {
  throw new Error(`design-contract: ${name}는 구현 단계에서 연결함(이 파일은 실행하지 않는 참고 자료)`);
};

/** DB 확인 도우미(구현 때 outing_db 연결). table은 outing-schema.md 표 이름 */
export const db = {
  count: async (_table: string, _where: Record<string, unknown>): Promise<number> => notWired('db.count'),
  one: async (_table: string, _where: Record<string, unknown>): Promise<Record<string, any> | undefined> =>
    notWired('db.one'),
  seed: async (_table: string, _row: Record<string, unknown>): Promise<void> => notWired('db.seed'),
};

/** 작업자 한 번 돌리기(Worker 진입점) */
export const worker = {
  locationQueueConsumerOnce: async (): Promise<void> => notWired('LocationQueueConsumer'),
  scheduleWorkerOnce: async (_opts?: { now?: string }): Promise<void> => notWired('ScheduleWorker'),
  outboxRelayOnce: async (): Promise<void> => notWired('OutboxRelayWorker'),
  innerEventConsumerOnce: async (): Promise<void> => notWired('InnerEventConsumer'),
  /** 구독 대기열(E-2 등) 메시지 하나 전달 */
  eventConsumerHandle: async (_message: Record<string, unknown>): Promise<'ACKED' | 'RETRY'> =>
    notWired('EventConsumer'),
  /** 마친 나들이의 WalkEnded → 기록 저장(InnerEventConsumer가 처리)까지 */
  retentionNightlyOnce: async (_opts?: { today?: string }): Promise<void> => notWired('nightly retention'),
};

/** 위치 대기열(E) 도우미 */
export const locationQueue = {
  send: async (_message: Record<string, unknown>): Promise<void> => notWired('locationQueue.send'),
  failNextEnqueue: async (): Promise<void> => notWired('locationQueue.failNextEnqueue'),
  pending: async (): Promise<number> => notWired('locationQueue.pending'),
  deadLetterCount: async (): Promise<number> => notWired('locationQueue.deadLetterCount'),
};

/** 바깥 연결 대역(Mock) 제어 */
export const ext = {
  course: { respond: async (_r: Record<string, unknown>): Promise<void> => notWired('ext.course.respond'),
            timeout: async (): Promise<void> => notWired('ext.course.timeout') },
  member: { respond: async (_r: Record<string, unknown>): Promise<void> => notWired('ext.member.respond'),
            fail: async (): Promise<void> => notWired('ext.member.fail') },
  push: { failNext: async (_reason: string, _deviceToken?: string): Promise<void> => notWired('ext.push.failNext'),
          sent: async (): Promise<Array<Record<string, any>>> => notWired('ext.push.sent') },
  photoStore: { putObject: async (_key: string, _size: number): Promise<void> => notWired('ext.photoStore.putObject'),
                down: async (): Promise<void> => notWired('ext.photoStore.down') },
  publisher: { published: async (): Promise<Array<Record<string, any>>> => notWired('ext.publisher.published') },
  config: { set: async (_key: string, _value: unknown): Promise<void> => notWired('ext.config.set') },
};

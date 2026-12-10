/**
 * 회원 서비스 행위 계약 테스트 공통 도구 (참고 자료, 직접 실행하지 않음)
 *
 * - HTTP 호출은 모두 supertest 로 하고, 서비스 주소는 환경변수 MEMBER_SERVICE_URL 로 바꿀 수 있음
 * - 경로 · 상태 코드 · 스키마 근거: docs/design/api/member-service-api.yaml
 * - 분기 근거: docs/design/sequence/inner/member-*.puml (각 it() 위 '출처' 주석)
 * - HTTP 로 볼 수 없는 부분(아웃박스 · 감사 기록 · 폐기 목록 · 사건 대기열 · 예약 작업)은
 *   MemberHarness 로 표현함. 실제 구현 단계(Step 4)에서 테스트 전용 도구로 채움
 */
import request from 'supertest';

export const BASE_URL = process.env.MEMBER_SERVICE_URL || 'http://localhost:8081';

export const api = () => request(BASE_URL);

export const bearer = (token: string): string => `Bearer ${token}`;

export type Row = Record<string, any>;

/** ErrorResponse(code · message · details · trace_id) + X-Request-Id 머리 규약 확인 */
export function expectErrorShape(res: request.Response, code?: string): void {
  expect(typeof res.body.code).toBe('string');
  expect(typeof res.body.message).toBe('string');
  expect(typeof res.body.trace_id).toBe('string');
  expect(res.headers['x-request-id']).toBe(res.body.trace_id);
  if (code) {
    expect(res.body.code).toBe(code);
  }
}

/** TokenResponse 스키마 확인 */
export function expectTokenShape(body: Row): void {
  expect(typeof body.access_token).toBe('string');
  expect(typeof body.access_token_expires_in).toBe('number');
  expect(typeof body.refresh_token).toBe('string');
  expect(body.token_type).toBe('Bearer');
}

/** 전화번호 원문이 응답 어디에도 없는지 확인(개인정보 규약) */
export function expectNoRawPhone(body: unknown): void {
  expect(JSON.stringify(body)).not.toMatch(/010[0-9]{8}/);
}

/** 테스트 전용 도구(HTTP 밖의 상태를 심고 · 읽고 · 일으킴) */
export interface MemberHarness {
  /**
   * 시작 상태 만들기. 이름은 시나리오별 약속:
   * - 'parent.awaitingSmsConfirm' | 'parent.smsConfirmed' | 'parent.proxyRegistered' | 'parent.consented'
   * - 'device.awaitingConsent' | 'device.awaitingPin' | 'device.connected' | 'device.disconnected'
   * - 'child.linkKeyIssued' | 'child.accepted' | 'child.pendingRequest' | 'child.rejectedRequest'
   * - 'couple.bothConsented' | 'couple.oneConsented' | 'couple.noneConsented'
   * - 'rights.received' | 'verification.locked' | 'verification.expired' | 'verification.used'
   * - 'outbox.pendingEvents' | 'outbox.pendingSms'
   * 세부 조건은 params(예: count, registeredDaysAgo, visibility)로 넘김. 실제 약속은 구현 단계에서 확정
   */
  seed(scenario: string, params?: Row): Promise<Row>;
  /** 게이트웨이가 검증해 넘기는 토큰(테스트 서명). kind: parent | setup | childLink | admin | internal */
  token(kind: 'parent' | 'setup' | 'childLink' | 'admin' | 'internal', claims?: Row): string;
  /** 표 읽기(필터는 열 이름 = 값) */
  find(table: string, where?: Row): Promise<Row[]>;
  /** 아웃박스 행 읽기(event_type · channel · status 로 거름) */
  outbox(filter?: Row): Promise<Row[]>;
  /** 감사 기록 읽기 */
  audit(filter?: Row): Promise<Row[]>;
  /** 문자 발송 기록 읽기 */
  smsLog(filter?: Row): Promise<Row[]>;
  /** API Gateway 폐기 목록 읽기(기기 번호 목록) */
  revokedDeviceIds(): Promise<string[]>;
  /** 구독 대기열에 사건 넣기 + 소비자 1회 실행(최소 한 번 전달 흉내) */
  deliverToQueue(queue: 'member-subscription', event: Row): Promise<{ acked: boolean; deadLettered: boolean }>;
  /** 예약 작업 1회 실행(미동의 정리 등) */
  runJob(name: 'PendingCleanupJob', input: { today: string }): Promise<{ noticed: number; deleted: number }>;
  /** 아웃박스 중계 작업자 1회 실행. 사건 발행 건수 또는 문자 발송 처리 건수 반환 */
  runRelayOnce(kind: 'event' | 'sms'): Promise<{ processed: number }>;
  /** 외부 문자 발송 업체 흉내 */
  smsProvider: {
    mode(mode: 'ok' | 'fail' | 'breaker-open'): void;
    sent(): Row[];
  };
  /** 사건 주제에 실제로 나간 사건 */
  publishedEvents(): Row[];
  /** 시계 고정(예: 등록 6일째, 7일 지난 뒤) */
  clock: { set(iso: string): void };
}

/** 실제 구현 단계에서 테스트 전용 도구로 교체함. 지금은 연결 전 표시만 함 */
export const harness: MemberHarness = new Proxy({} as MemberHarness, {
  get(_target, prop) {
    throw new Error(`MemberHarness.${String(prop)} 는 구현 단계(Step 4)에서 연결함 - 계약 참고 자료`);
  },
});

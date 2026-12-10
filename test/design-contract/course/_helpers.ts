/**
 * 코스 서비스 행위 계약 테스트 공통 도우미(실행하지 않는 참고 자료).
 * - HTTP 호출은 supertest, 서비스 주소는 환경변수로 주입(기본: develop 포트표 8082).
 * - 사건 구독 · 작업자 · 정기 작업처럼 HTTP가 없는 시퀀스는 `harness`(사건 입력 → 저장 · 발행 결과)로 표현함.
 *   harness 구현은 Step 4(pytest 픽스처)에서 채우며, 여기서는 시그니처만 둠(Python 구현 시 같은 이름으로 대응).
 */
import request from 'supertest';

export const BASE_URL = process.env.COURSE_SERVICE_URL || 'http://localhost:8082';

/** 고정 시험 자료 번호(UUID). 시험 데이터 적재 시 같은 값을 씀 */
export const ids = {
  courseA: '00000000-0000-4000-8000-0000000000a1',
  courseB: '00000000-0000-4000-8000-0000000000b2',
  courseMissing: '00000000-0000-4000-8000-0000000000ff',
  shelter: '00000000-0000-4000-8000-0000000000c1',
  shelterOther: '00000000-0000-4000-8000-0000000000c2',
  report: '00000000-0000-4000-8000-0000000000d1',
  reportGroup: '00000000-0000-4000-8000-0000000000d2',
  couple: 'couple-0001',
  person: 'person-0001',
  pseudonym: 'ps_0001',
  operator: 'operator-0001',
  region: 'GANGWON_SAMPLE',
} as const;

/** 부모님 앱 요청 머리말. 로컬은 JWT, 운영은 Gateway가 넘기는 클레임(AUTH_MODE) */
export const parentAuth = (): Record<string, string> => ({
  Authorization: `Bearer ${process.env.PARENT_TOKEN || 'test-parent-token'}`,
  'X-Request-Id': 'contract-test-request',
});

/** 운영자 요청 머리말(역할 '코스 관리') */
export const operatorAuth = (role: string = 'COURSE_ADMIN'): Record<string, string> => ({
  Authorization: `Bearer ${process.env.OPERATOR_TOKEN || 'test-operator-token'}`,
  'X-Operator-Role': role,
  'X-Request-Id': 'contract-test-request',
});

/** 내부 서비스 인증(나들이 → 코스 S-2) */
export const serviceAuth = (): Record<string, string> => ({
  Authorization: `Bearer ${process.env.SERVICE_TOKEN || 'test-service-token'}`,
  'X-Request-Id': 'contract-test-request',
});

export const api = () => request(BASE_URL);

/** ErrorResponse 규약: code · message · trace_id 존재, details는 배열이면 항목은 field · reason */
export function expectErrorResponse(body: any, code?: string): void {
  expect(body).toHaveProperty('code');
  expect(body).toHaveProperty('message');
  expect(body).toHaveProperty('trace_id');
  if (code !== undefined) expect(body.code).toBe(code);
  if (body.details !== undefined) {
    expect(Array.isArray(body.details)).toBe(true);
    for (const d of body.details) {
      expect(d).toHaveProperty('field');
      expect(d).toHaveProperty('reason');
    }
  }
}

export function expectKeys(obj: any, keys: string[]): void {
  for (const k of keys) expect(obj).toHaveProperty(k);
}

export const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export type StubBehavior = 'ok' | 'timeout' | 'circuit_open' | 'error' | 'late';

export interface OutboxRow {
  event_type: string;
  payload: any;
  sent: boolean;
}

export interface JobResult {
  [key: string]: any;
}

function todo(name: string): never {
  throw new Error(`harness.${name}: Step 4에서 pytest 픽스처로 구현(실행하지 않는 계약 시험)`);
}

/**
 * 시험 환경 조작 도구. 사건 입력 · 정기 작업 실행 · 외부 서비스 대역 · 저장소 읽기를 한곳에 모음.
 * 계약 시험에서는 호출 형태와 기대 결과만 정의하고 실제 구현은 하지 않음.
 */
export const harness = {
  /** 표에 시험 자료 적재 */
  seed: async (_table: string, _rows: any[]): Promise<void> => todo('seed'),
  /** 표 읽기(조건 일치 행) */
  table: async (_table: string, _where?: Record<string, unknown>): Promise<any[]> => todo('table'),
  /** 외부 서비스 대역 동작 지정(회원 S-1 · 기상청 · 공공데이터 · 국립공원 · 사진 저장소 · CDN · 설정 저장소) */
  stub: async (_target: string, _behavior: StubBehavior, _body?: unknown): Promise<void> => todo('stub'),
  /** 호출 기록(대역이 받은 호출 수) */
  calls: async (_target: string): Promise<number> => todo('calls'),
  /** 주입 시계 고정(NOW() 대신) */
  setClock: async (_iso: string): Promise<void> => todo('setClock'),
  /** 설정 표 값 지정 */
  setConfig: async (_key: string, _value: unknown): Promise<void> => todo('setConfig'),
  /** 정기 작업 1회 실행(실행 번호) */
  runJob: async (_job: string, _runId: string): Promise<JobResult> => todo('runJob'),
  /** 구독 대기열에 사건 넣고 작업자가 처리하게 함. 결과로 확인 응답(삭제) 여부 반환 */
  consume: async (_queue: string, _event: unknown): Promise<{ acked: boolean; error?: string }> => todo('consume'),
  /** 아웃박스 행 읽기 */
  outbox: async (_eventType?: string): Promise<OutboxRow[]> => todo('outbox'),
  /** 아웃박스 중계 작업자 1회 실행 */
  relayOnce: async (): Promise<void> => todo('relayOnce'),
  /** 사건 주제로 실제 발행된 메시지 */
  published: async (_topic: string): Promise<any[]> => todo('published'),
  /** CDN에 올라간 파일 */
  cdnFile: async (_path: string): Promise<any | undefined> => todo('cdnFile'),
};

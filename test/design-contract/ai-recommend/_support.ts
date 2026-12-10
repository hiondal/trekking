/**
 * AI 추천 서비스(ai-recommend) 행위 계약 테스트 공통 부품. 직접 실행하지 않는 참고 자료임.
 * - 내부 창구(/health · /ready · /internal/*)는 supertest로 부름(API 명세: docs/design/api/ai-recommend-service-api.yaml)
 * - 사건 구독 · 작업자 · 색인 명령은 HTTP가 아니라서 '입력 → 저장 · 발행 결과' 형태의 Harness로 표현함
 *   (구현 때 시험용 DB · 가짜 대기열 · 가짜 LLM으로 채움)
 */
import request from 'supertest';

export const AI_URL = process.env.AI_RECOMMEND_URL || 'http://localhost:8084';

/** 내부 서비스 토큰(ServiceToken). scope: ai.recompute | ai.metrics.read */
export const serviceToken = (...scopes: string[]): string =>
  `Bearer ${process.env.SERVICE_TOKEN_PREFIX || 'test-service-token'}:${scopes.join(',')}`;

export const api = () => request(AI_URL);

export type EventType = 'E-1' | 'E-2' | 'E-3' | 'E-4' | 'E-5' | 'E-6';
export type JobKind = 'COUPLE_RECOMPUTE' | 'SENTENCE_BUILD';

export interface Job { kind: JobKind; pseudonymId?: string; region?: string; sentenceKey?: SentenceKey }
export interface SentenceKey { course_id: string; weather_band: string; stage: number; season: string }
export interface OutboxEvent { event_type: string; payload: Record<string, any> }

/** 시험용 구성 요소 묶음. 구현 단계에서 실제 시험 장치로 연결함 */
export interface Harness {
  /** 재계산 대기열 → 작업자 · 구독자 전달(ack 여부 반환) */
  deliver(message: Record<string, any>): Promise<{ acked: boolean; skipped?: boolean }>;
  /** 재계산 대기열에 쌓인 작업(종류별) */
  queuedJobs(kind?: JobKind): Promise<Job[]>;
  /** 시험용 DB 읽기(표 이름, 조건) */
  rows(table: string, where?: Record<string, unknown>): Promise<Record<string, any>[]>;
  /** 시험용 DB 준비(표 이름, 행) */
  seed(table: string, rows: Record<string, unknown>[]): Promise<void>;
  /** 아웃박스에 적힌 사건(미발행) */
  outbox(): Promise<OutboxEvent[]>;
  /** 아웃박스 중계 1회(예약 작업) → 사건 주제로 나간 사건 */
  relayOutbox(): Promise<OutboxEvent[]>;
  /** 가짜 LLM(Groq) */
  llm: {
    reply(r: { sentence?: string; chunkId?: string; quote?: string; missing?: string; tokens?: number }): void;
    fail(kind: 'TIMEOUT' | 'HTTP_429' | 'CIRCUIT_OPEN' | 'ALLOWLIST_VIOLATION' | 'BAD_FORMAT', retryAfterSec?: number): void;
    requests(): Record<string, any>[];
  };
  /** 가짜 임베딩 API */
  embedding: { fail(): void; calls(): number };
  /** rag-index 볼륨(세대 · 포인터) */
  ragIndex: { activeGeneration(): Promise<string | null>; generations(): Promise<string[]>; chunks(): Promise<Record<string, any>[]> };
  /** 시험용 설정값 */
  settings: { set(key: string, value: unknown): void };
  /** 시험용 시계 */
  clock: { now(): Date; setMonthCostRatio(ratio: number): Promise<void> };
  /** 예약 작업 진입점 */
  nightlyJob: { run(): Promise<{ enqueued: number }> };
  /** 색인 명령(python -m app.presentation.rag_index_cli) */
  ragIndexCli: { run(args?: string[]): Promise<{ exitCode: number; summary?: Record<string, any>; error?: string }> };
  /** 서비스 안 직접 호출(작업자 진입점) */
  worker: { handleRecompute(job: Job): Promise<{ acked: boolean; result: 'DONE' | 'SKIPPED' | 'NO_COUPLE_INPUT' }>;
            handleSentence(job: Job): Promise<{ acked: boolean; result: 'DONE' | 'SKIPPED' }> };
}

let bound: Harness | undefined;
export const bindHarness = (h: Harness): void => { bound = h; };
export const harness = (): Harness => {
  if (!bound) throw new Error('Harness 미연결: 구현 단계에서 bindHarness()로 시험 장치를 연결함');
  return bound;
};

/** 자주 쓰는 시험 값 */
export const PS = 'ps_7f3a9c2e5b10';
export const COURSE = '7f3c2a10-5b1e-4c2d-9a8b-1e2f3a4b5c6d';
export const KEY: SentenceKey = { course_id: COURSE, weather_band: 'MILD', stage: 2, season: 'WINTER' };
export const e1 = (over: Record<string, unknown> = {}) => ({
  event_id: '3b1f6c2e-8a4d-4c7e-9f21-6d0b5a7e9c11', event_type: 'CoupleProfileChanged', schema_version: 1,
  pseudonym_id: PS, weakest_stage: 2, age_band: '60S', region: 'SEOUL-NORTH', consent_version: 1, profile_version: 4, ...over,
});
export const e2 = (scope: 'WITHDRAWAL' | 'LEAVE' | 'DELETE_REQUEST' | 'STOP_PROCESSING' | 'PHYSICAL_CONSENT' | 'LOCATION_CONSENT' | 'OPTIONAL_CONSENT', over: Record<string, unknown> = {}) => ({
  event_id: '9c0d2a51-1e7b-4f3a-a6c8-2b5e7d9f0a33', event_type: 'CoupleConsentWithdrawn', schema_version: 1,
  pseudonym_id: PS, withdrawal_kind: scope, consent_version: 3, ...over,
});

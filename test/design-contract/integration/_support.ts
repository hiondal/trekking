/**
 * 외부 시퀀스(서비스 간 호출 시나리오) 행위 계약 테스트 공통 부품. 직접 실행하지 않는 참고 자료임.
 * - 화면(휴대폰 앱 · 자녀 링크 웹 · 운영자 웹)이 API Gateway로 보내는 요청은 supertest로 표현함.
 * - 비동기 사건 · 문자 · 푸시 · 외부 서비스(날씨 · LLM) · 휴대폰 안 계산은 World 시험 장치로 표현함.
 * - API 경로 · 응답 필드 근거: docs/design/api/{member,course,outing,ai-recommend}-service-api.yaml
 */
import request from 'supertest';

export const GW_URL = process.env.GATEWAY_URL || 'http://localhost:8080';
export const API_PREFIX = process.env.API_PREFIX || '';
export const gw = () => request(GW_URL);
export const url = (path: string): string => `${API_PREFIX}${path}`;

export type Who = 'parentA' | 'parentB' | 'child' | 'admin';
/** 시험 세계에서 발급한 토큰 · 링크 열쇠 */
export const auth = (who: Who): string => `Bearer ${process.env[`TEST_TOKEN_${who.toUpperCase()}`] || `test-${who}`}`;
/** 자녀 링크 열쇠(범위 한정 · 72시간). 명세상 childLinkKey = Bearer 방식 */
export const linkKey = (): string => `Bearer ${process.env.TEST_LINK_KEY || 'test-child-link-key'}`;

export type ServiceName = 'member' | 'course' | 'outing' | 'ai';
export interface BusEvent { type: string; payload: Record<string, any> }

/** 시험 세계: 서비스 DB 읽기 · 사건 주제 · 가짜 바깥 시스템 · 휴대폰 앱 흉내 */
export interface World {
  db(service: ServiceName): { rows(table: string, where?: Record<string, unknown>): Promise<Record<string, any>[]>; seed(table: string, rows: Record<string, unknown>[]): Promise<void> };
  /** 사건 주제 · 구독 대기열. 발행된 사건 조회와 전달 */
  bus: { published(type?: string): Promise<BusEvent[]>; deliver(to: ServiceName, ev: BusEvent): Promise<void>; relayAll(): Promise<void> };
  /** 작업자 · 예약 작업을 한 번 돌림 */
  runWorker(service: ServiceName, job?: string): Promise<void>;
  fakes: {
    sms: { sent(): { to: string; text: string }[]; fail(): void };
    push: { sent(): { to: string; text: string; kind?: string }[]; fail(): void };
    kma: { fail(): void; calls(): number };
    llm: { reply(sentence: string): void; fail(): void; calls(): number };
    map: { fail(): void };
    photo: { upload(key: string): Promise<boolean>; fail(): void };
    openData: { fail(source: 'forest' | 'nationalPark'): void };
    /** 서비스 간 동기 호출(S-1 · S-2 · S-3) 실패 주입 */
    sync: { fail(call: 'S-1' | 'S-2' | 'S-3'): void };
  };
  clock: { advance(ms: number): void; set(iso: string): void };
  metrics(): { type: string; value: unknown }[];
}
/** 휴대폰 앱 흉내(휴대폰 안 계산 · 화면 · 로컬 알림 · 내려받은 길 정보) */
export interface Phone {
  tap(label: string, input?: Record<string, unknown>): Promise<void>;
  screen(): string;
  localNotifications(): string[];
  networkCalls(): { method: string; path: string }[];
  offline(on: boolean): void;
  stored(key: string): unknown;
}

let w: World | undefined;
const phones: Partial<Record<string, Phone>> = {};
export const bindWorld = (world: World, p: Record<string, Phone> = {}): void => { w = world; Object.assign(phones, p); };
export const world = (): World => { if (!w) throw new Error('World 미연결: 구현 단계에서 bindWorld()로 시험 장치를 연결함'); return w; };
export const phone = (name: 'parent' | 'parentA' | 'parentB' | 'child' | 'admin' = 'parent'): Phone => {
  const p = phones[name]; if (!p) throw new Error(`Phone 미연결: ${name}`); return p;
};

export const ok = (status: number) => (res: { status: number }) => expect(res.status).toBe(status);

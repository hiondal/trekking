/**
 * 걷는 중 상태. 휴대폰 안 기록(나들이별)은 저장소에 남겨 앱을 다시 열어도 이어짐.
 * 남기는 것: 위치 순번 · 멈춤 · 걸은 거리 · 쉼 횟수 · 알린 쉼터 · 마친 시각 · 남긴 것(후기 · 사진).
 * 좌표 자체는 저장소에 남기지 않음(보낼 몫은 IndexedDB 대기열에만, 보내면 지움)
 */
import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'
import type { LatLng } from './geo'

export interface OutingLocal {
  seq: number
  paused: boolean
  /** 함께 시작 시각(서버 값 우선) */
  startedAt: string | null
  courseName: string | null
  distanceM: number
  restCount: number
  /** 쉬어가자 알림을 이미 띄운 쉼터 */
  alertedShelters: string[]
  /** 이미 처리한 알림 번호(같은 알림 두 번 처리 0) */
  handledNotifications: string[]
  /** 알림 조회 다음 자리 */
  notificationCursor: string | null
  finishedAt: string | null
  finishType: 'ARRIVAL' | 'MIDWAY' | null
  /** 이번 나들이에서 남긴 것 */
  leftReview: boolean
  leftPhoto: boolean
  /** 배우자에게 내 위치 보임(시작 때 정한 값) */
  visibleToPartner: boolean
}

const EMPTY: OutingLocal = {
  seq: 0,
  paused: false,
  startedAt: null,
  courseName: null,
  distanceM: 0,
  restCount: 0,
  alertedShelters: [],
  handledNotifications: [],
  notificationCursor: null,
  finishedAt: null,
  finishType: null,
  leftReview: false,
  leftPhoto: false,
  visibleToPartner: false,
}

export interface Fix extends LatLng {
  accuracy: number
  at: number
}

export interface SignalState {
  signalId: string
  phase: 'counting' | 'undone' | 'sent' | 'already' | 'failed' | 'resent' | 'closed'
  delayedMinutes: number
  message?: string
}

export type SignalLevel = 'good' | 'weak' | 'none'

/** 화면 위에 띄우는 띠(지도 위에만 겹침) */
export type WalkBanner =
  | { kind: 'restSoon'; shelterName: string; distanceM: number; alertId: string }
  | { kind: 'late'; title: string; minutes: number }
  | { kind: 'down'; minutes: number }
  | { kind: 'off' }
  | { kind: 'weak'; lastAt: number | null }

interface WalkState {
  outings: Record<string, OutingLocal>
  /** 아래는 저장하지 않는 값 */
  fix: Fix | null
  /** 길을 벗어난 뒤 지나온 자리(코스로 돌아가는 길 = 왔던 길) */
  offTrack: LatLng[]
  locating: boolean
  locationDenied: boolean
  signal: SignalLevel
  lastSentAt: number | null
  banner: WalkBanner | null
  /** 무응답 확인 질문이 왔음 */
  stillWalkingAsked: boolean
  /** 상대가 보낸 '우리 쉼'(받은 시각, 늦은 분) */
  incomingSignal: { at: number; delayedMinutes: number } | null
  /** 머무름이 시작된 쉼터와 시각 */
  stay: { shelterId: string; since: number } | null
  /** 내가 보낸 '우리 쉼'의 결과(22 화면) */
  signalState: SignalState | null
  local: (id: string) => OutingLocal
  patch: (id: string, p: Partial<OutingLocal>) => void
  set: (p: Partial<Omit<WalkState, 'outings' | 'local' | 'patch' | 'set'>>) => void
  forget: () => void
}

export const useWalkStore = create<WalkState>()(
  persist(
    (set, get) => ({
      outings: {},
      fix: null,
      offTrack: [],
      locating: false,
      locationDenied: false,
      signal: typeof navigator !== 'undefined' && !navigator.onLine ? 'none' : 'good',
      lastSentAt: null,
      banner: null,
      stillWalkingAsked: false,
      incomingSignal: null,
      stay: null,
      signalState: null,
      local: (id) => get().outings[id] ?? EMPTY,
      patch: (id, p) => set((s) => ({ outings: { ...s.outings, [id]: { ...(s.outings[id] ?? EMPTY), ...p } } })),
      set: (p) => set(p),
      forget: () =>
        set({ outings: {}, fix: null, offTrack: [], banner: null, stay: null, incomingSignal: null, signalState: null }),
    }),
    {
      name: 'swieom-walk',
      storage: createJSONStorage(() => localStorage),
      partialize: (s) => ({ outings: s.outings }),
    },
  ),
)

/** 화면에서 한 나들이 기록만 읽음 */
export function useOutingLocal(id: string): OutingLocal {
  return useWalkStore((s) => s.outings[id] ?? EMPTY)
}

/** 걷는 중 누름 동작: 위치 멈춤 · 다시 켜기, 마치기. 전파가 없으면 대기열에 두고 화면은 바로 넘어감 */
import { toApiFailure } from '@/services/api/apiError'
import type {
  LocationPauseRequest,
  OutingFinishRequest,
  RestSignalRequest,
  RestSignalResponse,
} from '@/services/api/outing'
import { flushQueues, sendOrQueue, vibrate } from './useWalkEngine'
import { useWalkStore, type SignalState } from './walkStore'

export async function setPaused(outingId: string, paused: boolean): Promise<void> {
  const s = useWalkStore.getState()
  s.patch(outingId, { paused })
  if (paused) s.set({ fix: null, banner: null, stay: null })
  await sendOrQueue(outingId, 'LOCATION_PAUSE', {
    action: paused ? 'PAUSE' : 'RESUME',
    pressed_at: new Date().toISOString(),
  } satisfies LocationPauseRequest).catch(() => undefined)
}

/**
 * 마치기: 모아 둔 위치를 먼저 보내고(마친 뒤 점은 서버가 버림) 마침을 알림.
 * 휴대폰 측정값은 참고값(걸은 시간 · 거리 · 쉼 횟수)이고 기록 값은 서버가 정함
 */
export async function finishWalk(
  outingId: string,
  type: 'ARRIVAL' | 'MIDWAY',
  startedAt: string | null,
  courseName: string | null,
): Promise<void> {
  await flushQueues(outingId).catch(() => undefined)
  const s = useWalkStore.getState()
  const cur = s.local(outingId)
  const finishedAt = new Date().toISOString()
  const start = startedAt ?? cur.startedAt
  const walked = start ? Math.max(0, Math.round((Date.parse(finishedAt) - Date.parse(start)) / 60000)) : null
  const body: OutingFinishRequest = {
    finish_request_id: crypto.randomUUID(),
    finish_type: type,
    finished_at: finishedAt,
    measured: {
      walked_minutes: walked,
      distance_meters: cur.distanceM > 0 ? Math.round(cur.distanceM) : null,
      rest_count: cur.restCount,
    },
  }
  await sendOrQueue(outingId, 'FINISH', body)
  s.patch(outingId, {
    finishedAt,
    finishType: type,
    startedAt: start,
    courseName: courseName ?? cur.courseName,
  })
  s.set({ fix: null, banner: null, stay: null, stillWalkingAsked: false, offTrack: [] })
}

/* ───────── '우리 쉼' 신호: 누르면 3초 되돌리기 뒤 보냄(화면을 떠나도 이어짐) ───────── */

export const UNDO_SECONDS = 3
let signalTimer: number | undefined

export function pressRestSignal(outingId: string, distanceToRestM: number | null): void {
  vibrate([60, 40, 60])
  const signalId = crypto.randomUUID()
  const pressedAt = new Date().toISOString()
  const s = useWalkStore.getState()
  window.clearTimeout(signalTimer)
  s.set({ incomingSignal: null, signalState: { signalId, phase: 'counting', delayedMinutes: 0 } })
  signalTimer = window.setTimeout(async () => {
    if (useWalkStore.getState().signalState?.signalId !== signalId) return
    const body: RestSignalRequest = {
      signal_id: signalId,
      pressed_at: pressedAt,
      distance_to_rest_meters: distanceToRestM == null ? null : Math.round(distanceToRestM),
    }
    const set = (phase: SignalState['phase'], delayedMinutes = 0, message?: string) =>
      useWalkStore.getState().set({ signalState: { signalId, phase, delayedMinutes, message } })
    try {
      const r = await sendOrQueue(outingId, 'REST_SIGNAL', body, signalId)
      if (!r.sent) {
        // 전파 없음: 이 휴대폰만 진동, 전파가 돌아오면 대기열이 저절로 보냄
        vibrate([200, 100, 200, 100, 200])
        set('failed')
        return
      }
      const res = r.result as RestSignalResponse
      if (res.result === 'SENT') {
        vibrate([200, 100, 200, 100, 200])
        set('sent', res.delayed_minutes ?? 0, res.message)
      } else if (res.result === 'OUTING_CLOSED') set('closed', 0, res.message)
      else set('already', res.delayed_minutes ?? 0, res.message)
    } catch (e) {
      set('closed', 0, toApiFailure(e).message)
    }
  }, UNDO_SECONDS * 1000)
}

export function undoRestSignal(): void {
  window.clearTimeout(signalTimer)
  const s = useWalkStore.getState()
  if (s.signalState?.phase === 'counting') s.set({ signalState: { ...s.signalState, phase: 'undone' } })
}

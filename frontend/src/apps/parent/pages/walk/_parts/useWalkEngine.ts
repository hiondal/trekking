/**
 * 걷는 중 엔진(웹 대체). 화면이 켜져 있는 동안만 동작함(dev-plan 0장 웹 한계).
 *  - 위치: Geolocation watchPosition → IndexedDB 대기열 → 설정 주기마다 묶음 전송(202 뒤 지움, 실패면 남김)
 *  - 미뤄 둔 요청: 전파가 돌아오면 순서대로 다시 보냄
 *  - 알림: 앱 푸시 대신 listOutingNotifications 를 poll_interval_seconds 간격으로 조회
 *  - 판정(20 화면만): 다음 쉴곳 '10분 전' 쉬어가자 · 쉼터 머무름 · 길 벗어남 · 해 지기 전 하산 — 모두 휴대폰 안 계산
 *  - 화면 꺼짐 막기: Screen Wake Lock(지원하는 브라우저만)
 */
import { useCallback, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { useUiStore } from '@/store'
import {
  finishOuting,
  listOutingNotifications,
  recordNotificationReceipt,
  sendRestSignal,
  startRest,
  submitLocationBatch,
  submitRestAlert,
  toggleLocationPause,
  type LocationPauseRequest,
  type OutingFinishRequest,
  type OutingNotification,
  type RestAlertRequest,
  type RestSignalRequest,
  type RestStartRequest,
} from '@/services/api/outing'
import { distanceM } from './geo'
import {
  deleteKeys,
  listByOuting,
  putItem,
  STORE_ACTIONS,
  STORE_POINTS,
  type QueuedAction,
  type QueuedPoint,
} from './offlineDb'
import { P2 } from './paths'
import { minutesUntil, pathDown, sunsetFor } from './routeModel'
import type { WalkData } from './useWalkData'
import { useWalkStore } from './walkStore'

const newId = () => crypto.randomUUID()
const nowIso = () => new Date().toISOString()

/** 전파 문제(응답 없음)인지 */
export function isNetworkError(e: unknown): boolean {
  return axios.isAxiosError(e) ? !e.response : false
}

/** 진동(지원 기기만). 사용자가 한 번이라도 누른 뒤에만 울림 */
export function vibrate(pattern: number[]) {
  try {
    const ua = (navigator as Navigator & { userActivation?: { hasBeenActive: boolean } }).userActivation
    if (navigator.vibrate && (!ua || ua.hasBeenActive)) navigator.vibrate(pattern)
  } catch {
    /* 진동 없는 기기 */
  }
}

function markNet(ok: boolean) {
  const st = useWalkStore.getState()
  if (ok) st.set({ signal: 'good', lastSentAt: Date.now() })
  else st.set({ signal: navigator.onLine ? 'weak' : 'none' })
}

/** 요청을 보내 보고, 전파 문제면 대기열에 남김 */
export async function sendOrQueue(
  outingId: string,
  kind: QueuedAction['kind'],
  body: unknown,
  id: string = newId(),
): Promise<{ sent: boolean; result?: unknown }> {
  try {
    const result = await runAction({ id, outingId, kind, body, createdAt: nowIso() })
    markNet(true)
    return { sent: true, result }
  } catch (e) {
    if (isNetworkError(e)) {
      markNet(false)
      await putItem<QueuedAction>(STORE_ACTIONS, { id, outingId, kind, body, createdAt: nowIso() })
      return { sent: false }
    }
    throw e
  }
}

function runAction(a: QueuedAction): Promise<unknown> {
  switch (a.kind) {
    case 'REST_SIGNAL':
      return sendRestSignal(a.outingId, a.body as RestSignalRequest)
    case 'LOCATION_PAUSE':
      return toggleLocationPause(a.outingId, a.body as LocationPauseRequest)
    case 'FINISH':
      return finishOuting(a.outingId, a.body as OutingFinishRequest)
    case 'REST_START':
      return startRest(a.outingId, a.body as RestStartRequest)
    case 'REST_ALERT':
      return submitRestAlert(a.outingId, a.body as RestAlertRequest)
  }
}

/** 미뤄 둔 요청 · 위치 점을 보냄(전파가 돌아오면) */
export async function flushQueues(outingId: string): Promise<void> {
  const actions = (await listByOuting<QueuedAction>(STORE_ACTIONS, outingId)).sort((a, b) =>
    a.createdAt.localeCompare(b.createdAt),
  )
  for (const a of actions) {
    try {
      const result = await runAction(a)
      markNet(true)
      await deleteKeys(STORE_ACTIONS, [a.id])
      if (a.kind === 'REST_SIGNAL') {
        const st = useWalkStore.getState()
        const r = result as { delayed_minutes?: number; message?: string }
        if (st.signalState?.signalId === a.id) {
          st.set({ signalState: { signalId: a.id, phase: 'resent', delayedMinutes: r.delayed_minutes ?? 0, message: r.message } })
        }
      }
    } catch (e) {
      if (isNetworkError(e)) {
        markNet(false)
        return
      }
      // 서버가 거절한 요청(이미 끝난 나들이 등)은 다시 보내지 않음
      await deleteKeys(STORE_ACTIONS, [a.id])
    }
  }
  const pts = await listByOuting<QueuedPoint>(STORE_POINTS, outingId)
  if (!pts.length) return
  try {
    await submitLocationBatch(outingId, { points: pts.map((p) => p.point) })
    markNet(true)
    await deleteKeys(
      STORE_POINTS,
      pts.map((p) => p.key as number),
    )
  } catch (e) {
    markNet(false)
    if (!isNetworkError(e) && axios.isAxiosError(e) && e.response && e.response.status < 500 && e.response.status !== 429) {
      // 받지 않는 점(나들이 종료 등)은 휴대폰에서도 지움(NFR-C03)
      await deleteKeys(
        STORE_POINTS,
        pts.map((p) => p.key as number),
      )
    }
  }
}

interface EngineOptions {
  /** 판정(쉬어가자 · 머무름 · 벗어남 · 하산)을 할 화면인지(20만) */
  judge?: boolean
}

export function useWalkEngine(outingId: string, data: WalkData, opt: EngineOptions = {}) {
  const navigate = useNavigate()
  const showToast = useUiStore((s) => s.showToast)
  const local = useWalkStore((s) => s.outings[outingId])
  const paused = local?.paused ?? false
  const finished = !!local?.finishedAt
  const { policy, model, me, next, nextMinutes, fix } = data
  const lastFixRef = useRef<{ lat: number; lng: number } | null>(null)

  /* 화면 꺼짐 막기 */
  useEffect(() => {
    if (finished) return
    let lock: { release: () => Promise<void> } | null = null
    const nav = navigator as Navigator & { wakeLock?: { request: (t: 'screen') => Promise<{ release: () => Promise<void> }> } }
    nav.wakeLock
      ?.request('screen')
      .then((l) => (lock = l))
      .catch(() => undefined)
    return () => {
      lock?.release().catch(() => undefined)
    }
  }, [finished])

  /* 위치 받기 */
  useEffect(() => {
    if (!outingId || paused || finished || !('geolocation' in navigator)) return
    const st = useWalkStore.getState()
    st.set({ locating: true })
    const watch = navigator.geolocation.watchPosition(
      (pos) => {
        const s = useWalkStore.getState()
        const cur = s.local(outingId)
        const f = { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy, at: pos.timestamp }
        const prev = lastFixRef.current
        const step = prev ? distanceM(prev, f) : 0
        const moved = step > Math.max(pos.coords.accuracy, 1)
        if (!prev || moved) lastFixRef.current = { lat: f.lat, lng: f.lng }
        const seq = cur.seq + 1
        s.patch(outingId, { seq, distanceM: cur.distanceM + (moved ? step : 0) })
        s.set({ fix: f, locating: false, locationDenied: false })
        void putItem<QueuedPoint>(STORE_POINTS, {
          outingId,
          point: {
            seq,
            recorded_at: new Date(pos.timestamp).toISOString(),
            lat: f.lat,
            lng: f.lng,
            accuracy_meters: Math.round(pos.coords.accuracy),
            active: true,
          },
        })
      },
      (err) => {
        useWalkStore.getState().set({ locating: false, locationDenied: err.code === err.PERMISSION_DENIED })
      },
      { enableHighAccuracy: true, maximumAge: 10_000, timeout: 30_000 },
    )
    return () => navigator.geolocation.clearWatch(watch)
  }, [outingId, paused, finished])

  /* 위치 묶음 · 미뤄 둔 요청 보내기(설정 주기, 쉴곳 가까우면 짧은 주기) */
  const nearShelter =
    !!next && !!fix && !!policy?.arrival_radius_m && distanceM(fix, next.pos.point) <= policy.arrival_radius_m * 4
  const intervalSec =
    (nearShelter ? policy?.location_interval_near_shelter_seconds : null) ?? policy?.location_interval_seconds ?? null
  useEffect(() => {
    if (!outingId) return
    const flush = () => void flushQueues(outingId)
    flush()
    window.addEventListener('online', flush)
    const onHide = () => document.visibilityState === 'hidden' && flush()
    document.addEventListener('visibilitychange', onHide)
    const t = intervalSec ? window.setInterval(flush, intervalSec * 1000) : undefined
    return () => {
      window.removeEventListener('online', flush)
      document.removeEventListener('visibilitychange', onHide)
      if (t) window.clearInterval(t)
    }
  }, [outingId, intervalSec])

  /* 알림 조회(웹 푸시 대체) */
  const handle = useCallback(
    (n: OutingNotification) => {
      const s = useWalkStore.getState()
      const lateMin = Math.floor((Date.now() - Date.parse(n.occurred_at)) / 60000)
      void recordNotificationReceipt(n.notification_id, nowIso()).catch(() => undefined)
      const delayed = Number((n.data as { delayed_minutes?: number } | undefined)?.delayed_minutes ?? 0)
      switch (n.notification_type) {
        case 'REST_SIGNAL':
          vibrate([200, 100, 200, 100, 200])
          s.set({ incomingSignal: { at: Date.now(), delayedMinutes: Math.max(delayed, lateMin) } })
          navigate(P2.signal(outingId), { state: { incoming: true } })
          break
        case 'REST_ALERT':
        case 'REST_ALERT_REMINDER':
          vibrate([200, 100, 200])
          if (lateMin >= 1) s.set({ banner: { kind: 'late', title: n.message, minutes: lateMin } })
          else {
            const alertId = String((n.data as { alert_id?: string } | undefined)?.alert_id ?? n.notification_id)
            s.set({ banner: { kind: 'restSoon', shelterName: n.message, distanceM: -1, alertId } })
          }
          break
        case 'STILL_WALKING_CHECK':
          vibrate([300, 150, 300])
          s.set({ stillWalkingAsked: true })
          navigate(P2.finish(outingId))
          break
        default:
          showToast(n.message, n.notification_type === 'REST_CHEER_OPENED' ? 'heart' : 'bell')
      }
    },
    [navigate, outingId, showToast],
  )

  useEffect(() => {
    if (!outingId || finished) return
    let stop = false
    let timer: number | undefined
    const tick = async () => {
      const s = useWalkStore.getState()
      const cur = s.local(outingId)
      let wait: number | null = null
      try {
        const res = await listOutingNotifications(outingId, { after: cur.notificationCursor ?? undefined })
        markNet(true)
        const handled = new Set(useWalkStore.getState().local(outingId).handledNotifications)
        const fresh = res.items.filter((n) => !handled.has(n.notification_id))
        useWalkStore.getState().patch(outingId, {
          notificationCursor: res.next_cursor ?? cur.notificationCursor,
          handledNotifications: [...handled, ...fresh.map((n) => n.notification_id)].slice(-200),
        })
        fresh.forEach(handle)
        wait = res.poll_interval_seconds
      } catch {
        markNet(false)
      }
      if (!stop && wait) timer = window.setTimeout(tick, wait * 1000)
      else if (!stop) {
        // 서버가 주기를 알려 주지 못했으면 전파가 돌아올 때 다시 조회
        const again = () => {
          window.removeEventListener('online', again)
          if (!stop) void tick()
        }
        window.addEventListener('online', again)
      }
    }
    void tick()
    return () => {
      stop = true
      if (timer) window.clearTimeout(timer)
    }
  }, [outingId, finished, handle])

  /* 판정(20 화면) */
  const judge = !!opt.judge
  useEffect(() => {
    if (!judge || !model || !me || !fix || !policy || paused || finished) return
    const s = useWalkStore.getState()
    const cur = s.local(outingId)
    const radius = policy.arrival_radius_m ?? null

    // 1) 머무름 감지 → 쉼 시작(21)
    if (radius != null && policy.stay_detect_minutes != null) {
      const here = model.shelters.find((p) => distanceM(fix, p.shelter.location ?? p.pos.point) <= radius)
      if (!here) {
        if (s.stay) s.set({ stay: null })
      } else if (!s.stay || s.stay.shelterId !== here.shelter.shelter_id) {
        s.set({ stay: { shelterId: here.shelter.shelter_id, since: Date.now() } })
      } else if (Date.now() - s.stay.since >= policy.stay_detect_minutes * 60000) {
        const restId = `rst_${newId()}`
        s.set({ stay: null, banner: null })
        s.patch(outingId, { restCount: cur.restCount + 1 })
        void sendOrQueue(outingId, 'REST_START', {
          rest_id: restId,
          rest_stop_id: here.shelter.shelter_id,
          started_at: nowIso(),
        } satisfies RestStartRequest).catch(() => undefined)
        navigate(`${P2.rest(outingId, restId)}?stop=${encodeURIComponent(here.shelter.shelter_id)}`)
        return
      }
    }

    // 2) 다음 쉴곳 '10분 전' 쉬어가자(쉼터마다 한 번)
    if (next && nextMinutes != null && nextMinutes <= policy.rest_alert_lead_minutes && !cur.alertedShelters.includes(next.shelter.shelter_id)) {
      const alertId = `alt_${outingId}_${next.shelter.shelter_id}_REST_SOON`
      s.patch(outingId, { alertedShelters: [...cur.alertedShelters, next.shelter.shelter_id] })
      vibrate([200, 100, 200])
      s.set({ banner: { kind: 'restSoon', shelterName: next.shelter.name, distanceM: Math.round(distanceM(fix, next.pos.point)), alertId } })
      void sendOrQueue(
        outingId,
        'REST_ALERT',
        { alert_id: alertId, rest_stop_id: next.shelter.shelter_id, decided_at: nowIso(), target: 'BOTH' } satisfies RestAlertRequest,
        alertId,
      ).catch(() => undefined)
      return
    }
    if (s.banner?.kind === 'restSoon' || s.banner?.kind === 'late') return

    // 3) 길 벗어남(도착 반경 + 위치 오차 밖)
    if (radius != null && me.offsetM > radius + fix.accuracy) {
      const track = s.offTrack.length ? s.offTrack : [me.point]
      const last = track[track.length - 1]
      s.set({
        banner: { kind: 'off' },
        offTrack: distanceM(last, fix) > fix.accuracy ? [...track, { lat: fix.lat, lng: fix.lng }] : track,
      })
      return
    }
    if (s.offTrack.length) s.set({ offTrack: [] })

    // 4) 해 지기 전 하산
    const sunset = sunsetFor(model.bundle, new Date())
    if (sunset) {
      const down = pathDown(model, me)
      if (minutesUntil(sunset, new Date()) <= down.minutes + policy.rest_alert_lead_minutes) {
        s.set({ banner: { kind: 'down', minutes: Math.round(down.minutes) } })
        return
      }
    }
    // 5) 전파 약함
    s.set({ banner: s.signal === 'good' ? null : { kind: 'weak', lastAt: s.lastSentAt } })
  }, [judge, model, me, fix, policy, paused, finished, next, nextMinutes, outingId, navigate])
}

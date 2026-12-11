/** 함께 걷기 시작 화면(16 ~ 19) 공통 값 · 훅 */
import { useEffect } from 'react'
import { useOuting, useOutingNotifications } from '@/hooks/useOutingStart'

/** 서버가 알림 조회 간격을 알려 주기 전 첫 조회 간격(초). 알려 주면 그 값을 씀(G-2 · G-3) */
export const FALLBACK_POLL_SECONDS = 10
/** 통제 정보를 확인한 지 이 일수가 넘으면 시작을 막음(프로토타입 19 '통제 정보 오래됨' 예: 7일, 설계 가정) */
export const CONTROL_STALE_DAYS = 7

/** 나들이 상태를 알림 조회 간격으로 다시 읽음(웹 푸시 대체). 화면이 켜진 동안만 */
export function useWatchedOuting(outingId: string | undefined) {
  const notes = useOutingNotifications(outingId)
  const sec = notes.data?.poll_interval_seconds ?? FALLBACK_POLL_SECONDS
  return useOuting(outingId, sec * 1000)
}

/** 일정 시간 뒤 한 번 실행(되돌아가기 정리 포함) */
export function useAfter(active: boolean, ms: number, run: () => void) {
  useEffect(() => {
    if (!active) return
    const t = window.setTimeout(run, ms)
    return () => window.clearTimeout(t)
  }, [active, ms, run])
}

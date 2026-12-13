import { useEffect, useState } from 'react'
import type { RoutePosition } from './geo'
import { sunsetAdvisory, type RouteModel } from './routeModel'

/** 위치가 그대로여도 화면에 켜 둔 동안 일몰과 하산 시각을 다시 확인 */
export function useSunsetAdvisory(model: RouteModel | null, me: RoutePosition | null) {
  const [now, setNow] = useState(() => new Date())
  const enabled = !!model?.bundle.sunset_table?.length
  useEffect(() => {
    if (!enabled) return
    const refresh = () => setNow(new Date())
    const timer = window.setInterval(refresh, 10_000)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [enabled])
  return model ? sunsetAdvisory(model, me, now) : null
}

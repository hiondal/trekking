import { useCallback, useEffect, useState } from 'react'

export type PermState = 'granted' | 'denied' | 'prompt' | 'unsupported'

/** 브라우저 위치 권한 상태(웹 대체: 휴대폰 '위치 항상 허용' 대신 브라우저 위치 권한) */
export function useGeolocationPermission() {
  const [state, setState] = useState<PermState>(typeof navigator !== 'undefined' && !('geolocation' in navigator) ? 'unsupported' : 'prompt')
  useEffect(() => {
    if (!('geolocation' in navigator)) return
    let status: PermissionStatus | null = null
    const onChange = () => status && setState(status.state as PermState)
    navigator.permissions
      ?.query({ name: 'geolocation' as PermissionName })
      .then((s) => {
        status = s
        setState(s.state as PermState)
        s.addEventListener('change', onChange)
      })
      .catch(() => setState('prompt'))
    return () => status?.removeEventListener('change', onChange)
  }, [])

  /** 위치 한 번 읽기로 브라우저 허용 창을 띄움 */
  const request = useCallback(
    () =>
      new Promise<PermState>((resolve) => {
        if (!('geolocation' in navigator)) return resolve('unsupported')
        navigator.geolocation.getCurrentPosition(
          () => {
            setState('granted')
            resolve('granted')
          },
          (e) => {
            const next: PermState = e.code === e.PERMISSION_DENIED ? 'denied' : 'prompt'
            setState(next)
            resolve(next)
          },
        )
      }),
    [],
  )
  return { state, request }
}

/** 화면 알림 권한(웹 대체: 앱 푸시 대신 화면이 켜진 동안 알림 조회 + 브라우저 알림) */
export function useNotificationPermission() {
  const supported = typeof window !== 'undefined' && 'Notification' in window
  const [state, setState] = useState<PermState>(supported ? (Notification.permission === 'default' ? 'prompt' : (Notification.permission as PermState)) : 'unsupported')
  const request = useCallback(async () => {
    if (!supported) return 'unsupported' as PermState
    const r = await Notification.requestPermission()
    const next: PermState = r === 'default' ? 'prompt' : (r as PermState)
    setState(next)
    return next
  }, [supported])
  return { state, request }
}

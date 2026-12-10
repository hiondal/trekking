import { useEffect } from 'react'
import { useUiStore } from '@/store'
import './OfflineBanner.css'

/** 전파가 끊기면 화면 위에 알림 띠를 띄움. 이미 받아 둔 내용은 계속 볼 수 있음 */
export default function OfflineBanner() {
  const offline = useUiStore((s) => s.offline)
  const setOffline = useUiStore((s) => s.setOffline)

  useEffect(() => {
    const on = () => setOffline(false)
    const off = () => setOffline(true)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => {
      window.removeEventListener('online', on)
      window.removeEventListener('offline', off)
    }
  }, [setOffline])

  if (!offline) return null
  return (
    <div className="offline-banner" role="status">
      전파가 약해요. 받아 둔 내용은 그대로 볼 수 있어요.
    </div>
  )
}

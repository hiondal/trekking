import { useEffect } from 'react'
import { useUiStore } from '@/store'
import Icon from './Icon'

const TOAST_MS = 2600

/** 잠깐 알림(화면 아래). 앱 틀에 하나만 둠 */
export default function ToastHost() {
  const toast = useUiStore((s) => s.toast)
  const hide = useUiStore((s) => s.hideToast)
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => hide(toast.id), TOAST_MS)
    return () => clearTimeout(t)
  }, [toast, hide])
  if (!toast) return null
  return (
    <div className="toast" role="status" key={toast.id}>
      <Icon name={toast.icon ?? 'checkCircle'} />
      <span>{toast.message}</span>
    </div>
  )
}

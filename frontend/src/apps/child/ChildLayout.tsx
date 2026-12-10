import { useEffect, useState } from 'react'
import { Navigate, Outlet } from 'react-router-dom'
import { OfflineBanner } from '@/components/common'
import { getChildLinkKey, setChildLinkKey } from '@/services/api/child'
import { useChildStore } from './store'
import { Toast } from './_parts/Controls'
import '@/styles/layouts.css'
import './child.css'

/** 문자 링크 주소에서 링크 열쇠(k)를 읽음. 주소창 · 기록에 남지 않도록 곧바로 지움 */
function takeLinkKeyFromUrl(): boolean {
  const url = new URL(window.location.href)
  const fromQuery = url.searchParams.get('k')
  const hash = new URLSearchParams(url.hash.replace(/^#/, ''))
  const key = fromQuery ?? hash.get('k')
  if (!key) return false
  setChildLinkKey(key)
  return true
}

function stripLinkKeyFromUrl() {
  const url = new URL(window.location.href)
  url.searchParams.delete('k')
  const hash = new URLSearchParams(url.hash.replace(/^#/, ''))
  hash.delete('k')
  const rest = hash.toString()
  window.history.replaceState(window.history.state, '', `${url.pathname}${url.search}${rest ? `#${rest}` : ''}`)
}

export default function ChildLayout() {
  // 화면들이 열쇠를 쓰기 전에(첫 그림 전에) 읽어 둠
  const [hadKey] = useState(takeLinkKeyFromUrl)
  const toast = useChildStore((s) => s.toast)
  const clearToast = useChildStore((s) => s.clearToast)

  useEffect(() => {
    if (hadKey) stripLinkKeyFromUrl()
  }, [hadKey])
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(clearToast, 4000)
    return () => clearTimeout(t)
  }, [toast, clearToast])

  return (
    <div className="app-shell app-shell--mobile">
      <a className="skip-link" href="#main">본문으로 바로가기</a>
      <OfflineBanner />
      <main id="main" className="ch-main">
        <Outlet />
      </main>
      <Toast message={toast} />
    </div>
  )
}

/** 링크 열쇠가 있어야 열리는 화면 묶음. 없으면 새 링크 받기(48)로 보냄 */
export function LinkRequired() {
  if (!getChildLinkKey()) return <Navigate to="/c/48" replace />
  return <Outlet />
}

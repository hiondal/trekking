import { useEffect } from 'react'
import { NavLink, Navigate, Outlet, useNavigate } from 'react-router-dom'
import { OfflineBanner } from '@/components/common'
import { ROLE_NAME } from './format'
import { useAdminStore } from './store'
import { Btn, Toast } from './_parts/Controls'
import '@/styles/layouts.css'
import './admin.css'

/** 운영자 화면 바깥 틀(로그인 화면 포함). 알림 · 전파 띠만 담당 */
export default function AdminLayout() {
  const toast = useAdminStore((s) => s.toast)
  const clearToast = useAdminStore((s) => s.clearToast)
  const signOut = useAdminStore((s) => s.signOut)
  const navigate = useNavigate()

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(clearToast, 4000)
    return () => clearTimeout(t)
  }, [toast, clearToast])
  // 다른 곳에서 토큰이 거부되면(만료) 로그인으로 돌아옴
  useEffect(() => {
    const out = () => {
      signOut()
      navigate('/admin/60', { replace: true })
    }
    window.addEventListener('swieom:admin-signed-out', out)
    return () => window.removeEventListener('swieom:admin-signed-out', out)
  }, [signOut, navigate])

  return (
    <div className="ad-root">
      <a className="skip-link" href="#main">본문으로 건너뛰기</a>
      <OfflineBanner />
      <Outlet />
      <Toast message={toast} />
    </div>
  )
}

const MENU = [
  { to: '/admin/61', name: '코스 등록', role: 'COURSE_MANAGER' },
  { to: '/admin/62', name: '쉼터 확인', role: 'COURSE_MANAGER' },
  { to: '/admin/63', name: '통제 정보', role: 'COURSE_MANAGER' },
  { to: '/admin/64', name: '권리 요청', role: 'RIGHTS_HANDLER' },
] as const

/** 로그인한 운영자만 들어오는 화면 묶음: 머리줄 + 역할별 왼쪽 메뉴 */
export function OperatorShell() {
  const session = useAdminStore((s) => s.session)
  const signOut = useAdminStore((s) => s.signOut)
  const navigate = useNavigate()
  if (!session) return <Navigate to="/admin/60" replace />
  const roleText = session.roles.map((r) => ROLE_NAME[r]).join(' · ')
  return (
    <>
      <header className="ad-top">
        <p className="ad-brand">쉬엄쉬엄 운영</p>
        <div className="ad-top-right">
          <span>{session.operatorId} · {roleText}</span>
          <Btn kind="secondary" onClick={() => { signOut(); navigate('/admin/60') }}>로그아웃</Btn>
        </div>
      </header>
      <div className="ad-layout">
        <nav className="ad-nav" aria-label="운영 메뉴">
          {MENU.filter((m) => session.roles.includes(m.role)).map((m) => (
            <NavLink key={m.to} to={m.to}>{m.name}</NavLink>
          ))}
        </nav>
        <main id="main" className="ad-main">
          <Outlet />
        </main>
      </div>
    </>
  )
}

/** 화면마다 필요한 역할이 아니면 막는 안내를 보임 */
export function RoleGate({ need, children }: { need: 'COURSE_MANAGER' | 'RIGHTS_HANDLER'; children: React.ReactNode }) {
  const session = useAdminStore((s) => s.session)
  if (!session?.roles.includes(need)) {
    return (
      <>
        <h1 className="ad-title">운영</h1>
        <p className="ad-error" role="alert">이 화면을 볼 수 있는 역할이 아니에요</p>
      </>
    )
  }
  return <>{children}</>
}

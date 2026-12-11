import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { OfflineBanner, ToastHost } from '@/components/common'
import { useAuthStore, useDeviceStore } from '@/store'
import { P1 } from './paths'

/**
 * 부모님 앱 틀: 휴대폰 한 칸(최대 480px). 탭 막대 없이 메인 하나 + 화면마다 [메인으로].
 * 잠깐 알림 · 전파 약함 띠는 이 틀에 하나씩
 */
export default function ParentLayout() {
  return (
    <div className="phone-shell">
      <a className="skip-link" href="#main">본문으로 바로가기</a>
      <OfflineBanner />
      <main id="main" className="phone-main">
        <Outlet />
      </main>
      <ToastHost />
    </div>
  )
}

/**
 * 로그인한 부모님만 들어오는 화면(07 ~ 37).
 * 접근 토큰은 메모리에만 있어 다시 열면 없음 → 연결된 휴대폰이면 간편 핀(06), 아니면 앱 소개(01) · 휴대폰 연결(02)
 */
export function RequireParent() {
  const accessToken = useAuthStore((s) => s.accessToken)
  const deviceId = useDeviceStore((s) => s.deviceId)
  const introSeen = useDeviceStore((s) => s.introSeen)
  const loc = useLocation()
  if (accessToken) return <Outlet />
  const from = `${loc.pathname}${loc.search}`
  if (deviceId) return <Navigate to={P1.pin} replace state={{ from }} />
  return <Navigate to={introSeen ? P1.connect : P1.intro} replace />
}

/** 연결 단계 화면(03 · 04 · 05): 시작번호로 연결한 직후만. 토큰이 없으면 02로 */
export function RequireSetup() {
  const setupToken = useAuthStore((s) => s.setupToken)
  const accessToken = useAuthStore((s) => s.accessToken)
  // 핀을 만든 직후에는 연결 단계 토큰이 먼저 지워지므로, 접근 토큰이 있으면 그대로 두어 메인으로 넘어가게 함
  if (!setupToken && !accessToken) return <Navigate to={P1.connect} replace />
  return <Outlet />
}

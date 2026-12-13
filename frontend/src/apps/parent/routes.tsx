import { Suspense, type ComponentType, type LazyExoticComponent } from 'react'
import { lazyPage } from '@/utils/chunkReload'
import { Route, Routes, type RouteObject } from 'react-router-dom'
import NotFound from '@/pages/NotFound'
import ParentLayout, { RequireParent, RequireSetup } from './ParentLayout'
import walkRoutes from './routes-walk'

const IntroPage = lazyPage(() => import('./pages/onboarding/IntroPage'))
const ConnectPage = lazyPage(() => import('./pages/onboarding/ConnectPage'))
const ConsentPage = lazyPage(() => import('./pages/onboarding/ConsentPage'))
const ProfilePage = lazyPage(() => import('./pages/onboarding/ProfilePage'))
const PinSetupPage = lazyPage(() => import('./pages/onboarding/PinSetupPage'))
const PinLoginPage = lazyPage(() => import('./pages/onboarding/PinLoginPage'))
const MainPage = lazyPage(() => import('./pages/main/MainPage'))
const RegionSheet = lazyPage(() => import('./pages/main/RegionSheet'))
const ConnectionRequestPage = lazyPage(() => import('./pages/family/ConnectionRequestPage'))
const VisibilityPage = lazyPage(() => import('./pages/family/VisibilityPage'))
const CourseDetailPage = lazyPage(() => import('./pages/course/CourseDetailPage'))
const SaveSheet = lazyPage(() => import('./pages/course/SaveSheet'))
const SheltersPage = lazyPage(() => import('./pages/course/SheltersPage'))
const ShelterDetailPage = lazyPage(() => import('./pages/course/ShelterDetailPage'))
const DownloadPage = lazyPage(() => import('./pages/course/DownloadPage'))
const MyInfoPage = lazyPage(() => import('./pages/family/MyInfoPage'))
const WithdrawPage = lazyPage(() => import('./pages/family/WithdrawPage'))
const DisconnectPage = lazyPage(() => import('./pages/family/DisconnectPage'))

function screen<P extends object>(C: LazyExoticComponent<ComponentType<P>>, props?: P) {
  return (
    <Suspense fallback={<div className="scr" aria-busy="true" />}>
      <C {...((props ?? {}) as P)} />
    </Suspense>
  )
}

/** 앱 소개 · 휴대폰 연결 · 간편 핀 입력: 로그인 전에도 들어오는 화면(01 · 02 · 06) */
const publicRoutes: RouteObject[] = [
  { path: 'intro', element: screen(IntroPage) }, // 01
  { path: 'intro/:slide', element: screen(IntroPage) },
  { path: 'connect', element: screen(ConnectPage) }, // 02
  { path: 'pin', element: screen(PinLoginPage) }, // 06
]

/** 연결 단계(시작번호로 연결한 직후만): 동의 · 내 정보 확인 · 핀 만들기(03 · 04 · 05) */
const setupRoutes: RouteObject[] = [
  { path: 'consent', element: screen(ConsentPage) }, // 03
  { path: 'consent/profile', element: screen(ProfilePage) }, // 04
  { path: 'pin/new', element: screen(PinSetupPage) }, // 05
]

/** 로그인한 부모님 화면(07 ~ 15, 34 ~ 37). 16 ~ 33은 routes-walk.tsx */
const memberRoutes: RouteObject[] = [
  { path: '', element: screen(MainPage), children: [{ path: 'region', element: screen(RegionSheet) }] }, // 07 · 08
  { path: 'connections/:requestId', element: screen(ConnectionRequestPage) }, // 09
  { path: 'visibility', element: screen(VisibilityPage) }, // 10
  { path: 'courses/:courseId', element: screen(CourseDetailPage), children: [{ path: 'save', element: screen(SaveSheet) }] }, // 11 · 14
  { path: 'courses/:courseId/shelters', element: screen(SheltersPage) }, // 12
  { path: 'courses/:courseId/shelters/:shelterId', element: screen(ShelterDetailPage) }, // 13
  { path: 'courses/:courseId/download', element: screen(DownloadPage) }, // 15
  { path: 'me', element: screen(MyInfoPage) }, // 34
  { path: 'me/requests', element: screen(MyInfoPage, { requestSheet: true }) }, // 35
  { path: 'me/withdraw', element: screen(WithdrawPage) }, // 36
  { path: 'me/disconnect', element: screen(DisconnectPage) }, // 37
  ...walkRoutes, // 16 ~ 33
]

const toRoutes = (list: RouteObject[]) =>
  list.map((r) => (
    <Route key={r.path ?? 'index'} path={r.path} element={r.element}>
      {r.children?.map((c) => (
        <Route key={c.path} path={c.path} element={c.element} />
      ))}
    </Route>
  ))

/** 이 앱의 경로 묶음. router 에서 지연 로딩하므로 다른 앱 코드가 함께 실리지 않음 */
export function Component() {
  return (
    <Routes>
      <Route element={<ParentLayout />}>
        {toRoutes(publicRoutes)}
        <Route element={<RequireSetup />}>{toRoutes(setupRoutes)}</Route>
        <Route element={<RequireParent />}>{toRoutes(memberRoutes)}</Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

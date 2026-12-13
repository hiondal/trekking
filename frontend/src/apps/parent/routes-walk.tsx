/**
 * 부모님 걷기 화면(16 ~ 33) 경로 묶음(경로 문자열은 앞의 '/' 없이 부모님 틀 안 기준).
 * routes.tsx 가 이 배열을 부모님 틀 안에 붙임. 화면마다 지연 로딩
 */
import { Suspense, type ComponentType, type LazyExoticComponent } from 'react'
import { lazyPage } from '@/utils/chunkReload'
import type { RouteObject } from 'react-router-dom'

const WaitingPage = lazyPage(() => import('./pages/together/WaitingPage'))
const InvitationPage = lazyPage(() => import('./pages/together/InvitationPage'))
const LocationConsentPage = lazyPage(() => import('./pages/together/LocationConsentPage'))
const StartCheckPage = lazyPage(() => import('./pages/together/StartCheckPage'))
const WalkPage = lazyPage(() => import('./pages/walk/WalkPage'))
const RestPage = lazyPage(() => import('./pages/walk/RestPage'))
const SignalPage = lazyPage(() => import('./pages/walk/SignalPage'))
const NearToiletPage = lazyPage(() => import('./pages/walk/NearToiletPage'))
const PathPage = lazyPage(() => import('./pages/walk/PathPage'))
const SosPage = lazyPage(() => import('./pages/walk/SosPage'))
const ResultPage = lazyPage(() => import('./pages/record/ResultPage'))
const ReviewPage = lazyPage(() => import('./pages/record/ReviewPage'))
const PhotosPage = lazyPage(() => import('./pages/record/PhotosPage'))
const SurveyPage = lazyPage(() => import('./pages/record/SurveyPage'))
const LeaveDonePage = lazyPage(() => import('./pages/record/LeaveDonePage'))
const MemoryPage = lazyPage(() => import('./pages/record/MemoryPage'))
const PointsPage = lazyPage(() => import('./pages/record/PointsPage'))

function screen<P extends object>(C: LazyExoticComponent<ComponentType<P>>, props?: P) {
  return (
    <Suspense fallback={<div className="scr" aria-busy="true" />}>
      <C {...((props ?? {}) as P)} />
    </Suspense>
  )
}

const walkRoutes: RouteObject[] = [
  { path: 'outings/:outingId/waiting', element: screen(WaitingPage) }, // 16
  { path: 'invitations/:outingId', element: screen(InvitationPage) }, // 17
  { path: 'outings/:outingId/location-consent', element: screen(LocationConsentPage) }, // 18
  { path: 'outings/:outingId/start', element: screen(StartCheckPage) }, // 19
  { path: 'outings/:outingId/walk', element: screen(WalkPage) }, // 20
  { path: 'outings/:outingId/walk/finish', element: screen(WalkPage, { finishDialog: true }) }, // 26
  { path: 'outings/:outingId/rest/:restId', element: screen(RestPage) }, // 21
  { path: 'outings/:outingId/signal', element: screen(SignalPage) }, // 22
  { path: 'outings/:outingId/toilet', element: screen(NearToiletPage) }, // 23
  { path: 'outings/:outingId/path/:kind', element: screen(PathPage) }, // 24
  { path: 'outings/:outingId/sos', element: screen(SosPage) }, // 25
  { path: 'outings/:outingId/result', element: screen(ResultPage) }, // 27
  { path: 'outings/:outingId/review', element: screen(ReviewPage) }, // 28
  { path: 'outings/:outingId/photos', element: screen(PhotosPage) }, // 29
  { path: 'outings/:outingId/survey', element: screen(SurveyPage) }, // 30
  { path: 'outings/:outingId/done', element: screen(LeaveDonePage) }, // 31
  { path: 'memories/:outingId', element: screen(MemoryPage) }, // 32
  { path: 'points', element: screen(PointsPage) }, // 33
]

export default walkRoutes

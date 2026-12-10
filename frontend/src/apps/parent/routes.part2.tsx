/**
 * 부모님 앱 화면 20 ~ 37 경로 묶음(데브-프론트 B).
 * routes.tsx 가 이 배열을 <Route path element /> 로 붙임. 화면마다 지연 로딩.
 * 경로 문자열은 walk/_parts/paths.ts 의 P2 와 같음(앞의 '/'만 뺌)
 */
import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from 'react'
import type { RouteObject } from 'react-router-dom'

const WalkPage = lazy(() => import('./walk/WalkPage'))
const RestPage = lazy(() => import('./walk/RestPage'))
const SignalPage = lazy(() => import('./walk/SignalPage'))
const NearToiletPage = lazy(() => import('./walk/NearToiletPage'))
const PathPage = lazy(() => import('./walk/PathPage'))
const SosPage = lazy(() => import('./walk/SosPage'))
const ResultPage = lazy(() => import('./record/ResultPage'))
const ReviewPage = lazy(() => import('./record/ReviewPage'))
const PhotosPage = lazy(() => import('./record/PhotosPage'))
const SurveyPage = lazy(() => import('./record/SurveyPage'))
const LeaveDonePage = lazy(() => import('./record/LeaveDonePage'))
const MemoryPage = lazy(() => import('./record/MemoryPage'))
const PointsPage = lazy(() => import('./record/PointsPage'))
const MyInfoPage = lazy(() => import('./me/MyInfoPage'))
const WithdrawPage = lazy(() => import('./me/WithdrawPage'))
const DisconnectPage = lazy(() => import('./me/DisconnectPage'))

function screen<P extends object>(C: LazyExoticComponent<ComponentType<P>>, props?: P) {
  return (
    <Suspense fallback={<div className="scr" aria-busy="true" />}>
      <C {...((props ?? {}) as P)} />
    </Suspense>
  )
}

export const parentPart2Routes: RouteObject[] = [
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
  { path: 'me', element: screen(MyInfoPage) }, // 34
  { path: 'me/requests', element: screen(MyInfoPage, { requestSheet: true }) }, // 35
  { path: 'me/withdraw', element: screen(WithdrawPage) }, // 36
  { path: 'me/disconnect', element: screen(DisconnectPage) }, // 37
]

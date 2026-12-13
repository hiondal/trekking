import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import RouteError from '@/pages/RouteError'
import { withChunkReload } from '@/utils/chunkReload'

/**
 * 경로 3그룹, 각각 지연 로딩(부모님 묶음에 운영자 코드가 실리지 않음)
 *  /admin/*  운영자 웹
 *  /c/*      자녀 문자 링크 웹
 *  /*        부모님 앱(휴대폰 웹)
 * 새 판 배포 뒤 옛 조각을 못 받으면 한 번 새로고침(withChunkReload), 그래도 안 되면 RouteError
 */
const router = createBrowserRouter([
  { path: '/admin/*', lazy: () => withChunkReload(() => import('@/apps/admin/routes')), errorElement: <RouteError /> },
  { path: '/c/*', lazy: () => withChunkReload(() => import('@/apps/child/routes')), errorElement: <RouteError /> },
  { path: '/*', lazy: () => withChunkReload(() => import('@/apps/parent/routes')), errorElement: <RouteError /> },
])

export default function AppRouter() {
  return <RouterProvider router={router} />
}

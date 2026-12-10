import { createBrowserRouter, RouterProvider } from 'react-router-dom'

/**
 * 경로 3그룹, 각각 지연 로딩(부모님 묶음에 운영자 코드가 실리지 않음)
 *  /admin/*  운영자 웹
 *  /c/*      자녀 문자 링크 웹
 *  /*        부모님 앱(휴대폰 웹)
 */
const router = createBrowserRouter([
  { path: '/admin/*', lazy: () => import('@/apps/admin/routes') },
  { path: '/c/*', lazy: () => import('@/apps/child/routes') },
  { path: '/*', lazy: () => import('@/apps/parent/routes') },
])

export default function AppRouter() {
  return <RouterProvider router={router} />
}

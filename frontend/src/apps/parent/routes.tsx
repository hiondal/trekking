import { Route, Routes } from 'react-router-dom'
import NotFound from '@/pages/NotFound'
import ParentLayout from './ParentLayout'
import ParentHome from './pages/Home'

/** 이 앱의 경로 묶음. router 에서 지연 로딩하므로 다른 앱 코드가 함께 실리지 않음 */
export function Component() {
  return (
    <Routes>
      <Route element={<ParentLayout />}>
        <Route index element={<ParentHome />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

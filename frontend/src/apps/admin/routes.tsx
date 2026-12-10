import { Navigate, Route, Routes } from 'react-router-dom'
import NotFound from '@/pages/NotFound'
import AdminLayout, { OperatorShell } from './AdminLayout'
import Page60Login from './pages/Page60Login'
import Page61Course from './pages/Page61Course'
import Page62Shelters from './pages/Page62Shelters'
import Page63Control from './pages/Page63Control'
import Page64Rights from './pages/Page64Rights'

/** 운영자 웹(경로 /admin). 60 은 로그인 전, 61 ~ 64 는 로그인 후 역할별로 열림 */
export function Component() {
  return (
    <Routes>
      <Route element={<AdminLayout />}>
        <Route index element={<Navigate to="60" replace />} />
        <Route path="60" element={<Page60Login />} />
        <Route element={<OperatorShell />}>
          <Route path="61" element={<Page61Course />} />
          <Route path="62" element={<Page62Shelters />} />
          <Route path="63" element={<Page63Control />} />
          <Route path="64" element={<Page64Rights />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

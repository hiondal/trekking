import { Navigate, Route, Routes } from 'react-router-dom'
import NotFound from '@/pages/NotFound'
import ChildLayout, { LinkRequired } from './ChildLayout'
import Page40Register from './pages/Page40Register'
import Page42Verify from './pages/Page42Verify'
import Page43Profile from './pages/Page43Profile'
import Page44StartResult from './pages/Page44StartResult'
import Page45Connect from './pages/Page45Connect'
import Page46Cheer from './pages/Page46Cheer'
import Page47CheerDone from './pages/Page47CheerDone'
import Page48Expired from './pages/Page48Expired'
import Page49DeviceCheck from './pages/Page49DeviceCheck'
import Page50Disconnect from './pages/Page50Disconnect'

/**
 * 자녀 문자 링크 화면(경로 /c). 41(번호 다시 확인)은 40 위에 뜨는 아래 창이라 따로 경로가 없음.
 * 40 · 48 은 열쇠 없이 열리고, 나머지는 링크 열쇠가 있어야 열림
 */
export function Component() {
  return (
    <Routes>
      <Route element={<ChildLayout />}>
        <Route index element={<Navigate to="40" replace />} />
        <Route path="40" element={<Page40Register />} />
        <Route path="41" element={<Navigate to="/c/40" replace />} />
        <Route path="48" element={<Page48Expired />} />
        <Route element={<LinkRequired />}>
          <Route path="42" element={<Page42Verify />} />
          <Route path="43" element={<Page43Profile />} />
          <Route path="44" element={<Page44StartResult />} />
          <Route path="45" element={<Page45Connect />} />
          <Route path="46" element={<Page46Cheer />} />
          <Route path="47" element={<Page47CheerDone />} />
          <Route path="49" element={<Page49DeviceCheck />} />
          <Route path="50" element={<Page50Disconnect />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

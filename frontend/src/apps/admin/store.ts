import { create } from 'zustand'
import { getOperatorSession, setOperatorSession, type OperatorSession } from '@/services/api/admin'

interface AdminState {
  session: OperatorSession | null
  toast: string | null
  signIn: (s: OperatorSession) => void
  signOut: () => void
  showToast: (m: string) => void
  clearToast: () => void
}

/** 운영자 로그인 상태. 접근 토큰은 탭 저장소에만 두고 탭을 닫으면 사라짐 */
export const useAdminStore = create<AdminState>((set) => ({
  session: getOperatorSession(),
  toast: null,
  signIn: (session) => {
    setOperatorSession(session)
    set({ session })
  },
  signOut: () => {
    setOperatorSession(null)
    set({ session: null })
  },
  showToast: (toast) => set({ toast }),
  clearToast: () => set({ toast: null }),
}))

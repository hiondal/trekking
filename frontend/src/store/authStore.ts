import { create } from 'zustand'

export type AuthRole = 'parent' | 'child' | 'operator'

/** 연결 단계 토큰은 짧은 기한이라 탭을 닫으면 사라지는 sessionStorage에만 둠(동의 중 새로고침 대비) */
const SETUP_KEY = 'swieom-setup-token'
const readSetup = () => (typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(SETUP_KEY) : null)
const writeSetup = (v: string | null) => {
  if (typeof sessionStorage === 'undefined') return
  if (v) sessionStorage.setItem(SETUP_KEY, v)
  else sessionStorage.removeItem(SETUP_KEY)
}

interface AuthState {
  role: AuthRole | null
  /** 접근 토큰은 메모리에만 둠(저장소에 남기지 않음) */
  accessToken: string | null
  /** 연결 단계 토큰(동의 · 핀 설정 범위, 짧은 기한) */
  setupToken: string | null
  setAuth: (role: AuthRole, accessToken: string) => void
  setSetupToken: (setupToken: string | null) => void
  clearAuth: () => void
}

export const useAuthStore = create<AuthState>((set) => ({
  role: null,
  accessToken: null,
  setupToken: readSetup(),
  setAuth: (role, accessToken) => set({ role, accessToken }),
  setSetupToken: (setupToken) => {
    writeSetup(setupToken)
    set({ setupToken })
  },
  clearAuth: () => {
    writeSetup(null)
    set({ role: null, accessToken: null, setupToken: null })
  },
}))

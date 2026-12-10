import { create } from 'zustand'
import type { IconName } from '@/components/common/icons'

export interface ToastMessage {
  id: number
  message: string
  icon?: IconName
}

interface UiState {
  /** 산속 전파 약함 · 끊김 표시 */
  offline: boolean
  setOffline: (offline: boolean) => void
  /** 잠깐 알림(화면 아래, 2.6초) */
  toast: ToastMessage | null
  showToast: (message: string, icon?: IconName) => void
  hideToast: (id: number) => void
  /** 메인보다 먼저 보여 준 함께 걷기 요청(같은 요청으로 두 번 넘기지 않음) */
  shownInvitations: string[]
  markInvitationShown: (outingId: string) => void
}

let toastSeq = 0

export const useUiStore = create<UiState>((set) => ({
  offline: typeof navigator !== 'undefined' ? !navigator.onLine : false,
  setOffline: (offline) => set({ offline }),
  toast: null,
  showToast: (message, icon) => {
    toastSeq += 1
    set({ toast: { id: toastSeq, message, icon } })
  },
  hideToast: (id) => set((s) => (s.toast?.id === id ? { toast: null } : s)),
  shownInvitations: [],
  markInvitationShown: (outingId) =>
    set((s) => ({ shownInvitations: s.shownInvitations.includes(outingId) ? s.shownInvitations : [...s.shownInvitations, outingId] })),
}))

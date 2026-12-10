import { create } from 'zustand'

/** 부모님 한 분의 가입 진행 상태. 휴대폰 번호는 이 탭 메모리에만 두고 어디에도 저장하지 않음 */
export interface ParentEntry {
  appellation: string
  phone: string
  /** 서버 응답 기준: 확인번호 문자를 보냄 / 이미 가입되어 멈춤 */
  status: 'CODE_SENT' | 'ALREADY_REGISTERED'
  confirmed: boolean
}

interface ChildState {
  parents: ParentEntry[]
  childPhone: string
  /** 부모님께 보이는 내 이름 · 호칭(연결 요청 · 응원에 씀) */
  senderName: string
  senderCall: string
  toast: string | null
  setSignup: (parents: ParentEntry[], childPhone: string) => void
  markConfirmed: (phone: string) => void
  setSender: (name: string, call: string) => void
  showToast: (message: string) => void
  clearToast: () => void
}

export const useChildStore = create<ChildState>((set) => ({
  parents: [],
  childPhone: '',
  senderName: '',
  senderCall: '',
  toast: null,
  setSignup: (parents, childPhone) => set({ parents, childPhone }),
  markConfirmed: (phone) =>
    set((s) => ({ parents: s.parents.map((p) => (p.phone === phone ? { ...p, confirmed: true } : p)) })),
  setSender: (senderName, senderCall) => set({ senderName, senderCall }),
  showToast: (toast) => set({ toast }),
  clearToast: () => set({ toast: null }),
}))

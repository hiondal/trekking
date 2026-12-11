import type { ShelterItem } from '@/services/api/course'

export type ShelterState = 'ok' | 'checking' | 'unknown'

/** 확인 상태: 현장 확인 전(미확인) · 다시 확인 중(6개월 지남, 서버가 판정) · 확인함 */
export function shelterState(s: ShelterItem): ShelterState {
  if (s.availability === 'UNCONFIRMED' || !s.last_checked_date) return 'unknown'
  if (s.check_status === 'RECHECKING') return 'checking'
  return 'ok'
}

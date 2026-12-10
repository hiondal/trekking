/** 오늘 날짜(이 컴퓨터 기준) YYYY-MM-DD */
export function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** 2027-03-02 오후 3:20 같은 모양 */
export function formatDateTime(iso?: string | null): string {
  if (!iso) return '-'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '-'
  return d.toLocaleString('ko-KR', { dateStyle: 'medium', timeStyle: 'short' })
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '-'
  return iso.slice(0, 10)
}

export const ROLE_NAME = { COURSE_MANAGER: '코스 관리', RIGHTS_HANDLER: '개인정보 열람' } as const

export const CONTROL_SOURCE_NAME = {
  FOREST_FIRE_RESTRICTION: '산불 입산통제',
  NATIONAL_PARK_TRAIL: '국립공원',
  LOCAL_TRAIL_CLOSURE: '지자체 둘레길',
} as const

export const RIGHTS_TYPE_NAME: Record<string, string> = {
  CORRECTION: '정정',
  DELETION: '삭제',
  PROCESSING_SUSPENSION: '처리 정지',
  LOCATION_RECORD_DELETION: '위치 기록 삭제',
  OPTIONAL_CONSENT_OFF: '선택 동의 끄기',
  LOCATION_CONSENT_WITHDRAWAL: '위치 동의 철회',
  LOCATION_USAGE_HISTORY: '내 위치 이용 · 제공 기록 보기',
  MEMORY_MAP_OFF: '추억 지도 끄기',
  WITHDRAWAL: '탈퇴',
}

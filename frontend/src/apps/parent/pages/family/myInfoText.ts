import type { ConsentType, RightsRequestType } from '@/services/api/member'

/** 34 동의 내역 줄 이름 */
export const CONSENT_LABEL: Record<ConsentType, string> = {
  PERSONAL_INFO: '개인정보 이용',
  FITNESS_INFO: '걸음 빠르기 정보 이용',
  OPTIONAL: '선택 동의',
  LOCATION: '위치 이용',
}

/** 34 · 35 보유 기간 안내(약관 · 위치 동의 화면과 같은 글) */
export const RETENTION_NOTICE = '위치 기록은 나들이가 끝난 뒤 90일 두어요. 추억 지도로 남기기를 고르면 1년이에요'

/** 35 요청 항목(탈퇴는 36에서 따로 받음) */
export const REQUEST_ITEMS: { type: Exclude<RightsRequestType, 'WITHDRAWAL'>; title: string; sub?: string }[] = [
  { type: 'CORRECTION', title: '내 정보 고치기' },
  { type: 'DELETION', title: '내 정보 지우기' },
  { type: 'PROCESSING_SUSPENSION', title: '내 정보 쓰지 않게 하기' },
  { type: 'LOCATION_RECORD_DELETION', title: '내 위치 기록 지우기' },
  { type: 'LOCATION_CONSENT_WITHDRAWAL', title: '위치 동의 그만하기' },
  { type: 'LOCATION_USAGE_HISTORY', title: '내 위치를 쓰고 준 기록 보기' },
  { type: 'MEMORY_MAP_OFF', title: '추억 지도 끄기', sub: "'추억 지도로 남기기'를 골랐을 때" },
  { type: 'OPTIONAL_CONSENT_OFF', title: '선택 동의 끄기' },
]

/** 고객 센터 전화번호. 환경 파일(VITE_SUPPORT_PHONE)에서만 읽음. 없으면 전화 걸기 없이 요청만 접수 */
export const SUPPORT_PHONE: string = String((import.meta.env as Record<string, string | undefined>).VITE_SUPPORT_PHONE ?? '').trim()

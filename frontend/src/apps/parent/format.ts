/** 화면 01 ~ 19 표시 도우미(날짜 · 시간 · 생활 표현). 업무 값은 서버 · 묶음에서 오고 여기서는 글자로만 바꿈 */
import type { AgeBand, WalkingPaceOption } from '@/services/api/member'
import type { SlopeLevel, WeatherBand, MeasuredNumber } from '@/services/api/course'

const WEEK = ['일', '월', '화', '수', '목', '금', '토']

/** 'YYYY-MM-DD' 또는 ISO 시각 → '12월 13일 토요일' */
export function dateLabel(value: string, withWeekday = true): string {
  const d = parseDate(value)
  if (!d) return value
  return `${d.getMonth() + 1}월 ${d.getDate()}일${withWeekday ? ` ${WEEK[d.getDay()]}요일` : ''}`
}

/** ISO 시각 → '오후 3:20' */
export function timeLabel(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const h = d.getHours()
  const m = d.getMinutes()
  return `${h < 12 ? '오전' : '오후'} ${h % 12 === 0 ? 12 : h % 12}:${String(m).padStart(2, '0')}`
}

/** ISO 시각 → '12월 9일 9:00' */
export function dateTimeLabel(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** 'YYYY-MM-DD'는 그 날 0시(휴대폰 시간대)로 읽음 */
export function parseDate(value: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  const d = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(value)
  return Number.isNaN(d.getTime()) ? null : d
}

/** Date → 'YYYY-MM-DD'(휴대폰 시간대) */
export function isoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** 분 → '2시간 30분' */
export function minutesLabel(min: number): string {
  const m = Math.round(min)
  const h = Math.floor(m / 60)
  const r = m % 60
  if (h === 0) return `${r}분`
  return r === 0 ? `${h}시간` : `${h}시간 ${r}분`
}

/** 확인 안 된 수치는 '미확인'(NFR-D05) */
export function measured(n: MeasuredNumber | undefined, fmt: (v: number) => string): string {
  if (!n || n.verification_status !== 'CONFIRMED' || n.value == null) return '미확인'
  return fmt(n.value)
}

export const AGE_LABEL: Record<AgeBand, string> = {
  FIFTIES_EARLY: '50대 초반',
  FIFTIES_MID: '50대 중반',
  FIFTIES_LATE: '50대 후반',
  SIXTIES_EARLY: '60대 초반',
  SIXTIES_MID: '60대 중반',
  SIXTIES_LATE: '60대 후반',
}

/** 걸음 빠르기 3칸(상 · 중 · 하 글자 쓰지 않음) */
export const PACE_OPTIONS: { value: WalkingPaceOption; title: string; sub: string }[] = [
  { value: 'BRISK', title: '보통보다 빠르게', sub: '오르막도 쉬지 않고 가는 편' },
  { value: 'STEADY', title: '보통으로', sub: '한 시간쯤 걸으면 한 번 쉬는 편' },
  { value: 'GENTLE', title: '천천히 쉬엄쉬엄', sub: '자주 쉬며 천천히 가는 편' },
]

export const SLOPE_LABEL: Record<'ascent' | 'stair', Record<SlopeLevel, string>> = {
  ascent: { LOW: '오르막 조금', MEDIUM: '오르막 보통', HIGH: '오르막 많음', UNCONFIRMED: '오르막 미확인' },
  stair: { LOW: '계단 조금', MEDIUM: '계단 보통', HIGH: '계단 많음', UNCONFIRMED: '계단 미확인' },
}

export const WEATHER_LABEL: Record<WeatherBand, string> = {
  MILD: '걷기 좋은 날씨',
  HOT: '더운 날',
  COLD: '추운 날',
  RAINY: '비 오는 날',
  WINDY: '바람 부는 날',
}

/** JWT 접근 토큰에서 사람 번호 꺼내기(서명 검증은 서버 몫, 여기서는 읽기만). 읽을 수 없으면 null */
export function personIdFromToken(token: string | null): string | null {
  if (!token) return null
  const part = token.split('.')[1]
  if (!part) return null
  try {
    const json = JSON.parse(atob(part.replace(/-/g, '+').replace(/_/g, '/')))
    const v = json.person_id ?? json.sub
    return typeof v === 'string' && v ? v : null
  } catch {
    return null
  }
}

/** 받침에 따라 조사 고르기: josa('딸', '이', '가') → '딸이' */
export function josa(word: string, withBatchim: string, withoutBatchim: string): string {
  const last = word.charCodeAt(word.length - 1)
  if (Number.isNaN(last) || last < 0xac00 || last > 0xd7a3) return `${word}${withoutBatchim}`
  return `${word}${(last - 0xac00) % 28 > 0 ? withBatchim : withoutBatchim}`
}

/** 남은 분 → '10분' · '1시간' · '1시간 30분'(잠김 안내) */
export function durationLabel(ms: number): string {
  return minutesLabel(Math.max(1, Math.ceil(ms / 60_000)))
}

/** 바이트 → '4.8MB'. 1MB보다 작으면 '48KB'(작은 길 정보가 '0.0MB'로 보이지 않게) */
export function mbLabel(bytes: number): string {
  if (bytes < 1_048_576 * 0.05) return `${Math.max(1, Math.round(bytes / 1024))}KB`
  return `${(bytes / 1_048_576).toFixed(1)}MB`
}

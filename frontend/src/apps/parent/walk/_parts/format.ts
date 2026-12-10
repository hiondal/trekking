/** 화면 글자 만들기(날짜 · 시간 · 거리). 못 잰 값은 '-'(지어낸 숫자 0건) */

export const SMALL_BTN = { minHeight: 52, padding: '0 16px', fontSize: 18 } as const

const DAYS = ['일', '월', '화', '수', '목', '금', '토']

function toDate(v: string | number | Date): Date {
  if (v instanceof Date) return v
  // 'YYYY-MM-DD'는 그날 0시(휴대폰 시간대)로 봄
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)) {
    const [y, m, d] = v.split('-').map(Number)
    return new Date(y, m - 1, d)
  }
  return new Date(v)
}

/** '12월 9일(수)' */
export function dateLong(v: string | number | Date): string {
  const d = toDate(v)
  return `${d.getMonth() + 1}월 ${d.getDate()}일(${DAYS[d.getDay()]})`
}

/** '12월 9일' */
export function dateShort(v: string | number | Date): string {
  const d = toDate(v)
  return `${d.getMonth() + 1}월 ${d.getDate()}일`
}

/** 'HH:MM' */
export function clock(v: string | number | Date | null | undefined): string | null {
  if (v == null) return null
  const d = toDate(v)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** '2시간 40분' · '50분'. 값이 없으면 '-' */
export function duration(minutes: number | null | undefined): string {
  if (minutes == null || !Number.isFinite(minutes)) return '-'
  const m = Math.max(0, Math.round(minutes))
  const h = Math.floor(m / 60)
  const r = m % 60
  if (!h) return `${r}분`
  return r ? `${h}시간 ${r}분` : `${h}시간`
}

/** 거리 km 글자(소수 한 자리). 값이 없으면 null */
export function km(meters: number | null | undefined): string | null {
  if (meters == null || !Number.isFinite(meters)) return null
  return (meters / 1000).toFixed(1)
}

/** 거리 글자: 1km 아래는 m, 위는 km */
export function distanceText(meters: number): string {
  return meters < 1000 ? `${Math.round(meters / 10) * 10}m` : `${(meters / 1000).toFixed(1)}km`
}

/** 'YYYY-MM-DD'(휴대폰 시간대) */
export function toYmdLocal(v: string | number | Date): string {
  const d = toDate(v)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

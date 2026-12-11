/** 숫자만 남김 */
export const digitsOf = (v: string): string => v.replace(/\D/g, '')

/** 010-0000-0000 모양으로 보이게 함(입력 중에도 사용) */
export function formatPhone(raw: string): string {
  const d = digitsOf(raw).slice(0, 11)
  if (d.length > 7) return `${d.slice(0, 3)}-${d.slice(3, 7)}-${d.slice(7)}`
  if (d.length > 3) return `${d.slice(0, 3)}-${d.slice(3)}`
  return d
}

/** 010 으로 시작하는 11자리 */
export const isValidPhone = (raw: string): boolean => /^010\d{8}$/.test(digitsOf(raw))

/** 010-****-1234 */
export const maskPhone = (raw: string): string => `010-****-${digitsOf(raw).slice(-4)}`

/** 부부 이름 규칙: 한글 · 영어 · 숫자만, 1 ~ 10자 */
export const isValidCoupleName = (v: string): boolean => v.length <= 10 && /^[가-힣A-Za-z0-9]+( [가-힣A-Za-z0-9]+)*$/.test(v)

/** 남은 초를 9:58 모양으로 */
export function formatRemain(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

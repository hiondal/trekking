/** 쉬운 숫자(같은 숫자 6개 · 이어진 숫자)는 다른 숫자를 권함(uiux 12.3 가정) */
export const PIN_LEN = 6
export const isWeakPin = (p: string) => /^(\d)\1{5}$/.test(p) || '0123456789'.includes(p) || '9876543210'.includes(p)

/** 숫자판 눌림을 핀 문자열에 반영 */
export function applyKey(pin: string, key: string): string {
  if (key === 'del') return pin.slice(0, -1)
  if (key === 'clear') return ''
  if (/^\d$/.test(key) && pin.length < PIN_LEN) return pin + key
  return pin
}

import { useEffect } from 'react'
import Icon from './Icon'

/** 6칸 번호(시작번호 · 확인번호) */
export function OtpBoxes({ value, length = 6, error }: { value: string; length?: number; error?: boolean }) {
  return (
    <div className={`otp${error ? ' error' : ''}`} aria-hidden="true">
      {Array.from({ length }, (_, i) => (
        <span key={i} className={i === value.length ? 'on' : ''}>
          {value[i] ?? ''}
        </span>
      ))}
    </div>
  )
}

/** 간편 핀 점 6개 */
export function PinDots({ count, length = 6, error, dim }: { count: number; length?: number; error?: boolean; dim?: boolean }) {
  return (
    <div
      className={`pin-dots${error ? ' error' : ''}`}
      role="img"
      aria-label={`${length}자리 중 ${count}자리 넣음`}
      style={dim ? { opacity: 0.4 } : undefined}
    >
      {Array.from({ length }, (_, i) => (
        <i key={i} className={i < count ? 'on' : ''} />
      ))}
    </div>
  )
}

export type KeypadKey = '0' | '1' | '2' | '3' | '4' | '5' | '6' | '7' | '8' | '9' | 'del' | 'clear'

interface KeypadProps {
  onKey: (key: KeypadKey) => void
  disabled?: boolean
  /** 컴퓨터 숫자 키 · 지우기 키도 받음 */
  listenKeyboard?: boolean
}

const DIGITS: KeypadKey[] = ['1', '2', '3', '4', '5', '6', '7', '8', '9']

/** 큰 숫자판(단추 높이 68px, 글자 30px) */
export function Keypad({ onKey, disabled, listenKeyboard = true }: KeypadProps) {
  useEffect(() => {
    if (!listenKeyboard || disabled) return
    const h = (e: KeyboardEvent) => {
      if (/^\d$/.test(e.key)) onKey(e.key as KeypadKey)
      else if (e.key === 'Backspace') onKey('del')
    }
    document.addEventListener('keydown', h)
    return () => document.removeEventListener('keydown', h)
  }, [onKey, listenKeyboard, disabled])

  return (
    <div
      className="keypad"
      role="group"
      aria-label="숫자판"
      aria-disabled={disabled || undefined}
      style={disabled ? { opacity: 0.4, pointerEvents: 'none' } : undefined}
    >
      {DIGITS.map((k) => (
        <button type="button" key={k} disabled={disabled} onClick={() => onKey(k)}>
          {k}
        </button>
      ))}
      <button type="button" className="fn" disabled={disabled} onClick={() => onKey('clear')}>
        전체 지움
      </button>
      <button type="button" disabled={disabled} onClick={() => onKey('0')}>
        0
      </button>
      <button type="button" className="fn" disabled={disabled} onClick={() => onKey('del')} aria-label="하나 지움">
        <Icon name="back" />
      </button>
    </div>
  )
}

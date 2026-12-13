import type { ReactNode } from 'react'

interface SwitchRowProps {
  title: ReactNode
  sub?: ReactNode
  checked: boolean
  onChange?: (next: boolean) => void
  disabled?: boolean
}

/** 스위치 한 줄(켬 · 끔). role=switch로 상태를 읽어 줌 */
export default function SwitchRow({ title, sub, checked, onChange, disabled }: SwitchRowProps) {
  return (
    <button
      type="button"
      className="switch-row"
      role="switch"
      aria-checked={checked}
      disabled={disabled || !onChange}
      onClick={() => onChange?.(!checked)}
    >
      <span className="s-main">
        <span className="s-title" style={{ display: 'block' }}>{title}</span>
        {sub ? <span className="s-sub" style={{ display: 'block' }}>{sub}</span> : null}
      </span>
      <span className={`switch${checked ? ' on' : ''}`} aria-hidden="true" />
    </button>
  )
}

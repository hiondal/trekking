import type { ReactNode } from 'react'
import Icon from './Icon'

interface ChoiceProps {
  title: ReactNode
  sub?: ReactNode
  checked: boolean
  onToggle: () => void
  /** 여러 개 고름(네모 체크) · 하나만 고름(동그라미) */
  multi?: boolean
  /** 카드 안에 넣을 때 테두리 없이 */
  plain?: boolean
}

/** 크게 고르는 행. 하나만 고를 때는 role=radio, 여러 개는 role=checkbox */
export default function Choice({ title, sub, checked, onToggle, multi, plain }: ChoiceProps) {
  return (
    <button
      type="button"
      className={`choice${checked ? ' on' : ''}`}
      role={multi ? 'checkbox' : 'radio'}
      aria-checked={checked}
      onClick={onToggle}
      style={plain ? { boxShadow: 'none', background: 'transparent' } : undefined}
    >
      <span className={multi ? 'check' : 'radio'}>{multi ? <Icon name="check" /> : null}</span>
      <span className="c-main">
        {title}
        {sub ? <span className="c-sub">{sub}</span> : null}
      </span>
    </button>
  )
}

/** 하나만 고르는 묶음 */
export function Choices({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div className="choices" role="radiogroup" aria-label={label}>
      {children}
    </div>
  )
}

/** 작은 고르기 칩 */
export function Chip({ children, on, onClick, label }: { children: ReactNode; on: boolean; onClick: () => void; label?: string }) {
  return (
    <button type="button" className={`chip${on ? ' on' : ''}`} aria-pressed={on} aria-label={label} onClick={onClick}>
      {children}
    </button>
  )
}

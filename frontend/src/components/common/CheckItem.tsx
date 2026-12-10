import type { ReactNode } from 'react'
import Icon from './Icon'

export type CheckState = 'ok' | 'todo' | 'wait'

/** 됨 · 덜 됨 · 기다림 동그라미(색 + 모양 + 글자로 구분) */
export function StateDot({ state }: { state: CheckState }) {
  if (state === 'ok') return <span className="dot-ok" aria-hidden="true"><Icon name="check" /></span>
  if (state === 'wait')
    return (
      <span className="dot-no" aria-hidden="true" style={{ background: 'var(--surface-sunken)', color: 'var(--ink-sub)' }}>
        <Icon name="clock" />
      </span>
    )
  return <span className="dot-no" aria-hidden="true"><Icon name="alert" /></span>
}

/** 준비 체크 한 줄 */
export default function CheckItem({ state, title, right, children }: { state: CheckState; title: ReactNode; right?: ReactNode; children?: ReactNode }) {
  return (
    <div className="check-item" style={children ? { alignItems: 'flex-start' } : undefined}>
      <span style={children ? { marginTop: 4 } : undefined}>
        <StateDot state={state} />
      </span>
      <div className="ci-main">
        {right !== undefined && children ? (
          <div className="row-flex" style={{ justifyContent: 'space-between', gap: 8 }}>
            <span>{title}</span>
            {right}
          </div>
        ) : (
          title
        )}
        {children}
      </div>
      {right !== undefined && !children ? right : null}
    </div>
  )
}

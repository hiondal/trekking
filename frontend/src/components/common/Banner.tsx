import type { ReactNode } from 'react'
import Icon from './Icon'
import type { IconName } from './icons'

export type BannerTone = 'info' | 'warn' | 'danger' | 'rest' | 'success' | 'neutral' | 'solid-rest' | 'solid-dark'

interface BannerProps {
  tone?: BannerTone
  icon?: IconName
  title?: ReactNode
  text?: ReactNode
  action?: ReactNode
  /** 경고는 alert(바로 읽음), 안내는 status */
  role?: 'status' | 'alert'
  /** 띠 전체를 누르는 단추로(메인 연결 요청 띠) */
  onClick?: () => void
  className?: string
}

/** 알림 띠(상태 띠) */
export default function Banner({ tone = 'info', icon = 'info', title, text, action, role = 'status', onClick, className = '' }: BannerProps) {
  const body = (
    <>
      <Icon name={icon} />
      <span className="b-main">
        {title ? <span className="b-title" style={{ display: 'block' }}>{title}</span> : null}
        {text ? <span className="b-text" style={{ display: 'block' }}>{text}</span> : null}
        {action ? <span className="b-action" style={{ display: 'block' }}>{action}</span> : null}
      </span>
      {onClick ? <Icon name="chevron" /> : null}
    </>
  )
  if (onClick) {
    return (
      <button type="button" className={`banner ${tone} ${className}`.trim()} onClick={onClick} style={{ width: '100%', textAlign: 'left' }}>
        {body}
      </button>
    )
  }
  return (
    <div className={`banner ${tone} ${className}`.trim()} role={role}>
      {body}
    </div>
  )
}

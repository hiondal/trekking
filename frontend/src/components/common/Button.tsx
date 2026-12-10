import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Icon from './Icon'
import type { IconName } from './icons'
import './Button.css'

export type ButtonKind = 'primary' | 'secondary' | 'tonal' | 'ghost' | 'rest' | 'toilet' | 'danger' | 'danger-text'

interface ButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  /** 단추 종류(프로토타입 .btn-*). 예전 이름 variant도 받음 */
  kind?: ButtonKind
  variant?: 'primary' | 'secondary' | 'danger'
  /** 한 줄 꽉 채움(기본 true) */
  block?: boolean
  icon?: IconName
  /** 누르는 중(두 번 눌림 막음, 돌아가는 표시) */
  loading?: boolean
  /** 주소가 있으면 링크로 그림(뒤로 가기 기록이 남음) */
  to?: string
  children?: ReactNode
}

function classOf(kind: ButtonKind, block: boolean, extra: string) {
  return ['btn', `btn-${kind}`, block ? 'btn-block' : '', extra].filter(Boolean).join(' ')
}

/** 큰 단추(높이 60px, 글자 20px). 화면마다 주 단추는 1개 */
export default function Button({
  kind,
  variant,
  block = true,
  icon,
  loading = false,
  to,
  className = '',
  type = 'button',
  disabled,
  children,
  ...rest
}: ButtonProps) {
  const k: ButtonKind = kind ?? variant ?? 'primary'
  const inner = (
    <>
      {loading ? <span className="spin" aria-hidden="true" /> : icon ? <Icon name={icon} /> : null}
      <span>{children}</span>
    </>
  )
  if (to && !disabled) {
    return (
      <Link to={to} className={classOf(k, block, className)}>
        {inner}
      </Link>
    )
  }
  return (
    <button
      type={type}
      className={classOf(k, block, className)}
      disabled={disabled}
      aria-busy={loading || undefined}
      {...rest}
    >
      {inner}
    </button>
  )
}

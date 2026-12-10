import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Icon from './Icon'
import type { IconName } from './icons'

interface ListRowProps {
  title: ReactNode
  sub?: ReactNode
  right?: ReactNode
  /** 앞 그림(사진 주소) */
  thumbUrl?: string | null
  icon?: IconName
  tone?: '' | 'primary' | 'rest' | 'toilet' | 'danger' | 'warn'
  to?: string
  onClick?: () => void
  chevron?: boolean
  alignTop?: boolean
}

/** 목록 한 줄(높이 72px 이상). 주소나 누름이 있으면 단추 · 링크로 그림 */
export default function ListRow({ title, sub, right, thumbUrl, icon, tone = '', to, onClick, chevron = true, alignTop }: ListRowProps) {
  const lead = thumbUrl !== undefined ? (
    <span className="row-thumb" style={thumbUrl ? { backgroundImage: `url("${thumbUrl}")` } : undefined} aria-hidden="true" />
  ) : icon ? (
    <span className={`ibox ${tone}`.trim()}>
      <Icon name={icon} />
    </span>
  ) : null
  const inner = (
    <>
      {lead}
      <span className="row-main">
        <span className="row-title" style={{ display: 'block' }}>{title}</span>
        {sub ? <span className="row-sub" style={{ display: 'block' }}>{sub}</span> : null}
      </span>
      {right ? <span className="row-right">{right}</span> : null}
      {(to || onClick) && chevron ? <Icon name="chevron" className="chev" /> : null}
    </>
  )
  const style = alignTop ? { alignItems: 'flex-start' as const } : undefined
  if (to) {
    return (
      <Link className="row" to={to} style={style}>
        {inner}
      </Link>
    )
  }
  if (onClick) {
    return (
      <button type="button" className="row" onClick={onClick} style={style}>
        {inner}
      </button>
    )
  }
  return (
    <div className="row" style={style}>
      {inner}
    </div>
  )
}

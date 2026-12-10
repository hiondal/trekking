import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Icon from './Icon'

interface ScreenProps {
  title: string
  /** 뒤로 갈 경로. 없으면 [뒤로]를 두지 않음(처음 들어오는 화면 · 끝 화면) */
  back?: string
  /** [처음으로](45)를 위쪽에 둠 */
  home?: boolean
  white?: boolean
  children: ReactNode
  /** 아래 고정 단추 칸 */
  cta?: ReactNode
}

/** 자녀 화면 공통 틀: 웹 머리(쉬엄쉬엄) + 제목줄 + 본문 + 아래 고정 단추 */
export default function Screen({ title, back, home, white, children, cta }: ScreenProps) {
  return (
    <div className={`ch-screen${white ? ' ch-screen--white' : ''}`}>
      <div className="ch-web-top">
        <span className="ch-brand-dot"><Icon name="footprints" /></span>
        <span>쉬엄쉬엄</span>
        <span className="ch-spacer" />
        {home && (
          <Link className="ch-tb-btn" to="/c/45">
            <Icon name="home" />
            <span>처음으로</span>
          </Link>
        )}
      </div>
      <div className="ch-topbar">
        <div className="ch-tb-side">
          {back && (
            <Link className="ch-tb-btn" to={back} aria-label="뒤로">
              <Icon name="back" />
              <span>뒤로</span>
            </Link>
          )}
        </div>
        <h1 className="ch-tb-title">{title}</h1>
        <div className="ch-tb-side" aria-hidden="true" />
      </div>
      <div className="ch-body">{children}</div>
      {cta && <div className="ch-cta">{cta}</div>}
    </div>
  )
}

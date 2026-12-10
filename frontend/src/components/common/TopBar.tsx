import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import Icon from './Icon'

interface TopBarProps {
  title?: ReactNode
  /** [뒤로]. false면 숨김. 문자열이면 그 주소로(기록이 없을 때 흐름상 앞 화면) */
  back?: boolean | string
  /** [메인]. 처음 한 번(01 ~ 06)에는 숨김 */
  home?: boolean
  left?: ReactNode
  right?: ReactNode
  white?: boolean
  /** 왼쪽 정렬 큰 제목 */
  titleLeft?: boolean
}

/** 머리줄: [뒤로] · 제목 · [메인]. 모든 화면에서 [메인]으로 돌아갈 수 있음(UFR-WALK-300) */
export default function TopBar({ title, back = true, home = true, left, right, white, titleLeft }: TopBarProps) {
  const navigate = useNavigate()
  const goBack = () => {
    if (typeof back === 'string') {
      if (window.history.length > 1 && window.history.state?.idx > 0) navigate(-1)
      else navigate(back, { replace: true })
      return
    }
    if (window.history.state?.idx > 0) navigate(-1)
    else navigate('/', { replace: true })
  }
  const leftNode =
    left !== undefined ? left : back !== false ? (
      <button type="button" className="tb-btn" onClick={goBack} aria-label="뒤로">
        <Icon name="back" />
        <span aria-hidden="true">뒤로</span>
      </button>
    ) : null
  const rightNode =
    right !== undefined ? right : home ? (
      <button type="button" className="tb-btn" onClick={() => navigate('/')} aria-label="메인으로">
        <Icon name="home" />
        <span aria-hidden="true">메인</span>
      </button>
    ) : null
  return (
    <header className={`topbar${white ? ' white' : ''}`}>
      <div className="tb-side">{leftNode}</div>
      <div className={`tb-title${titleLeft ? ' left' : ''}`}>{title}</div>
      <div className="tb-side right">{rightNode}</div>
    </header>
  )
}

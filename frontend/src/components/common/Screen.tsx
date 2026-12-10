import type { ReactNode } from 'react'

interface ScreenProps {
  /** 흰 바탕(소개 · 핀 화면) · 어두운 바탕(잠금 화면 흉내) */
  tone?: 'default' | 'white' | 'dark'
  children: ReactNode
  label?: string
}

/** 화면 하나(.scr): 머리줄 + 스크롤 본문 + 아래 고정 단추 칸. 아래 창 · 확인 창은 이 안에 띄움 */
export default function Screen({ tone = 'default', children, label }: ScreenProps) {
  const cls = tone === 'white' ? 'scr white' : tone === 'dark' ? 'scr dark' : 'scr'
  return (
    <div className={cls} aria-label={label}>
      {children}
    </div>
  )
}

interface ScreenBodyProps {
  children: ReactNode
  /** 세로로 쌓아 남는 칸을 아래로(핀 · 소개 화면) */
  column?: boolean
  flush?: boolean
}

export function ScreenBody({ children, column, flush }: ScreenBodyProps) {
  return (
    <div
      className={`scr-body${flush ? ' flush' : ''}`}
      style={column ? { display: 'flex', flexDirection: 'column' } : undefined}
    >
      {children}
    </div>
  )
}

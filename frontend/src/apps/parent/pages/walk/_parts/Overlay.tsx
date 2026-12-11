/**
 * 아래 창 · 확인 창(프로토타입 ui.sheet · ui.dialog). 화면(.scr) 위에 겹쳐 띄움.
 * 바깥(어두운 곳)을 누르거나 Esc 를 누르면 onClose. 열리면 창 안 첫 단추로 초점을 옮김
 */
import { useEffect, useRef, type ReactNode } from 'react'

interface OverlayProps {
  children: ReactNode
  onClose?: () => void
  label: string
}

function useOverlay(onClose?: () => void) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const first = box.current?.querySelector<HTMLElement>('button, a[href], textarea, input')
    first?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose?.()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return box
}

export function Sheet({ children, onClose, label }: OverlayProps) {
  const box = useOverlay(onClose)
  return (
    <div className="overlay" onClick={(e) => e.target === e.currentTarget && onClose?.()} role="presentation">
      <div className="sheet" role="dialog" aria-modal="true" aria-label={label} ref={box}>
        <div className="grabber" />
        {children}
      </div>
    </div>
  )
}

export function Dialog({ children, onClose, label }: OverlayProps) {
  const box = useOverlay(onClose)
  return (
    <div className="overlay center" onClick={(e) => e.target === e.currentTarget && onClose?.()} role="presentation">
      <div className="dialog" role="alertdialog" aria-modal="true" aria-label={label} ref={box}>
        {children}
      </div>
    </div>
  )
}

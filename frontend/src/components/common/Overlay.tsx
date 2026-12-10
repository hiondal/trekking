import { useEffect, useRef, type ReactNode } from 'react'

interface OverlayProps {
  /** 바깥(흐린 곳)을 누르거나 Esc를 누를 때 */
  onClose: () => void
  children: ReactNode
  /** 제목 요소 id(보조기기에 이름으로 읽어 줌) */
  labelledBy?: string
}

function useDialogFocus(onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    const first = ref.current?.querySelector<HTMLElement>('button, a[href], input, [tabindex]:not([tabindex="-1"])')
    first?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      prev?.focus?.()
    }
  }, [onClose])
  return ref
}

/** 아래 창(시트). 밑 화면을 흐리게 깔고 아래에서 올라옴 */
export function Sheet({ onClose, children, labelledBy }: OverlayProps) {
  const ref = useDialogFocus(onClose)
  return (
    <div className="overlay" onClick={(e) => e.target === e.currentTarget && onClose()} role="presentation">
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby={labelledBy} ref={ref}>
        <div className="grabber" aria-hidden="true" />
        {children}
      </div>
    </div>
  )
}

/** 확인 창(가운데) */
export function Dialog({ onClose, children, labelledBy }: OverlayProps) {
  const ref = useDialogFocus(onClose)
  return (
    <div className="overlay center" onClick={(e) => e.target === e.currentTarget && onClose()} role="presentation">
      <div className="dialog" role="alertdialog" aria-modal="true" aria-labelledby={labelledBy} ref={ref}>
        {children}
      </div>
    </div>
  )
}

import { useEffect, useId, useRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from 'react'
import Icon, { type IconName } from './Icon'

export function Btn({ kind = 'primary', icon, children, className = '', type = 'button', ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: 'primary' | 'secondary' | 'danger' | 'row'; icon?: IconName }) {
  return (
    <button type={type} className={`ad-btn ad-btn--${kind} ${className}`.trim()} {...rest}>
      {icon && <Icon name={icon} />}
      {children}
    </button>
  )
}

export function ErrorText({ id, children }: { id?: string; children: ReactNode }) {
  return <p className="ad-error" id={id} role="alert"><Icon name="warning" /><span>{children}</span></p>
}

export function Banner({ tone, children }: { tone: 'info' | 'warn' | 'danger' | 'ok'; children: ReactNode }) {
  return (
    <div className={`ad-banner ad-banner--${tone}`} role={tone === 'info' || tone === 'ok' ? 'status' : 'alert'}>
      <Icon name={tone === 'ok' || tone === 'info' ? 'check' : 'warning'} />
      <span>{children}</span>
    </div>
  )
}

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  hint?: string
  error?: string
}

export function Field({ label, hint, error, ...rest }: FieldProps) {
  const id = useId()
  const msg = `${id}-m`
  return (
    <div className="ad-field">
      <label className="ad-label" htmlFor={id}>{label}</label>
      <input id={id} className="ad-input" aria-invalid={error ? true : undefined} aria-describedby={error || hint ? msg : undefined} {...rest} />
      {error ? <ErrorText id={msg}>{error}</ErrorText> : hint ? <p className="ad-hint" id={msg} style={{ margin: 0 }}>{hint}</p> : null}
    </div>
  )
}

export function SelectField({ label, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  const id = useId()
  return (
    <div className="ad-field">
      <label className="ad-label" htmlFor={id}>{label}</label>
      <select id={id} className="ad-select" {...rest}>{children}</select>
    </div>
  )
}

/** 파일 고르기. 겉은 단추, 안은 숨긴 파일 칸(키보드로도 고를 수 있음) */
export function FilePick({ label, icon, accept, multiple, onFiles, describedBy }: { label: string; icon: IconName; accept: string; multiple?: boolean; onFiles: (f: File[]) => void; describedBy?: string }) {
  const id = useId()
  return (
    <>
      <input id={id} type="file" accept={accept} multiple={multiple} className="sr-only-ad ad-file-input" aria-describedby={describedBy} onChange={(e) => { onFiles(Array.from(e.target.files ?? [])); e.target.value = '' }} />
      <label htmlFor={id} className="ad-btn ad-btn--secondary"><Icon name={icon} />{label}</label>
    </>
  )
}

export function ConfirmDialog({ open, title, okLabel, cancelLabel, onOk, onCancel, children }: { open: boolean; title: string; okLabel: string; cancelLabel: string; onOk: () => void; onCancel: () => void; children?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (open && !el.open) el.showModal()
    if (!open && el.open) el.close()
  }, [open])
  return (
    <dialog ref={ref} className="ad-dialog" aria-labelledby={id} onClose={onCancel}>
      <h2 id={id}>{title}</h2>
      {children}
      <div className="ad-dialog-actions">
        <Btn kind="danger" onClick={onOk}>{okLabel}</Btn>
        <Btn kind="secondary" onClick={onCancel}>{cancelLabel}</Btn>
      </div>
    </dialog>
  )
}

export function Toast({ message }: { message: string | null }) {
  if (!message) return null
  return <div className="ad-toast" role="status">{message}</div>
}

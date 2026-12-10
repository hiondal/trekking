import { useEffect, useId, useRef, type ButtonHTMLAttributes, type ChangeEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { formatPhone } from '../format'
import Icon, { type IconName } from './Icon'

export function Headline({ title, sub }: { title: string; sub?: string }) {
  return (
    <div className="ch-headline">
      <h2>{title}</h2>
      {sub && <p>{sub}</p>}
    </div>
  )
}

export function Steps({ now, total }: { now: number; total: number }) {
  return (
    <div className="ch-steps" role="img" aria-label={`${total}단계 중 ${now}단계`}>
      <span>{now} / {total}</span>
      <span className="ch-steps-bar"><i style={{ width: `${(now / total) * 100}%` }} /></span>
    </div>
  )
}

interface BtnProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  kind?: 'primary' | 'secondary' | 'tonal' | 'danger'
  small?: boolean
  icon?: IconName
  /** 값이 있으면 단추 모양 링크 */
  to?: string
}

export function Btn({ kind = 'primary', small, icon, to, children, className = '', type = 'button', ...rest }: BtnProps) {
  const cls = `ch-btn ch-btn--${kind}${small ? ' ch-btn--small' : ''} ${className}`.trim()
  const inner = (
    <>
      {icon && <Icon name={icon} />}
      <span>{children}</span>
    </>
  )
  if (to && !rest.disabled) return <Link className={cls} to={to}>{inner}</Link>
  return <button type={type} className={cls} {...rest}>{inner}</button>
}

export function CtaNote({ children }: { children: ReactNode }) {
  return <p className="ch-cta-note">{children}</p>
}

export function ErrorLine({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <div className="ch-error" id={id} role="alert">
      <Icon name="alert" />
      <span>{children}</span>
    </div>
  )
}

export function Help({ id, children }: { id?: string; children: ReactNode }) {
  return <div className="ch-help" id={id}>{children}</div>
}

export function Banner({ tone = 'info', icon = 'info', children }: { tone?: 'info' | 'warn' | 'neutral'; icon?: IconName; children: ReactNode }) {
  return (
    <div className={`ch-banner ch-banner--${tone}`} role={tone === 'warn' ? 'alert' : undefined}>
      <Icon name={icon} />
      <div>{children}</div>
    </div>
  )
}

export function Badge({ tone, icon, children }: { tone?: 'primary' | 'danger' | 'warn'; icon?: IconName; children: ReactNode }) {
  return (
    <span className={`ch-badge${tone ? ` ch-badge--${tone}` : ''}`}>
      {icon && <Icon name={icon} />}
      {children}
    </span>
  )
}

export function Kv({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="ch-kv">
      {rows.map(([k, v]) => (
        <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
      ))}
    </dl>
  )
}

export function Result({ icon, tone, title, text }: { icon: IconName; tone?: 'warn'; title: string; text: string }) {
  return (
    <div className="ch-result">
      <div className={`ch-result-icon${tone ? ` ch-result-icon--${tone}` : ''}`}><Icon name={icon} /></div>
      <h2 style={{ margin: 0, font: '700 28px/1.35 var(--font-sans)', letterSpacing: '-0.02em' }}>{title}</h2>
      <p>{text}</p>
    </div>
  )
}

export function Loading({ children = '불러오는 중이에요' }: { children?: ReactNode }) {
  return <div className="ch-loading" role="status">{children}</div>
}

interface PhoneFieldProps {
  label: string
  value: string
  onChange: (v: string) => void
  error?: string
  help?: string
  disabled?: boolean
}

/** 숫자만 받고 010-0000-0000 모양으로 보여 주는 번호 칸 */
export function PhoneField({ label, value, onChange, error, help, disabled }: PhoneFieldProps) {
  const id = useId()
  const msgId = `${id}-msg`
  return (
    <div className="ch-field">
      <label htmlFor={id}>{label}</label>
      <div className={`ch-input-box${error ? ' ch-input-box--error' : ''}`}>
        <input
          id={id}
          type="tel"
          inputMode="numeric"
          autoComplete="off"
          placeholder="010-0000-0000"
          value={formatPhone(value)}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error || help ? msgId : undefined}
          onChange={(e: ChangeEvent<HTMLInputElement>) => onChange(formatPhone(e.target.value))}
        />
      </div>
      {error ? <ErrorLine id={msgId}>{error}</ErrorLine> : help ? <Help id={msgId}>{help}</Help> : null}
    </div>
  )
}

interface TextFieldProps {
  label: string
  value: string
  onChange: (v: string) => void
  maxLength?: number
  placeholder?: string
  error?: string
  help?: string
  multiline?: boolean
}

export function TextField({ label, value, onChange, maxLength, placeholder, error, help, multiline }: TextFieldProps) {
  const id = useId()
  const msgId = `${id}-msg`
  const common = {
    id,
    value,
    maxLength,
    placeholder,
    'aria-invalid': error ? (true as const) : undefined,
    'aria-describedby': error || help ? msgId : undefined,
  }
  return (
    <div className="ch-field">
      <label htmlFor={id}>{label}</label>
      <div className={`ch-input-box${error ? ' ch-input-box--error' : ''}`}>
        {multiline ? (
          <textarea {...common} onChange={(e) => onChange(e.target.value)} />
        ) : (
          <input type="text" {...common} onChange={(e) => onChange(e.target.value)} />
        )}
      </div>
      {error ? <ErrorLine id={msgId}>{error}</ErrorLine> : help ? <Help id={msgId}>{help}</Help> : null}
    </div>
  )
}

interface OtpProps {
  label: string
  value: string
  onChange: (v: string) => void
  error?: boolean
  disabled?: boolean
  describedBy?: string
}

/** 6칸 확인번호. 겉은 6칸, 안은 숫자 입력 칸 하나(문자 확인번호 자동 채움 지원) */
export function OtpInput({ label, value, onChange, error, disabled, describedBy }: OtpProps) {
  return (
    <div className={`ch-otp${error ? ' ch-otp--error' : ''}${disabled ? ' ch-otp--off' : ''}`}>
      <div className="ch-otp-boxes" aria-hidden="true">
        {Array.from({ length: 6 }, (_, i) => (
          <span key={i}>{value[i] ?? ''}</span>
        ))}
      </div>
      <input
        className="ch-otp-input"
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        value={value}
        disabled={disabled}
        aria-label={label}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, '').slice(0, 6))}
      />
    </div>
  )
}

interface ChoiceProps {
  label: string
  sub?: string
  checked: boolean
  onClick: () => void
  /** radio: 하나만 고름 / check: 여러 개 고름 */
  mode: 'radio' | 'check'
}

/** 고르는 큰 행. 하나 고르기는 둥근 표시, 여러 개 고르기는 네모 표시 */
export function Choice({ label, sub, checked, onClick, mode }: ChoiceProps) {
  return (
    <button type="button" role={mode === 'radio' ? 'radio' : 'checkbox'} aria-checked={checked} className="ch-choice" onClick={onClick}>
      <span className={`ch-choice-mark ch-choice-mark--${mode}`}>{mode === 'check' && checked ? <Icon name="check" /> : null}</span>
      <span className="ch-choice-main">
        {label}
        {sub && <span className="ch-choice-sub">{sub}</span>}
      </span>
    </button>
  )
}

export function Chips({ items, value, onPick, label, grid }: { items: { value: string; label: string }[]; value: string; onPick: (v: string) => void; label: string; grid?: boolean }) {
  return (
    <div className={`ch-chips${grid ? ' ch-chips--grid' : ''}`} role="group" aria-label={label}>
      {items.map((it) => (
        <button key={it.value} type="button" className="ch-chip" aria-pressed={it.value === value} onClick={() => onPick(it.value)}>
          {it.label}
        </button>
      ))}
    </div>
  )
}

interface DialogProps {
  open: boolean
  onClose: () => void
  variant: 'sheet' | 'center'
  labelledBy: string
  children: ReactNode
}

/** 아래 창(sheet) · 확인 창(center). 브라우저 기본 dialog 를 써서 포커스 가두기 · ESC 닫기를 따름 */
export function Dialog({ open, onClose, variant, labelledBy, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (open && !el.open) el.showModal()
    if (!open && el.open) el.close()
  }, [open])
  return (
    <dialog ref={ref} className={`ch-dialog ch-dialog--${variant}`} aria-labelledby={labelledBy} onClose={onClose}>
      {open && (variant === 'sheet' ? (
        <div className="ch-sheet">
          <div className="ch-sheet-grabber" />
          {children}
        </div>
      ) : (
        <div className="ch-confirm">{children}</div>
      ))}
    </dialog>
  )
}

export function Toast({ message }: { message: string | null }) {
  if (!message) return null
  return <div className="ch-toast" role="status">{message}</div>
}

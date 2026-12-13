import type { ReactNode } from 'react'
import Icon from './Icon'
import type { IconName } from './icons'

/** 화면 첫머리 질문 */
export function Headline({ title, text }: { title: ReactNode; text?: ReactNode }) {
  return (
    <div className="headline">
      <h1>{title}</h1>
      {text ? <p>{text}</p> : null}
    </div>
  )
}

/** 구역 제목(오른쪽에 [목록 보기] 같은 단추를 둘 수 있음) */
export function SectionTitle({ children, more }: { children: ReactNode; more?: ReactNode }) {
  return (
    <h2 className="section-title">
      <span>{children}</span>
      {more}
    </h2>
  )
}

/** 아래 고정 단추 칸 */
export function Cta({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return (
    <div className="cta">
      {note ? <p className="cta-note">{note}</p> : null}
      {children}
    </div>
  )
}

export type Tone = '' | 'primary' | 'rest' | 'toilet' | 'info' | 'warn' | 'danger' | 'solid' | 'white'

/** 딱지 */
export function Badge({ children, tone = '', icon }: { children: ReactNode; tone?: Tone; icon?: IconName }) {
  return (
    <span className={`badge ${tone}`.trim()}>
      {icon ? <Icon name={icon} /> : null}
      {children}
    </span>
  )
}

/** 의료 아님 고정 한 줄(NFR-COMM-100) */
export function LegalLine({ children }: { children?: ReactNode }) {
  return (
    <p className="legal-line">
      <Icon name="info" />
      <span>{children ?? '이 서비스는 의료 서비스가 아니에요. 위급하면 119에 전화하세요.'}</span>
    </p>
  )
}

/** 입력 · 동의 오류 한 줄 */
export function ErrorLine({ children, id }: { children: ReactNode; id?: string }) {
  return (
    <p className="f-error" role="alert" id={id} style={{ margin: 0 }}>
      <Icon name="alert" />
      <span>{children}</span>
    </p>
  )
}

/** 점 목록 */
export function Bullets({ items, icon = 'check', muted }: { items: ReactNode[]; icon?: IconName; muted?: boolean }) {
  return (
    <ul className={`bullets${muted ? ' x' : ''}`}>
      {items.map((t, i) => (
        <li key={i}>
          <Icon name={icon} />
          <span>{t}</span>
        </li>
      ))}
    </ul>
  )
}

/** 키-값 표 */
export function KeyValue({ pairs }: { pairs: [ReactNode, ReactNode][] }) {
  return (
    <dl className="kv">
      {pairs.map(([k, v], i) => (
        <div key={i}>
          <dt className="k">{k}</dt>
          <dd className="v">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/** 큰 수치 */
export function Stat({ label, value, unit }: { label: ReactNode; value: ReactNode; unit?: ReactNode }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">
        {value}
        {unit ? <small>{unit}</small> : null}
      </span>
    </div>
  )
}

/** 결과 · 빈 상태 */
export function ResultBlock({
  icon = 'checkCircle',
  tone = '',
  headingLevel = 1,
  title,
  text,
}: {
  icon?: IconName
  tone?: '' | 'rest' | 'warn' | 'danger'
  headingLevel?: 1 | 2
  title: ReactNode
  text?: ReactNode
}) {
  const Heading = headingLevel === 2 ? 'h2' : 'h1'
  return (
    <div className="result">
      <div className={`r-icon ${tone}`.trim()}>
        <Icon name={icon} />
      </div>
      <Heading>{title}</Heading>
      {text ? <p>{text}</p> : null}
    </div>
  )
}

/** 단계 표시(1 / 2) */
export function Steps({ current, total }: { current: number; total: number }) {
  return (
    <div className="steps" aria-label={`${total}단계 중 ${current}단계`}>
      <span>
        {current} / {total}
      </span>
      <span className="bar">
        <i style={{ width: `${(current / total) * 100}%` }} />
      </span>
    </div>
  )
}

/** 진행 막대(내려받기) */
export function Progress({ value, label }: { value: number; label: string }) {
  const v = Math.max(0, Math.min(100, Math.round(value)))
  return (
    <div className="progress mt-12" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={v}>
      <i style={{ width: `${v}%`, transition: 'width .25s linear' }} />
    </div>
  )
}

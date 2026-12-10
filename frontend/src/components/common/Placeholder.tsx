interface PlaceholderProps {
  title: string
  note: string
}

/** 화면 구현(Phase 2) 전까지 쓰는 자리표시 */
export default function Placeholder({ title, note }: PlaceholderProps) {
  return (
    <section>
      <h1 className="title-1">{title}</h1>
      <p className="body" style={{ marginTop: 'var(--space-3)', color: 'var(--ink-sub)' }}>
        {note}
      </p>
    </section>
  )
}

import { Link } from 'react-router-dom'

export default function NotFound() {
  return (
    <section>
      <h1 className="title-1">찾는 화면이 없어요</h1>
      <p className="body" style={{ margin: 'var(--space-3) 0 var(--space-6)', color: 'var(--ink-sub)' }}>
        주소가 바뀌었거나 잘못 입력되었을 수 있어요.
      </p>
      <Link to="/" className="label" style={{ color: 'var(--info)', textDecoration: 'underline', padding: 'var(--space-3) 0', display: 'inline-block' }}>
        메인으로
      </Link>
    </section>
  )
}

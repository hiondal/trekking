import { useRouteError } from 'react-router-dom'
import Button from '@/components/common/Button'
import { isChunkLoadError } from '@/utils/chunkReload'

/** 화면을 그리다 난 오류. 새 판 배포 뒤 옛 조각을 못 받은 경우는 '새로 열기'로 안내 */
export default function RouteError() {
  const error = useRouteError()
  const newVersion = isChunkLoadError(error)
  return (
    <section style={{ padding: 'var(--space-6) var(--space-5)' }}>
      <h1 className="title-1">{newVersion ? '앱이 새로 바뀌었어요' : '화면을 여는 중 문제가 생겼어요'}</h1>
      <p className="body" style={{ margin: 'var(--space-3) 0 var(--space-6)', color: 'var(--ink-sub)' }}>
        {newVersion ? '[새로 열기]를 누르면 바뀐 앱으로 다시 열려요' : '[새로 열기]를 눌러 다시 해 주세요. 계속되면 잠시 뒤 다시 열어 주세요'}
      </p>
      <Button onClick={() => window.location.reload()}>새로 열기</Button>
      <a href="/" className="label" style={{ color: 'var(--info)', textDecoration: 'underline', padding: 'var(--space-3) 0', display: 'inline-block', marginTop: 'var(--space-4)' }}>
        메인으로
      </a>
    </section>
  )
}

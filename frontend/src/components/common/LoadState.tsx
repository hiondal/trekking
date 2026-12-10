import type { ReactNode } from 'react'
import Button from './Button'
import { ResultBlock } from './Text'

/** 불러오는 중(화면 전체) */
export function Loading({ label = '불러오고 있어요' }: { label?: string }) {
  return (
    <div className="scr-body" aria-busy="true">
      <div className="result" role="status">
        <span className="spin" style={{ width: 44, height: 44, borderRadius: '50%', border: '4px solid var(--primary)', borderRightColor: 'transparent', animation: 'spin .8s linear infinite' }} aria-hidden="true" />
        <p>{label}</p>
      </div>
    </div>
  )
}

/** 불러오지 못함(서버 안내 문장을 그대로 크게 보임) + 다시 시도 */
export function LoadError({ message, onRetry, children }: { message: string; onRetry?: () => void; children?: ReactNode }) {
  return (
    <div className="scr-body">
      <ResultBlock icon="alert" tone="warn" title="불러오지 못했어요" text={message} />
      <div className="stack mt-24">
        {onRetry ? (
          <Button icon="refresh" onClick={onRetry}>
            다시 불러오기
          </Button>
        ) : null}
        {children}
      </div>
    </div>
  )
}

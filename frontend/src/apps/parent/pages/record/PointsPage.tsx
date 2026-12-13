/**
 * 33 포인트 이력. 받은 날짜 · 사유 · 점수를 최근 날짜부터(서버 순서), 최근 몇 줄 + [더 보기].
 * 사유는 자녀 응원 메시지 · 트래킹 후기 · 사진 등록 세 가지만(누가 눌렀는지 · 화장실 · 거리 · 걸음 수 0건).
 * 사유별 점수 표는 서버가 주지 않아 '이렇게 쌓여요'에는 사유만 보여 줌
 */
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import ListRow from '@/components/common/ListRow'
import { LoadError } from '@/components/common/LoadState'
import TopBar from '@/components/common/TopBar'
import { Bullets, ResultBlock, SectionTitle } from '@/components/common/Text'
import type { IconName } from '@/components/common/icons'
import { toApiFailure } from '@/services/api/apiError'
import type { PointHistoryItem } from '@/services/api/outing'
import { dateShort } from '../walk/_parts/format'
import { useMemorySummary, usePointHistory } from './_parts/useRecord'

type Reason = PointHistoryItem['reason']
const REASON: Record<Reason, { label: string; icon: IconName; tone: 'rest' | 'primary' }> = {
  CHILD_CHEER: { label: '자녀 응원 메시지', icon: 'heart', tone: 'rest' },
  WALK_REVIEW: { label: '트래킹 후기', icon: 'edit', tone: 'primary' },
  PHOTO: { label: '사진 등록', icon: 'camera', tone: 'primary' },
}

export default function PointsPage() {
  const summary = useMemorySummary()
  const history = usePointHistory()
  const items = history.data?.pages.flatMap((p) => p.items) ?? []
  const total = summary.data?.total_points

  const how = (
    <>
      <SectionTitle>이렇게 쌓여요</SectionTitle>
      <div className="card">
        <Bullets items={[REASON.WALK_REVIEW.label, REASON.PHOTO.label, REASON.CHILD_CHEER.label]} icon="coin" />
        <p className="body-sm sub" style={{ margin: '8px 0 0' }}>
          한 나들이에 사유마다 한 번씩 쌓여요
        </p>
      </div>
    </>
  )

  return (
    <div className="scr" aria-label="포인트 이력">
      <TopBar title="포인트 이력" />
      {history.isError && !items.length ? (
        <LoadError message={toApiFailure(history.error).message} onRetry={() => void history.refetch()} />
      ) : (
        <div className="scr-body">
          <div className="card">
            <h1 className="label sub">모은 포인트</h1>
            <div className="display t-primary num" style={{ marginTop: 4 }}>
              {total != null ? total.toLocaleString() : '-'}
              <span className="title-2" style={{ marginLeft: 4 }}>
                점
              </span>
            </div>
            <div className="mt-16">
              <Banner tone="neutral" icon="info" text="포인트는 돈이 아니에요. 바꾸거나 남에게 줄 수 없어요" />
            </div>
          </div>
          {history.isLoading ? (
            <p className="body sub mt-16" role="status">
              불러오고 있어요
            </p>
          ) : items.length ? (
            <>
              <SectionTitle>받은 내역</SectionTitle>
              <div className="list">
                {items.map((it, i) => {
                  const r = REASON[it.reason]
                  return (
                    <ListRow
                      key={`${it.earned_at}-${i}`}
                      icon={r.icon}
                      tone={r.tone}
                      title={r.label}
                      sub={dateShort(it.earned_at)}
                      right={<span className="t-primary num">+{it.points}점</span>}
                    />
                  )
                })}
              </div>
              {history.hasNextPage ? (
                <div className="mt-12">
                  <Button
                    kind="secondary"
                    icon="chevronDown"
                    loading={history.isFetchingNextPage}
                    onClick={() => void history.fetchNextPage()}
                  >
                    더 보기
                  </Button>
                </div>
              ) : null}
            </>
          ) : (
            <ResultBlock icon="coin" headingLevel={2} title="아직 모은 포인트가 없어요" text="쉼터에서 쉬면 자녀분 응원이 열려요" />
          )}
          {how}
        </div>
      )}
    </div>
  )
}

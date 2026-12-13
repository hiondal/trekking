/**
 * 32 추억 상세(첫 시범판 모양): 사진 · 서로에게 쓴 한 줄 · 자녀 응원.
 * 한 분만 연결을 수락한 자녀의 응원은 수락한 분 화면에만 글, 다른 분 화면에는 개수만(서버가 나눠 줌).
 * 후기 · 사진을 아직 안 남긴 나들이는 '남겨 볼까요?' 칸(leave_memory_prompt)
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import ListRow from '@/components/common/ListRow'
import { LoadError, Loading } from '@/components/common/LoadState'
import TopBar from '@/components/common/TopBar'
import { SectionTitle } from '@/components/common/Text'
import { toApiFailure } from '@/services/api/apiError'
import { dateLong, dateShort, duration, km } from '../walk/_parts/format'
import { P2 } from '../walk/_parts/paths'
import Hero from './_parts/Hero'
import { HERO_IMAGES } from './_parts/images'
import { flushPhotos } from './_parts/photoUpload'
import { useMemoryDetail, useMyTitle, usePartnerTitle } from './_parts/useRecord'

function StarsView({ n }: { n: number }) {
  return (
    <span role="img" style={{ display: 'inline-flex', gap: 2, color: 'var(--rest)' }} aria-label={`별 ${n}개`}>
      {Array.from({ length: n }, (_, i) => (
        <svg key={i} className="ic" viewBox="0 0 24 24" style={{ fill: 'currentColor', width: 22, height: 22 }} aria-hidden="true">
          <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z" />
        </svg>
      ))}
    </span>
  )
}

export default function MemoryPage() {
  const { outingId = '' } = useParams()
  const detail = useMemoryDetail(outingId)
  const partner = usePartnerTitle()
  const me = useMyTitle() ?? '나'
  const [pos, setPos] = useState(0)

  // 열 때와 전파가 돌아올 때(online) 대기 사진을 올림
  useEffect(() => {
    const flush = () => void flushPhotos(outingId).catch(() => undefined)
    flush()
    window.addEventListener('online', flush)
    return () => window.removeEventListener('online', flush)
  }, [outingId])

  if (detail.isLoading) return <Loading />
  if (!detail.data) {
    return (
      <div className="scr" aria-label="추억">
        <TopBar title="추억" />
        <LoadError message={toApiFailure(detail.error).message} onRetry={() => void detail.refetch()} />
      </div>
    )
  }
  const m = detail.data
  const photos = m.photos
  const dist = km(m.distance_meters)
  const sub = [dateLong(m.outing_date), m.walked_minutes != null ? duration(m.walked_minutes) : null, dist ? `${dist}km` : null]
    .filter(Boolean)
    .join(' · ')
  const mine = m.reviews.find((r) => r.writer === 'ME')
  const theirs = m.reviews.find((r) => r.writer === 'PARTNER')

  return (
    <div className="scr" aria-label={`${dateShort(m.outing_date)} 나들이`}>
      <TopBar title={`${dateShort(m.outing_date)} 나들이`} />
      <div className="scr-body">
        {photos.length ? (
          <>
            <div style={{ position: 'relative' }}>
              <div
                style={{
                  display: 'flex',
                  gap: 8,
                  overflowX: 'auto',
                  scrollSnapType: 'x mandatory',
                  scrollbarWidth: 'none',
                  borderRadius: 'var(--radius-lg)',
                }}
                role="group"
                aria-label={`두 분 사진 ${photos.length}장, 옆으로 넘겨 보세요`}
                onScroll={(e) => {
                  const el = e.currentTarget
                  setPos(Math.round(el.scrollLeft / (el.clientWidth + 8)))
                }}
              >
                {photos.map((p) => (
                  <div
                    key={p.photo_id}
                    role="img"
                    aria-label="나들이 사진"
                    style={{
                      flex: '0 0 100%',
                      aspectRatio: '16 / 10',
                      borderRadius: 'var(--radius-lg)',
                      scrollSnapAlign: 'center',
                      backgroundImage: `url('${p.view_url}')`,
                      backgroundSize: 'cover',
                      backgroundPosition: 'center',
                      backgroundColor: 'var(--surface-sunken)',
                    }}
                  />
                ))}
              </div>
              <span className="badge white num" style={{ position: 'absolute', right: 12, top: 12 }}>
                {pos + 1} / {photos.length}
              </span>
            </div>
            <div className="dots mt-12" aria-hidden="true">
              {photos.map((p, i) => (
                <i key={p.photo_id} className={i === pos ? 'on' : ''} />
              ))}
            </div>
          </>
        ) : (
          <Hero src={HERO_IMAGES.memory} ratio="16 / 10" />
        )}
        {m.photos_unavailable ? (
          <div className="mt-12">
            <Banner tone="warn" icon="image" text="사진을 불러오지 못했어요" />
          </div>
        ) : null}
        <div className="headline mt-16">
          <h1>{m.course_name ?? '나들이'}</h1>
          <p>{sub}</p>
        </div>
        {m.summary_line ? (
          <div className="card row-flex" style={{ padding: '16px 18px' }}>
            <span className="ibox primary sm">
              <Icon name="bench" />
            </span>
            <p className="body" style={{ margin: 0 }}>
              {m.summary_line}
            </p>
          </div>
        ) : null}

        {m.leave_memory_prompt ? (
          <div className="card soft mt-16">
            <div className="title-3">이날 후기 · 사진을 남겨 볼까요?</div>
            <p className="body-sm sub" style={{ margin: '4px 0 14px' }}>
              지금 남겨도 같은 나들이에 모여요
            </p>
            <div className="btn-row">
              <Button kind="secondary" icon="edit" to={`${P2.review(outingId)}?from=memory`}>
                후기 남기기
              </Button>
              <Button kind="secondary" icon="camera" to={`${P2.photos(outingId)}?from=memory`}>
                사진 남기기
              </Button>
            </div>
          </div>
        ) : null}

        <SectionTitle>서로에게 쓴 한 줄</SectionTitle>
        <div className="card stack">
          {mine ? (
            <div className="quote primary">
              {mine.message}
              <span className="q-from" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                <span>
                  {me} → {partner}
                </span>
                {mine.rating ? <StarsView n={mine.rating} /> : null}
              </span>
            </div>
          ) : null}
          {theirs ? (
            <div className="quote">
              {theirs.message}
              <span className="q-from" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                <span>
                  {partner} → {me}
                </span>
                {theirs.rating ? <StarsView n={theirs.rating} /> : null}
              </span>
            </div>
          ) : null}
          {!mine && !theirs ? <p className="body sub" style={{ margin: 0 }}>아직 남긴 한 줄이 없어요</p> : null}
        </div>
        {mine ? (
          <div className="mt-12">
            <Button kind="ghost" icon="edit" to={`${P2.review(outingId)}?from=memory`}>
              내 한 줄 고치기
            </Button>
          </div>
        ) : null}

        <SectionTitle>자녀 응원</SectionTitle>
        {m.cheers.visible_cheers.length ? (
          <div className="card stack">
            {m.cheers.visible_cheers.map((c, i) => (
              <div key={i} className="quote rest">
                {c.message}
                <span className="q-from">{c.sender_title}</span>
              </div>
            ))}
          </div>
        ) : null}
        {m.cheers.hidden_cheer_count ? (
          <div className={`list${m.cheers.visible_cheers.length ? ' mt-12' : ''}`}>
            <ListRow
              icon="heart"
              tone="rest"
              title={`응원 ${m.cheers.hidden_cheer_count}개`}
              sub="연결을 수락한 분 화면에서 글을 볼 수 있어요"
            />
          </div>
        ) : null}
        {!m.cheers.visible_cheers.length && !m.cheers.hidden_cheer_count ? (
          <div className="card">
            <p className="body sub" style={{ margin: 0 }}>
              이날 받은 응원이 없어요
            </p>
          </div>
        ) : null}
      </div>
    </div>
  )
}

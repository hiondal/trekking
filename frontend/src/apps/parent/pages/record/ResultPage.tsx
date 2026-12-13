/**
 * 27 나들이 결과. 결과(코스 · 날짜 · 걸은 시간 · 거리)가 먼저, 남기기는 고를 때만.
 * 서버 기록이 저장 중(202)이거나 전파가 없으면 휴대폰 안 기록으로 먼저 보여 줌. 202면 서버 안내 문장을 띠로 보여 줌
 * (한 분만 마쳤으면 '배우자가 마칠 때까지 기다려요'), 두 분 모두 마쳐 200이 오면 결과로 바뀜. 못 잰 값은 '-'.
 * 걷기가 끝나 [뒤로]는 없음. [다 남겼어요] · [나중에 남기기] 모두 30으로
 */
import { useEffect } from 'react'
import { useParams } from 'react-router-dom'
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import ListRow from '@/components/common/ListRow'
import TopBar from '@/components/common/TopBar'
import { Badge, Cta } from '@/components/common/Text'
import { markLocationNoticeSeen } from '@/services/api/outing'
import { dateLong, duration, km } from '../walk/_parts/format'
import { P2 } from '../walk/_parts/paths'
import { useOutingLocal } from '../walk/_parts/walkStore'
import Hero from './_parts/Hero'
import { HERO_IMAGES } from './_parts/images'
import { flushPhotos } from './_parts/photoUpload'
import { useOutingResult, usePartnerTitle } from './_parts/useRecord'

export default function ResultPage() {
  const { outingId = '' } = useParams()
  const result = useOutingResult(outingId)
  const local = useOutingLocal(outingId)
  const partner = usePartnerTitle()
  const r = result.data
  /** 202: 서버 안내 문장(배우자가 마칠 때까지 기다려요 · 기록을 저장하고 있어요) */
  const pending = result.pending

  const finishType = r?.finish_type ?? local.finishType
  const mid = r ? !r.completed_to_end : finishType === 'MIDWAY'
  const course = r?.course_name ?? local.courseName ?? ''
  const date = r?.outing_date ?? local.finishedAt ?? local.startedAt
  const localMinutes =
    local.startedAt && local.finishedAt ? (Date.parse(local.finishedAt) - Date.parse(local.startedAt)) / 60000 : null
  const minutes = r ? r.walked_minutes : localMinutes
  const distance = km(r ? r.distance_meters : local.distanceM > 0 ? local.distanceM : null)
  const notice = r?.location_visible_notice ?? null

  // 걷는 중 · 전파 없을 때 모아 둔 사진이 있으면 이어서 올림
  // 열 때와 전파가 돌아올 때(online) 대기 사진을 올림
  useEffect(() => {
    const flush = () => void flushPhotos(outingId).catch(() => undefined)
    flush()
    window.addEventListener('online', flush)
    return () => window.removeEventListener('online', flush)
  }, [outingId])

  useEffect(() => {
    if (notice) void markLocationNoticeSeen(outingId).catch(() => undefined)
  }, [notice, outingId])

  const done = (
    <Badge tone="primary" icon="check">
      남겼어요
    </Badge>
  )
  const leftAny = local.leftReview || local.leftPhoto

  return (
    <div className="scr" aria-label="나들이 결과">
      <TopBar title="나들이 결과" back={false} />
      <div className="scr-body">
        <Hero src={mid ? HERO_IMAGES.midway : HERO_IMAGES.arrival} ratio="21 / 9" />
        <div className="headline mt-16">
          <h1>{mid ? '여기까지도 좋은 나들이예요' : '오늘 함께 잘 걸었어요'}</h1>
          <p>
            {course}
            {date ? ` · ${dateLong(date)}` : ''}
          </p>
        </div>
        {pending ? (
          <div className="mt-12">
            <Banner tone="info" icon="clock" title={pending.message} text="휴대폰 안 기록으로 먼저 보여 드려요" />
          </div>
        ) : result.isFetching && !r ? (
          <p className="body-sm sub" role="status" style={{ margin: '0 4px' }}>
            기록을 불러오고 있어요. 휴대폰 안 기록으로 먼저 보여 드려요
          </p>
        ) : null}
        <div className="card mt-12" style={{ display: 'grid', gridTemplateColumns: '1fr 1px 1fr', gap: 16, padding: '18px 20px' }}>
          <div className="stat">
            <span className="stat-label">걸은 시간</span>
            <span className="stat-value" style={{ fontSize: 26, whiteSpace: 'nowrap' }}>
              {duration(minutes)}
            </span>
          </div>
          <div style={{ background: 'var(--line)' }} />
          <div className="stat">
            <span className="stat-label">걸은 거리</span>
            <span className="stat-value" style={{ fontSize: 26, whiteSpace: 'nowrap' }}>
              {distance ?? '-'}
              {distance ? <small style={{ fontSize: 20 }}>km</small> : null}
            </span>
          </div>
          {distance == null || minutes == null ? (
            <p className="body-sm sub" style={{ gridColumn: '1 / -1', margin: 0 }}>
              전파가 약해 재지 못한 값은 &apos;-&apos;로 보여 드려요
            </p>
          ) : null}
        </div>
        {mid ? (
          <div className="list mt-12">
            <ListRow
              icon="route"
              tone="primary"
              title="가까운 하산 길 보기"
              sub="가장 가까운 내려가는 길"
              to={`${P2.path(outingId, 'down')}?from=result`}
            />
          </div>
        ) : null}

        <div className="section-title" style={{ margin: '24px 4px 4px' }}>
          오늘을 남겨 볼까요?
        </div>
        <p className="body-sm sub" style={{ margin: '0 4px 12px' }}>
          언제든 추억에서도 남길 수 있어요
        </p>
        <div className="list">
          <ListRow
            icon="edit"
            tone="primary"
            title="후기 남기기"
            sub={local.leftReview ? `${partner}에게 쓴 한 줄 고치기` : `${partner}에게 한 줄`}
            to={P2.review(outingId)}
            right={local.leftReview ? done : undefined}
          />
          <ListRow
            icon="camera"
            tone="primary"
            title="사진 남기기"
            sub={local.leftPhoto ? '사진 더하기' : '두 분 사진을 한곳에'}
            to={P2.photos(outingId)}
            right={local.leftPhoto ? done : undefined}
          />
        </div>
        {notice ? (
          <div className="mt-16">
            <Banner tone="neutral" icon="eye" text={notice} />
          </div>
        ) : null}
      </div>
      <Cta>
        {leftAny ? (
          <>
            <Button to={P2.survey(outingId)}>다 남겼어요</Button>
            <Button kind="ghost" to={P2.survey(outingId)}>
              나중에 남기기
            </Button>
          </>
        ) : (
          <Button kind="secondary" to={P2.survey(outingId)}>
            나중에 남기기
          </Button>
        )}
      </Cta>
    </div>
  )
}

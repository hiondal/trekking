/**
 * 31 남기기 완료. 거리 · 걸음 수로 상을 주는 말 0건.
 * 받은 포인트 줄은 이 나들이에 적립된 후기 · 사진 포인트만 더해 보여 줌(없으면 줄 없음).
 * 아래 단추 둘이 길을 맡아 머리줄에 [뒤로] · [메인] 없음
 */
import { Link, useParams } from 'react-router-dom'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import TopBar from '@/components/common/TopBar'
import { Cta } from '@/components/common/Text'
import type { PointHistoryItem } from '@/services/api/outing'
import { duration } from '../walk/_parts/format'
import { P1, P2 } from '../walk/_parts/paths'
import { useOutingLocal } from '../walk/_parts/walkStore'
import Hero from './_parts/Hero'
import { HERO_IMAGES } from './_parts/images'
import { useOutingPointHistory, useOutingResult } from './_parts/useRecord'

/** 이 화면에서 더하는 포인트 사유(후기 · 사진) */
const LEAVE_REASONS = [
  { reason: 'WALK_REVIEW', label: '후기' },
  { reason: 'PHOTO', label: '사진' },
] as const

export default function LeaveDonePage() {
  const { outingId = '' } = useParams()
  const result = useOutingResult(outingId)
  const local = useOutingLocal(outingId)
  const expected: PointHistoryItem['reason'][] = []
  if (local.leftReview) expected.push('WALK_REVIEW')
  if (local.leftPhoto) expected.push('PHOTO')
  const history = useOutingPointHistory(outingId, expected)
  const r = result.data
  const course = r?.course_name ?? local.courseName ?? ''
  const localMinutes =
    local.startedAt && local.finishedAt ? (Date.parse(local.finishedAt) - Date.parse(local.startedAt)) / 60000 : null
  const minutes = r ? r.walked_minutes : localMinutes

  const items = history.data ?? []
  const totals = LEAVE_REASONS.map(({ reason, label }) => ({
    label,
    points: items.filter((item) => item.reason === reason && item.points > 0).reduce((total, item) => total + item.points, 0),
  })).filter(({ points }) => points > 0)
  const pts = totals.reduce((total, item) => total + item.points, 0)
  const what = totals.map(({ label }) => label).join(' · ')

  return (
    <div className="scr white" aria-label="남기기 완료">
      <TopBar title="" back={false} home={false} white />
      <div className="scr-body">
        <Hero src={HERO_IMAGES.done} ratio="4 / 3" />
        <div className="center" style={{ padding: '28px 8px 0' }}>
          <h1 className="title-1" style={{ margin: 0 }}>
            오늘 이만큼 걸었어요
          </h1>
          <p className="body sub" style={{ margin: '8px 0 0' }}>
            {course}
            {minutes != null ? ` · ${duration(minutes)}` : ''}
          </p>
        </div>
        {pts > 0 ? (
          <div className="card soft row-flex mt-24" style={{ padding: '18px 20px' }}>
            <span className="ibox primary" style={{ background: 'var(--surface)' }}>
              <Icon name="coin" />
            </span>
            <div className="flex1">
              <div className="label sub">받은 포인트 · {what}</div>
              <div className="title-2 t-primary num">+{pts}점</div>
            </div>
            <Link to={P2.points()} className="link-btn">
              이력 <Icon name="chevron" />
            </Link>
          </div>
        ) : null}
      </div>
      <Cta>
        <Button to={P1.main}>메인으로</Button>
        <Button kind="secondary" to={P2.memory(outingId)}>
          추억 보기
        </Button>
      </Cta>
    </div>
  )
}

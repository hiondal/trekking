/** 함께 걷기 시작 화면(16 ~ 19)이 같이 쓰는 부품 · 값 */
import { useMemo, useState } from 'react'
import { CheckItem, Icon, ListRow, type CheckState } from '@/components/common'
import { useCourseView } from '../../course/useCourseView'
import { minutesLabel, measured } from '../../../format'
import { minutesUntil, sunsetFor } from '../../walk/_parts/routeModel'

/** 코스 한 줄(이름 · 거리 · 시간) */
export function CourseRow({ courseId, name }: { courseId: string | undefined; name?: string | null }) {
  const view = useCourseView(courseId)
  const s = view.detail.data?.summary
  const km = s ? measured(s.distance_km, (v) => `${v}km`) : null
  const time = s ? measured(s.expected_walk_minutes, (v) => `예상 ${minutesLabel(v)}`) : null
  const sub = [km, time, view.shelters.length ? `쉼터 ${view.shelters.length}곳` : null].filter(Boolean).join(' · ')
  return (
    <ListRow
      thumbUrl={view.detail.data?.photo_urls?.[0] ?? ''}
      title={view.name ?? name ?? '함께 걸을 길'}
      sub={sub || undefined}
      to={courseId ? `/courses/${encodeURIComponent(courseId)}` : undefined}
    />
  )
}

/** 해 지는 시각 카드. 묶음의 일몰 표를 씀(없으면 안내만) */
export function SunsetCard({ courseId, expectedMinutes }: { courseId: string | undefined; expectedMinutes?: number | null }) {
  const view = useCourseView(courseId)
  const [now] = useState(() => new Date())
  const sunset = useMemo(() => {
    const b = view.stored?.data
    return b ? sunsetFor(b, now) : null
  }, [view.stored, now])
  if (!sunset) {
    return (
      <div className="card tight row-flex">
        <span className="ibox sm warn"><Icon name="sunset" /></span>
        <div className="flex1">
          <div className="label">해 지는 시각을 아직 몰라요</div>
          <div className="body-sm sub">길 정보를 받으면 알려 드려요</div>
        </div>
      </div>
    )
  }
  const left = Math.max(0, Math.round(minutesUntil(sunset, now)))
  const short = expectedMinutes != null && left < expectedMinutes
  return (
    <div className="card tight row-flex" style={{ alignItems: 'flex-start' }}>
      <span className="ibox sm warn"><Icon name="sunset" /></span>
      <div className="flex1">
        <div className="label">오늘 해 지는 시각 {sunset}</div>
        <div className="body-sm sub">
          해 지기까지 {minutesLabel(left)}
          {expectedMinutes != null ? ` · 예상 걷는 시간 ${minutesLabel(expectedMinutes)}` : ''}
        </div>
        {short ? <div className="body-sm t-warn" style={{ fontWeight: 600, marginTop: 4 }}>해 지기 전에 내려오기 어려울 수 있어요</div> : null}
      </div>
    </div>
  )
}

/** 준비 상태 한 줄(나 · 배우자) */
export function WhoRow({ name, state, word }: { name: string; state: CheckState; word: string }) {
  const cls = state === 'ok' ? 't-primary' : state === 'wait' ? 'sub' : 't-warn'
  return <CheckItem state={state} title={name} right={<span className={`label ${cls}`}>{word}</span>} />
}

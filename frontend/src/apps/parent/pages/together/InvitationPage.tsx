import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { Banner, Button, Cta, Headline, Icon, LoadError, Loading, ResultBlock, Screen, ScreenBody, TopBar } from '@/components/common'
import { usePendingInvitations } from '@/hooks/useOutingStart'
import { errorMessage } from '@/services/api'
import { P1 } from '../../paths'
import { useCourseView } from '../course/useCourseView'
import { measured, minutesLabel, timeLabel } from '../../format'
import { SunsetCard } from './_parts/TogetherParts'

/** 17 함께 걷기 참여 요청(받은 분). 알림을 놓쳐도 앱을 열면 메인보다 먼저 이 화면이 보임 */
export default function InvitationPage() {
  const { outingId = '' } = useParams()
  const navigate = useNavigate()
  const missed = !!(useLocation().state as { missed?: boolean } | null)?.missed
  const list = usePendingInvitations()
  const inv = list.data?.invitations.find((i) => i.outing_id === outingId)
  const view = useCourseView(inv?.course_id)
  const bar = <TopBar title="함께 걷기 요청" back={P1.main} />

  if (list.isPending) return <Screen>{bar}<Loading /></Screen>
  if (list.isError) return <Screen>{bar}<LoadError message={errorMessage(list.error)} onRetry={() => list.refetch()} /></Screen>
  if (!inv) {
    return (
      <Screen>
        {bar}
        <ScreenBody>
          <ResultBlock icon="info" title="기다리는 요청이 없어요" text="이미 참여했거나 요청이 끝났어요" />
        </ScreenBody>
        <Cta><Button onClick={() => navigate(P1.main)}>메인으로</Button></Cta>
      </Screen>
    )
  }
  const s = view.detail.data?.summary
  const km = s ? measured(s.distance_km, (v) => `${v}km`) : null
  const time = s ? measured(s.expected_walk_minutes, (v) => `예상 ${minutesLabel(v)}`) : null
  const expected = s?.expected_walk_minutes.verification_status === 'CONFIRMED' ? s.expected_walk_minutes.value : null
  return (
    <Screen>
      {bar}
      <ScreenBody>
        {missed ? (
          <div style={{ marginBottom: 12 }}>
            <Banner tone="info" icon="bell" title="기다리는 요청이 있어요" text={`${timeLabel(inv.requested_at)}에 온 요청이에요`} />
          </div>
        ) : null}
        <Headline title="같은 길을 함께 걸어요" text="배우자가 보냈어요" />
        <article className="hero-card mt-16" style={{ cursor: 'default' }}>
          <div className="hero-img" style={view.detail.data?.photo_urls?.[0] ? { backgroundImage: `url("${view.detail.data.photo_urls[0]}")` } : undefined}>
            {view.shelters.length ? <span className="badge white"><Icon name="bench" />쉼터 {view.shelters.length}곳</span> : null}
          </div>
          <div className="hero-body">
            <h2 className="card-title">{view.name ?? inv.course_name ?? '함께 걸을 길'}</h2>
            <div className="card-meta">
              {km ? <span><Icon name="route" />{km}</span> : null}
              {time ? <span><Icon name="clock" />{time}</span> : null}
            </div>
            {s?.reason_sentence ? <p className="card-text">{s.reason_sentence}</p> : null}
          </div>
        </article>
        <div className="mt-12"><SunsetCard courseId={inv.course_id} expectedMinutes={expected} /></div>
      </ScreenBody>
      <Cta>
        <Button onClick={() => navigate(P1.locationConsent(outingId))}>참여할게요</Button>
        <Button kind="secondary" to={P1.course(inv.course_id)}>코스 자세히 보기</Button>
      </Cta>
    </Screen>
  )
}

import { useEffect, type ReactNode } from 'react'
import { Link, Outlet, useNavigate } from 'react-router-dom'
import { Badge, Banner, Button, Icon, ListRow, Screen, SectionTitle } from '@/components/common'
import { useMainRecommendations, useSavedCourses } from '@/hooks/useCourse'
import { useConnectionRequests } from '@/hooks/useMember'
import { useMemorySummary, usePendingInvitations } from '@/hooks/useOutingStart'
import { errorMessage } from '@/services/api'
import type { RecommendationCard, SavedCourseItem, WeatherNotice } from '@/services/api/course'
import { useUiStore } from '@/store'
import { WEATHER_LABEL, dateLabel, isoDate, josa, parseDate, timeLabel } from '../../format'
import { P1 } from '../../paths'

function Hero({ to, photo, badge, title, text, meta }: { to: string; photo?: string | null; badge?: ReactNode; title: string; text: string; meta?: ReactNode }) {
  return (
    <Link className="hero-card" to={to} style={{ display: 'block', color: 'inherit' }}>
      <div className="hero-img" style={photo ? { backgroundImage: `url("${photo}")` } : undefined}>
        {badge}
      </div>
      <div className="hero-body">
        <h2 className="card-title" style={{ fontSize: 28 }}>
          {title}
        </h2>
        <p className="card-text">{text}</p>
        {meta ? <div className="card-meta">{meta}</div> : null}
      </div>
    </Link>
  )
}

function WeatherLine({ weather }: { weather: WeatherNotice | null | undefined }) {
  if (!weather || weather.has_severe_warning) return null
  if (weather.weather_status === 'UNAVAILABLE' || weather.weather_status === 'EXPIRED' || !weather.weather_band) {
    return <Banner tone="warn" icon="alert" text={weather.message ?? '오늘 날씨를 확인하지 못했어요. 출발 전에 기상청에서 확인해 주세요'} />
  }
  const parts = [WEATHER_LABEL[weather.weather_band]]
  if (weather.base_time) parts.push(`${timeLabel(weather.base_time)} 기준`)
  return (
    <div className="row-flex sub" style={{ padding: '0 4px', font: '500 18px/1.4 var(--font-sans)' }}>
      <Icon name="sun" />
      <span>{parts.join(' · ')}</span>
    </div>
  )
}

/** 오늘 이후로 날짜를 정한 담은 길 중 가장 가까운 것 */
function upcoming(items: SavedCourseItem[]): SavedCourseItem | null {
  const today = isoDate(new Date())
  return (
    items
      .filter((s) => s.planned_date && s.planned_date >= today)
      .sort((a, b) => (a.planned_date ?? '').localeCompare(b.planned_date ?? ''))[0] ?? null
  )
}

/**
 * 07 메인. 누를 곳은 지역 · 내 정보 · (요청 띠) · 큰 카드 4개 이하.
 * 추천은 3초 안에 못 받으면 안내로 바꾸고, 담은 길 · 지난 나들이는 따로 불러 먼저 보임
 */
export default function MainPage() {
  const navigate = useNavigate()
  const rec = useMainRecommendations()
  const saved = useSavedCourses()
  const memory = useMemorySummary()
  const requests = useConnectionRequests()
  const invitations = usePendingInvitations()
  const shown = useUiStore((s) => s.shownInvitations)
  const markShown = useUiStore((s) => s.markInvitationShown)

  // 기다리는 함께 걷기 요청이 있으면 메인보다 먼저 17을 보여 줌(알림을 놓친 경우). 요청마다 한 번만
  const pending = invitations.data?.invitations.find((i) => !shown.includes(i.outing_id))
  useEffect(() => {
    if (!pending) return
    markShown(pending.outing_id)
    navigate(P1.invitation(pending.outing_id), { state: { missed: true } })
  }, [pending, markShown, navigate])

  const r = rec.data
  const weather = r?.weather
  const severeWeather = weather?.has_severe_warning
  const request = requests.data?.requests[0]
  const savedItems = saved.data?.items ?? []
  const next = upcoming(savedItems)
  const restSaved = savedItems.filter((s) => s !== next)
  const lastOuting = memory.data?.outings[0]
  const cards: RecommendationCard[] = r?.status === 'RECOMMENDED' ? [...r.cards].sort((a, b) => a.rank - b.rank) : []
  const [top, ...others] = cards

  const regionLabel = r?.region_name ?? (r?.status === 'REGION_REQUIRED' ? '지역 고르기' : '내 지역')

  let recBlock: ReactNode
  if (rec.isPending) {
    recBlock = (
      <div className="card center" style={{ padding: '32px 20px' }} aria-busy="true">
        <p className="card-text" role="status">
          두 분께 맞는 길을 고르고 있어요
        </p>
      </div>
    )
  } else if (rec.isError) {
    recBlock = (
      <div className="card" style={{ padding: 20 }}>
        <div className="title-3">지금은 길 추천을 불러오지 못했어요</div>
        <p className="card-text">{errorMessage(rec.error, '응답이 늦어요. 잠시 뒤 다시 불러와 주세요')}</p>
        <div className="mt-16">
          <Button kind="secondary" icon="refresh" onClick={() => rec.refetch()}>
            다시 불러오기
          </Button>
        </div>
      </div>
    )
  } else if (r?.status === 'REGION_REQUIRED') {
    recBlock = (
      <div className="card center" style={{ padding: '32px 20px' }}>
        <span className="ibox lg primary" style={{ margin: '0 auto 16px' }}>
          <Icon name="pin" />
        </span>
        <div className="title-2">어느 쪽에서 걸을까요?</div>
        <p className="card-text">{r.message ?? '지역을 고르면 두 분께 맞는 길을 골라 드려요'}</p>
        <div className="mt-24">
          <Button to={P1.region}>지역 고르기</Button>
        </div>
      </div>
    )
  } else if (r?.status === 'NO_MATCHING_COURSE' || !top) {
    recBlock = (
      <div className="card" style={{ padding: 20 }}>
        <div className="title-3">지금 맞는 길이 없어요</div>
        <p className="card-text">{r?.message ?? '다른 지역을 골라 보시겠어요?'}</p>
        <div className="mt-16">
          <Button kind="secondary" to={P1.region}>
            지역 바꾸기
          </Button>
        </div>
      </div>
    )
  } else {
    recBlock = (
      <Hero
        to={P1.course(top.course_id)}
        photo={top.photo_url}
        title={top.course_name}
        text={top.reason_sentence}
        meta={
          <span>
            <Icon name="thumb" />
            좋았어요 {top.like_count}
          </span>
        }
      />
    )
  }

  return (
    <Screen>
      <header className="topbar" style={{ padding: '8px 12px 4px' }}>
        <Link className="tb-btn" to={P1.region} style={{ font: '700 24px/1.2 var(--font-sans)', gap: 2 }} aria-label={`지역: ${regionLabel}. 바꾸기`}>
          {regionLabel}
          <Icon name="chevronDown" />
        </Link>
        <div className="spacer" />
        <Link className="tb-btn" to={P1.me}>
          <Icon name="user" />
          <span>내 정보</span>
        </Link>
      </header>
      <div className="scr-body">
        <h1 className="sr-only">메인</h1>
        <div className="stack">
          <WeatherLine weather={weather} />
          {severeWeather ? (
            <div className="card rest" style={{ padding: 22 }} role="alert">
              <div className="row-flex" style={{ alignItems: 'flex-start' }}>
                <span className="ibox rest">
                  <Icon name="sun" />
                </span>
                <div>
                  <div className="title-3">오늘은 쉬어 가요</div>
                  <p className="card-text" style={{ color: 'var(--rest-ink)' }}>
                    {weather.message ?? '오늘은 그늘에서 쉬고, 걷기는 다음에 해요.'}
                  </p>
                </div>
              </div>
            </div>
          ) : null}
          {request ? (
            <Banner
              tone="info"
              icon="users"
              title={`${josa(request.child_appellation, '이', '가')} 연결을 요청했어요`}
              text="눌러서 확인해 주세요"
              onClick={() => navigate(P1.connection(request.request_id))}
            />
          ) : null}
          {r?.is_default_recommendation && r.status === 'RECOMMENDED' ? (
            <Banner tone="neutral" icon="info" text={r.message ?? '지금은 기본 추천이에요. 잠시 뒤 두 분께 맞춘 길로 바뀌어요'} />
          ) : null}
        </div>

        {next ? (
          <>
            <SectionTitle>다가오는 나들이</SectionTitle>
            <Hero
              to={P1.course(next.course_id)}
              photo={next.photo_url}
              badge={
                <Badge tone="solid" icon="calendar">
                  {dateLabel(next.planned_date ?? '')}
                </Badge>
              }
              title={next.course_name}
              text="담아 둔 길이에요. 출발 전에 길 정보를 받아 두세요"
              meta={
                next.control_alert.has_alert ? (
                  <span className="t-warn">
                    <Icon name="alert" />
                    통제 정보가 바뀌었어요
                  </span>
                ) : null
              }
            />
          </>
        ) : null}

        <SectionTitle>{severeWeather ? '특보가 지나면 가 볼 길' : '오늘 걷기 좋은 길'}</SectionTitle>
        {recBlock}

        <SectionTitle>지난 나들이</SectionTitle>
        {memory.isPending ? null : lastOuting ? (
          <div className="list">
            <ListRow
              thumbUrl={lastOuting.cover_photo_url ?? null}
              title={lastOuting.course_name ?? '함께 걸은 길'}
              sub={`${dateLabel(lastOuting.outing_date, false)} · 함께 걸은 날`}
              to={P1.memory(lastOuting.outing_id)}
            />
          </div>
        ) : memory.isError ? (
          <p className="body-sm sub" style={{ padding: '0 4px' }}>
            {errorMessage(memory.error)}
          </p>
        ) : (
          <div className="card flat" style={{ padding: 20 }}>
            <div className="title-3">아직 함께 걸은 날이 없어요</div>
            <p className="card-text">
              {severeWeather ? '특보가 지난 뒤 첫 나들이로 갈 길을 골라 보세요' : '첫 나들이를 골라 볼까요? 위의 길이 두 분께 맞는 길이에요'}
            </p>
          </div>
        )}

        {restSaved.length > 0 ? (
          <>
            <SectionTitle>다음에 갈 길</SectionTitle>
            <div className="list">
              {restSaved.map((s) => (
                <ListRow
                  key={s.course_id}
                  thumbUrl={s.photo_url ?? null}
                  title={s.course_name}
                  sub={
                    s.control_alert.has_alert
                      ? '통제 정보가 바뀌었어요'
                      : s.planned_date && parseDate(s.planned_date)
                        ? dateLabel(s.planned_date)
                        : '날짜는 나중에 정해요'
                  }
                  to={P1.course(s.course_id)}
                />
              ))}
            </div>
          </>
        ) : null}

        {others.length > 0 ? (
          <>
            <SectionTitle>{severeWeather ? '특보가 지나면 가 볼 다른 길' : '다른 추천 길'}</SectionTitle>
            <div className="list">
              {others.slice(0, 2).map((c) => (
                <ListRow
                  key={c.course_id}
                  thumbUrl={c.photo_url ?? null}
                  title={c.course_name}
                  sub={c.distinguishing_name ?? `좋았어요 ${c.like_count}`}
                  to={P1.course(c.course_id)}
                />
              ))}
            </div>
          </>
        ) : null}

        {memory.data ? (
          <div className="list mt-24">
            <ListRow icon="coin" tone="primary" title={`포인트 ${memory.data.total_points.toLocaleString()}점`} sub="쉼을 잘 지킨 날 쌓여요" to={P1.points} />
          </div>
        ) : null}
      </div>
      <Outlet context={{ regionCode: r?.region_code ?? null }} />
    </Screen>
  )
}

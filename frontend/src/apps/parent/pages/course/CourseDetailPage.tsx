import { Outlet, useNavigate, useParams } from 'react-router-dom'
import {
  Badge,
  Button,
  Cta,
  Dialog,
  ErrorLine,
  Icon,
  KeyValue,
  ListRow,
  LoadError,
  Loading,
  Screen,
  ScreenBody,
  SectionTitle,
  SimpleMap,
  Stat,
  TopBar,
} from '@/components/common'
import { SHELTER_META } from '@/components/common/shelterMeta'
import { useMainRecommendations, usePassInterest } from '@/hooks/useCourse'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import { SLOPE_LABEL, dateLabel, measured, minutesLabel } from '../../format'
import { P1 } from '../../paths'
import { useStartTogether } from '../together/useStartTogether'
import { Attribution, ControlBlock } from './CourseParts'
import { useCourseView } from './useCourseView'

/** 11 코스 상세. 숫자는 운영자가 현장에서 확인한 값만, 확인 안 된 값은 '미확인' */
export default function CourseDetailPage() {
  const { courseId = '' } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const v = useCourseView(courseId)
  const rec = useMainRecommendations()
  const interest = usePassInterest()
  const together = useStartTogether(courseId)
  const d = v.detail.data

  if (v.loading) {
    return (
      <Screen>
        <TopBar title="코스" />
        <Loading />
      </Screen>
    )
  }
  if (v.unavailable || !v.name) {
    return (
      <Screen>
        <TopBar title="코스" />
        <LoadError message={errorMessage(v.detail.error)} onRetry={() => v.detail.refetch()} />
      </Screen>
    )
  }

  const s = d?.summary
  const toilets = s?.confirmed_facts.toilet_count ?? v.shelters.filter((x) => x.shelter_type === 'TOILET').length
  const closed = v.control?.control_status === 'CONTROLLED'
  const weather = rec.data?.weather
  const feature = d?.pass_feature_guide.features[0]

  return (
    <Screen>
      <TopBar title={v.name} />
      <ScreenBody>
        <div className="map-card">
          <SimpleMap route={v.route} markers={v.markers} label={`${v.name} 그림 지도`} />
        </div>
        <div className="mt-16" style={{ padding: '0 4px' }}>
          <h1 className="title-1" style={{ margin: 0 }}>
            {v.name}
          </h1>
          {d?.distinguishing_name ? (
            <p className="body-sm sub" style={{ margin: '4px 0 0' }}>
              {d.distinguishing_name}
            </p>
          ) : null}
        </div>
        {s ? (
          <>
            <div className="stat-grid mt-16">
              <Stat label="거리" value={measured(s.distance_km, (n) => n.toFixed(1))} unit={s.distance_km.verification_status === 'CONFIRMED' ? 'km' : undefined} />
              <Stat label="예상 시간" value={measured(s.expected_walk_minutes, minutesLabel)} />
            </div>
            <p className="body-sm sub" style={{ margin: '8px 4px 0' }}>
              쉬는 시간을 넣은 두 분 걸음 기준이에요
            </p>
            <div className="chips mt-12">
              <Badge icon="mountain">{SLOPE_LABEL.ascent[s.ascent_level]}</Badge>
              <Badge icon="stairs">{SLOPE_LABEL.stair[s.stair_level]}</Badge>
              <Badge tone="toilet" icon="toilet">
                화장실 {toilets}곳
              </Badge>
            </div>

            <SectionTitle>왜 이 길이에요?</SectionTitle>
            <div className="card">
              <p className="body" style={{ margin: 0 }}>
                {s.reason_sentence}
              </p>
              <details className="mt-12">
                <summary className="link-btn" style={{ listStyle: 'none', cursor: 'pointer' }}>
                  확인한 숫자 보기 <Icon name="chevronDown" />
                </summary>
                <div className="mt-8">
                  <KeyValue
                    pairs={[
                      ['쉼터 사이 가장 긴 시간', measured(s.confirmed_facts.max_shelter_interval_minutes, (n) => `${n}분`)],
                      ['쉼터 사이 보통 시간', measured(s.confirmed_facts.average_shelter_interval_minutes, (n) => `${n}분`)],
                      [
                        '화장실',
                        `${toilets}곳${s.confirmed_facts.last_checked_date ? ` · ${dateLabel(s.confirmed_facts.last_checked_date, false)} 확인` : ''}`,
                      ],
                    ]}
                  />
                </div>
              </details>
            </div>
          </>
        ) : (
          <p className="body-sm sub mt-12" style={{ padding: '0 4px' }}>
            전파가 약해 받아 둔 길 정보로 보여 드려요
          </p>
        )}

        <SectionTitle
          more={
            <button type="button" className="more" onClick={() => navigate(P1.shelters(courseId))}>
              목록 보기
              <Icon name="chevron" />
            </button>
          }
        >
          쉼터 {v.shelters.length}곳
        </SectionTitle>
        <div className="card">
          <div className="stops">
            {v.shelters.slice(0, 4).map((x, i) => {
              const m = SHELTER_META[x.shelter_type]
              return (
                <div className="stop" key={x.shelter_id}>
                  <div className="s-rail">
                    <span className={`ibox sm ${m.tone}`}>
                      <Icon name={m.icon} />
                    </span>
                  </div>
                  <div className="s-body">
                    <div className="s-time">
                      {i === 0 ? '첫 쉼터' : `${i + 1}번째 쉼터`} · {m.label}
                    </div>
                    <div className="s-name">{x.name}</div>
                    {x.is_off_course && x.access_walk_minutes != null ? <div className="s-sub">길에서 {x.access_walk_minutes}분 들어가요</div> : null}
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {v.control ? (
          <>
            <SectionTitle>출입 통제</SectionTitle>
            <ControlBlock control={v.control} />
          </>
        ) : null}

        <div className="list mt-16">
          <ListRow icon="bookmark" tone="primary" title="다음에 갈 길로 담기" to={P1.save(courseId)} />
          <ListRow icon="download" tone="primary" title="길 정보 받기" sub="산에서 전파가 없을 때 대비해요" to={P1.download(courseId)} />
        </div>

        {d && feature ? (
          <div className="card flat mt-16 row-flex">
            <div className="flex1">
              <div className="label">{d.pass_feature_guide.message}</div>
              <div className="body-sm sub">지금은 모두 무료예요</div>
            </div>
            <button
              type="button"
              className="btn btn-tonal"
              style={{ minHeight: 48, padding: '0 14px', fontSize: 18 }}
              disabled={interest.isSuccess || interest.isPending}
              onClick={() =>
                interest.mutate(feature.feature_code, {
                  onSuccess: () => toast('지금은 모두 무료예요. 준비되면 알려 드릴게요'),
                  onError: (e) => toast(errorMessage(e), 'alert'),
                })
              }
            >
              {interest.isSuccess ? (
                <>
                  <Icon name="check" />
                  관심 남김
                </>
              ) : (
                '관심 있어요'
              )}
            </button>
          </div>
        ) : null}
        <Attribution items={v.attributions} />
      </ScreenBody>
      <Cta>
        {weather?.has_severe_warning && !closed ? (
          <div className="banner rest" style={{ padding: '12px 16px' }}>
            <Icon name="sun" />
            <div className="b-main">
              <b>오늘은 쉬어 가요</b>
              {weather.message ? ` · ${weather.message}` : ''}
            </div>
          </div>
        ) : null}
        {together.error ? <ErrorLine>{together.error}</ErrorLine> : null}
        {closed ? (
          <Button to={P1.main}>다른 길 보기</Button>
        ) : (
          <Button icon="walk" onClick={together.start} loading={together.pending}>
            함께 걷기 시작
          </Button>
        )}
      </Cta>
      {together.warning ? (
        <Dialog onClose={together.dismissWarning} labelledBy="warn-title">
          <h2 id="warn-title">오늘은 쉬어 가요</h2>
          <p>{together.warning}</p>
          <div className="stack">
            <Button icon="calendar" onClick={() => { together.dismissWarning(); navigate(P1.save(courseId)) }}>
              다른 날 갈래요
            </Button>
            <Button kind="secondary" onClick={together.startAnyway} loading={together.pending}>
              그래도 시작
            </Button>
          </div>
        </Dialog>
      ) : null}
      <Outlet />
    </Screen>
  )
}

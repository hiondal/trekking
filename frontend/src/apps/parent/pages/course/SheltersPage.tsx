import { Link, useParams } from 'react-router-dom'
import { Badge, Banner, Headline, Icon, LoadError, Loading, Screen, ScreenBody, TopBar } from '@/components/common'
import { SHELTER_META } from '@/components/common/shelterMeta'
import { errorMessage } from '@/services/api'
import { P1 } from '../../paths'
import { ShelterStatusLine } from './shelterStatus'
import { shelterState } from './shelterState'
import { useCourseView } from './useCourseView'

/** 12 쉼터 목록: 걷는 순서, 아이콘 모양 + 글자로 종류 구분, 모든 줄에 확인 날짜 */
export default function SheltersPage() {
  const { courseId = '' } = useParams()
  const v = useCourseView(courseId)
  const bar = <TopBar title="쉼터 목록" />
  if (v.loading) {
    return (
      <Screen>
        {bar}
        <Loading />
      </Screen>
    )
  }
  if (v.unavailable) {
    return (
      <Screen>
        {bar}
        <LoadError message={errorMessage(v.detail.error)} onRetry={() => v.detail.refetch()} />
      </Screen>
    )
  }
  const states = v.shelters.map(shelterState)
  const rest = v.shelters.filter((s) => s.shelter_type !== 'TOILET').length
  const toilets = v.shelters.length - rest
  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Headline title={v.name ?? ''} text="출발점에서 걷는 순서예요" />
        <div className="chips mt-12">
          <Badge tone="rest" icon="bench">
            쉼터 {rest}곳
          </Badge>
          <Badge tone="toilet" icon="toilet">
            화장실 {toilets}곳
          </Badge>
        </div>
        {states.includes('checking') ? (
          <div className="mt-16">
            <Banner tone="warn" icon="refresh" text="확인한 지 6개월이 지난 곳은 쉬엄쉬엄이 다시 확인하고 있어요" />
          </div>
        ) : null}
        {states.includes('unknown') ? (
          <div className="mt-16">
            <Banner tone="neutral" icon="help" text="'미확인'은 아직 현장에서 보지 못한 곳이에요. 다른 쉼터를 먼저 생각해 두세요" />
          </div>
        ) : null}
        <div className="list mt-16">
          {v.shelters.map((s, i) => {
            const m = SHELTER_META[s.shelter_type]
            const where = s.is_off_course && s.access_walk_minutes != null ? `길에서 ${s.access_walk_minutes}분 들어가요` : '길 위에 있어요'
            return (
              <Link key={s.shelter_id} className="row" to={P1.shelter(courseId, s.shelter_id)} style={{ alignItems: 'flex-start' }}>
                <span className={`ibox ${m.tone}`}>
                  <Icon name={m.icon} />
                </span>
                <span className="row-main">
                  <span className="row-title" style={{ display: 'block' }}>
                    {i + 1}. {s.name}
                  </span>
                  <span className="row-sub" style={{ display: 'block' }}>
                    {m.label} · {where}
                  </span>
                  <span className="row-sub" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 6 }}>
                    <ShelterStatusLine s={s} />
                  </span>
                </span>
                <Icon name="chevron" className="chev" />
              </Link>
            )
          })}
        </div>
        <p className="body-sm muted mt-16" style={{ padding: '0 4px' }}>
          확인 날짜는 쉬엄쉬엄이 현장에서 직접 본 날이에요. 6개월이 지나면 다시 확인해요.
        </p>
      </ScreenBody>
    </Screen>
  )
}

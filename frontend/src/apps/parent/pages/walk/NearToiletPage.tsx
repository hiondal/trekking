/**
 * 23 가까운 쉼터 · 화장실 길. 요청한 분 휴대폰에만 보이고 어디에도 남지 않음(서버 호출 0).
 * 이용할 수 있는 곳 가운데 가장 가까운 곳 먼저, 잠김 · 이용 불가는 빼고 미확인은 '? 미확인'으로 아래에.
 * 걸리는 시간 = 코스 묶음 표준시간 + 접근로 시간(휴대폰 안 계산). 큰 단추 넷은 이 화면에 없음
 */
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import ListRow from '@/components/common/ListRow'
import { Badge, Headline, SectionTitle } from '@/components/common/Text'
import { dateShort } from './_parts/format'
import { P2 } from './_parts/paths'
import { minutesToShelter, type PlacedShelter } from './_parts/routeModel'
import { useWalkData } from './_parts/useWalkData'
import { useWalkEngine } from './_parts/useWalkEngine'
import { WalkTopBar } from './_parts/WalkParts'

/** 걸어서 갈 시간으로 좁혀 보기(분) — 화면 고르기 칸 */
const RANGE_CHOICES = [20, 40, 60] as const

function checkedText(s: PlacedShelter): string {
  if (s.shelter.check_status === 'RECHECKING') return '다시 확인 중'
  return s.shelter.last_checked_date ? `${dateShort(s.shelter.last_checked_date)} 확인` : '확인 날짜 없음'
}

export default function NearToiletPage() {
  const { outingId = '' } = useParams()
  const data = useWalkData(outingId)
  useWalkEngine(outingId, data)
  const { model, me } = data
  const [range, setRange] = useState<number | null>(null)
  const [open, setOpen] = useState(false)

  const toilets = (model?.shelters ?? []).filter(
    (s) => s.shelter.shelter_type === 'TOILET' && s.shelter.availability !== 'UNAVAILABLE',
  )
  const withTime = me && model ? toilets.map((s) => ({ s, min: Math.round(minutesToShelter(model, me, s)) })) : []
  const usable = withTime.filter((x) => x.s.shelter.availability === 'AVAILABLE').sort((a, b) => a.min - b.min)
  const unknown = withTime.filter((x) => x.s.shelter.availability === 'UNCONFIRMED').sort((a, b) => a.min - b.min)
  const best = usable[0] ?? null
  const others = [...usable.slice(1), ...unknown].filter((x) => range == null || x.min <= range)

  const courseToilets = (
    <div className="list">
      {toilets.length ? (
        toilets.map((s) => (
          <ListRow
            key={s.shelter.shelter_id}
            icon="toilet"
            tone="toilet"
            title={s.shelter.name}
            sub={s.shelter.availability === 'UNCONFIRMED' ? '? 미확인 · 이용 여부를 아직 몰라요' : checkedText(s)}
          />
        ))
      ) : (
        <ListRow title="이 코스에 확인된 화장실이 없어요" />
      )}
    </div>
  )

  let body
  if (!model) {
    body = (
      <Banner tone="warn" icon="download" title="이 길 정보를 아직 받지 않았어요" text="전파가 있을 때 받으면 화장실 길을 알려 드려요" />
    )
  } else if (!me) {
    body = (
      <>
        <Banner tone="info" icon="locate" title="화장실 길은 위치 동의 뒤에 볼 수 있어요" text="코스에 있는 화장실은 지금도 볼 수 있어요" />
        <SectionTitle>이 코스의 화장실</SectionTitle>
        {courseToilets}
      </>
    )
  } else if (!best) {
    body = (
      <>
        <Banner tone="warn" icon="alert" title="가까이에 확인된 화장실이 없어요" text="코스에 있는 화장실을 알려 드려요" />
        <SectionTitle>이 코스의 화장실</SectionTitle>
        {courseToilets}
      </>
    )
  } else {
    body = (
      <>
        <div className="section-title" style={{ marginTop: 12 }}>
          가장 가까운 곳
        </div>
        <div className="card">
          <div className="row-flex">
            <span className="ibox toilet lg">
              <Icon name="toilet" />
            </span>
            <div className="flex1">
              <h2 className="title-1" style={{ margin: 0 }}>
                {best.s.shelter.name}
              </h2>
              <div className="body sub">
                지금 걸음으로{' '}
                <b className="t-toilet num" style={{ fontSize: 26 }}>
                  {best.min}분
                </b>
              </div>
            </div>
          </div>
          <div className="chips mt-16">
            <Badge tone="primary" icon="check">
              {checkedText(best.s)}
            </Badge>
          </div>
          <div className="mt-16">
            <Button icon="route" to={P2.path(outingId, 'shelter', best.s.shelter.shelter_id)}>
              길 보기
            </Button>
          </div>
        </div>
        <div className="mt-16">
          <button
            type="button"
            className="link-btn"
            style={{ padding: '0 4px' }}
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
          >
            다른 곳도 볼래요 <Icon name="chevronDown" />
          </button>
          {open ? (
            <>
              <div className="list mt-8">
                {others.length ? (
                  others.map((x) => (
                    <ListRow
                      key={x.s.shelter.shelter_id}
                      icon="toilet"
                      tone={x.s.shelter.availability === 'AVAILABLE' ? 'toilet' : ''}
                      title={x.s.shelter.name}
                      sub={x.s.shelter.availability === 'AVAILABLE' ? checkedText(x.s) : '? 미확인 · 이용 여부를 아직 몰라요'}
                      right={<span className="num">{x.min}분</span>}
                      to={P2.path(outingId, 'shelter', x.s.shelter.shelter_id)}
                    />
                  ))
                ) : (
                  <ListRow title={range ? `${range}분 안에는 다른 곳이 없어요` : '다른 곳이 없어요'} />
                )}
              </div>
              <div className="body-sm sub mt-16" style={{ padding: '0 4px' }}>
                걸어서 갈 시간으로 좁혀 보기
              </div>
              <div className="chips mt-8">
                {RANGE_CHOICES.map((m) => (
                  <button
                    key={m}
                    type="button"
                    className={`chip${range === m ? ' on' : ''}`}
                    aria-pressed={range === m}
                    onClick={() => setRange(range === m ? null : m)}
                  >
                    {m}분 안
                  </button>
                ))}
              </div>
            </>
          ) : null}
        </div>
      </>
    )
  }

  return (
    <div className="scr" aria-label="가까운 쉼터 · 화장실 길">
      <WalkTopBar outingId={outingId} />
      <div className="scr-body">
        <Headline title="가까운 쉼터 · 화장실 길" />
        <div className="mt-16">{body}</div>
        <p className="legal-line mt-24">
          <Icon name="lock" />
          <span>이 안내는 이 휴대폰에만 보이고 어디에도 남지 않아요</span>
        </p>
      </div>
    </div>
  )
}

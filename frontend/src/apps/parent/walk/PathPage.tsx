/**
 * 24 걷는 길 보기. 운영자가 현장에서 확인한 길(코스 선 · 접근로)과 내가 지나온 길만 점선으로 그림.
 * 확인 안 된 곳은 "경로를 확인할 수 없어요"(직선 화살표 · 직선길 0건). 길 안내 글은 운영자가 넣은 곳만.
 *  - shelter: 쉼터 · 화장실 가는 길(?to=쉼터 번호)
 *  - down: 가장 가까운 코스 끝으로 내려가는 길(하산 안내, 마친 뒤 결과 화면에서도 ?from=result)
 *  - back: 코스로 돌아가는 길 = 길을 벗어난 뒤 지나온 길을 거꾸로
 */
import { useEffect } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import ListRow from '@/components/common/ListRow'
import { Cta, Headline, SectionTitle } from '@/components/common/Text'
import { dateShort, duration } from './_parts/format'
import type { LatLng } from './_parts/geo'
import { P2, type PathKind } from './_parts/paths'
import { minutesToShelter, minutesUntil, pathDown, pathToShelter, sunsetFor } from './_parts/routeModel'
import { useWalkData } from './_parts/useWalkData'
import { useWalkEngine } from './_parts/useWalkEngine'
import WalkMap, { SHELTER_MARKER, type MapExtra, type MapMarker } from './_parts/WalkMap'
import { SunLine, WalkTopBar } from './_parts/WalkParts'
import { useWalkStore } from './_parts/walkStore'

const LINE_COLOR = { toilet: 'var(--toilet)', exit: 'var(--map-exit)', back: 'var(--ink-sub)' }

export default function PathPage() {
  const { outingId = '', kind = 'shelter' } = useParams() as { outingId?: string; kind?: PathKind }
  const [sp] = useSearchParams()
  const target = sp.get('to')
  const fromResult = sp.get('from') === 'result'
  const navigate = useNavigate()
  const data = useWalkData(outingId)
  useWalkEngine(outingId, data)
  const offTrack = useWalkStore((s) => s.offTrack)
  const { model, me, fix } = data

  // 마친 뒤(위치 수집 멈춤)에는 이 화면을 볼 때만 한 번 위치를 읽음(보내지 않고 남기지 않음)
  useEffect(() => {
    if (!fromResult || fix || !('geolocation' in navigator)) return
    navigator.geolocation.getCurrentPosition(
      (p) =>
        useWalkStore.getState().set({
          fix: { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy, at: p.timestamp },
        }),
      () => undefined,
      { enableHighAccuracy: true, timeout: 20_000, maximumAge: 60_000 },
    )
  }, [fromResult, fix])

  const back = fromResult ? (
    <button type="button" className="tb-btn" onClick={() => navigate(P2.result(outingId))} aria-label="나들이 결과로">
      <Icon name="back" />
      <span aria-hidden="true">나들이 결과로</span>
    </button>
  ) : undefined
  const cta = fromResult ? (
    <Button to={P2.result(outingId)}>나들이 결과로 돌아가기</Button>
  ) : (
    <Button to={P2.walk(outingId)}>걷는 화면으로 돌아가기</Button>
  )
  const courseToilets = model ? (
    <div className="list">
      {model.shelters
        .filter((s) => s.shelter.shelter_type === 'TOILET' && s.shelter.availability === 'AVAILABLE' && !s.shelter.is_off_course)
        .map((s) => (
          <ListRow
            key={s.shelter.shelter_id}
            icon="toilet"
            tone="toilet"
            title={s.shelter.name}
            sub={s.shelter.last_checked_date ? `${dateShort(s.shelter.last_checked_date)} 확인` : undefined}
          />
        ))}
    </div>
  ) : null

  let title = ''
  let minutes: number | null = null
  let pts: LatLng[] | null = null
  let dest: MapMarker | null = null
  let lineKind: MapExtra['kind'] = 'toilet'
  let steps: string[] = []
  let unknownText = '걸어서 가는 길을 아직 확인하지 못했어요'

  if (model && me && fix) {
    if (kind === 'shelter') {
      const s = model.shelters.find((x) => x.shelter.shelter_id === target) ?? null
      if (s) {
        title = s.shelter.shelter_type === 'TOILET' ? `${s.shelter.name}까지 가는 길` : `${s.shelter.name} 가는 길`
        pts = pathToShelter(model, me, s)
        minutes = Math.round(minutesToShelter(model, me, s))
        dest = { p: s.shelter.location ?? s.pos.point, type: SHELTER_MARKER[s.shelter.shelter_type], label: s.shelter.name.slice(0, 6) }
        steps = s.shelter.access_description ? [s.shelter.access_description] : []
        if (s.shelter.availability === 'UNCONFIRMED') unknownText = '이용 여부를 아직 확인하지 못한 곳이에요'
      }
    } else if (kind === 'down') {
      const d = pathDown(model, me)
      title = '내려가는 길'
      pts = d.pts
      minutes = Math.round(d.minutes)
      lineKind = 'exit'
      dest = { p: d.pts[d.pts.length - 1], type: 'end', label: d.toEnd ? '도착점' : '출발점' }
    } else {
      title = '코스로 돌아가는 길'
      lineKind = 'back'
      // 지나온 길(벗어난 뒤 자취)을 거꾸로. 자취가 없으면 확인된 길이 없음
      pts = offTrack.length >= 2 ? [{ lat: fix.lat, lng: fix.lng }, ...[...offTrack].reverse()] : null
      dest = { p: me.point, type: 'start', label: '코스' }
      steps = pts ? ['지나온 길을 따라 되돌아가요'] : []
      unknownText = '왔던 길로 천천히 돌아가 주세요'
    }
  }

  const sunset = model ? sunsetFor(model.bundle, new Date()) : null
  let body
  if (!model) {
    body = <Banner tone="warn" icon="download" title="이 길 정보를 아직 받지 않았어요" />
  } else if (!fix || !me) {
    body = <Banner tone="info" icon="locate" title="지금 위치를 찾는 중이에요" text="위치를 찾으면 길을 그려 드려요" />
  } else if (!pts) {
    body = (
      <>
        <div className="map-card mt-16">
          <WalkMap
            route={model.route}
            focus={[fix, ...(dest ? [dest.p] : [])]}
            markers={[...(dest ? [{ ...dest, dim: true }] : []), { p: fix, type: 'me' as const, label: '나' }]}
            label="경로를 확인할 수 없는 곳 그림 지도"
          />
        </div>
        <div className="mt-12">
          <Banner tone="warn" icon="alert" role="alert" title="경로를 확인할 수 없어요" text={unknownText} />
        </div>
        {kind === 'shelter' ? (
          <>
            <SectionTitle>걷던 길로 갈 수 있는 곳</SectionTitle>
            {courseToilets}
          </>
        ) : null}
      </>
    )
  } else {
    body = (
      <>
        <div className="map-card mt-16">
          <WalkMap
            route={model.route}
            focus={pts}
            extra={[{ pts, kind: lineKind }]}
            markers={[...(dest ? [dest] : []), { p: fix, type: 'me' as const, label: '나' }]}
            label={title}
          />
        </div>
        <div className="map-legend">
          <span>
            <i style={{ display: 'inline-block', width: 16, height: 16, borderRadius: '50%', background: 'var(--map-me)' }} />
            지금 내 자리
          </span>
          <span>
            <i style={{ display: 'inline-block', width: 28, borderTop: `5px dashed ${LINE_COLOR[lineKind]}` }} />
            {kind === 'back' ? '지나온 길' : '현장에서 확인한 길'}
          </span>
        </div>
        {kind === 'down' && sunset ? (
          <div className="mt-16">
            <SunLine>
              해 지는 시각 {sunset} ·{' '}
              {minutesUntil(sunset, new Date()) > (minutes ?? 0) ? '지금 내려가면 넉넉해요' : '서둘러 내려가요'}
            </SunLine>
          </div>
        ) : null}
        {steps.length ? (
          <>
            <SectionTitle>이렇게 가요</SectionTitle>
            <div className="card">
              <ol style={{ margin: 0, padding: 0, listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 12 }}>
                {steps.map((t, i) => (
                  <li key={i} className="row-flex" style={{ alignItems: 'flex-start' }}>
                    <span className="badge primary num" style={{ minWidth: 36, justifyContent: 'center' }}>
                      {i + 1}
                    </span>
                    <span className="body">{t}</span>
                  </li>
                ))}
              </ol>
            </div>
          </>
        ) : (
          <p className="body-sm sub mt-16" style={{ padding: '0 4px' }}>
            이 길은 안내 글 없이 지도로만 보여 드려요
          </p>
        )}
      </>
    )
  }

  return (
    <div className="scr" aria-label={title || '걷는 길 보기'}>
      <WalkTopBar outingId={outingId} left={back} />
      <div className="scr-body">
        <Headline
          title={title || '걷는 길 보기'}
          text={
            minutes != null && pts ? (
              <>
                지금 걸음으로{' '}
                <b className="num" style={{ color: 'var(--ink)' }}>
                  {duration(minutes)}
                </b>
              </>
            ) : undefined
          }
        />
        {body}
      </div>
      <Cta>{cta}</Cta>
    </div>
  )
}

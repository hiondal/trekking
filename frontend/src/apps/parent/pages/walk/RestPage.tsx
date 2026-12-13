/**
 * 21 쉬는 중. 쉼터 가까이에 정한 시간 넘게 머물면 저절로 열림(누를 단추 없음).
 * 다시 움직이면(쉼터 반경 밖) 20 으로 돌아감. 큰 단추 넷은 20과 같은 자리 · 크기. 상태 줄 [설정]은 20과 같은 설정 창.
 * 열린 자녀 응원은 화면을 열 때와 잠시 뒤 한 번 더 조회(getRestCheer)
 */
import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import Icon from '@/components/common/Icon'
import { Badge } from '@/components/common/Text'
import { getRestCheer } from '@/services/api/outing'
import { distanceM } from './_parts/geo'
import { clock } from './_parts/format'
import { P2 } from './_parts/paths'
import { setPaused } from './_parts/walkActions'
import { useSunsetAdvisory } from './_parts/useSunsetAdvisory'
import { useWalkData } from './_parts/useWalkData'
import { useWalkEngine } from './_parts/useWalkEngine'
import WalkMap from './_parts/WalkMap'
import { NextRest, SunsetAlert, WalkGrid, WalkStatus } from './_parts/WalkParts'
import { WalkSettingsButton, WalkSettingsSheet } from './_parts/WalkSettings'
import { useOutingLocal, useWalkStore } from './_parts/walkStore'

export default function RestPage() {
  const { outingId = '', restId = '' } = useParams()
  const [sp] = useSearchParams()
  const [settingsOpen, setSettingsOpen] = useState(false)
  const stopId = sp.get('stop')
  const navigate = useNavigate()
  const data = useWalkData(outingId)
  useWalkEngine(outingId, data)
  const signal = useWalkStore((s) => s.signal)
  const lastSentAt = useWalkStore((s) => s.lastSentAt)
  const paused = useOutingLocal(outingId).paused
  const { model, fix, me, next, nextMinutes, policy } = data
  const sunset = useSunsetAdvisory(model, paused ? null : me)

  // 응원은 쉼 시작 처리(비동기) 뒤 열리므로 처음 한 번 + 잠시 뒤 한 번 더
  const cheer = useQuery({
    queryKey: ['rest-cheer', outingId, restId],
    queryFn: () => getRestCheer(outingId, restId),
    enabled: !!outingId && !!restId,
    refetchInterval: (q) => (q.state.data?.cheer || q.state.dataUpdateCount >= 2 ? false : 15_000),
  })

  const here = model?.shelters.find((s) => s.shelter.shelter_id === stopId) ?? null
  const radius = policy?.arrival_radius_m ?? null

  // 다시 움직이면 걷는 화면으로
  useEffect(() => {
    if (!here || !fix || radius == null) return
    if (distanceM(fix, here.shelter.location ?? here.pos.point) > radius + fix.accuracy) {
      navigate(P2.walk(outingId), { replace: true })
    }
  }, [here, fix, radius, navigate, outingId])

  const c = cheer.data?.cheer
  return (
    <div className="scr" style={{ background: 'var(--surface)' }} aria-label="쉬는 중">
      <div style={{ display: 'contents' }} inert={settingsOpen || undefined} aria-hidden={settingsOpen || undefined}>
        <WalkStatus
          signal={signal}
          loc={paused ? 'paused' : fix ? 'on' : 'searching'}
          right={<WalkSettingsButton onClick={() => setSettingsOpen(true)} />}
        />
      </div>
      <div className="walk-map" inert={settingsOpen || undefined} aria-hidden={settingsOpen || undefined}>
        {model ? (
          <WalkMap
            route={model.route}
            split={me}
            markers={fix ? [{ p: fix, type: 'me', label: '나' }] : []}
            label={`${model.bundle.course_name} 그림 지도`}
          />
        ) : null}
        {sunset?.message ? (
          <SunsetAlert advisory={sunset} outingId={outingId} />
        ) : data.bundleMissing ? (
          <div className="banner warn float-banner" role="status">
            <Icon name="download" />
            <div className="b-main">
              <div className="b-title">이 길 정보를 아직 받지 않았어요</div>
              <div className="b-text">전파가 있을 때 받으면 다음 쉴곳을 알려 드려요</div>
            </div>
          </div>
        ) : signal !== 'good' ? (
          <div className="banner warn float-banner" role="status">
            <Icon name="signalLow" />
            <div className="b-main">
              <div className="b-title">전파가 약해 알림이 늦을 수 있어요</div>
              {lastSentAt ? <div className="b-text">마지막 위치 확인 {clock(lastSentAt)}</div> : null}
            </div>
          </div>
        ) : null}
      </div>
      <div className="walk-panel" inert={settingsOpen || undefined} aria-hidden={settingsOpen || undefined}>
        <div className="card rest" style={{ padding: '14px 16px', marginBottom: 12 }}>
          <div className="row-flex">
            <span className="ibox rest sm" style={{ background: 'var(--surface)' }}>
              <Icon name="bench" />
            </span>
            <h1 className="title-3" style={{ margin: 0, color: 'var(--rest-ink)' }}>
              {here ? `${here.shelter.name}에서 쉬는 중이에요` : '쉬는 중이에요'}
            </h1>
          </div>
          {c ? (
            <div style={{ background: 'var(--surface)', borderRadius: 'var(--radius-md)', padding: '14px 16px', marginTop: 12 }}>
              <div className="row-flex" style={{ justifyContent: 'space-between' }}>
                <span className="label t-rest">{c.sender_title}이 보낸 응원이 열렸어요</span>
                {c.points ? (
                  <Badge tone="rest" icon="coin">
                    +{c.points}점
                  </Badge>
                ) : null}
              </div>
              <p style={{ margin: '4px 0 0', font: '700 20px/1.45 var(--font-sans)' }}>&ldquo;{c.message}&rdquo;</p>
              {c.points === 0 ? (
                <div className="body-sm sub mt-8 row-flex" style={{ gap: 6 }}>
                  <Icon name="coin" />
                  <span>오늘은 포인트를 다 받으셨어요</span>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="row-flex" style={{ background: 'var(--surface)', borderRadius: 'var(--radius-md)', padding: '14px 16px', marginTop: 12 }}>
              <Icon name="leaf" className="t-primary" />
              <span className="title-3">{cheer.data?.message ?? '오늘도 잘 걷고 있어요'}</span>
            </div>
          )}
        </div>
        {paused ? (
          <NextRest onResume={() => void setPaused(outingId, false)} />
        ) : next ? (
          <div className="row-flex" style={{ padding: '0 6px 12px', font: '600 18px/1.3 var(--font-sans)' }}>
            <span className="row-flex sub" style={{ gap: 6 }}>
              <Icon name="bench" />
              다음 쉴곳
            </span>
            <span className="flex1" style={{ fontSize: 20, fontWeight: 700 }}>
              {next.shelter.name}
            </span>
            {nextMinutes != null ? (
              <span className="num" style={{ font: '800 28px/1 var(--font-sans)' }}>
                {nextMinutes}
                <small style={{ fontSize: 18 }}>분</small>
              </span>
            ) : null}
          </div>
        ) : null}
        <WalkGrid outingId={outingId} restDistanceM={data.nextDistanceM} />
      </div>
      {settingsOpen ? <WalkSettingsSheet outingId={outingId} onClose={() => setSettingsOpen(false)} /> : null}
    </div>
  )
}

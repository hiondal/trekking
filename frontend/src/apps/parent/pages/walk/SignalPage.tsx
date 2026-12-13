/**
 * 22 '우리 쉼' 보냄.
 *  - 누른 분: "알렸어요" · 3초 되돌리기 · [화장실이 급해요](누른 분만 23으로)
 *  - 3초 뒤(또는 상대가 받은 화면): 두 분 화면이 똑같은 띠 "우리 잠깐 쉬어 가요"(누가 · 왜 0건)
 *  - 이미 보냄(1분 안 연타) · 전파 없음(이 휴대폰만 진동, 돌아오면 저절로) · 저절로 보냄 · 늦게 감(꼬리표)
 */
import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import { Badge } from '@/components/common/Text'
import { distanceText, SMALL_BTN } from './_parts/format'
import { P2 } from './_parts/paths'
import { UNDO_SECONDS, undoRestSignal } from './_parts/walkActions'
import { useWalkData } from './_parts/useWalkData'
import { useWalkEngine } from './_parts/useWalkEngine'
import WalkMap from './_parts/WalkMap'
import { NextRest, WalkGrid, WalkTopBar } from './_parts/WalkParts'
import { useWalkStore } from './_parts/walkStore'

export default function SignalPage() {
  const { outingId = '' } = useParams()
  const navigate = useNavigate()
  const incomingNav = !!(useLocation().state as { incoming?: boolean } | null)?.incoming
  const data = useWalkData(outingId)
  useWalkEngine(outingId, data)
  const state = useWalkStore((s) => s.signalState)
  const incoming = useWalkStore((s) => s.incomingSignal)
  const { model, me, fix, next, nextMinutes, nextDistanceM } = data
  const [left, setLeft] = useState(UNDO_SECONDS)

  const counting = !incomingNav && state?.phase === 'counting'
  useEffect(() => {
    if (!counting) return
    const startedAt = Date.now()
    const t = window.setInterval(() => setLeft(Math.max(0, UNDO_SECONDS - Math.floor((Date.now() - startedAt) / 1000))), 250)
    return () => window.clearInterval(t)
  }, [counting, state?.signalId])


  const band = (late: number) => (
    <div className="banner solid-rest" role="alert" style={{ marginBottom: 14, padding: 18 }}>
      <Icon name="bench" />
      <div className="b-main">
        {late > 0 ? (
          <div style={{ marginBottom: 6 }}>
            <Badge tone="white" icon="clock">
              {late}분 전 알림
            </Badge>
          </div>
        ) : null}
        <div style={{ font: '700 26px/1.3 var(--font-sans)' }}>우리 잠깐 쉬어 가요</div>
        {nextDistanceM != null ? (
          <div className="b-text" style={{ fontSize: 20 }}>
            쉴 곳까지 {distanceText(nextDistanceM)}
          </div>
        ) : null}
        <div className="row-flex mt-12">
          <span className="flex1" style={{ fontWeight: 700, fontSize: 20 }}>
            {next?.shelter.name ?? ''}
          </span>
          <button
            type="button"
            className="btn"
            style={{ ...SMALL_BTN, background: 'var(--surface)', color: 'var(--rest-ink)' }}
            onClick={() => {
              useWalkStore.getState().set({ incomingSignal: null })
              navigate(P2.walk(outingId), { replace: true })
            }}
          >
            알겠어요
          </button>
        </div>
      </div>
    </div>
  )

  const nextRest = <NextRest name={next?.shelter.name} minutes={nextMinutes} />
  let top
  if (incomingNav || (!state && incoming)) {
    top = band(incoming?.delayedMinutes ?? 0)
  } else if (!state || state.phase === 'counting') {
    top = (
      <>
        <div className="card tight" style={{ boxShadow: 'inset 0 0 0 2px var(--primary)', marginBottom: 12 }}>
          <div className="row-flex">
            <span className="ibox primary sm">
              <Icon name="check" />
            </span>
            <span className="title-2 t-primary">알렸어요</span>
          </div>
          <div className="row-flex mt-12">
            <button type="button" className="btn btn-secondary" style={SMALL_BTN} onClick={undoRestSignal}>
              <Icon name="undo" />
              <span>되돌리기</span>
            </button>
            <div className="flex1" style={{ height: 10, borderRadius: 5, background: 'var(--surface-sunken)', overflow: 'hidden' }}>
              <i
                style={{
                  display: 'block',
                  height: '100%',
                  width: `${(left / UNDO_SECONDS) * 100}%`,
                  background: 'var(--primary)',
                  borderRadius: 5,
                  transition: 'width 1s linear',
                }}
              />
            </div>
            <span className="label sub num" style={{ minWidth: 36, textAlign: 'right' }} aria-live="polite">
              {left}초
            </span>
          </div>
        </div>
        <div style={{ marginBottom: 12 }}>
          <Button kind="toilet" icon="toilet" onClick={() => navigate(P2.toilet(outingId))}>
            화장실이 급해요
          </Button>
        </div>
      </>
    )
  } else if (state.phase === 'undone') {
    top = (
      <>
        <div className="banner neutral" role="status" style={{ marginBottom: 12 }}>
          <Icon name="undo" />
          <div className="b-main">
            <div className="b-title">보내지 않았어요</div>
            <div className="b-text">상대 휴대폰에는 아무것도 가지 않았어요</div>
          </div>
        </div>
        {nextRest}
      </>
    )
  } else if (state.phase === 'already') {
    top = (
      <>
        <div className="banner info" role="status" style={{ marginBottom: 12 }}>
          <Icon name="checkCircle" />
          <div className="b-main">
            <div className="b-title">{state.message ?? '이미 보냈어요'}</div>
            <div className="b-text">1분 안에 다시 누르면 한 번으로 묶어요</div>
          </div>
        </div>
        {nextRest}
      </>
    )
  } else if (state.phase === 'failed') {
    top = (
      <>
        <div className="banner warn" role="alert" style={{ marginBottom: 12 }}>
          <Icon name="signalLow" />
          <div className="b-main">
            <div className="b-title">알리지 못했어요</div>
            <div className="b-text">이 휴대폰만 진동으로 알려요. 전파가 돌아오면 저절로 알려요</div>
          </div>
        </div>
        {nextRest}
      </>
    )
  } else if (state.phase === 'resent') {
    top = (
      <>
        <div className="banner success" role="status" style={{ marginBottom: 12 }}>
          <Icon name="checkCircle" />
          <div className="b-main">
            <div className="b-title">알렸어요</div>
            <div className="b-text">전파가 돌아와 저절로 보냈어요</div>
          </div>
        </div>
        {nextRest}
      </>
    )
  } else if (state.phase === 'closed') {
    top = (
      <>
        <div className="banner neutral" role="status" style={{ marginBottom: 12 }}>
          <Icon name="info" />
          <div className="b-main">
            <div className="b-title">{state.message ?? '이 나들이는 이미 끝났어요'}</div>
          </div>
        </div>
        {nextRest}
      </>
    )
  } else {
    top = band(state.delayedMinutes)
  }

  return (
    <div className="scr" style={{ background: 'var(--surface)' }} aria-label="우리 쉼">
      <h1 className="sr-only">우리 쉼</h1>
      <WalkTopBar outingId={outingId} title="우리 쉼" white />
      <div className="walk-map">
        {model ? (
          <WalkMap
            route={model.route}
            split={me}
            markers={fix ? [{ p: fix, type: 'me', label: '나' }] : []}
            label={`${model.bundle.course_name} 그림 지도`}
          />
        ) : null}
        {data.bundleMissing ? (
          <div className="banner warn float-banner" role="status">
            <Icon name="download" />
            <div className="b-main">
              <div className="b-title">이 길 정보를 아직 받지 않았어요</div>
              <div className="b-text">전파가 있을 때 받으면 다음 쉴곳을 알려 드려요</div>
            </div>
          </div>
        ) : null}
      </div>
      <div className="walk-panel">
        {top}
        <WalkGrid outingId={outingId} restDistanceM={nextDistanceM} />
      </div>
    </div>
  )
}

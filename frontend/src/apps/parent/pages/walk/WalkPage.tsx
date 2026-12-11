/**
 * 20 함께 걷기 · 26 마치기 확인(이 화면 위 확인 창).
 * 큰 단추 넷은 어떤 띠가 떠도 같은 자리 · 같은 크기. 띠는 지도 위에만 겹침. 뒤로 · 메인 없음 — 나가는 길은 [마치기]
 */
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import { Badge } from '@/components/common/Text'
import { acknowledgeRestAlert, confirmStillWalking } from '@/services/api/outing'
import { toApiFailure } from '@/services/api/apiError'
import { useUiStore } from '@/store'
import { clock, distanceText, duration, SMALL_BTN } from './_parts/format'
import { nearEnd, sunsetFor } from './_parts/routeModel'
import { P2 } from './_parts/paths'
import { Dialog, Sheet } from './_parts/Overlay'
import { finishWalk, setPaused } from './_parts/walkActions'
import { useOutingStatus, useWalkData } from './_parts/useWalkData'
import { useWalkEngine } from './_parts/useWalkEngine'
import WalkMap, { SHELTER_MARKER, type MapMarker } from './_parts/WalkMap'
import { NextRest, SunLine, WalkGrid, WalkStatus } from './_parts/WalkParts'
import { useOutingLocal, useWalkStore } from './_parts/walkStore'

export default function WalkPage({ finishDialog = false }: { finishDialog?: boolean }) {
  const { outingId = '' } = useParams()
  const navigate = useNavigate()
  const data = useWalkData(outingId)
  useWalkEngine(outingId, data, { judge: !finishDialog })
  const outing = useOutingStatus(outingId)
  const local = useOutingLocal(outingId)
  const banner = useWalkStore((s) => s.banner)
  const signal = useWalkStore((s) => s.signal)
  const locating = useWalkStore((s) => s.locating)
  const denied = useWalkStore((s) => s.locationDenied)
  const lastSentAt = useWalkStore((s) => s.lastSentAt)
  const asked = useWalkStore((s) => s.stillWalkingAsked)
  const setStore = useWalkStore((s) => s.set)
  const showToast = useUiStore((s) => s.showToast)
  const [settings, setSettings] = useState(false)
  const [arrived, setArrived] = useState(false)
  const [busy, setBusy] = useState(false)
  const [arriving, setArriving] = useState(false)

  const { model, me, fix, next, nextMinutes, policy } = data
  const sunset = model ? sunsetFor(model.bundle, new Date()) : null
  const loc = local.paused ? 'paused' : denied ? 'denied' : !fix || locating ? 'searching' : 'on'
  const mine = outing.data?.participants.find((p) => p.relation === 'ME')

  const finish = async (type: 'ARRIVAL' | 'MIDWAY') => {
    setBusy(true)
    if (type === 'ARRIVAL') setArriving(true)
    try {
      await finishWalk(outingId, type, outing.data?.started_at ?? null, outing.data?.course_name ?? data.courseName)
      if (type === 'ARRIVAL') setArrived(true)
      else navigate(P2.result(outingId), { replace: true })
    } catch (e) {
      showToast(toApiFailure(e).message, 'alert')
    } finally {
      setBusy(false)
    }
  }

  // 26: 도착점 가까이에서 [마치기]를 누르면 묻지 않고 바로 마침
  const radius = policy?.arrival_radius_m
  const atEnd = !!(finishDialog && !asked && model && fix && radius != null && nearEnd(model, fix, radius))
  const autoFinished = useRef(false)
  useEffect(() => {
    if (!atEnd || autoFinished.current) return
    autoFinished.current = true
    void finish('ARRIVAL')
  })

  const ackBanner = () => {
    if (banner?.kind === 'restSoon') {
      void acknowledgeRestAlert(outingId, banner.alertId, new Date().toISOString()).catch(() => undefined)
    }
    setStore({ banner: null })
  }

  const keepWalking = async () => {
    setBusy(true)
    try {
      if (asked) await confirmStillWalking(outingId)
      setStore({ stillWalkingAsked: false })
      navigate(P2.walk(outingId), { replace: true })
    } catch (e) {
      showToast(toApiFailure(e).message, 'alert')
    } finally {
      setBusy(false)
    }
  }

  const markers: MapMarker[] = model
    ? [
        ...(model.route[0] ? [{ p: model.route[0], type: 'start' as const }] : []),
        ...model.shelters
          .filter((s) => s.shelter.location)
          .map((s) => ({
            p: s.shelter.location!,
            type: SHELTER_MARKER[s.shelter.shelter_type],
            dim: s.shelter.availability !== 'AVAILABLE',
          })),
        { p: model.route[model.route.length - 1], type: 'end' as const, label: '도착' },
        ...(fix ? [{ p: fix, type: 'me' as const, label: '나' }] : []),
      ]
    : []

  let bannerNode = null
  if (banner?.kind === 'restSoon') {
    bannerNode = (
      <div className="banner solid-rest float-banner" role="alert">
        <Icon name="bench" />
        <div className="b-main">
          <div className="b-title">곧 쉼터예요. 잠깐 쉬어 가요</div>
          <div className="b-text">
            {banner.distanceM >= 0 ? `${banner.shelterName}까지 ${distanceText(banner.distanceM)}` : banner.shelterName}
          </div>
          <div className="b-action">
            <button type="button" className="btn" style={{ ...SMALL_BTN, background: '#fff', color: 'var(--rest-ink)' }} onClick={ackBanner}>
              확인했어요
            </button>
          </div>
        </div>
      </div>
    )
  } else if (banner?.kind === 'late') {
    bannerNode = (
      <div className="banner info float-banner" role="status">
        <Icon name="bell" />
        <div className="b-main">
          <div className="b-title">{banner.title}</div>
          <div className="b-text">
            <Badge tone="info">{banner.minutes}분 전 알림</Badge> 전파가 약해 늦게 왔어요
          </div>
          <div className="b-action">
            <button type="button" className="link-btn" style={{ color: 'inherit' }} onClick={ackBanner}>
              확인했어요
            </button>
          </div>
        </div>
      </div>
    )
  } else if (banner?.kind === 'down') {
    bannerNode = (
      <div className="banner warn float-banner" role="alert">
        <Icon name="sunset" />
        <div className="b-main">
          <div className="b-title">해 지기 전에 내려가요</div>
          <div className="b-text">내려가는 길 {duration(banner.minutes)}. 지금 내려가면 넉넉해요</div>
          <div className="b-action">
            <button type="button" className="link-btn" style={{ color: 'inherit' }} onClick={() => navigate(P2.path(outingId, 'down'))}>
              내려가는 길 보기 <Icon name="chevron" />
            </button>
          </div>
        </div>
      </div>
    )
  } else if (banner?.kind === 'off') {
    bannerNode = (
      <div className="banner warn float-banner" role="alert">
        <Icon name="route" />
        <div className="b-main">
          <div className="b-title">길에서 벗어났어요</div>
          <div className="b-action">
            <button type="button" className="link-btn" style={{ color: 'inherit' }} onClick={() => navigate(P2.path(outingId, 'back'))}>
              돌아가는 길 보기 <Icon name="chevron" />
            </button>
          </div>
        </div>
      </div>
    )
  } else if (banner?.kind === 'weak') {
    bannerNode = (
      <div className="banner warn float-banner" role="status">
        <Icon name="signalLow" />
        <div className="b-main">
          <div className="b-title">전파가 약해 알림이 늦을 수 있어요</div>
          {banner.lastAt ? <div className="b-text">마지막 위치 확인 {clock(banner.lastAt)}</div> : null}
        </div>
      </div>
    )
  } else if (data.bundleMissing) {
    bannerNode = (
      <div className="banner warn float-banner" role="status">
        <Icon name="download" />
        <div className="b-main">
          <div className="b-title">이 길 정보를 아직 받지 않았어요</div>
          <div className="b-text">전파가 있을 때 받으면 다음 쉴곳을 알려 드려요</div>
        </div>
      </div>
    )
  }

  // 확인 창 · 도착 창이 떠 있는 동안 뒤 화면(큰 단추 넷 포함)은 누를 수도 읽힐 수도 없게 함 → 창 안 단추 이름과 겹치지 않음
  const dialogOpen = arrived || (finishDialog && !arriving && !atEnd)

  return (
    <div className="scr" style={{ background: 'var(--surface)' }} aria-label="함께 걷기">
      <div style={{ display: 'contents' }} inert={dialogOpen || undefined} aria-hidden={dialogOpen || undefined}>
        <WalkStatus
          signal={signal}
          loc={loc}
          right={
            <button type="button" className="tb-btn" style={{ minHeight: 48, padding: '0 8px' }} onClick={() => setSettings(true)}>
              <Icon name="settings" />
              <span>설정</span>
            </button>
          }
        />
        <div className="walk-map">
          {model ? <WalkMap route={model.route} split={me} markers={markers} label={`${model.bundle.course_name} 그림 지도`} /> : null}
          {bannerNode}
        </div>
        <div className="walk-panel">
          {local.paused ? (
            <NextRest onResume={() => void setPaused(outingId, false)} />
          ) : (
            <NextRest name={next?.shelter.name} minutes={nextMinutes} />
          )}
          {sunset ? (
            <SunLine>
              해 지는 시각 {sunset} · {banner?.kind === 'down' ? '지금 내려가면 넉넉해요' : '내려갈 시간 넉넉해요'}
            </SunLine>
          ) : null}
          <WalkGrid outingId={outingId} restDistanceM={data.nextDistanceM} />
        </div>
      </div>

      {settings ? (
        <Sheet label="걷는 중 설정" onClose={() => setSettings(false)}>
          <h2>걷는 중 설정</h2>
          <div className="list flat" style={{ margin: '0 -20px' }}>
            <button
              type="button"
              className="row"
              onClick={() => {
                void setPaused(outingId, !local.paused)
                setSettings(false)
              }}
            >
              <span className="ibox">
                <Icon name={local.paused ? 'locate' : 'pause'} />
              </span>
              <span className="row-main">
                <span className="row-title" style={{ display: 'block' }}>
                  {local.paused ? '내 위치 다시 켜기' : '내 위치 잠깐 멈추기'}
                </span>
                <span className="row-sub" style={{ display: 'block' }}>
                  {local.paused ? '켜면 다음 쉴곳을 다시 알려 드려요' : '다시 켤 때까지 위치를 쓰지 않아요'}
                </span>
              </span>
            </button>
            <div className="row">
              <span className="ibox">
                <Icon name="eye" />
              </span>
              <span className="row-main">
                <span className="row-title" style={{ display: 'block' }}>
                  배우자에게 내 위치 {mine?.location_visible_to_partner ? '보임' : '안 보임'}
                </span>
                <span className="row-sub" style={{ display: 'block' }}>
                  함께 시작할 때 정한 대로예요
                </span>
              </span>
            </div>
            <div className="row">
              <span className="ibox">
                <Icon name="eye" />
              </span>
              <span className="row-main">
                <span className="row-title" style={{ display: 'block' }}>
                  글씨 크기
                </span>
                <span className="row-sub" style={{ display: 'block' }}>
                  휴대폰 설정의 글씨 크기를 따라요
                </span>
              </span>
            </div>
          </div>
          {lastSentAt ? <p className="body-sm sub mt-8">마지막 위치 확인 {clock(lastSentAt)}</p> : null}
          <div className="mt-16">
            <Button kind="secondary" onClick={() => setSettings(false)}>
              닫기
            </Button>
          </div>
        </Sheet>
      ) : null}

      {finishDialog && !arrived && !arriving && !atEnd ? (
        asked ? (
          <Dialog label="아직 걷고 계세요?" onClose={() => void keepWalking()}>
            <h2>아직 걷고 계세요?</h2>
            <p>한동안 움직임이 없어 여쭤봐요. 답이 없으면 나들이를 마쳐 둘게요</p>
            <div className="stack">
              <Button loading={busy} onClick={() => void keepWalking()}>
                계속 걷고 있어요
              </Button>
              <Button kind="secondary" disabled={busy} onClick={() => void finish('MIDWAY')}>
                여기서 마치기
              </Button>
            </div>
          </Dialog>
        ) : (
          <Dialog label="여기서 마칠까요" onClose={() => navigate(P2.walk(outingId), { replace: true })}>
            <h2>여기까지도 좋은 나들이예요</h2>
            <p>
              여기서 마칠까요, 더 걸을까요?
              <br />
              마치면 가까운 하산 길을 알려 드려요
            </p>
            <div className="stack">
              <Button loading={busy} onClick={() => void finish('MIDWAY')}>
                여기서 마치기
              </Button>
              <Button kind="secondary" disabled={busy} onClick={() => navigate(P2.walk(outingId), { replace: true })}>
                더 걷기
              </Button>
            </div>
          </Dialog>
        )
      ) : null}

      {arrived ? (
        <Dialog label="끝까지 함께 걸었어요">
          <div className="center">
            <span className="ibox primary lg" style={{ margin: '0 auto 14px' }}>
              <Icon name="flag" />
            </span>
          </div>
          <h2 className="center">끝까지 함께 걸었어요</h2>
          <p className="center">나들이를 마쳤어요. 위치 기록도 멈췄어요</p>
          <Button onClick={() => navigate(P2.result(outingId), { replace: true })}>나들이 결과 보기</Button>
        </Dialog>
      ) : null}
    </div>
  )
}

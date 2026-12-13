/**
 * 걷는 중 화면 공통 부품(프로토타입 App.walk.*). 큰 단추 넷은 WalkGrid 로만 그림(자리 · 크기 고정)
 */
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Icon from '@/components/common/Icon'
import TopBar from '@/components/common/TopBar'
import { duration, SMALL_BTN } from './format'
import { P2 } from './paths'
import type { sunsetAdvisory } from './routeModel'
import { pressRestSignal } from './walkActions'
import type { SignalLevel } from './walkStore'


/** 위치 · 전파 상태 줄(20 · 21 머리줄 자리) */
export function WalkStatus({
  signal,
  loc,
  right,
}: {
  signal: SignalLevel
  loc: 'on' | 'searching' | 'paused' | 'denied'
  right?: ReactNode
}) {
  const locNode =
    loc === 'searching' ? (
      <span className="ws-item t-warn">
        <Icon name="locate" />
        위치를 찾는 중
      </span>
    ) : loc === 'paused' ? (
      <span className="ws-item muted">
        <Icon name="pause" />내 위치 멈춤
      </span>
    ) : loc === 'denied' ? (
      <span className="ws-item t-warn">
        <Icon name="locate" />
        위치 허용 필요
      </span>
    ) : (
      <span className="ws-item t-primary">
        <i className="live" />
        위치 켜짐
      </span>
    )
  const sigNode =
    signal === 'weak' ? (
      <span className="ws-item t-warn">
        <Icon name="signalLow" />
        전파 약함
      </span>
    ) : signal === 'none' ? (
      <span className="ws-item t-danger">
        <Icon name="signalLow" />
        전파 없음
      </span>
    ) : (
      <span className="ws-item sub">
        <Icon name="signal" />
        전파 좋음
      </span>
    )
  return (
    <div className="walk-status" role="status">
      {locNode}
      {sigNode}
      <span className="spacer" />
      {right}
    </div>
  )
}

/** 큰 단추 넷 — 어떤 상태에서도 자리 · 크기 그대로 */
export function WalkGrid({
  outingId,
  restDistanceM,
}: {
  outingId: string
  /** 다음 쉴곳까지 거리(위치 동의 없으면 null → '우리 쉼'에 거리 없이) */
  restDistanceM?: number | null
}) {
  const navigate = useNavigate()
  return (
    <div className="walk-grid">
      <button
        type="button"
        className="walk-btn rest"
        onClick={() => {
          pressRestSignal(outingId, restDistanceM ?? null)
          navigate(P2.signal(outingId))
        }}
      >
        <Icon name="bench" />
        <span>쉬고 싶어요</span>
      </button>
      <button type="button" className="walk-btn toilet" onClick={() => navigate(P2.toilet(outingId))}>
        <Icon name="toilet" />
        <span>화장실</span>
      </button>
      <button type="button" className="walk-btn finish" onClick={() => navigate(P2.finish(outingId))}>
        <Icon name="flag" />
        <span>마치기</span>
      </button>
      {/* 확인 창 없이 휴대폰 기본 전화로 119. 통화 화면 뒤에 25 화면이 열려 있음 */}
      <a className="walk-btn sos" href="tel:119" onClick={() => navigate(P2.sos(outingId))} style={{ textDecoration: 'none' }}>
        <Icon name="phone" />
        <span>119</span>
      </a>
    </div>
  )
}

export function NextRest({ name, minutes, onResume }: { name?: string | null; minutes?: number | null; onResume?: () => void }) {
  if (onResume) {
    return (
      <div className="next-rest">
        <div>
          <div className="nr-label">
            <Icon name="pause" />
            다음 쉴곳
          </div>
          <div className="nr-name">위치를 멈췄어요</div>
        </div>
        <button type="button" className="btn btn-tonal" style={SMALL_BTN} onClick={onResume}>
          다시 켜기
        </button>
      </div>
    )
  }
  return (
    <div className="next-rest">
      <div className="flex1">
        <div className="nr-label">
          <Icon name="bench" />
          다음 쉴곳
        </div>
        <div className="nr-name">{name ?? '위치를 찾으면 알려 드려요'}</div>
      </div>
      {minutes != null ? (
        <div className="nr-time" aria-label={`${minutes}분`}>
          {minutes}
          <small>분</small>
        </div>
      ) : null}
    </div>
  )
}

export function SunLine({ children }: { children: ReactNode }) {
  return (
    <div className="sun-line">
      <Icon name="sunset" />
      <span>{children}</span>
    </div>
  )
}

/** 지도 위 일몰 안내. 내 위치가 있을 때만 지금 위치에서 내려가는 길을 안내 */
export function SunsetAlert({ advisory, outingId }: { advisory: NonNullable<ReturnType<typeof sunsetAdvisory>>; outingId: string }) {
  return (
    <div className={`banner ${advisory.goDown ? 'warn' : 'info'} float-banner`} role={advisory.goDown ? 'alert' : 'status'}>
      <Icon name="sunset" />
      <div className="b-main">
        <div className="b-title">{advisory.message}</div>
        {advisory.goDown && advisory.descent != null ? (
          <>
            <div className="b-text">내려가는 길 {duration(Math.ceil(advisory.descent))}</div>
            <div className="b-action">
              <Link className="link-btn" style={{ color: 'inherit' }} to={P2.path(outingId, 'down')}>
                내려가는 길 보기 <Icon name="chevron" />
              </Link>
            </div>
          </>
        ) : null}
      </div>
    </div>
  )
}

/** 22 ~ 26 머리줄: 왼쪽 '걷는 화면으로', [메인] 없음 */
export function WalkTopBar({ outingId, title, white, left }: { outingId: string; title?: string; white?: boolean; left?: ReactNode }) {
  const navigate = useNavigate()
  return (
    <TopBar
      title={title ?? ''}
      white={white}
      right={null}
      left={
        left ?? (
          <button type="button" className="tb-btn" onClick={() => navigate(P2.walk(outingId))} aria-label="걷는 화면으로">
            <Icon name="back" />
            <span aria-hidden="true">걷는 화면으로</span>
          </button>
        )
      }
    />
  )
}

/**
 * 걷는 중 설정(20 · 21 공통): 상태 줄 오른쪽 [설정] 단추와 '걷는 중 설정' 창.
 * '배우자에게 내 위치 보임'은 명세상 시작할 때(19) 정한 값만 받으므로 걷는 중에는 읽기 전용으로 보여 줌
 */
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import SwitchRow from '@/components/common/SwitchRow'
import { clock } from './format'
import { Sheet } from './Overlay'
import { useOutingStatus } from './useWalkData'
import { setPaused } from './walkActions'
import { useOutingLocal, useWalkStore } from './walkStore'

/** 상태 줄 오른쪽 [설정] 단추 */
export function WalkSettingsButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="tb-btn" style={{ minHeight: 48, padding: '0 8px' }} onClick={onClick} aria-haspopup="dialog">
      <Icon name="settings" />
      <span>설정</span>
    </button>
  )
}

export function WalkSettingsSheet({ outingId, onClose }: { outingId: string; onClose: () => void }) {
  const outing = useOutingStatus(outingId)
  const local = useOutingLocal(outingId)
  const lastSentAt = useWalkStore((s) => s.lastSentAt)
  const mine = outing.data?.participants.find((p) => p.relation === 'ME')

  return (
    <Sheet label="걷는 중 설정" onClose={onClose}>
      <h2>걷는 중 설정</h2>
      <div className="list flat" style={{ margin: '0 -20px' }}>
        <button
          type="button"
          className="row"
          onClick={() => {
            void setPaused(outingId, !local.paused)
            onClose()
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
        {mine ? (
          <SwitchRow
            title="배우자에게 내 위치 보임"
            sub="시작할 때 정한 값이에요. 새 위치를 보내지 않으려면 위에서 내 위치를 잠깐 멈춰 주세요"
            checked={mine.location_visible_to_partner}
          />
        ) : (
          <div className="row">
            <span className="row-title">배우자에게 내 위치가 보이는지 아직 확인하지 못했어요</span>
          </div>
        )}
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
        <Button kind="secondary" onClick={onClose}>
          닫기
        </Button>
      </div>
    </Sheet>
  )
}

import { Badge, Icon } from '@/components/common'
import type { ShelterItem } from '@/services/api/course'
import { dateLabel } from '../../format'
import { shelterState } from './shelterState'

export function ShelterStatusLine({ s }: { s: ShelterItem }) {
  const st = shelterState(s)
  if (st === 'checking') {
    return (
      <>
        <Badge tone="warn" icon="refresh">
          다시 확인 중
        </Badge>{' '}
        <span className="sub">마지막 확인 {dateLabel(s.last_checked_date ?? '', false)}</span>
      </>
    )
  }
  if (st === 'unknown') {
    return (
      <>
        <Badge icon="help">미확인</Badge> <span className="sub">아직 현장 확인 전</span>
      </>
    )
  }
  return (
    <span className="t-primary" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
      <Icon name="checkCircle" />
      {dateLabel(s.last_checked_date ?? '', false)} 확인
    </span>
  )
}

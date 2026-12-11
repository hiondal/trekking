import { Banner, Icon } from '@/components/common'
import type { ControlNotice, DataAttribution } from '@/services/api/course'
import { dateTimeLabel } from '../../format'

/** 공식 사이트 열기(설계서 sources[].official_site_url). 주소가 없으면 단추를 그리지 않음 */
function OfficialLink({ control, inherit }: { control: ControlNotice; inherit?: boolean }) {
  const url = control.sources.find((s) => s.official_site_url)?.official_site_url
  if (!url) return null
  return (
    <a className="link-btn" href={url} target="_blank" rel="noopener noreferrer" style={inherit ? { color: 'inherit' } : undefined}>
      공식 사이트 열기 <Icon name="chevron" />
    </a>
  )
}

/** 출입 통제 안내(11 · 19). 통제 중 · 확인 못 함 · 통제 없음 */
export function ControlBlock({ control }: { control: ControlNotice }) {
  const checked = control.status_checked_at ? `${dateTimeLabel(control.status_checked_at)} 확인` : null
  if (control.control_status === 'CONTROLLED') {
    return (
      <Banner
        tone="danger"
        icon="alert"
        role="alert"
        title="지금은 들어갈 수 없는 구간이 있어요"
        text={[control.message, checked].filter(Boolean).join(' · ')}
        action={<OfficialLink control={control} inherit />}
      />
    )
  }
  if (control.control_status === 'UNVERIFIABLE') {
    return (
      <Banner
        tone="warn"
        icon="alert"
        title="통제 정보를 확인하지 못했어요"
        text="공식 사이트에서 꼭 확인해 주세요"
        action={<OfficialLink control={control} inherit />}
      />
    )
  }
  return (
    <div className="card tight row-flex" style={{ alignItems: 'flex-start' }}>
      <span className="ibox primary sm">
        <Icon name="shieldCheck" />
      </span>
      <div className="flex1">
        <div className="label">출입 통제 없음</div>
        <div className="body-sm sub">{[checked, '최종 확인은 직접 해 주세요'].filter(Boolean).join(' · ')}</div>
        {control.is_fire_caution_period ? <div className="body-sm t-warn">산불 조심 기간이에요. 불씨를 가져가지 마세요</div> : null}
        <OfficialLink control={control} />
      </div>
    </div>
  )
}

/** 출처 · 공공누리 표시(맨 아래 고정 자리) */
export function Attribution({ items }: { items: DataAttribution[] }) {
  const parts = items.map(
    (a) => `${a.agency_name}${a.dataset_name ? ` ${a.dataset_name}` : ''}(공공누리 제${a.kogl_type}유형${a.is_modified ? ', 가공함' : ''})`,
  )
  return (
    <p className="body-sm muted mt-24" style={{ padding: '0 4px' }}>
      출처: {[...parts, '쉼터는 쉬엄쉬엄이 현장에서 확인'].join(' · ')}
    </p>
  )
}

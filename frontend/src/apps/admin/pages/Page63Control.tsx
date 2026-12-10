import { useState } from 'react'
import { toApiFailure } from '@/services/api/apiError'
import type { ControlSourceType, ControlStatus } from '@/services/api/admin'
import { CONTROL_SOURCE_NAME, formatDateTime } from '../format'
import { useControlOverview, useRegisterControlCheck } from '../hooks/useAdmin'
import { useAdminStore } from '../store'
import { RoleGate } from '../AdminLayout'
import { Banner, Btn, Field, SelectField } from '../_parts/Controls'
import Icon from '../_parts/Icon'

const STATUS_TEXT: Record<ControlStatus, string> = { CONTROLLED: '통제 중', NOT_CONTROLLED: '통제 없음', UNVERIFIABLE: '확인 불가' }
const DAY = 24 * 60 * 60 * 1000

function Content() {
  const overview = useControlOverview()
  const register = useRegisterControlCheck()
  const showToast = useAdminStore((s) => s.showToast)
  const [courseId, setCourseId] = useState('')
  const [source, setSource] = useState<ControlSourceType | ''>('')
  const [controlled, setControlled] = useState('true')
  const [url, setUrl] = useState('')
  const [error, setError] = useState('')
  const [now] = useState(() => Date.now())

  const courses = overview.data?.courses ?? []
  const course = courses.find((c) => c.course_id === courseId) ?? courses[0]
  const sourceChoices = course?.sources ?? []
  const sourceValue = sourceChoices.some((s) => s.source_type === source) ? source : (sourceChoices[0]?.source_type ?? '')
  const recent = courses.filter((c) => c.status_changed_at && now - new Date(c.status_changed_at).getTime() < DAY).length > 0

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (!course || !sourceValue) return setError('코스와 출처를 골라 주세요')
    try { new URL(url) } catch { return setError('공지 주소를 http 로 시작하는 주소로 넣어 주세요') }
    register.mutate(
      { courseId: course.course_id, body: { source_type: sourceValue, is_controlled: controlled === 'true', checked_at: new Date().toISOString(), official_notice_url: url } },
      { onSuccess: () => { showToast('저장했어요'); setUrl('') }, onError: (err) => setError(toApiFailure(err).message) },
    )
  }

  return (
    <>
      <h1 className="ad-title">통제 정보 관리</h1>
      {overview.isPending && <p role="status">불러오는 중이에요</p>}
      {overview.isError && <Banner tone="danger">{toApiFailure(overview.error).message}</Banner>}
      {overview.data && (
        <>
          {recent && <Banner tone="info">통제 정보가 바뀌었어요</Banner>}
          <div className="ad-table-wrap">
            <table className="ad-table is-narrow">
              <caption>출처별 마지막 성공 시각</caption>
              <thead><tr><th scope="col">출처</th><th scope="col">마지막 성공 시각</th><th scope="col">상태</th></tr></thead>
              <tbody>
                {overview.data.sources.map((s) => (
                  <tr key={s.source_type}>
                    <td>{s.agency_name}</td>
                    <td>{formatDateTime(s.last_success_at)}</td>
                    <td>{s.is_stale
                      ? <span className="ad-mark ad-mark--warn"><Icon name="warning" />{Math.round(overview.data.stale_after_hours / 24)}일 넘음(통제 의심 길 추천 제외 중)</span>
                      : <span className="ad-mark ad-mark--ok"><Icon name="check" />정상</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="ad-table-wrap">
            <table className="ad-table is-narrow">
              <caption>코스별 통제 상태(상태가 바뀐 길이 맨 위)</caption>
              <thead><tr><th scope="col">코스</th><th scope="col">통제 상태</th><th scope="col">확인 방법</th></tr></thead>
              <tbody>
                {courses.map((c, i) => (
                  <tr key={c.course_id} className={i === 0 && recent ? 'ad-row-changed' : undefined}>
                    <td>{c.course_name}</td>
                    <td>
                      {c.control_status === 'CONTROLLED' && <span className="ad-mark ad-mark--urgent"><Icon name="warning" />{STATUS_TEXT.CONTROLLED}</span>}
                      {c.control_status === 'UNVERIFIABLE' && <span className="ad-mark ad-mark--warn">{STATUS_TEXT.UNVERIFIABLE}</span>}
                      {c.control_status === 'NOT_CONTROLLED' && `${STATUS_TEXT.NOT_CONTROLLED}(${formatDateTime(c.status_checked_at)})`}
                    </td>
                    <td>{c.sources.some((s) => s.check_method === 'MANUAL') ? '수기 포함' : '자동'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <form className="ad-panel" onSubmit={onSubmit} noValidate aria-labelledby="manual-title">
            <h2 className="ad-panel-title" id="manual-title">수기 확인 등록</h2>
            <div className="ad-form-row">
              <SelectField label="코스" value={course?.course_id ?? ''} onChange={(e) => setCourseId(e.target.value)}>
                {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.course_name}</option>)}
              </SelectField>
              <SelectField label="출처" value={sourceValue} onChange={(e) => setSource(e.target.value as ControlSourceType)}>
                {sourceChoices.map((s) => <option key={s.source_type} value={s.source_type}>{CONTROL_SOURCE_NAME[s.source_type]}</option>)}
              </SelectField>
              <SelectField label="상태" value={controlled} onChange={(e) => setControlled(e.target.value)}>
                <option value="true">통제 중</option>
                <option value="false">통제 없음</option>
              </SelectField>
              <Field label="공지 주소" type="url" inputMode="url" autoComplete="off" value={url} onChange={(e) => setUrl(e.target.value)} />
            </div>
            {error && <Banner tone="danger">{error}</Banner>}
            <div><Btn type="submit" disabled={register.isPending || !course}>등록</Btn></div>
          </form>
        </>
      )}
    </>
  )
}

/** 63 통제 정보 관리. 코스 관리 역할 */
export default function Page63Control() {
  return <RoleGate need="COURSE_MANAGER"><Content /></RoleGate>
}

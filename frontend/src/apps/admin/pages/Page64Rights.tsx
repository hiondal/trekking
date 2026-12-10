import { useState } from 'react'
import { toApiFailure } from '@/services/api/apiError'
import type { AdminLocationRequest, RightsRequestSummary } from '@/services/api/admin'
import { RIGHTS_TYPE_NAME, formatDate, todayIso } from '../format'
import { useLocationRequest, useResolveRights, useRightsRequests } from '../hooks/useAdmin'
import { useAdminStore } from '../store'
import { RoleGate } from '../AdminLayout'
import { Banner, Btn, ConfirmDialog, ErrorText, Field } from '../_parts/Controls'
import Icon from '../_parts/Icon'

// 위치 기록은 나들이 서비스 운영 창구가 처리하고, 회원 서비스에는 결과만 기록함
const LOCATION_ACTION: Record<string, AdminLocationRequest['request_type']> = {
  LOCATION_RECORD_DELETION: 'DELETE_LOCATION_HISTORY',
  LOCATION_CONSENT_WITHDRAWAL: 'WITHDRAW_LOCATION_CONSENT',
}

function Content() {
  const list = useRightsRequests()
  const resolve = useResolveRights()
  const location = useLocationRequest()
  const showToast = useAdminStore((s) => s.showToast)
  const [selectedId, setSelectedId] = useState('')
  const [verified, setVerified] = useState(false)
  const [note, setNote] = useState('')
  const [personId, setPersonId] = useState('')
  const [errors, setErrors] = useState({ self: '', note: '', person: '' })
  const [failure, setFailure] = useState('')
  const [result, setResult] = useState('')
  const [purgeOpen, setPurgeOpen] = useState(false)
  const [purgeDate, setPurgeDate] = useState(todayIso())
  const [purgeMsg, setPurgeMsg] = useState('')

  // 기한 임박(OVERDUE → IMMINENT → NORMAL)이 맨 위
  const rank = { OVERDUE: 0, IMMINENT: 1, NORMAL: 2 } as const
  const rows = [...(list.data?.requests ?? [])].sort((a, b) => rank[a.deadline_flag] - rank[b.deadline_flag] || a.due_date.localeCompare(b.due_date))
  const target: RightsRequestSummary | undefined = rows.find((r) => r.request_id === selectedId) ?? rows[0]
  const locationType = target ? LOCATION_ACTION[target.request_type] : undefined

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!target) return
    setFailure('')
    setResult('')
    const next = {
      self: verified ? '' : '본인 확인을 해 주세요',
      note: note.trim() ? '' : '처리 내용을 적어 주세요',
      person: locationType && !personId.trim() ? '대상 가명 번호를 넣어 주세요' : '',
    }
    setErrors(next)
    if (next.self || next.note || next.person) return
    try {
      if (locationType) {
        await location.mutateAsync({ request_type: locationType, person_id: personId.trim(), rights_request_id: target.request_id })
      }
      await resolve.mutateAsync({ id: target.request_id, body: { identity_verified: true, resolution_note: note.trim() } })
      setResult('요청하신 분께 결과 알림을 보냈어요')
      setVerified(false)
      setNote('')
      setPersonId('')
      setSelectedId('')
    } catch (err) {
      setFailure(toApiFailure(err).message)
    }
  }

  const onPurge = () => {
    setPurgeOpen(false)
    setPurgeMsg('')
    if (!target) return
    location.mutate(
      { request_type: 'BULK_DELETE_EXPIRED', base_date: purgeDate, rights_request_id: target.request_id },
      {
        onSuccess: (r) => { setPurgeMsg(`${r.processed_count}건을 지웠어요`); showToast('저장했어요') },
        onError: (err) => setPurgeMsg(toApiFailure(err).message),
      },
    )
  }

  return (
    <>
      <h1 className="ad-title">권리 요청 목록</h1>
      {list.isPending && <p role="status">불러오는 중이에요</p>}
      {list.isError && <Banner tone="danger">{toApiFailure(list.error).message}</Banner>}
      {list.data && (
        <>
          <div className="ad-table-wrap">
            <table className="ad-table">
              <caption>받은 요청(기한 임박이 맨 위)</caption>
              <thead><tr><th scope="col">받은 날</th><th scope="col">요청 종류</th><th scope="col">요청한 분</th><th scope="col">상태</th><th scope="col"><span className="sr-only-ad">고르기</span></th></tr></thead>
              <tbody>
                {rows.length === 0 && <tr><td colSpan={5}>처리할 요청이 없어요</td></tr>}
                {rows.map((r) => (
                  <tr key={r.request_id} aria-current={r.request_id === target?.request_id ? 'true' : undefined}>
                    <td>{formatDate(r.received_at)}</td>
                    <td>{RIGHTS_TYPE_NAME[r.request_type] ?? r.request_type}</td>
                    <td>{r.requester_appellation} · {r.requester_phone_masked}</td>
                    <td>
                      {r.deadline_flag === 'OVERDUE' && <span className="ad-mark ad-mark--urgent"><Icon name="warning" />기한 넘김({r.due_date})</span>}
                      {r.deadline_flag === 'IMMINENT' && <span className="ad-mark ad-mark--urgent"><Icon name="warning" />기한 임박({r.due_date})</span>}
                      {r.deadline_flag === 'NORMAL' && `처리 전 · ${r.due_date}까지`}
                    </td>
                    <td><Btn kind="row" onClick={() => { setSelectedId(r.request_id); setResult('') }}>처리하기</Btn></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <form className="ad-panel" onSubmit={(e) => void onSubmit(e)} noValidate aria-labelledby="process-title">
            <h2 className="ad-panel-title" id="process-title">처리 등록</h2>
            <p className="ad-sub" style={{ margin: 0 }}>
              {target ? `처리할 요청: ${RIGHTS_TYPE_NAME[target.request_type] ?? target.request_type} · ${target.requester_appellation} ${target.requester_phone_masked}${target.memo ? ` · 메모: ${target.memo}` : ''}` : '처리할 요청이 없어요'}
            </p>
            {locationType && (
              <Field label="대상 가명 번호" value={personId} error={errors.person} hint="위치 기록은 가명 번호로 찾아요. 전화 요청 때 확인한 번호를 넣어 주세요" onChange={(e) => setPersonId(e.target.value)} />
            )}
            <label className="ad-check">
              <input type="checkbox" checked={verified} aria-describedby={errors.self ? 'self-err' : undefined} onChange={(e) => setVerified(e.target.checked)} />
              본인 확인
            </label>
            {errors.self && <ErrorText id="self-err">{errors.self}</ErrorText>}
            <div className="ad-field">
              <label className="ad-label" htmlFor="p-body">처리 내용</label>
              <textarea id="p-body" className="ad-input" value={note} aria-invalid={errors.note ? true : undefined} onChange={(e) => setNote(e.target.value)} />
              {errors.note && <ErrorText>{errors.note}</ErrorText>}
            </div>
            {failure && <Banner tone="danger">{failure}</Banner>}
            {result && <Banner tone="ok">{result}</Banner>}
            <div><Btn type="submit" disabled={!target || resolve.isPending || location.isPending}>처리 완료 · 결과 알리기</Btn></div>
          </form>

          <section className="ad-panel" aria-labelledby="purge-title">
            <h2 className="ad-panel-title" id="purge-title">보유 기간 지난 경로 일괄 삭제(자동 삭제 켜지기 전 임시)</h2>
            <p className="ad-sub" style={{ margin: 0 }}>'추억 지도로 남기기'에 동의한 경로는 빠져요. 위 목록에서 고른 요청의 접수 번호를 처리 기록에 남겨요</p>
            <div style={{ maxWidth: 260 }}><Field label="이 날짜 이전에 만료된 위치" type="date" value={purgeDate} onChange={(e) => setPurgeDate(e.target.value)} /></div>
            {purgeMsg && <Banner tone="info">{purgeMsg}</Banner>}
            <div><Btn kind="danger" disabled={!target || !purgeDate || location.isPending} onClick={() => setPurgeOpen(true)}>지금 지우기</Btn></div>
          </section>
          <ConfirmDialog open={purgeOpen} title={`${purgeDate} 이전에 만료된 위치를 지우면 되살릴 수 없어요`} okLabel="지우기" cancelLabel="그만두기" onOk={onPurge} onCancel={() => setPurgeOpen(false)} />
        </>
      )}
    </>
  )
}

/** 64 권리 요청 목록. 개인정보 열람 역할만 볼 수 있음 */
export default function Page64Rights() {
  return <RoleGate need="RIGHTS_HANDLER"><Content /></RoleGate>
}

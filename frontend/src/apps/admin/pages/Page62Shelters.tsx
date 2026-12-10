import { useState } from 'react'
import { toApiFailure } from '@/services/api/apiError'
import { formatDate, todayIso } from '../format'
import { usePhotoUpload, useRegisterShelterRecheck, useShelterRecheckList } from '../hooks/useAdmin'
import { useAdminStore } from '../store'
import { RoleGate } from '../AdminLayout'
import { Banner, Btn, ErrorText, Field, FilePick, SelectField } from '../_parts/Controls'
import Icon from '../_parts/Icon'

const REPORT_NAME = { LOCKED: '잠겨 있어요', GONE: '없어졌어요' } as const

function Content() {
  const list = useShelterRecheckList()
  const upload = usePhotoUpload()
  const recheck = useRegisterShelterRecheck()
  const showToast = useAdminStore((s) => s.showToast)
  const [shelterId, setShelterId] = useState('')
  const [date, setDate] = useState(todayIso())
  const [available, setAvailable] = useState(true)
  const [photo, setPhoto] = useState<File | null>(null)
  const [photoError, setPhotoError] = useState('')
  const [failure, setFailure] = useState('')

  const items = list.data?.items ?? []
  const current = items.find((i) => i.shelter_id === shelterId) ?? items[0]
  const ratio = list.data ? (list.data.recent_check_ratio <= 1 ? list.data.recent_check_ratio * 100 : list.data.recent_check_ratio) : 0
  const target = list.data ? (list.data.target_ratio <= 1 ? list.data.target_ratio * 100 : list.data.target_ratio) : 90

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setFailure('')
    if (!photo) return setPhotoError('사진이 있어야 저장할 수 있어요')
    if (!current) return
    setPhotoError('')
    try {
      const [key] = await upload.mutateAsync([photo])
      await recheck.mutateAsync({
        shelterId: current.shelter_id,
        body: {
          checked_date: date,
          availability: available ? 'AVAILABLE' : 'UNAVAILABLE',
          photo_keys: [key],
          resolved_report_group_ids: current.pending_reports.map((r) => r.report_group_id),
        },
      })
      setPhoto(null)
      showToast('저장했어요')
    } catch (err) {
      const f = toApiFailure(err)
      if (f.code === 'PHOTO_REQUIRED') setPhotoError(f.message)
      else setFailure(f.message)
    }
  }

  return (
    <>
      <h1 className="ad-title">쉼터 확인 목록</h1>
      {list.isPending && <p role="status">불러오는 중이에요</p>}
      {list.isError && <Banner tone="danger">{toApiFailure(list.error).message}</Banner>}
      {list.data && (
        <>
          <p className="ad-rate"><span>3개월 안에 확인한 쉼터</span><span className="ad-rate-num">{Math.round(ratio)}%</span><span className="ad-sub">(목표 {Math.round(target)}% 이상)</span></p>
          <div className="ad-table-wrap">
            <table className="ad-table">
              <caption>확인할 쉼터(제보 들어온 쉼터가 맨 위)</caption>
              <thead><tr><th scope="col">상태</th><th scope="col">쉼터</th><th scope="col">코스</th><th scope="col">마지막 확인</th><th scope="col">제보</th><th scope="col"><span className="sr-only-ad">재확인</span></th></tr></thead>
              <tbody>
                {items.length === 0 && <tr><td colSpan={6}>확인할 쉼터가 없어요</td></tr>}
                {items.map((r) => {
                  const n = r.pending_reports.reduce((s, p) => s + p.report_count, 0)
                  return (
                    <tr key={r.shelter_id}>
                      <td>
                        {n > 0 ? <span className="ad-mark ad-mark--urgent"><Icon name="warning" />제보 {n}건</span> : <span className="ad-mark ad-mark--warn"><Icon name="hourglass" />기한 지남</span>}
                      </td>
                      <td>{r.shelter_name}</td>
                      <td>{r.course_name}</td>
                      <td>{formatDate(r.last_checked_date)}</td>
                      <td>{r.pending_reports.length ? r.pending_reports.map((p) => `${REPORT_NAME[p.report_type]} ×${p.report_count}`).join(', ') : '-'}</td>
                      <td><Btn kind="row" onClick={() => setShelterId(r.shelter_id)}>재확인 등록</Btn></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <form className="ad-panel" onSubmit={(e) => void onSubmit(e)} noValidate aria-labelledby="recheck-title">
            <h2 className="ad-panel-title" id="recheck-title">현장 재확인 등록</h2>
            <div className="ad-form-row">
              <SelectField label="쉼터" value={current?.shelter_id ?? ''} onChange={(e) => setShelterId(e.target.value)}>
                {items.map((i) => <option key={i.shelter_id} value={i.shelter_id}>{i.shelter_name}</option>)}
              </SelectField>
              <Field label="확인 날짜" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            </div>
            <fieldset className="ad-fieldset">
              <legend>이용</legend>
              <label className="ad-check"><input type="radio" name="avail" checked={available} onChange={() => setAvailable(true)} />가능</label>
              <label className="ad-check"><input type="radio" name="avail" checked={!available} onChange={() => setAvailable(false)} />불가</label>
            </fieldset>
            {!available && <p className="ad-sub" style={{ margin: 0 }}>불가로 저장하면 화장실 찾기 후보에서 빠져요</p>}
            <div className="ad-field">
              <span className="ad-label">사진(꼭 넣음)</span>
              <div className="ad-file-line">
                <FilePick label="올리기" icon="camera" accept="image/jpeg,image/png" describedBy={photoError ? 'photo-err' : undefined} onFiles={(f) => { setPhoto(f[0] ?? null); setPhotoError('') }} />
                <span className="ad-sub">{photo?.name ?? ''}</span>
              </div>
              {photoError && <ErrorText id="photo-err">{photoError}</ErrorText>}
            </div>
            <p className="ad-sub" style={{ margin: 0 }}>저장하면 부부 화면의 확인 날짜도 바뀌어요</p>
            {failure && <Banner tone="danger">{failure}</Banner>}
            <div><Btn type="submit" disabled={!current || upload.isPending || recheck.isPending}>{upload.isPending || recheck.isPending ? '저장 중이에요' : '저장'}</Btn></div>
          </form>
        </>
      )}
    </>
  )
}

/** 62 쉼터 확인 목록. 코스 관리 역할 */
export default function Page62Shelters() {
  return <RoleGate need="COURSE_MANAGER"><Content /></RoleGate>
}

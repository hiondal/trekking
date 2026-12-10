import { useState } from 'react'
import { toApiFailure } from '@/services/api/apiError'
import type { ControlSourceType, CourseDeficiency, CourseRegistrationRequest, Season, ShelterType } from '@/services/api/admin'
import { CONTROL_SOURCE_NAME, todayIso } from '../format'
import { usePhotoUpload, useRegionOptions, useRegisterCourse } from '../hooks/useAdmin'
import { useAdminStore } from '../store'
import { RoleGate } from '../AdminLayout'
import { Banner, Btn, ErrorText, Field, FilePick, SelectField } from '../_parts/Controls'
import Icon from '../_parts/Icon'

const MAX_GAP = 40 // 쉴곳 사이 최대 40분(41분부터 등록 막음)
const KIND: Record<ShelterType, string> = { TOILET: '화장실', BENCH: '벤치', SHADE: '그늘', TEAHOUSE: '찻집' }
const SEASONS: Record<Season, string> = { SPRING: '봄', SUMMER: '여름', AUTUMN: '가을', WINTER: '겨울' }
const SOURCES = Object.keys(CONTROL_SOURCE_NAME) as ControlSourceType[]

interface Row { name: string; type: ShelterType; minutes: string; offCourse: boolean; access: string; lat: string; lng: string; photo: File | null }
interface Mid { segment: string; name: string; minutes: string; lat: string; lng: string }
const newRow = (): Row => ({ name: '', type: 'TOILET', minutes: '', offCourse: false, access: '', lat: '', lng: '', photo: null })
const num = (v: string): number | null => (v.trim() === '' || Number.isNaN(Number(v)) ? null : Number(v))

function Content() {
  const session = useAdminStore((s) => s.session)
  const showToast = useAdminStore((s) => s.showToast)
  const regions = useRegionOptions()
  const upload = usePhotoUpload()
  const register = useRegisterCourse()
  const [name, setName] = useState('')
  const [distinct, setDistinct] = useState('')
  const [region, setRegion] = useState('')
  const [season, setSeason] = useState<Season>('AUTUMN')
  const [gpx, setGpx] = useState<File | null>(null)
  const [coursePhotos, setCoursePhotos] = useState<File[]>([])
  const [rows, setRows] = useState<Row[]>([newRow()])
  const [endMinutes, setEndMinutes] = useState('')
  const [mids, setMids] = useState<Mid[]>([])
  const [sources, setSources] = useState<ControlSourceType[]>(['FOREST_FIRE_RESTRICTION', 'NATIONAL_PARK_TRAIL'])
  // 칸별 오류: 'name' · 'gpx' · 'photos' · 'sources' · 'row-i' · 'end'
  const [errs, setErrs] = useState<Record<string, string>>({})
  const [failure, setFailure] = useState('')
  const [doneId, setDoneId] = useState('')

  const regionValue = region || regions.data?.regions[0]?.region_code || ''
  const checker = session?.operatorId ?? ''
  const today = todayIso()
  const setRow = (i: number, patch: Partial<Row>) => setRows(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)))

  const validate = (): Record<string, string> => {
    const e: Record<string, string> = {}
    if (!name.trim()) e.name = '코스 이름을 넣어 주세요'
    if (!gpx) e.gpx = '걸은 경로 파일(GPX)을 올려 주세요'
    if (coursePhotos.length === 0) e.photos = '코스 사진을 1장 이상 올려 주세요'
    if (sources.length === 0) e.sources = '통제 정보 출처를 1개 이상 골라 주세요'
    rows.forEach((r, i) => {
      const m = num(r.minutes)
      if (!r.name.trim()) e[`row-${i}`] = '쉴곳 이름을 넣어 주세요'
      else if (m == null) e[`row-${i}`] = '표준시간을 넣어 주세요'
      else if (m > MAX_GAP) e[`row-${i}`] = '40분을 넘어요. 사이에 쉴곳을 넣어 주세요'
      else if (num(r.lat) == null || num(r.lng) == null) e[`row-${i}`] = '위도와 경도를 넣어 주세요'
      else if (r.offCourse && num(r.access) == null) e[`row-${i}`] = '표준시간과 접근로를 넣어 주세요'
    })
    const end = num(endMinutes)
    if (end == null) e.end = '도착점까지 표준시간을 넣어 주세요'
    else if (end > MAX_GAP) e.end = '40분을 넘어요. 사이에 쉴곳을 넣어 주세요'
    return e
  }

  /** 서버 탈락 사유를 줄 · 칸으로 옮김 */
  const applyDeficiencies = (list: CourseDeficiency[]) => {
    const e: Record<string, string> = {}
    for (const d of list) {
      const text = d.detail ?? d.reason
      const seg = /^segments\[(\d+)\]/.exec(d.field)
      const sh = /^shelters\[(\d+)\]/.exec(d.field)
      if (seg) e[Number(seg[1]) >= rows.length ? 'end' : `row-${seg[1]}`] = text
      else if (sh) e[`row-${sh[1]}`] = text
      else if (d.reason === 'DUPLICATE_NAME_NEEDS_DISTINCTION') e.name = '구별할 이름을 붙여 주세요'
      else if (d.reason === 'GPX_INVALID') e.gpx = text
      else if (d.reason === 'CONTROL_SOURCES_EMPTY') e.sources = text
      else if (d.reason.startsWith('PHOTO')) e.photos = text
      else e.form = text
    }
    setErrs(e)
  }

  const onSubmit = async (ev: React.FormEvent) => {
    ev.preventDefault()
    setFailure('')
    setDoneId('')
    const e = validate()
    setErrs(e)
    if (Object.keys(e).length || !gpx) {
      document.querySelector<HTMLElement>('[data-first-error]')?.scrollIntoView({ block: 'center' })
      return
    }
    try {
      const shelterPhotoFiles = rows.map((r) => r.photo)
      const files = [...coursePhotos, ...shelterPhotoFiles.filter((f): f is File => f != null)]
      const keys = await upload.mutateAsync(files)
      const courseKeys = keys.slice(0, coursePhotos.length)
      let cursor = coursePhotos.length
      const refOf = (i: number) => `S${i + 1}`
      const payload: CourseRegistrationRequest = {
        course_name: name.trim(),
        ...(distinct.trim() ? { distinguishing_name: distinct.trim() } : {}),
        region_code: regionValue,
        segments: [...rows.map((r, i) => ({ minutes: num(r.minutes) as number, from: i === 0 ? 'START' : refOf(i - 1), to: refOf(i) })), { minutes: num(endMinutes) as number, from: refOf(rows.length - 1), to: 'END' }].map((s, k) => ({
          order: k + 1,
          from_point_ref: s.from,
          to_point_ref: s.to,
          standard_minutes: s.minutes,
          measured_by: checker,
          measured_date: today,
          checkpoints: mids
            .filter((m) => Number(m.segment) === k && m.name.trim() && num(m.minutes) != null && num(m.lat) != null && num(m.lng) != null)
            .map((m) => ({ name: m.name.trim(), cumulative_standard_minutes: num(m.minutes) as number, location: { lat: num(m.lat) as number, lng: num(m.lng) as number } })),
        })),
        shelters: rows.map((r, i) => ({
          client_ref: refOf(i),
          shelter_type: r.type,
          name: r.name.trim(),
          location: { lat: num(r.lat) as number, lng: num(r.lng) as number },
          is_off_course: r.offCourse,
          access_path: r.offCourse ? { walk_minutes: num(r.access) as number, measured_by: checker, measured_date: today } : null,
          availability: 'AVAILABLE',
          photo_keys: r.photo ? [keys[cursor++]] : [],
          checked_by: checker,
          checked_date: today,
        })),
        photo_keys: courseKeys,
        checked_by: checker,
        checked_date: today,
        measured_season: season,
        control_sources: sources.map((s) => ({ source_type: s, source_ref: null, official_site_url: null })),
      }
      const res = await register.mutateAsync({ gpx, payload })
      setDoneId(res.course_id)
      showToast('저장했어요')
    } catch (err) {
      const f = toApiFailure(err)
      const body = f.body as { deficiencies?: CourseDeficiency[] } | undefined
      if (f.status === 422 && body?.deficiencies?.length) {
        applyDeficiencies(body.deficiencies)
        setFailure(f.message)
      } else setFailure(f.message)
    }
  }

  const rowMsg = (key: string, cols: number) =>
    errs[key] ? (
      <tr className="ad-row-msg"><td colSpan={cols} data-first-error><Icon name="warning" /> {errs[key]}</td></tr>
    ) : null
  const busy = upload.isPending || register.isPending

  return (
    <>
      <h1 className="ad-title">코스 등록</h1>
      {failure && <Banner tone="danger">{failure}</Banner>}
      {doneId && <Banner tone="ok">코스가 등록됐어요(코스 번호 {doneId})</Banner>}
      <form className="ad-stack" onSubmit={(e) => void onSubmit(e)} noValidate>
        <div className="ad-form-row">
          <Field label="코스 이름" value={name} error={errs.name} onChange={(e) => setName(e.target.value)} />
          <Field label="구별 이름" value={distinct} hint="같은 이름 코스가 있을 때만 적어요" onChange={(e) => setDistinct(e.target.value)} />
          <SelectField label="지역" value={regionValue} onChange={(e) => setRegion(e.target.value)}>
            {(regions.data?.regions ?? []).map((r) => <option key={r.region_code} value={r.region_code}>{r.label}</option>)}
          </SelectField>
          <SelectField label="잰 계절" value={season} onChange={(e) => setSeason(e.target.value as Season)}>
            {(Object.keys(SEASONS) as Season[]).map((s) => <option key={s} value={s}>{SEASONS[s]}</option>)}
          </SelectField>
        </div>
        {regions.isError && <Banner tone="warn">지역 목록을 불러오지 못했어요. 잠시 뒤에 다시 열어 주세요</Banner>}

        <div className="ad-field">
          <span className="ad-label">걸은 경로 파일(GPX)</span>
          <div className="ad-file-line">
            <FilePick label="파일 올리기" icon="download" accept=".gpx,application/gpx+xml" describedBy={errs.gpx ? 'gpx-err' : undefined} onFiles={(f) => setGpx(f[0] ?? null)} />
            {gpx && <span className="ad-mark ad-mark--ok"><Icon name="check" />{gpx.name}</span>}
          </div>
          {errs.gpx && <ErrorText id="gpx-err">{errs.gpx}</ErrorText>}
        </div>
        <div className="ad-field">
          <span className="ad-label">코스 사진(JPG · PNG)</span>
          <div className="ad-file-line">
            <FilePick label="사진 올리기" icon="camera" accept="image/jpeg,image/png" multiple describedBy={errs.photos ? 'photos-err' : undefined} onFiles={(f) => setCoursePhotos(f)} />
            {coursePhotos.length > 0 && <span className="ad-mark ad-mark--ok"><Icon name="check" />{coursePhotos.length}장</span>}
          </div>
          {errs.photos && <ErrorText id="photos-err">{errs.photos}</ErrorText>}
        </div>

        <div className="ad-table-wrap">
          <table className="ad-table" style={{ minWidth: 1100 }}>
            <caption>쉴곳 순서와 쉴곳 사이 표준시간</caption>
            <thead>
              <tr><th scope="col">쉴곳 순서</th><th scope="col">이름</th><th scope="col">종류</th><th scope="col">앞 쉴곳에서(분)</th><th scope="col">위도</th><th scope="col">경도</th><th scope="col">코스 밖</th><th scope="col">접근로(분)</th><th scope="col">사진</th></tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <FragmentRows key={i}>
                  <tr className={errs[`row-${i}`] ? 'ad-row-err' : undefined}>
                    <td>{i + 1}</td>
                    <td><input className="ad-input" aria-label={`${i + 1}번 쉴곳 이름`} value={r.name} onChange={(e) => setRow(i, { name: e.target.value })} /></td>
                    <td>
                      <select className="ad-select" aria-label={`${i + 1}번 쉴곳 종류`} value={r.type} onChange={(e) => setRow(i, { type: e.target.value as ShelterType })}>
                        {(Object.keys(KIND) as ShelterType[]).map((k) => <option key={k} value={k}>{KIND[k]}</option>)}
                      </select>
                    </td>
                    <td><input className="ad-input" type="number" min={0} max={MAX_GAP} inputMode="numeric" aria-label={`${i + 1}번 쉴곳 앞 쉴곳에서 분`} value={r.minutes} onChange={(e) => setRow(i, { minutes: e.target.value })} /></td>
                    <td><input className="ad-input" type="number" step="any" aria-label={`${i + 1}번 쉴곳 위도`} value={r.lat} onChange={(e) => setRow(i, { lat: e.target.value })} /></td>
                    <td><input className="ad-input" type="number" step="any" aria-label={`${i + 1}번 쉴곳 경도`} value={r.lng} onChange={(e) => setRow(i, { lng: e.target.value })} /></td>
                    <td><input type="checkbox" style={{ width: 24, height: 24 }} aria-label={`${i + 1}번 쉴곳 코스 밖`} checked={r.offCourse} onChange={(e) => setRow(i, { offCourse: e.target.checked })} /></td>
                    <td><input className="ad-input" type="number" min={0} disabled={!r.offCourse} aria-label={`${i + 1}번 쉴곳 접근로 분`} value={r.access} onChange={(e) => setRow(i, { access: e.target.value })} /></td>
                    <td>
                      <FilePick label={r.photo ? '바꾸기' : '올리기'} icon="camera" accept="image/jpeg,image/png" onFiles={(f) => setRow(i, { photo: f[0] ?? null })} />
                      {r.photo && <span className="ad-mark ad-mark--ok"><Icon name="check" /><span className="sr-only-ad">있음</span></span>}
                    </td>
                  </tr>
                  {rowMsg(`row-${i}`, 9)}
                </FragmentRows>
              ))}
              <tr className={errs.end ? 'ad-row-err' : undefined}>
                <td>도착</td><td>도착점</td><td>-</td>
                <td><input className="ad-input" type="number" min={0} max={MAX_GAP} inputMode="numeric" aria-label="도착점 앞 쉴곳에서 분" value={endMinutes} onChange={(e) => setEndMinutes(e.target.value)} /></td>
                <td colSpan={5} />
              </tr>
              {rowMsg('end', 9)}
            </tbody>
          </table>
        </div>
        <div className="ad-file-line">
          <Btn kind="secondary" onClick={() => setRows([...rows, newRow()])}>+ 쉴곳 더하기</Btn>
          <Btn kind="secondary" onClick={() => setMids([...mids, { segment: '0', name: '', minutes: '', lat: '', lng: '' }])}>+ 중간 지점 더하기(고개 · 꺾이는 곳, 고를 때만)</Btn>
          {rows.length > 1 && <Btn kind="secondary" onClick={() => setRows(rows.slice(0, -1))}>마지막 쉴곳 빼기</Btn>}
        </div>

        {mids.length > 0 && (
          <div className="ad-table-wrap">
            <table className="ad-table">
              <caption>중간 지점(구간 안 고개 · 꺾이는 곳)</caption>
              <thead><tr><th scope="col">구간</th><th scope="col">이름</th><th scope="col">구간 시작부터(분)</th><th scope="col">위도</th><th scope="col">경도</th></tr></thead>
              <tbody>
                {mids.map((m, k) => {
                  const set = (patch: Partial<Mid>) => setMids(mids.map((x, j) => (j === k ? { ...x, ...patch } : x)))
                  return (
                    <tr key={k}>
                      <td>
                        <select className="ad-select" aria-label={`${k + 1}번 중간 지점 구간`} value={m.segment} onChange={(e) => set({ segment: e.target.value })}>
                          {[...rows.map((_, i) => i), rows.length].map((i) => <option key={i} value={i}>{i === rows.length ? '마지막 쉴곳 → 도착점' : `${i + 1}번 쉴곳 앞`}</option>)}
                        </select>
                      </td>
                      <td><input className="ad-input" aria-label={`${k + 1}번 중간 지점 이름`} value={m.name} onChange={(e) => set({ name: e.target.value })} /></td>
                      <td><input className="ad-input" type="number" min={0} aria-label={`${k + 1}번 중간 지점 분`} value={m.minutes} onChange={(e) => set({ minutes: e.target.value })} /></td>
                      <td><input className="ad-input" type="number" step="any" aria-label={`${k + 1}번 중간 지점 위도`} value={m.lat} onChange={(e) => set({ lat: e.target.value })} /></td>
                      <td><input className="ad-input" type="number" step="any" aria-label={`${k + 1}번 중간 지점 경도`} value={m.lng} onChange={(e) => set({ lng: e.target.value })} /></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        <fieldset className="ad-fieldset">
          <legend>통제 정보 출처</legend>
          {SOURCES.map((s) => (
            <label className="ad-check" key={s}>
              <input type="checkbox" checked={sources.includes(s)} onChange={(e) => setSources(e.target.checked ? [...sources, s] : sources.filter((x) => x !== s))} />
              {CONTROL_SOURCE_NAME[s]}
            </label>
          ))}
        </fieldset>
        {errs.sources && <ErrorText>{errs.sources}</ErrorText>}
        {errs.form && <ErrorText>{errs.form}</ErrorText>}

        <p className="ad-sub" style={{ margin: 0 }}>확인한 사람 · 날짜: {checker} · {today}(저절로)</p>
        <div><Btn type="submit" disabled={busy}>{busy ? '등록 중이에요' : '등록'}</Btn></div>
      </form>
    </>
  )
}

function FragmentRows({ children }: { children: React.ReactNode }) {
  return <>{children}</>
}

/** 61 코스 등록. 코스 관리 역할. 지도 위에 그리는 기능 없음(경로 파일 올리기만) */
export default function Page61Course() {
  return <RoleGate need="COURSE_MANAGER"><Content /></RoleGate>
}

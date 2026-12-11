import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import type { AgeBand, WalkingPaceOption } from '@/services/api/child'
import { isValidCoupleName } from '../format'
import { useConfigBundle, useNicknameSuggestion, usePrepareProfile } from '../hooks/useChild'
import { useChildStore } from '../store'
import { Banner, Btn, Choice, Chips, ErrorLine, Headline, Steps, TextField } from '../_parts/Controls'
import Screen from '../_parts/Screen'

const AGES: { value: AgeBand; label: string }[] = [
  { value: 'FIFTIES_EARLY', label: '50대 초반' },
  { value: 'FIFTIES_MID', label: '50대 중반' },
  { value: 'FIFTIES_LATE', label: '50대 후반' },
  { value: 'SIXTIES_EARLY', label: '60대 초반' },
  { value: 'SIXTIES_MID', label: '60대 중반' },
  { value: 'SIXTIES_LATE', label: '60대 후반' },
]
// 생활 표현만 보임(상 · 중 · 하 글자 없음)
const PACES: { value: WalkingPaceOption; label: string }[] = [
  { value: 'BRISK', label: '보통보다 빠르게' },
  { value: 'STEADY', label: '보통으로' },
  { value: 'GENTLE', label: '천천히 쉬엄쉬엄' },
]

interface Pick { age: AgeBand | ''; pace: WalkingPaceOption | '' }

/** 43 두 분 정보 준비. 병 · 아픈 곳 · 몸 상태를 묻는 칸은 없음 */
export default function Page43Profile() {
  const navigate = useNavigate()
  const parents = useChildStore((s) => s.parents)
  const targets = parents.filter((p) => p.status === 'CODE_SENT')
  const suggestion = useNicknameSuggestion()
  const config = useConfigBundle()
  const prepare = usePrepareProfile()
  const [typed, setTyped] = useState('')
  const [nameTouched, setNameTouched] = useState(false)
  const [picks, setPicks] = useState<Record<string, Pick>>({})
  const [region, setRegion] = useState('')
  const [nameError, setNameError] = useState('')
  const [missing, setMissing] = useState<string[]>([])
  const [failure, setFailure] = useState('')

  // 직접 쓰기 전에는 추천 이름을 보여 주고, 쓰기 시작하면 쓴 값을 씀
  const name = nameTouched ? typed : (suggestion.data?.suggested_nickname ?? '')

  if (targets.length === 0) return <Navigate to="/c/40" replace />

  const pickOf = (phone: string): Pick => picks[phone] ?? { age: '', pace: '' }
  const update = (phone: string, patch: Partial<Pick>) => setPicks({ ...picks, [phone]: { ...pickOf(phone), ...patch } })

  const onDone = () => {
    setFailure('')
    const nameOk = isValidCoupleName(name.trim())
    setNameError(nameOk ? '' : '한글 · 영어 · 숫자 10자 이내, 띄어쓰기는 한 칸까지')
    const lack = targets.filter((p) => !pickOf(p.phone).age || !pickOf(p.phone).pace).map((p) => p.phone)
    setMissing(lack)
    if (!nameOk || lack.length) return
    prepare.mutate(
      {
        couple_nickname: name.trim(),
        parents: targets.map((p) => ({
          phone_number: p.phone,
          age_band: pickOf(p.phone).age as AgeBand,
          walking_pace: pickOf(p.phone).pace as WalkingPaceOption,
        })),
        ...(region ? { region_code: region } : {}),
      },
      { onSuccess: () => navigate('/c/44'), onError: (e) => setFailure(toApiFailure(e).message) },
    )
  }

  return (
    <Screen
      title="두 분 정보 준비"
      back="/c/42"
      cta={
        <>
          {failure && <Banner tone="warn" icon="alert">{failure}</Banner>}
          <Btn disabled={prepare.isPending} onClick={onDone}>{prepare.isPending ? '저장 중이에요' : '준비 끝'}</Btn>
        </>
      }
    >
      <Steps now={3} total={4} />
      <Headline title="부모님이 다시 넣지 않게 미리 준비해 드려요" sub="부모님이 앱을 처음 여실 때 그대로 보여요" />
      <div className="ch-card ch-mt-16">
        <TextField
          label="부부 이름"
          value={name}
          maxLength={12}
          error={nameError}
          help="한글 · 영어 · 숫자 10자 이내, 띄어쓰기는 한 칸까지"
          onChange={(v) => { setNameTouched(true); setTyped(v) }}
        />
        <div className="ch-mt-12">
          <Btn kind="tonal" small icon="refresh" disabled={suggestion.isFetching} onClick={() => { setNameTouched(false); void suggestion.refetch() }}>
            다른 이름 추천
          </Btn>
        </div>
      </div>
      <div className="ch-stack ch-mt-12">
        {targets.map((p) => {
          const pk = pickOf(p.phone)
          return (
            <div className="ch-card" key={p.phone}>
              <div className="ch-card-title" style={{ fontSize: 24 }}>{p.appellation}</div>
              <div className="ch-label ch-mt-16">나이대</div>
              <div className="ch-mt-8">
                <Chips grid label={`${p.appellation} 나이대`} items={AGES} value={pk.age} onPick={(v) => update(p.phone, { age: v as AgeBand })} />
              </div>
              <div className="ch-label" style={{ marginTop: 24 }}>걸음 빠르기</div>
              <div className="ch-choices ch-mt-8" role="radiogroup" aria-label={`${p.appellation} 걸음 빠르기`}>
                {PACES.map((o) => (
                  <Choice key={o.value} mode="radio" label={o.label} checked={pk.pace === o.value} onClick={() => update(p.phone, { pace: o.value })} />
                ))}
              </div>
              {missing.includes(p.phone) && (
                <div className="ch-mt-8"><ErrorLine>{p.appellation} 나이대와 걸음 빠르기를 골라 주세요</ErrorLine></div>
              )}
            </div>
          )
        })}
      </div>
      <h2 className="ch-section-title">
        추천 지역 <span className="ch-sub" style={{ font: '400 18px/1.4 var(--font-sans)' }}>고르지 않아도 돼요</span>
      </h2>
      {config.isError && <p className="ch-note">지역 목록을 불러오지 못했어요. 고르지 않고 넘어가도 돼요</p>}
      {config.data && (
        <Chips
          label="추천 지역"
          items={config.data.regions.map((r) => ({ value: r.region_code, label: r.label }))}
          value={region}
          onPick={(v) => setRegion(v === region ? '' : v)}
        />
      )}
      <div className="ch-mt-24">
        <Banner tone="neutral" icon="clock">부모님이 7일 안에 시작하지 않으시면 넣은 정보는 저절로 지워져요</Banner>
      </div>
    </Screen>
  )
}

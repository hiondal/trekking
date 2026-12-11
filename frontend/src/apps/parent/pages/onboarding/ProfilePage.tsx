import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import {
  Button,
  Choice,
  Choices,
  Chip,
  Cta,
  ErrorLine,
  Headline,
  KeyValue,
  LoadError,
  Loading,
  Screen,
  ScreenBody,
  Steps,
  TopBar,
} from '@/components/common'
import { useConsentForm, useSubmitConsent } from '@/hooks/useMember'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import type { AgeBand, ProfileCorrection, WalkingPaceOption } from '@/services/api/member'
import { useDeviceStore } from '@/store'
import { AGE_LABEL, PACE_OPTIONS } from '../../format'
import { P1 } from '../../paths'
import { pickConsentDocs } from './consentDocs'

/** 부부 이름 규칙: 한글 · 영어 · 숫자, 단어 사이 띄어쓰기 한 칸, 띄어쓰기 포함 10자 이하(설계서 pattern) */
const NAME_RE = /^[가-힣A-Za-z0-9]+( [가-힣A-Za-z0-9]+)*$/
const NAME_MAX = 10
const AGE_ORDER = Object.keys(AGE_LABEL) as AgeBand[]

/** 04 내 정보 확인: 자녀가 준비한 정보 확인 + 걸음 빠르기 동의(꼭). 배우자 정보는 보이지 않음 */
export default function ProfilePage() {
  const navigate = useNavigate()
  const loc = useLocation()
  const toast = useToast()
  const agreed = (loc.state as { personalAgreed?: boolean } | null)?.personalAgreed === true
  const form = useConsentForm(agreed)
  const submit = useSubmitConsent()
  const setProfileLabel = useDeviceStore((s) => s.setProfileLabel)
  const setLocationConsentDoc = useDeviceStore((s) => s.setLocationConsentDoc)
  const [on, setOn] = useState(false)
  const [need, setNeed] = useState(false)
  const [edit, setEdit] = useState(false)
  const [corr, setCorr] = useState<ProfileCorrection>({})
  const [draft, setDraft] = useState<{ name: string; age: AgeBand; pace: WalkingPaceOption } | null>(null)
  const [nameErr, setNameErr] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  // 03에서 개인정보 동의 없이 바로 들어오면 03으로
  if (!agreed) return <Navigate to={P1.consent} replace />

  const bar = <TopBar title="내 정보 확인" home={false} back={P1.consent} />
  if (form.isPending) {
    return (
      <Screen>
        {bar}
        <Loading />
      </Screen>
    )
  }
  if (form.isError) {
    return (
      <Screen>
        {bar}
        <LoadError message={errorMessage(form.error)} onRetry={() => form.refetch()} />
      </Screen>
    )
  }

  const p = form.data.my_profile
  const { personal, fitness, location } = pickConsentDocs(form.data)
  const name = corr.couple_nickname ?? p.couple_nickname
  const age = corr.age_band ?? p.age_band
  const pace = corr.walking_pace ?? p.walking_pace
  const paceText = corr.walking_pace ? (PACE_OPTIONS.find((o) => o.value === corr.walking_pace)?.title ?? p.walking_pace_description) : p.walking_pace_description

  const confirm = () => {
    if (!on || !personal || !fitness) {
      setNeed(true)
      return
    }
    setErr(null)
    const changed = Object.keys(corr).length > 0
    submit.mutate(
      {
        decision: 'AGREE',
        consents: [
          { consent_type: personal.consent_type, version: personal.version, agreed: true },
          { consent_type: fitness.consent_type, version: fitness.version, agreed: true },
        ],
        profile_confirmation: changed ? 'CORRECT' : 'CONFIRMED',
        corrections: changed ? corr : undefined,
      },
      {
        onSuccess: (res) => {
          setProfileLabel(name, p.appellation)
          setLocationConsentDoc(
            location ? { version: location.version, title: location.title, summary: location.summary, documentUrl: location.document_url ?? null } : null,
          )
          if (res.next_step === 'START_OVER') navigate(P1.intro, { replace: true })
          else navigate(P1.pinNew, { replace: true })
        },
        onError: (e) => setErr(errorMessage(e)),
      },
    )
  }

  if (edit && draft) {
    const save = () => {
      const n = draft.name.trim()
      // 이름을 고치지 않았다면 자녀분이 준비한 이름(띄어쓰기 포함)을 그대로 두고, 고친 이름만 규칙을 확인함
      if (n !== p.couple_nickname && (n.length > NAME_MAX || !NAME_RE.test(n))) {
        setNameErr(true)
        return
      }
      const next: ProfileCorrection = {}
      if (n !== p.couple_nickname) next.couple_nickname = n
      if (draft.age !== p.age_band) next.age_band = draft.age
      if (draft.pace !== p.walking_pace) next.walking_pace = draft.pace
      setCorr(next)
      setEdit(false)
      toast('고친 대로 저장했어요')
    }
    return (
      <Screen>
        <TopBar title="내 정보 고치기" home={false} back={false} />
        <ScreenBody>
          <Steps current={2} total={2} />
          <div className="mt-16">
            <Headline title="고칠 것만 바꿔 주세요" text="바꾸지 않은 것은 그대로 둬요" />
          </div>
          <div className="stack-lg mt-24">
            <div className="field">
              <label htmlFor="coupleName">부부 이름</label>
              <div className={`input-box${nameErr ? ' error' : ''}`}>
                <input
                  id="coupleName"
                  type="text"
                  value={draft.name}
                  maxLength={20}
                  aria-invalid={nameErr || undefined}
                  onChange={(e) => {
                    setDraft({ ...draft, name: e.target.value })
                    setNameErr(false)
                  }}
                />
              </div>
              {nameErr ? <ErrorLine>부부 이름은 한글 · 영어 · 숫자 10자 이내, 띄어쓰기는 한 칸까지만 적어 주세요</ErrorLine> : null}
              <p className="f-help">한글 · 영어 · 숫자 10자 이내, 띄어쓰기는 한 칸까지</p>
            </div>
            <div className="field">
              <span className="f-label">나이대</span>
              <div className="chips" role="radiogroup" aria-label="나이대">
                {AGE_ORDER.map((a) => (
                  <Chip key={a} on={draft.age === a} onClick={() => setDraft({ ...draft, age: a })}>
                    {AGE_LABEL[a]}
                  </Chip>
                ))}
              </div>
            </div>
            <div className="field">
              <span className="f-label">걸음 빠르기</span>
              <Choices label="걸음 빠르기">
                {PACE_OPTIONS.map((o) => (
                  <Choice key={o.value} title={o.title} sub={o.sub} checked={draft.pace === o.value} onToggle={() => setDraft({ ...draft, pace: o.value })} />
                ))}
              </Choices>
            </div>
          </div>
        </ScreenBody>
        <Cta>
          <Button onClick={save}>고친 대로 저장</Button>
          <Button kind="ghost" onClick={() => setEdit(false)}>
            그대로 둘게요
          </Button>
        </Cta>
      </Screen>
    )
  }

  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Steps current={2} total={2} />
        <div className="mt-16">
          <Headline
            title={
              <>
                자녀분이 이렇게 준비했어요
                <br />
                맞나요?
              </>
            }
          />
        </div>
        <div className="card mt-24" style={{ padding: '8px 20px' }}>
          <KeyValue pairs={[['부부 이름', name], ['나이대', AGE_LABEL[age]], ['걸음 빠르기', paceText]]} />
        </div>
        <p className="body-sm muted" style={{ margin: '10px 4px 0' }}>
          배우자분 정보는 배우자분 휴대폰에서 따로 확인해요
        </p>
        <div className="mt-24">
          <div className="card" style={{ padding: 8, boxShadow: need && !on ? 'inset 0 0 0 2.5px var(--danger)' : undefined }}>
            <Choice
              multi
              plain
              checked={on}
              onToggle={() => {
                setOn(!on)
                if (!on) setNeed(false)
              }}
              title={fitness ? `${fitness.title}(꼭)` : '걸음 빠르기 정보로 길을 고르는 데 동의해요(꼭)'}
              sub={fitness?.summary ?? '두 분 걸음에 맞춘 길을 고를 때만 써요'}
            />
          </div>
        </div>
        {need && !on ? (
          <div className="mt-12">
            <ErrorLine>두 분 걸음에 맞춘 길을 고르려면 꼭 필요해요</ErrorLine>
          </div>
        ) : null}
        {err ? (
          <div className="mt-12">
            <ErrorLine>{err}</ErrorLine>
          </div>
        ) : null}
      </ScreenBody>
      <Cta>
        <Button onClick={confirm} loading={submit.isPending}>
          맞아요
        </Button>
        <Button
          kind="secondary"
          onClick={() => {
            setDraft({ name, age, pace })
            setNameErr(false)
            setEdit(true)
          }}
        >
          고칠게요
        </Button>
      </Cta>
    </Screen>
  )
}

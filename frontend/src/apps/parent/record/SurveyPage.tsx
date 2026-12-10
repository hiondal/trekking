/**
 * 30 세 가지 질문. 두 분 각자 따로 답하고 답은 배우자 · 자녀에게 보이지 않음(포인트 없음).
 * 질문 글 · 보기는 설정 묶음(survey_questions)에서 읽음. 순서대로 1번 = 끝까지 함께 걸었는지,
 * 2번 = 참은 일이 있었는지(+ 이유), 3번 = 만족(보기 위에서부터 5 ~ 1점)으로 보냄(SurveyAnswerRequest).
 * [건너뛰기] 한 번 또는 마지막 질문을 마치면 31로
 */
import { useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import Choice, { Choices } from '@/components/common/Choice'
import Icon from '@/components/common/Icon'
import { Loading } from '@/components/common/LoadState'
import TopBar from '@/components/common/TopBar'
import { Cta, ErrorLine, Headline, SectionTitle } from '@/components/common/Text'
import { useLatestConfigBundle } from '@/hooks/useBundles'
import { toApiFailure } from '@/services/api/apiError'
import { submitSurveyAnswer, type SurveyAnswerRequest } from '@/services/api/outing'
import { P2 } from '../walk/_parts/paths'

type Reason = NonNullable<SurveyAnswerRequest['held_back_reason']>
/** 2번 질문 '있었어요' 뒤 이유(API 고정 값 2개) */
const REASONS: { value: Reason; label: string }[] = [
  { value: 'COULD_NOT_SAY', label: '말을 못 해서' },
  { value: 'DID_NOT_KNOW_WHERE', label: '어디 있는지 몰라서' },
]
/** 만족 질문 가장 높은 점수(5점 척도) */
const SATISFACTION_TOP = 5

function Face({ k }: { k: number }) {
  return (
    <svg className="ic" viewBox="0 0 24 24" style={{ width: 36, height: 36, color: 'var(--primary)' }} aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      <path d="M8.5 9.5h.01M15.5 9.5h.01" strokeWidth={3} />
      <path d={`M8 15.5 Q12 ${(15.5 + k * 1.6).toFixed(1)} 16 15.5`} />
    </svg>
  )
}

export default function SurveyPage() {
  const { outingId = '' } = useParams()
  const [sp] = useSearchParams()
  const fromNotice = sp.get('from') === 'notice'
  const navigate = useNavigate()
  const config = useLatestConfigBundle()
  const questions = config.data?.survey_questions ?? []
  const [step, setStep] = useState(0)
  const [picks, setPicks] = useState<(number | null)[]>([])
  const [reason, setReason] = useState<Reason | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const total = questions.length
  const q = questions[step]
  const pick = picks[step] ?? null

  const send = async (body: SurveyAnswerRequest) => {
    setBusy(true)
    setError(null)
    try {
      await submitSurveyAnswer(outingId, body)
      navigate(P2.done(outingId), { replace: true })
    } catch (e) {
      setError(toApiFailure(e).message)
    } finally {
      setBusy(false)
    }
  }

  const answers = (): SurveyAnswerRequest => {
    const yes = (i: number) => (picks[i] == null ? null : picks[i] === 0)
    const sat = picks[2]
    const satCount = questions[2]?.choices?.length ?? 0
    return {
      skipped: false,
      walked_together_to_end: yes(0),
      held_back: yes(1),
      held_back_reason: yes(1) ? reason : null,
      satisfaction: sat == null || !satCount ? null : Math.round(SATISFACTION_TOP - (sat * (SATISFACTION_TOP - 1)) / Math.max(1, satCount - 1)),
    }
  }

  const next = () => {
    if (step + 1 < total) setStep(step + 1)
    else void send(answers())
  }

  const choose = (i: number) => {
    const copy = [...picks]
    copy[step] = i
    setPicks(copy)
    if (step === 1 && i !== 0) setReason(null)
  }

  if (config.isLoading) return <Loading />

  return (
    <div className="scr" aria-label="세 가지 질문">
      <TopBar
        title="세 가지 질문"
        back={false}
        right={
          total ? (
            <span className="label sub num" style={{ display: 'flex', alignItems: 'center', padding: '0 12px' }}>
              질문 {step + 1}/{total}
            </span>
          ) : null
        }
      />
      <div className="scr-body">
        {total ? (
          <div className="progress" style={{ height: 6 }} aria-hidden="true">
            <i style={{ width: `${((step + 1) / total) * 100}%` }} />
          </div>
        ) : null}
        <div className="mt-16">
          {fromNotice ? (
            <div style={{ marginBottom: 12 }}>
              <Banner tone="info" icon="bell" title="저녁 알림에서 열었어요" text="오늘 나들이, 세 가지만 여쭤봐도 될까요?" />
            </div>
          ) : null}
          {step === 0 ? (
            <div className="card tight row-flex" style={{ alignItems: 'flex-start' }}>
              <span className="ibox sm primary">
                <Icon name="lock" />
              </span>
              <p className="body-sm" style={{ margin: 0 }}>
                답은 서비스를 고치는 데만 쓰고 배우자 · 자녀에게 보이지 않아요. 답하지 않아도 괜찮아요
              </p>
            </div>
          ) : (
            <p className="legal-line" style={{ margin: '0 4px' }}>
              <Icon name="lock" />
              <span>배우자 · 자녀에게 보이지 않아요</span>
            </p>
          )}
        </div>
        {q ? (
          <>
            <div className="mt-16">
              <Headline title={q.text} />
            </div>
            <div className="mt-16">
              <Choices label={q.text}>
                {(q.choices ?? []).map((c, i) => (
                  <Choice
                    key={c}
                    checked={pick === i}
                    onToggle={() => choose(i)}
                    title={
                      step === 2 ? (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 12 }}>
                          <Face k={(q.choices?.length ?? 1) > 1 ? 2 - (4 * i) / ((q.choices?.length ?? 2) - 1) : 0} />
                          {c}
                        </span>
                      ) : (
                        c
                      )
                    }
                  />
                ))}
              </Choices>
            </div>
            {step === 1 && pick === 0 ? (
              <>
                <SectionTitle>어떤 일이었나요?</SectionTitle>
                <p className="body-sm sub" style={{ margin: '-6px 4px 12px' }}>
                  가장 가까운 것을 골라 주세요
                </p>
                <Choices label="어떤 일이었나요?">
                  {REASONS.map((r) => (
                    <Choice key={r.value} checked={reason === r.value} onToggle={() => setReason(r.value)} title={r.label} />
                  ))}
                </Choices>
              </>
            ) : null}
          </>
        ) : (
          <div className="mt-16">
            <Banner tone="warn" icon="download" title="질문을 불러오지 못했어요" text="건너뛰어도 괜찮아요" />
          </div>
        )}
        {error ? (
          <div className="mt-12">
            <ErrorLine>{error}</ErrorLine>
          </div>
        ) : null}
      </div>
      <Cta>
        {q ? (
          <Button loading={busy} onClick={next}>
            {step + 1 === total ? '마치기' : '다음'}
          </Button>
        ) : null}
        <Button kind="ghost" disabled={busy} onClick={() => void send({ skipped: true })}>
          건너뛰기
        </Button>
      </Cta>
    </div>
  )
}

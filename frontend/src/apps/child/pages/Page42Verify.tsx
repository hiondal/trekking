import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import { formatRemain, maskPhone } from '../format'
import { useConfirmVerification, useResendVerification } from '../hooks/useChild'
import { useChildStore, type ParentEntry } from '../store'
import { Banner, Btn, CtaNote, ErrorLine, Headline, OtpInput, Steps } from '../_parts/Controls'
import Icon from '../_parts/Icon'
import Screen from '../_parts/Screen'

type Phase = { kind: 'idle' } | { kind: 'wrong'; remaining?: number; message: string } | { kind: 'locked'; until: number; message: string } | { kind: 'error'; message: string }

/** 풀리는 시각까지 남은 시간을 1초마다 줄여 보임 */
function Countdown({ until, onEnd }: { until: number; onEnd: () => void }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])
  const left = Math.max(0, Math.round((until - now) / 1000))
  useEffect(() => {
    if (left === 0) onEnd()
  }, [left, onEnd])
  return <div className="ch-sub ch-num" style={{ paddingLeft: 30, font: '400 18px/1.5 var(--font-sans)' }}>{formatRemain(left)} 남음</div>
}

function VerifyBlock({ entry }: { entry: ParentEntry }) {
  const confirm = useConfirmVerification()
  const resend = useResendVerification()
  const markConfirmed = useChildStore((s) => s.markConfirmed)
  const showToast = useChildStore((s) => s.showToast)
  const [code, setCode] = useState('')
  const [phase, setPhase] = useState<Phase>({ kind: 'idle' })
  const [resendLeft, setResendLeft] = useState<number | null>(null)

  const locked = phase.kind === 'locked'
  const full = resendLeft === 0

  const onCode = (v: string) => {
    setCode(v)
    if (phase.kind !== 'idle') setPhase({ kind: 'idle' })
    if (v.length < 6) return
    confirm.mutate(
      { phone: entry.phone, code: v },
      {
        onSuccess: (res) => {
          if (res.confirmed) markConfirmed(entry.phone)
          else setPhase({ kind: 'error', message: '아직 확인되지 않았어요. 다시 넣어 주세요' })
        },
        onError: (e) => {
          const f = toApiFailure(e)
          setCode('')
          if (f.status === 423) {
            const until = f.unlockAt ? new Date(f.unlockAt).getTime() : Date.now() + 10 * 60 * 1000
            setPhase({ kind: 'locked', until, message: f.message })
          } else if (f.code === 'CODE_MISMATCH') {
            setPhase({ kind: 'wrong', remaining: f.remainingAttempts, message: f.message })
          } else {
            setPhase({ kind: 'error', message: f.message })
          }
        },
      },
    )
  }

  const onResend = () => {
    resend.mutate(entry.phone, {
      onSuccess: (r) => {
        setResendLeft(r.remaining_today)
        showToast(`${entry.appellation} 휴대폰으로 확인 문자를 다시 보냈어요`)
      },
      onError: (e) => {
        const f = toApiFailure(e)
        if (f.status === 429) setResendLeft(0)
        else setPhase({ kind: 'error', message: f.message })
      },
    })
  }

  const msgId = `verify-msg-${entry.phone.slice(-4)}`
  return (
    <div className="ch-card">
      <div className="ch-row-flex" style={{ justifyContent: 'space-between', marginBottom: 12 }}>
        <span className="ch-card-title">{entry.appellation}</span>
        <span className="ch-sub ch-num" style={{ font: '400 18px/1.5 var(--font-sans)' }}>{maskPhone(entry.phone)}</span>
      </div>
      {entry.confirmed ? (
        <>
          <OtpInput label={`${entry.appellation} 확인번호`} value="" onChange={() => undefined} disabled />
          <div className="ch-row-flex ch-mt-12" style={{ color: 'var(--primary)', font: '700 20px/1.4 var(--font-sans)', gap: 8 }}>
            <Icon name="checkCircle" />
            <span>문자 수신 확인 완료</span>
          </div>
        </>
      ) : (
        <>
          <OtpInput
            label={`${entry.appellation} 확인번호 6자리 넣기`}
            value={code}
            onChange={onCode}
            disabled={locked || confirm.isPending}
            error={phase.kind === 'wrong' || locked}
            describedBy={phase.kind === 'idle' ? undefined : msgId}
          />
          {phase.kind === 'wrong' && (
            <div className="ch-mt-12">
              <ErrorLine id={msgId}>{phase.remaining != null ? `번호가 달라요. ${phase.remaining}번 더 넣을 수 있어요` : phase.message}</ErrorLine>
            </div>
          )}
          {phase.kind === 'locked' && (
            <>
              <div className="ch-mt-12"><ErrorLine id={msgId}>{phase.message}</ErrorLine></div>
              <Countdown until={phase.until} onEnd={() => setPhase({ kind: 'idle' })} />
            </>
          )}
          {phase.kind === 'error' && <div className="ch-mt-12"><ErrorLine id={msgId}>{phase.message}</ErrorLine></div>}
          <div className="ch-mt-12">
            <div className="ch-row-flex">
              <Btn kind="secondary" small icon="refresh" disabled={locked || full || resend.isPending} onClick={onResend}>다시 보내기</Btn>
              {resendLeft != null && !full && <span className="ch-sub">오늘 {resendLeft}번 남음</span>}
            </div>
            {full && <p className="ch-note" style={{ paddingLeft: 0 }}>오늘은 더 보낼 수 없어요. 내일 다시 해 주세요</p>}
          </div>
        </>
      )}
    </div>
  )
}

/** 42 문자 확인번호 넣기. 부모님이 읽어 준 숫자 6자리를 자녀가 넣음(문자 수신 확인) */
export default function Page42Verify() {
  const parents = useChildStore((s) => s.parents)
  if (parents.length === 0) return <Navigate to="/c/40" replace />

  const targets = parents.filter((p) => p.status === 'CODE_SENT')
  const stopped = parents.filter((p) => p.status === 'ALREADY_REGISTERED')
  const waiting = targets.filter((p) => !p.confirmed)
  const ready = waiting.length === 0
  const note = ready ? '' : targets.length > 1 && waiting.length === 1 ? `${waiting[0].appellation} 번호를 아직 확인하지 못했어요` : '모두 확인되면 다음으로 갈 수 있어요'

  return (
    <Screen
      title="확인번호 넣기"
      back="/c/40"
      cta={
        <>
          {note && <CtaNote>{note}</CtaNote>}
          <Btn to="/c/43" disabled={!ready}>다음</Btn>
        </>
      }
    >
      <Steps now={2} total={4} />
      <Headline title="부모님 휴대폰에 온 숫자 6자리를 받아서 넣어 주세요" sub="부모님께 전화로 여쭤보고 넣으면 돼요" />
      {stopped.length > 0 && (
        <div className="ch-mt-16">
          <Banner tone="info">
            {stopped.map((p) => p.appellation).join(' · ')} 번호는 이미 가입되어 있어서 여기서 멈췄어요. 나머지 번호만 다음으로 가요
          </Banner>
        </div>
      )}
      <div className="ch-stack ch-mt-16">
        {targets.map((p) => (
          <VerifyBlock key={p.phone} entry={p} />
        ))}
      </div>
      <p className="ch-note ch-mt-16">문자를 받을 수 있는 번호인지만 확인해요</p>
    </Screen>
  )
}

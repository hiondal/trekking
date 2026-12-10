import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import { useRequestDeviceCode, useVerifyDevice } from '../hooks/useChild'
import { useChildStore } from '../store'
import { Btn, ErrorLine, Headline, Help, OtpInput } from '../_parts/Controls'
import Countdown from '../_parts/Countdown'
import Screen from '../_parts/Screen'

type Phase = { kind: 'idle' } | { kind: 'wrong'; text: string } | { kind: 'locked'; until: number; text: string } | { kind: 'error'; text: string }

/** 49 내 번호 확인. 처음 연 휴대폰과 다른 휴대폰에서 링크를 열면 자녀 번호로 온 확인번호를 넣음 */
export default function Page49DeviceCheck() {
  const navigate = useNavigate()
  const from = ((useLocation().state ?? {}) as { from?: string }).from
  const target = `/c/${from ?? '45'}`
  const verify = useVerifyDevice()
  const requestCode = useRequestDeviceCode()
  const showToast = useChildStore((s) => s.showToast)
  const [code, setCode] = useState('')
  const [phase, setPhase] = useState<Phase>({ kind: 'idle' })
  const asked = useRef(false)

  const askCode = (announce: boolean) => {
    requestCode.mutate(undefined, {
      // 이미 확인된 휴대폰이면 바로 원래 화면으로
      onSuccess: () => navigate(target, { replace: true }),
      onError: (e) => {
        const f = toApiFailure(e)
        if (f.code === 'CHILD_DEVICE_VERIFICATION_REQUIRED') {
          if (announce) showToast('확인번호를 문자로 다시 보냈어요')
        } else if (f.status === 401) navigate('/c/48', { replace: true })
        else setPhase({ kind: 'error', text: f.message })
      },
    })
  }

  // 이 화면에 바로 들어왔다면(확인번호가 아직 안 갔을 수 있음) 한 번 요청해 문자를 보내게 함
  useEffect(() => {
    if (from || asked.current) return
    asked.current = true
    requestCode.mutate(undefined, {
      onSuccess: () => navigate(target, { replace: true }),
      onError: (e) => {
        const f = toApiFailure(e)
        if (f.status === 401 && f.code !== 'CHILD_DEVICE_VERIFICATION_REQUIRED') navigate('/c/48', { replace: true })
      },
    })
  }, [from, requestCode, navigate, target])

  const locked = phase.kind === 'locked'
  const onConfirm = () => {
    verify.mutate(code, {
      onSuccess: (r) => {
        if (r.verified) navigate(target, { replace: true })
        else setPhase({ kind: 'error', text: '아직 확인되지 않았어요. 다시 넣어 주세요' })
      },
      onError: (e) => {
        const f = toApiFailure(e)
        setCode('')
        if (f.status === 423) setPhase({ kind: 'locked', until: f.unlockAt ? new Date(f.unlockAt).getTime() : Date.now() + 600000, text: f.message })
        else if (f.code === 'CODE_MISMATCH') setPhase({ kind: 'wrong', text: f.remainingAttempts != null ? `번호가 달라요. ${f.remainingAttempts}번 더 넣을 수 있어요` : f.message })
        else if (f.status === 401) navigate('/c/48', { replace: true })
        else setPhase({ kind: 'error', text: f.message })
      },
    })
  }

  return (
    <Screen title="내 번호 확인" cta={<Btn disabled={code.length !== 6 || locked || verify.isPending} onClick={onConfirm}>확인</Btn>}>
      <Headline title="처음 연 휴대폰과 달라요" sub="내 휴대폰 번호로 보낸 확인번호를 넣어 주세요" />
      <div className="ch-card ch-mt-16">
        <div className="ch-field">
          <span className="ch-label">확인번호 6자리</span>
          <OtpInput label="확인번호 6자리" value={code} onChange={(v) => { setCode(v); if (phase.kind !== 'idle') setPhase({ kind: 'idle' }) }} error={phase.kind === 'wrong' || locked} disabled={locked} describedBy="device-msg" />
          {(phase.kind === 'wrong' || phase.kind === 'error' || locked) && <ErrorLine id="device-msg">{phase.text}</ErrorLine>}
          {locked && <Countdown until={phase.until} onEnd={() => setPhase({ kind: 'idle' })} />}
          {phase.kind === 'idle' && <Help id="device-msg">문자로 온 숫자를 넣어 주세요</Help>}
        </div>
        <div className="ch-mt-12">
          <Btn kind="secondary" small disabled={locked || requestCode.isPending} onClick={() => askCode(true)}>확인번호 다시 받기</Btn>
        </div>
      </div>
      <p className="ch-note ch-mt-16">확인되면 보려던 화면으로 바로 가요</p>
    </Screen>
  )
}

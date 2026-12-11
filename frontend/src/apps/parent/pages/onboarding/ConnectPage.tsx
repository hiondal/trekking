import { useEffect, useId, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Banner, Button, Cta, ErrorLine, Headline, Icon, LegalLine, OtpBoxes, Screen, ScreenBody, Sheet, TopBar } from '@/components/common'
import { useConnectFirstDevice } from '@/hooks/useMember'
import { useToast } from '@/hooks/useToast'
import { apiErrorOf, errorMessage } from '@/services/api'
import type { DeviceInfo } from '@/services/api/member'
import { durationLabel, timeLabel } from '../../format'
import { P1 } from '../../paths'
import { SUPPORT_PHONE } from '../family/myInfoText'

const CODE_LEN = 6
const PHONE_RE = /^010\d{8}$/

/** 웹 대체: 앱 푸시 주소 대신 '화면 알림 조회' 표시를 보냄(이 브라우저에 한 번 만들어 둠) */
function webDeviceInfo(): DeviceInfo {
  const ua = navigator.userAgent
  const key = 'swieom-web-push-id'
  let id = localStorage.getItem(key)
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem(key, id)
  }
  return {
    platform: /iPhone|iPad|iPod/i.test(ua) ? 'IOS' : 'ANDROID',
    model: 'web',
    push_token: `web-poll:${id}`,
  }
}

type Block = { kind: 'locked'; unlockAt: string | null; waitMs: number | null } | { kind: 'expired' } | null

/** 02 휴대폰 연결: 자녀가 보낸 문자 속 시작번호 6자리 */
export default function ConnectPage() {
  const navigate = useNavigate()
  const loc = useLocation()
  const cut = (loc.state as { cut?: boolean } | null)?.cut === true
  const connect = useConnectFirstDevice()
  const toast = useToast()
  const [phone, setPhone] = useState('')
  const [code, setCode] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [codeErr, setCodeErr] = useState(false)
  const [block, setBlock] = useState<Block>(null)
  const [sheet, setSheet] = useState(false)
  const [filled, setFilled] = useState(false)
  const errId = useId()

  // 잠김이 풀리는 시각이 되면 다시 넣을 수 있게
  useEffect(() => {
    if (block?.kind !== 'locked' || !block.unlockAt) return
    const ms = new Date(block.unlockAt).getTime() - Date.now()
    const t = setTimeout(() => setBlock(null), Math.max(0, ms))
    return () => clearTimeout(t)
  }, [block])

  // 문자 자동 채움(Web OTP). 지원하는 휴대폰 브라우저에서만 동작
  useEffect(() => {
    if (!('OTPCredential' in window)) return
    const ac = new AbortController()
    navigator.credentials
      .get({ otp: { transport: ['sms'] }, signal: ac.signal } as CredentialRequestOptions)
      .then((c) => {
        const v = (c as unknown as { code?: string } | null)?.code?.replace(/\D/g, '').slice(0, CODE_LEN)
        if (v) {
          setCode(v)
          setFilled(true)
        }
      })
      .catch(() => undefined)
    return () => ac.abort()
  }, [])

  // 전화로 문의하기: 고객 센터 번호가 있으면 휴대폰 전화를 열고, 아직 없으면 그 사실을 알림
  const callSupport = () => {
    if (SUPPORT_PHONE) window.location.href = `tel:${SUPPORT_PHONE.replace(/[^0-9+]/g, '')}`
    else toast('고객 센터 전화번호를 준비하고 있어요. 자녀분께 시작번호를 다시 받아 주세요')
  }

  const locked = block?.kind === 'locked'
  const expired = block?.kind === 'expired'
  const disabled = locked || expired

  const submit = () => {
    const p = phone.replace(/\D/g, '')
    if (!PHONE_RE.test(p)) {
      setErr('휴대폰 번호 11자리를 010부터 넣어 주세요')
      return
    }
    if (code.length < CODE_LEN) {
      setErr('시작번호 6자리를 모두 넣어 주세요')
      document.getElementById('startCode')?.focus()
      return
    }
    connect.mutate(
      { phone_number: p, start_code: code, device: webDeviceInfo() },
      {
        onSuccess: (res) => navigate(res.next_step === 'PIN_SETUP' ? P1.pinNew : P1.consent, { replace: true }),
        onError: (e) => {
          const { status, body } = apiErrorOf(e)
          if (status === 423) {
            setBlock({
            kind: 'locked',
            unlockAt: body?.unlock_at ?? null,
            waitMs: body?.unlock_at ? new Date(body.unlock_at).getTime() - Date.now() : null,
          })
            setErr(null)
            return
          }
          if (status === 410) {
            setBlock({ kind: 'expired' })
            setErr(null)
            return
          }
          setCodeErr(true)
          if (status === 400 && body?.remaining_attempts != null) {
            // 남은 횟수가 0이면 '0번 더'라고 쓰지 않고 번호와 휴대폰 번호를 함께 다시 보도록 안내
            setErr(
              body.remaining_attempts > 0
                ? `문자에 적힌 번호를 다시 확인해 주세요. ${body.remaining_attempts}번 더 넣을 수 있어요`
                : '휴대폰 번호와 문자에 적힌 시작번호를 다시 확인해 주세요',
            )
          } else setErr(errorMessage(e))
        },
      },
    )
  }

  let top = null
  if (locked) {
    const ms = block.waitMs
    top = (
      <Banner
        tone="warn"
        icon="clock"
        title={ms ? `${durationLabel(ms)} 동안 쉬어 가요` : '잠시 쉬어 가요'}
        text={block.unlockAt ? `${timeLabel(block.unlockAt)}에 다시 넣을 수 있어요` : '잠시 뒤 다시 넣어 주세요'}
      />
    )
  } else if (expired) {
    top = (
      <Banner
        tone="warn"
        icon="alert"
        role="alert"
        title="자녀분께 시작번호를 다시 받아 주세요"
        text="시작번호는 정해진 기간이 지나거나 한 번 쓰면 다시 쓸 수 없어요"
      />
    )
  } else if (cut) {
    top = <Banner tone="info" icon="unlink" title="이 휴대폰은 연결이 끊겼어요" text="새 시작번호로 다시 연결해 주세요" />
  }

  let help = null
  if (locked) {
    help = (
      <p className="f-help" style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
        <Icon name="lock" />
        <span>지금은 넣을 수 없어요</span>
      </p>
    )
  } else if (!expired) {
    help = err ? (
      <ErrorLine id={errId}>{err}</ErrorLine>
    ) : filled ? (
      <p className="f-help t-primary" style={{ display: 'flex', gap: 6, alignItems: 'center', fontWeight: 600 }}>
        <Icon name="checkCircle" />
        <span>문자에서 시작번호를 채웠어요</span>
      </p>
    ) : (
      <p className="f-help">문자가 오면 저절로 채워져요</p>
    )
  }

  return (
    <Screen>
      <TopBar title="휴대폰 연결" home={false} back={P1.intro} />
      <ScreenBody>
        <Headline
          title={
            <>
              자녀분이 보낸 문자 속
              <br />
              시작번호를 넣어 주세요
            </>
          }
        />
        {top ? <div className="mt-16">{top}</div> : null}
        <div className="stack-lg mt-24">
          <div className="field">
            <label htmlFor="phoneNo">내 휴대폰 번호</label>
            <div className="input-box">
              <Icon name="smartphone" />
              <input
                id="phoneNo"
                type="tel"
                inputMode="numeric"
                autoComplete="tel"
                placeholder="010부터 11자리"
                value={phone}
                disabled={disabled}
                onChange={(e) => {
                  setPhone(e.target.value.replace(/[^\d-]/g, '').slice(0, 13))
                  setErr(null)
                }}
              />
            </div>
          </div>
          <div className="field">
            <label htmlFor="startCode">시작번호 6자리</label>
            <div style={{ position: 'relative', opacity: disabled ? 0.45 : undefined }}>
              <OtpBoxes value={disabled ? '' : code} error={codeErr} />
              <input
                id="startCode"
                className="visually-hidden-input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={CODE_LEN}
                value={code}
                disabled={disabled}
                aria-label="시작번호 6자리"
                aria-describedby={err ? errId : undefined}
                onChange={(e) => {
                  setCode(e.target.value.replace(/\D/g, '').slice(0, CODE_LEN))
                  setErr(null)
                  setCodeErr(false)
                }}
              />
            </div>
            {help}
          </div>
        </div>
      </ScreenBody>
      <Cta>
        {expired ? (
          <>
            <Button icon="phone" onClick={callSupport}>
              전화로 문의하기
            </Button>
            <Button kind="ghost" onClick={() => navigate(P1.intro, { replace: true })}>
              처음 화면으로
            </Button>
          </>
        ) : (
          <>
            <Button onClick={submit} disabled={locked} loading={connect.isPending}>
              연결하기
            </Button>
            <button type="button" className="link-btn" onClick={() => setSheet(true)} style={{ alignSelf: 'center', color: 'var(--ink-sub)' }}>
              시작번호를 다시 받고 싶어요
            </button>
          </>
        )}
      </Cta>
      {sheet ? (
        <Sheet onClose={() => setSheet(false)} labelledBy="resend-title">
          <h2 id="resend-title">시작번호를 다시 받고 싶어요</h2>
          <p className="sheet-text">
            시작번호는 자녀분이 다시 보내 줄 수 있어요. 자녀분께 &apos;쉬엄쉬엄 시작번호를 다시 보내 줘&apos;라고 말해 주세요
          </p>
          <LegalLine>시작번호는 정해진 기간이 지나거나 한 번 쓰면 다시 쓸 수 없어요</LegalLine>
          <div className="mt-24 stack">
            <Button kind="secondary" icon="phone" onClick={callSupport}>
              전화로 문의하기
            </Button>
            <Button kind="ghost" onClick={() => setSheet(false)}>
              닫기
            </Button>
          </div>
        </Sheet>
      ) : null}
    </Screen>
  )
}

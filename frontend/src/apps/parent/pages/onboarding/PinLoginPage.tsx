import { useCallback, useEffect, useRef, useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Banner, Icon, Keypad, PinDots, Screen, ScreenBody, TopBar, type KeypadKey } from '@/components/common'
import { useLoginWithPin } from '@/hooks/useMember'
import { apiErrorOf, errorMessage } from '@/services/api'
import { clearBundles } from '@/services/offline/bundleDb'
import { useAuthStore, useDeviceStore } from '@/store'
import { durationLabel, timeLabel } from '../../format'
import { P1 } from '../../paths'
import { PIN_LEN, applyKey } from './pinRules'

const FULL_DELAY_MS = 220
const WRONG_CLEAR_MS = 700

/** 06 간편 핀 입력(다음 실행부터). 맞으면 07 메인(또는 보던 화면) */
export default function PinLoginPage() {
  const navigate = useNavigate()
  const loc = useLocation()
  const from = (loc.state as { from?: string } | null)?.from
  const deviceId = useDeviceStore((s) => s.deviceId)
  const couple = useDeviceStore((s) => s.coupleNickname)
  const appellation = useDeviceStore((s) => s.appellation)
  const clearDevice = useDeviceStore((s) => s.clearDevice)
  const accessToken = useAuthStore((s) => s.accessToken)
  const { mutate: loginMutate, isPending: loginPending } = useLoginWithPin()
  const [pin, setPin] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [dotErr, setDotErr] = useState(false)
  const [unlockAt, setUnlockAt] = useState<string | null>(null)
  const [now, setNow] = useState(() => Date.now())
  const busy = useRef(false)

  const lockedMs = unlockAt ? new Date(unlockAt).getTime() - now : 0
  const locked = lockedMs > 0

  // 잠김 동안 1분마다 남은 시간을 다시 셈, 풀리면 숫자판을 다시 켬
  useEffect(() => {
    if (!unlockAt) return
    const t = setInterval(() => setNow(Date.now()), 15_000)
    const end = setTimeout(() => {
      setUnlockAt(null)
      setNow(Date.now())
    }, Math.max(0, new Date(unlockAt).getTime() - Date.now()))
    return () => {
      clearInterval(t)
      clearTimeout(end)
    }
  }, [unlockAt])

  const onFull = useCallback(
    (p: string) => {
      if (!deviceId) return
      loginMutate(
        { deviceId, pin: p },
        {
          onSuccess: () => navigate(from && from !== P1.pin ? from : P1.main, { replace: true }),
          onError: (e) => {
            const { status, body } = apiErrorOf(e)
            if (status === 401) {
              // 끊긴 휴대폰: 이 휴대폰에 남은 길 정보 · 기기 정보를 지우고 02로
              clearDevice()
              clearBundles().catch(() => undefined)
              navigate(P1.connect, { replace: true, state: { cut: true } })
              return
            }
            if (status === 423) {
              setPin('')
              setMsg(null)
              setNow(Date.now())
              setUnlockAt(body?.unlock_at ?? null)
              return
            }
            setDotErr(true)
            setMsg(
              status === 400 && body?.remaining_attempts != null
                ? `숫자가 맞지 않아요. ${body.remaining_attempts}번 더 넣을 수 있어요`
                : errorMessage(e),
            )
            setTimeout(() => {
              setPin('')
              setDotErr(false)
            }, WRONG_CLEAR_MS)
          },
        },
      )
    },
    [deviceId, loginMutate, navigate, from, clearDevice],
  )

  useEffect(() => {
    if (pin.length !== PIN_LEN || busy.current) return
    busy.current = true
    const t = setTimeout(() => {
      busy.current = false
      onFull(pin)
    }, FULL_DELAY_MS)
    return () => {
      clearTimeout(t)
      busy.current = false
    }
  }, [pin, onFull])

  const onKey = useCallback((k: KeypadKey) => {
    setDotErr(false)
    setPin((p) => applyKey(p, k))
  }, [])

  if (accessToken) return <Navigate to={from ?? P1.main} replace />
  if (!deviceId) return <Navigate to={P1.connect} replace />

  const label = [couple, appellation].filter(Boolean).join(' · ')
  return (
    <Screen tone="white">
      <TopBar white title="쉬엄쉬엄" left={null} right={null} />
      <ScreenBody column>
        {label ? (
          <div className="center">
            <span className="badge primary">
              <Icon name="user" />
              {label}
            </span>
          </div>
        ) : null}
        <h1 className="title-1 center" style={{ margin: '16px 0 0' }}>
          숫자 6자리를
          <br />
          넣어 주세요
        </h1>
        {locked && unlockAt ? (
          <>
            <PinDots count={0} dim />
            <div className="mt-8">
              <Banner tone="warn" icon="clock" title={`${durationLabel(lockedMs)} 뒤에 다시 넣을 수 있어요`} text={`${timeLabel(unlockAt)}부터 넣을 수 있어요`} />
            </div>
          </>
        ) : (
          <>
            <PinDots count={pin.length} error={dotErr} />
            <p
              className="body center"
              role="status"
              style={{ margin: '4px 0 0', minHeight: 31, fontWeight: 600, color: msg ? 'var(--danger)' : 'var(--ink-sub)' }}
            >
              {msg ?? ''}
            </p>
          </>
        )}
        <div className="spacer" />
        <p className="body-sm sub center" style={{ margin: '12px 0 0' }}>
          숫자를 잊으셨으면 자녀분께 새 시작번호를
          <br />
          받아 다시 연결해 주세요
        </p>
      </ScreenBody>
      <Keypad onKey={onKey} disabled={locked || loginPending} />
    </Screen>
  )
}

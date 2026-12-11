import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Badge, Keypad, PinDots, Screen, ScreenBody, TopBar, type KeypadKey } from '@/components/common'
import { useSetupPin } from '@/hooks/useMember'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import { P1 } from '../../paths'
import { PIN_LEN, applyKey, isWeakPin } from './pinRules'

const FULL_DELAY_MS = 220
const MISMATCH_CLEAR_MS = 700

/** 05 간편 핀 만들기: 6자리를 두 번 넣어 같으면 첫 로그인 완료 → 07 메인 */
export default function PinSetupPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const { mutate: setupMutate, isPending: setupPending } = useSetupPin()
  const [pin, setPin] = useState('')
  const [first, setFirst] = useState<string | null>(null)
  const [msg, setMsg] = useState<{ text: string; error: boolean } | null>(null)
  const [dotErr, setDotErr] = useState(false)
  const busy = useRef(false)

  const onFull = useCallback(
    (p: string) => {
      if (!first) {
        if (isWeakPin(p)) {
          setPin('')
          setMsg({ text: '쉬운 숫자예요. 다른 숫자를 골라 주세요', error: true })
          return
        }
        setFirst(p)
        setPin('')
        setMsg(null)
        return
      }
      if (p === first) {
        setupMutate(p, {
          onSuccess: () => {
            navigate(P1.main, { replace: true })
            toast('준비가 끝났어요. 두 분 길을 골라 드릴게요')
          },
          onError: (e) => {
            setFirst(null)
            setPin('')
            setMsg({ text: errorMessage(e), error: true })
          },
        })
        return
      }
      // 틀린 값은 즉시 비움(남겨 두면 새 첫 핀으로 다시 읽힘). 점 흔들림만 잠깐 보여 줌
      setFirst(null)
      setPin('')
      setDotErr(true)
      setMsg({ text: '두 번 넣은 숫자가 달라요. 처음부터 다시 넣어 주세요', error: true })
      setTimeout(() => setDotErr(false), MISMATCH_CLEAR_MS)
    },
    [first, setupMutate, navigate, toast],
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
    setPin((p) => (p.length >= PIN_LEN && /^\d$/.test(k) ? p : applyKey(p, k)))
  }, [])

  return (
    <Screen tone="white">
      <TopBar title="간편 핀 만들기" white home={false} back={P1.profile} />
      <ScreenBody column>
        <div className="center">
          <Badge tone="primary" icon="sparkle">
            거의 다 됐어요
          </Badge>
        </div>
        <div className="center mt-16" aria-live="polite">
          <h1 className="title-1" style={{ margin: 0 }}>
            {first ? (
              <>
                같은 숫자를
                <br />한 번 더 넣어 주세요
              </>
            ) : (
              <>
                다음부터 쓸 숫자 6자리를
                <br />
                정해 주세요
              </>
            )}
          </h1>
        </div>
        <PinDots count={pin.length} error={dotErr} />
        <p
          className="body center"
          role="status"
          style={{ margin: '4px 0 0', minHeight: 31, fontWeight: 600, color: msg?.error ? 'var(--danger)' : 'var(--ink-sub)' }}
        >
          {msg?.text ?? ''}
        </p>
        <div className="spacer" />
        <p className="body-sm muted center" style={{ margin: '8px 0 0' }}>
          다음에 앱을 열 때 이 숫자만 넣으면 돼요
        </p>
      </ScreenBody>
      <Keypad onKey={onKey} disabled={setupPending} />
    </Screen>
  )
}

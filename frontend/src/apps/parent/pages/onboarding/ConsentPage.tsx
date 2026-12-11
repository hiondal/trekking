import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Button,
  Choice,
  Cta,
  Dialog,
  ErrorLine,
  Headline,
  Icon,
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
import { clearBundles } from '@/services/offline/bundleDb'
import { useAuthStore, useDeviceStore } from '@/store'
import { P1 } from '../../paths'
import { pickConsentDocs } from './consentDocs'

/** 03 개인정보 동의. 위치 동의는 여기서 받지 않음(함께 걷기 시작 직전 18) */
export default function ConsentPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const form = useConsentForm()
  const submit = useSubmitConsent()
  const clearAuth = useAuthStore((s) => s.clearAuth)
  const clearDevice = useDeviceStore((s) => s.clearDevice)
  const setIntroSeen = useDeviceStore((s) => s.setIntroSeen)
  const [on, setOn] = useState(false)
  const [need, setNeed] = useState(false)
  const [decline, setDecline] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const wiped = useRef(false)

  // 연결 토큰은 이 화면을 떠난 뒤에 지움: 먼저 지우면 연결 단계 보호막이 02로 되돌려 보내 01에 가지 못함
  useEffect(
    () => () => {
      if (wiped.current) clearAuth()
    },
    [clearAuth],
  )

  const bar = <TopBar title="개인정보 동의" home={false} back={P1.connect} />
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
  const { personal } = pickConsentDocs(form.data)

  const next = () => {
    if (!on || !personal) {
      setNeed(true)
      return
    }
    navigate(P1.profile, { state: { personalAgreed: true } })
  }

  const wipe = () => {
    setErr(null)
    submit.mutate(
      { decision: 'DECLINE' },
      {
        onSuccess: () => {
          wiped.current = true
          clearDevice()
          setIntroSeen(false)
          clearBundles().catch(() => undefined)
          navigate(P1.intro, { replace: true })
          toast('넣어 둔 정보를 지웠어요')
        },
        onError: (e) => setErr(errorMessage(e)),
      },
    )
  }

  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Steps current={1} total={2} />
        <div className="mt-16">
          <Headline
            title={
              <>
                쉬엄쉬엄을 쓰려면
                <br />
                이것만 동의해 주세요
              </>
            }
          />
        </div>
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
              title={personal ? `${personal.title}(꼭)` : '개인정보 이용에 동의해요(꼭)'}
              sub={personal?.summary}
            />
            {personal ? (
              <details style={{ padding: '0 18px 8px 60px' }}>
                <summary className="link-btn" style={{ listStyle: 'none', cursor: 'pointer', color: 'var(--ink-sub)' }}>
                  자세히 <Icon name="chevronDown" />
                </summary>
                <div className="mt-8">
                  <KeyValue pairs={[['동의 판', personal.version], ['내용', personal.summary]]} />
                  {personal.document_url ? (
                    <a className="link-btn" href={personal.document_url} target="_blank" rel="noopener noreferrer">
                      전문 보기 <Icon name="chevron" />
                    </a>
                  ) : null}
                </div>
              </details>
            ) : null}
          </div>
        </div>
        {need && !on ? (
          <div className="mt-12">
            <ErrorLine>쉬엄쉬엄을 쓰려면 꼭 필요해요. 두 분께 맞는 길을 고르는 데만 써요</ErrorLine>
          </div>
        ) : null}
        <div className="card flat tight row-flex mt-16" style={{ alignItems: 'flex-start' }}>
          <span className="ibox sm primary">
            <Icon name="pin" />
          </span>
          <p className="body-sm sub" style={{ margin: '8px 0 0' }}>
            위치 동의는 걷기를 시작할 때 따로 여쭤봐요
          </p>
        </div>
      </ScreenBody>
      <Cta>
        <Button onClick={next}>동의하고 다음</Button>
        <Button kind="ghost" onClick={() => setDecline(true)}>
          동의하지 않을게요
        </Button>
      </Cta>
      {decline ? (
        <Dialog onClose={() => setDecline(false)} labelledBy="decline-title">
          <h2 id="decline-title">
            자녀분이 넣은 정보는
            <br />
            바로 지워요
          </h2>
          <p>동의하지 않으면 쉬엄쉬엄을 쓸 수 없어서 처음 화면으로 돌아가요. 자녀분께는 &apos;아직 시작하지 않으셨어요&apos;만 알려요</p>
          {err ? <ErrorLine>{err}</ErrorLine> : null}
          <div className="stack">
            <Button kind="danger" onClick={wipe} loading={submit.isPending}>
              지우고 처음으로
            </Button>
            <Button kind="ghost" onClick={() => setDecline(false)}>
              다시 생각해 볼게요
            </Button>
          </div>
        </Dialog>
      ) : null}
    </Screen>
  )
}

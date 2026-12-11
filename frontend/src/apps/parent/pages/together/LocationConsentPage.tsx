import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Bullets, Button, Choice, Cta, ErrorLine, Headline, LoadError, Loading, ResultBlock, Screen, ScreenBody, SectionTitle, StateDot, TopBar } from '@/components/common'
import { useConsentForm, useSubmitConsent } from '@/hooks/useMember'
import { useGeolocationPermission, useNotificationPermission, type PermState } from '@/hooks/usePermissions'
import { errorMessage } from '@/services/api'
import { useDeviceStore } from '@/store'
import { P1 } from '../../paths'
import { pickConsentDocs } from '../onboarding/consentDocs'

function PermRow({ name, state, action, onAction }: { name: string; state: PermState; action: string; onAction: () => void }) {
  const ok = state === 'granted'
  return (
    <div className="check-item">
      <StateDot state={ok ? 'ok' : 'todo'} />
      <div className="ci-main">
        {name}
        {ok ? null : <button type="button" className="link-btn" style={{ display: 'flex' }} onClick={onAction}>{action}</button>}
      </div>
      <span className={`label ${ok ? 't-primary' : 't-warn'}`}>{ok ? '됨' : '덜 됨'}</span>
    </div>
  )
}

/** 18 위치 동의. 처음 받는 자리. 동의하면 문서 판 번호를 19의 준비 기록에 씀 */
export default function LocationConsentPage() {
  const { outingId = '' } = useParams()
  const navigate = useNavigate()
  const stored = useDeviceStore((s) => s.locationConsentDoc)
  const setVersion = useDeviceStore((s) => s.setLocationConsentVersion)
  const battery = useDeviceStore((s) => s.batteryExceptionConfirmed)
  const setBattery = useDeviceStore((s) => s.setBatteryExceptionConfirmed)
  const form = useConsentForm(!stored)
  const submit = useSubmitConsent()
  const geo = useGeolocationPermission()
  const note = useNotificationPermission()
  const [on, setOn] = useState(false)
  const [declined, setDeclined] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const bar = <TopBar title="위치 동의" back={P1.waiting(outingId)} />
  const doc = stored ?? (form.data ? pickConsentDocs(form.data).location : null)
  const version = doc?.version ?? null
  if (!stored && form.isPending) return <Screen>{bar}<Loading /></Screen>
  if (!stored && form.isError) return <Screen>{bar}<LoadError message={errorMessage(form.error)} onRetry={() => form.refetch()} /></Screen>

  if (declined) {
    return (
      <Screen>
        {bar}
        <ScreenBody>
          <ResultBlock icon="bell" tone="warn" title="알림이 늦을 수 있어요" text="위치를 쓰지 않으면 쉼터 알림이 늦거나 오지 않을 수 있어요. 코스 보기는 그대로 할 수 있어요" />
          <div className="card mt-24">
            <Bullets muted icon="x" items={['배우자 화면에는 \'준비 덜 됨\'으로 보여요', '마음이 바뀌면 언제든 다시 동의할 수 있어요']} />
          </div>
        </ScreenBody>
        <Cta>
          <Button onClick={() => setDeclined(false)}>다시 생각해 볼게요</Button>
          <Button kind="secondary" onClick={() => navigate(-1)}>코스 보기</Button>
        </Cta>
      </Screen>
    )
  }

  const agree = async () => {
    setErr(null)
    if (!version) {
      setErr('위치 동의 문서를 불러오지 못했어요. 잠시 뒤 다시 해 주세요')
      return
    }
    try {
      await submit.mutateAsync({ decision: 'AGREE', consents: [{ consent_type: 'LOCATION', version, agreed: true }] })
    } catch (e) {
      setErr(errorMessage(e))
      return
    }
    setVersion(version)
    if (geo.state !== 'granted') await geo.request()
    navigate(P1.startCheck(outingId))
  }

  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Headline title="걷는 동안 위치를 쓸게요" />
        <div className="card mt-16">
          <div className="title-3">왜 쓰나요?</div>
          <div className="mt-8"><Bullets items={['다음 쉼터까지 시간을 알려 드리려고', '두 분이 멀리 떨어지면 알림 시각을 맞추려고 서로의 위치를 씁니다']} /></div>
          <div className="title-3 mt-24">얼마나 두나요?</div>
          <div className="mt-8"><Bullets icon="clock" items={['나들이가 끝난 뒤 90일(추억 지도로 남기기를 고르면 1년)']} /></div>
          <div className="title-3 mt-24">배우자에게 보이나요?</div>
          <div className="mt-8"><Bullets icon="eye" items={['시작할 때 직접 켜야만 보여요(처음엔 꺼짐)', '보이게 하면 배우자에게 \'제공\'하는 것이에요']} /></div>
        </div>
        <div className="mt-16">
          <Choice multi checked={on} onToggle={() => setOn((v) => !v)} title="위치 이용에 동의해요" sub="걷기에 꼭 필요해요" />
        </div>
        <SectionTitle>이 휴대폰에서 이렇게 허용해 주세요</SectionTitle>
        <div className="list check-list">
          <PermRow name="위치: 브라우저 허용" state={geo.state} action="허용하기" onAction={() => void geo.request()} />
          <PermRow name="알림: 허용" state={note.state} action="허용하기" onAction={() => void note.request()} />
          <PermRow name="화면 켜 두기(절전 예외)" state={battery ? 'granted' : 'prompt'} action="설정했어요" onAction={() => setBattery(true)} />
        </div>
        <p className="body-sm sub mt-16" style={{ padding: '0 4px' }}>동의를 거두려면 내 정보 → 전화로 요청하기에서 할 수 있어요.</p>
        {err ? <div className="mt-12"><ErrorLine>{err}</ErrorLine></div> : null}
      </ScreenBody>
      <Cta note={on ? undefined : '위 동의 칸을 눌러야 다음으로 갈 수 있어요'}>
        <Button disabled={!on} loading={submit.isPending} onClick={() => void agree()}>동의하고 다음</Button>
        <Button kind="ghost" onClick={() => { setVersion(null); setDeclined(true) }}>동의하지 않을게요</Button>
      </Cta>
    </Screen>
  )
}

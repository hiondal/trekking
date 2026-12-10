import { useState } from 'react'
import { toApiFailure } from '@/services/api/apiError'
import { useDisconnectableDevices, useDisconnectDevice, useLinkErrorRedirect } from '../hooks/useChild'
import { Banner, Btn, Choice, Dialog, Headline, Loading, Result } from '../_parts/Controls'
import Screen from '../_parts/Screen'

/** 50 부모님 휴대폰 연결 끊기. 연결을 수락한 부모님 휴대폰만 끊을 수 있음 */
export default function Page50Disconnect() {
  const list = useDisconnectableDevices()
  const disconnect = useDisconnectDevice()
  const [picked, setPicked] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [doneName, setDoneName] = useState('')
  const [error, setError] = useState('')
  useLinkErrorRedirect(list.error, '50')

  const devices = list.data?.devices ?? []
  const target = devices.find((d) => d.device_id === picked)

  const onDisconnect = () => {
    if (!target) return
    setConfirm(false)
    disconnect.mutate(target.device_id, {
      onSuccess: () => { setDoneName(target.owner_appellation); setPicked('') },
      onError: (e) => setError(toApiFailure(e).message),
    })
  }

  if (doneName) {
    return (
      <Screen title="휴대폰 연결 끊기" back="/c/45" home white cta={<Btn to="/c/45">처음으로</Btn>}>
        <Result icon="checkCircle" title={`${doneName} 휴대폰 연결을 끊었어요`} text="새 휴대폰은 앱을 깔고 시작번호로 다시 연결하시면 돼요" />
      </Screen>
    )
  }
  if (list.data && devices.length === 0) {
    return (
      <Screen title="휴대폰 연결 끊기" back="/c/45" home white cta={<Btn kind="secondary" to="/c/45">처음으로</Btn>}>
        <Result icon="unlink" tone="warn" title="끊을 수 있는 연결이 없어요" text="연결을 수락하신 부모님 휴대폰만 끊을 수 있어요" />
      </Screen>
    )
  }

  return (
    <Screen
      title="휴대폰 연결 끊기"
      back="/c/45"
      home
      cta={
        <>
          {error && <Banner tone="warn" icon="alert">{error}</Banner>}
          <Btn kind="danger" icon="unlink" disabled={!target || disconnect.isPending} onClick={() => { setError(''); setConfirm(true) }}>연결 끊기</Btn>
        </>
      }
    >
      {list.isPending && <Loading />}
      {list.isError && !list.data && <div className="ch-mt-16"><Banner tone="warn" icon="alert">{toApiFailure(list.error).message}</Banner></div>}
      {list.data && (
        <>
          <Headline title="어느 분 휴대폰을 끊을까요?" sub="잃어버린 휴대폰을 골라 주세요" />
          <div className="ch-choices ch-mt-16" role="radiogroup" aria-label="끊을 휴대폰">
            {devices.map((d) => (
              <Choice key={d.device_id} mode="radio" label={`${d.owner_appellation}(연결됨)`} sub={d.model} checked={picked === d.device_id} onClick={() => setPicked(d.device_id)} />
            ))}
          </div>
          <div className="ch-mt-24">
            <Banner tone="info">끊으면 잃어버린 휴대폰에서 쉬엄쉬엄이 보이지 않아요. 새 휴대폰은 시작번호로 다시 연결해요</Banner>
          </div>
        </>
      )}
      <Dialog open={confirm} onClose={() => setConfirm(false)} variant="center" labelledBy="disc-title">
        <h2 id="disc-title">{target?.owner_appellation} 휴대폰 연결을 끊을까요?</h2>
        <p>1분 안에 그 휴대폰에서 쉬엄쉬엄이 보이지 않아요</p>
        <div className="ch-stack">
          <Btn kind="danger" onClick={onDisconnect}>연결 끊기</Btn>
          <Btn kind="secondary" onClick={() => setConfirm(false)}>그만두기</Btn>
        </div>
      </Dialog>
    </Screen>
  )
}

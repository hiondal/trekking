import { useState } from 'react'
import { Bullets, Button, Cta, Dialog, ErrorLine, Headline, Icon, LoadError, Loading, ResultBlock, Screen, ScreenBody, TopBar } from '@/components/common'
import { useDisconnectDevice, useDisconnectableDevices } from '@/hooks/useMember'
import { errorMessage } from '@/services/api'
import { useDeviceStore } from '@/store'
import { P1 } from '../../paths'

/** 37 배우자 휴대폰 연결 끊기. 확인 창 → 끊는 중 → 끊었어요. 끊을 휴대폰이 없으면 '이미 끊어 두었어요' */
export default function DisconnectPage() {
  const myDevice = useDeviceStore((s) => s.deviceId)
  const q = useDisconnectableDevices()
  const cut = useDisconnectDevice()
  const [asking, setAsking] = useState(false)
  const [done, setDone] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const bar = <TopBar title="휴대폰 연결 끊기" />

  if (q.isPending) {
    return (
      <Screen>
        {bar}
        <Loading />
      </Screen>
    )
  }
  if (q.isError) {
    return (
      <Screen>
        {bar}
        <LoadError message={errorMessage(q.error)} onRetry={() => q.refetch()} />
      </Screen>
    )
  }

  // 지금 쓰는 이 휴대폰은 끊을 수 없음(그대로)
  const target = q.data.devices.find((d) => d.device_id !== myDevice)
  const who = target?.owner_appellation ?? '배우자'

  const next = (
    <div className="card mt-24 row-flex" style={{ alignItems: 'flex-start' }}>
      <span className="ibox primary sm">
        <Icon name="smartphone" />
      </span>
      <span className="body">새 휴대폰은 자녀분께 시작번호를 다시 받아 연결해요</span>
    </div>
  )

  if (done || !target) {
    return (
      <Screen>
        {bar}
        <ScreenBody>
          <ResultBlock
            icon={done ? 'checkCircle' : 'unlink'}
            tone={done ? '' : 'warn'}
            title={done ? '끊었어요' : '이미 연결을 끊어 두었어요'}
            text={done ? `1분 안에 ${who} 휴대폰에서 쉬엄쉬엄이 보이지 않아요` : '지금 연결된 배우자 휴대폰이 없어요'}
          />
          {next}
        </ScreenBody>
        <Cta>
          <Button to={P1.main}>메인으로</Button>
          <Button kind="secondary" to={P1.me}>
            내 정보로
          </Button>
        </Cta>
      </Screen>
    )
  }

  const run = () => {
    setErr(null)
    cut.mutate(target.device_id, {
      onSuccess: () => {
        setAsking(false)
        setDone(true)
      },
      onError: (e) => {
        setAsking(false)
        setErr(errorMessage(e, '연결을 끊지 못했어요. 다시 눌러 주세요'))
      },
    })
  }

  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Headline title={`${who} 휴대폰을 잃어버리셨나요?`} />
        <div className="card mt-16">
          <Bullets
            icon="info"
            items={[
              '끊으면 잃어버린 휴대폰에서 쉬엄쉬엄이 보이지 않아요(1분 안)',
              '걷는 중이었다면 그 휴대폰의 위치 기록도 멈춰요',
              '새 휴대폰은 자녀분께 시작번호를 다시 받아 연결해요',
            ]}
          />
        </div>
        <p className="body-sm sub mt-16" style={{ padding: '0 4px' }}>
          지금 쓰시는 이 휴대폰은 그대로예요
        </p>
        {err ? (
          <div className="mt-16">
            <ErrorLine>{err}</ErrorLine>
          </div>
        ) : null}
      </ScreenBody>
      <Cta>
        <Button icon="unlink" onClick={() => setAsking(true)}>
          연결 끊기
        </Button>
      </Cta>
      {asking ? (
        <Dialog onClose={() => !cut.isPending && setAsking(false)} labelledBy="cut-title">
          <h2 id="cut-title">{who} 휴대폰 연결을 끊을까요?</h2>
          <p>끊은 뒤에는 새 휴대폰으로 다시 연결해야 해요</p>
          <div className="stack">
            <Button kind="danger" loading={cut.isPending} onClick={run}>
              연결 끊기
            </Button>
            <Button kind="secondary" disabled={cut.isPending} onClick={() => setAsking(false)}>
              아니요
            </Button>
          </div>
        </Dialog>
      ) : null}
    </Screen>
  )
}

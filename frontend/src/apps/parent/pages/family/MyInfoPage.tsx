import { useNavigate } from 'react-router-dom'
import { Bullets, Button, Icon, KeyValue, ListRow, LoadError, Loading, Screen, ScreenBody, SectionTitle, TopBar } from '@/components/common'
import { useMyInfo } from '@/hooks/useMember'
import { errorMessage } from '@/services/api'
import { useDeviceStore } from '@/store'
import { AGE_LABEL, dateLabel } from '../../format'
import { P1 } from '../../paths'
import { CONSENT_LABEL, RETENTION_NOTICE } from './myInfoText'
import RequestSheet from './RequestSheet'

/** 34 내 정보(본인 것만). 35 전화로 요청하기는 이 화면 위 아래 창(requestSheet) */
export default function MyInfoPage({ requestSheet = false }: { requestSheet?: boolean }) {
  const navigate = useNavigate()
  const deviceId = useDeviceStore((s) => s.deviceId)
  const q = useMyInfo()
  const bar = <TopBar title="내 정보" />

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

  const info = q.data
  const agreed = info.consents.filter((c) => c.status === 'AGREED')
  const locationAgreed = agreed.some((c) => c.consent_type === 'LOCATION')
  const thisDevice = info.devices.find((d) => d.device_id === deviceId) ?? info.devices[0]

  return (
    <Screen>
      {bar}
      <ScreenBody>
        <div className="card">
          <div className="row-flex">
            <span className="ibox primary lg">
              <Icon name="user" />
            </span>
            <h1 className="title-1" style={{ margin: 0 }}>
              {info.appellation} · {AGE_LABEL[info.age_band]}
            </h1>
          </div>
          <div className="mt-12">
            <KeyValue
              pairs={[
                ['걸음 빠르기', info.walking_pace_description],
                ['이 휴대폰', thisDevice ? `연결됨 · ${dateLabel(thisDevice.connected_at, false)}부터` : '연결됨'],
              ]}
            />
          </div>
        </div>

        <SectionTitle>동의한 것</SectionTitle>
        <div className="card">
          {agreed.length > 0 ? (
            <Bullets items={agreed.map((c) => `${CONSENT_LABEL[c.consent_type]} · ${dateLabel(c.changed_at, false)}`)} />
          ) : (
            <p className="body sub" style={{ margin: 0 }}>
              동의한 내역이 없어요
            </p>
          )}
          {!locationAgreed ? (
            <p className="body-sm sub" style={{ margin: '12px 0 0' }}>
              위치 이용은 동의하지 않으셨어요. 코스 보기 · 추억 보기는 그대로 쓸 수 있어요
            </p>
          ) : null}
          <div className="card flat tight mt-16 row-flex" style={{ alignItems: 'flex-start' }}>
            <Icon name="clock" className="t-primary" />
            <span className="body-sm">{RETENTION_NOTICE}</span>
          </div>
        </div>

        <div className="list mt-24">
          <ListRow icon="eye" tone="primary" title="자녀에게 보이는 것" to={P1.visibility} />
          <ListRow icon="unlink" title="배우자 휴대폰 연결 끊기" sub="휴대폰을 잃어버렸을 때" to={P1.disconnect} />
          <ListRow icon="phone" title="전화로 요청하기" sub="내 정보 고치기 · 지우기 · 위치 동의 그만하기" to={P1.requests} />
        </div>

        <div className="center mt-32">
          <Button kind="danger-text" block={false} to={P1.withdraw}>
            탈퇴하기
          </Button>
        </div>
      </ScreenBody>
      {requestSheet ? <RequestSheet onClose={() => navigate(P1.me, { replace: true })} /> : null}
    </Screen>
  )
}

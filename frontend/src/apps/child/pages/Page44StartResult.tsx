import { toApiFailure } from '@/services/api/apiError'
import { useResendStartMessage, useStartMessageStatus, useLinkErrorRedirect } from '../hooks/useChild'
import { useChildStore } from '../store'
import { Badge, Banner, Btn, Headline, Loading, Steps } from '../_parts/Controls'
import Icon from '../_parts/Icon'
import Screen from '../_parts/Screen'

/** 44 시작 문자 결과. 실패를 '발송 완료'로 보이지 않음 */
export default function Page44StartResult() {
  const status = useStartMessageStatus()
  const resend = useResendStartMessage()
  const parents = useChildStore((s) => s.parents)
  const showToast = useChildStore((s) => s.showToast)
  useLinkErrorRedirect(status.error, '44')

  const items = status.data?.items ?? []
  const anySent = items.some((i) => i.status === 'SENT')
  const allFailed = items.length > 0 && items.every((i) => i.status === 'NOT_RECEIVED')

  const onResend = (appellation: string) => {
    const phone = parents.find((p) => p.appellation === appellation)?.phone
    if (!phone) {
      showToast('번호를 다시 넣어야 보낼 수 있어요. 처음 화면에서 다시 시작해 주세요')
      return
    }
    resend.mutate(phone, {
      onSuccess: () => showToast('새 시작번호를 보냈어요'),
      onError: (e) => showToast(toApiFailure(e).message),
    })
  }

  return (
    <Screen title="시작 문자 결과" cta={<Btn to="/c/45">연결 요청하러 가기</Btn>}>
      <Steps now={4} total={4} />
      {status.isPending && <Loading />}
      {status.isError && <div className="ch-mt-16"><Banner tone="warn" icon="alert">{toApiFailure(status.error).message}</Banner></div>}
      {status.data && (
        <>
          <Headline
            title={anySent ? '부모님께 시작 문자를 보냈어요' : '시작 문자가 아직 가지 않았어요'}
            sub={anySent ? '두 분 각자 휴대폰으로 갔어요' : '잠시 뒤에 다시 보내 주세요'}
          />
          {allFailed && <div className="ch-mt-16"><Banner tone="warn" icon="alert">문자 보내는 곳이 잠시 멈췄어요. 다시 보내기를 눌러 주세요</Banner></div>}
          <div className="ch-list ch-mt-16">
            {items.map((i) => (
              <div className="ch-row" key={i.phone_number_masked}>
                <span className="ch-row-main">
                  <span className="ch-row-title">{i.appellation}</span>
                  <span className="ch-row-sub ch-num">{i.phone_number_masked}</span>
                </span>
                {i.status === 'SENT' && <Badge tone="primary" icon="check">발송 완료</Badge>}
                {i.status === 'PENDING' && <Badge icon="clock">보내는 중</Badge>}
                {i.status === 'NOT_RECEIVED' && <Badge tone="danger" icon="alert">받지 못한 번호</Badge>}
                {i.status === 'NOT_RECEIVED' && (
                  <div style={{ width: '100%', paddingTop: 10 }}>
                    <Btn kind="secondary" small icon="refresh" disabled={resend.isPending} onClick={() => onResend(i.appellation)}>다시 보내기</Btn>
                  </div>
                )}
              </div>
            ))}
          </div>
          <p className="ch-note">다시 보내면 새 시작번호가 가고, 앞 번호는 쓸 수 없어요</p>
          <div className="ch-card ch-card--soft ch-mt-24">
            <div className="ch-row-flex" style={{ alignItems: 'flex-start' }}>
              <span className="ch-ibox ch-ibox--primary"><Icon name="smartphone" /></span>
              <div style={{ flex: 1 }}>
                <div className="ch-card-title">이제 부모님 차례예요</div>
                <p className="ch-card-text">문자 속 링크로 앱을 깔고 시작하시면 돼요</p>
              </div>
            </div>
            <div className="ch-row-flex ch-mt-16" style={{ alignItems: 'flex-start' }}>
              <span className="ch-ibox ch-ibox--primary"><Icon name="heart" /></span>
              <div style={{ flex: 1 }}>
                <div className="ch-card-title">응원을 보내려면</div>
                <p className="ch-card-text">부모님께 연결 요청을 해 주세요. 안내 문자를 따로 보내 드려요</p>
              </div>
            </div>
          </div>
        </>
      )}
    </Screen>
  )
}

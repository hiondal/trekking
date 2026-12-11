import { useState } from 'react'
import { Banner, Button, Choice, Choices, ErrorLine, Icon, ResultBlock, Sheet } from '@/components/common'
import { useSubmitRightsRequest } from '@/hooks/useMember'
import { errorMessage } from '@/services/api'
import type { RightsRequestSubmitResponse, RightsRequestType } from '@/services/api/member'
import { dateLabel } from '../../format'
import { REQUEST_ITEMS, SUPPORT_PHONE } from './myInfoText'

/** 35 전화로 요청하기(아래 창). 항목을 고르고 [전화 걸기]를 누르면 요청이 접수되고 휴대폰 전화가 열림 */
export default function RequestSheet({ onClose }: { onClose: () => void }) {
  const submit = useSubmitRightsRequest()
  const [pick, setPick] = useState<RightsRequestType | null>(null)
  const [done, setDone] = useState<RightsRequestSubmitResponse | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const send = () => {
    if (!pick) return
    setErr(null)
    submit.mutate(
      { request_type: pick },
      {
        onSuccess: (res) => {
          setDone(res)
          if (SUPPORT_PHONE) window.location.href = `tel:${SUPPORT_PHONE.replace(/[^0-9+]/g, '')}`
        },
        onError: (e) => setErr(errorMessage(e, '요청을 받지 못했어요. 다시 눌러 주세요')),
      },
    )
  }

  if (done) {
    return (
      <Sheet onClose={onClose} labelledBy="req-title">
        <ResultBlock title={<span id="req-title">요청을 받았어요</span>} text={`${dateLabel(done.due_date)}까지 처리해 드려요. 처리 결과는 알림으로 알려 드려요`} />
        {SUPPORT_PHONE ? (
          <div className="card flat tight mt-24 row-flex">
            <Icon name="phone" className="t-primary" />
            <span className="body-sm">고객 센터 {SUPPORT_PHONE}</span>
          </div>
        ) : null}
        <div className="mt-24">
          <Button onClick={onClose}>닫기</Button>
        </div>
      </Sheet>
    )
  }

  return (
    <Sheet onClose={onClose} labelledBy="req-title">
      <h2 id="req-title">무엇을 요청할까요?</h2>
      <p className="sheet-text">{SUPPORT_PHONE ? '하나를 고르고 전화를 걸어 주세요' : '하나를 골라 요청을 보내 주세요'}</p>
      <Choices label="요청할 일">
        {REQUEST_ITEMS.map((it) => (
          <Choice key={it.type} title={it.title} sub={it.sub} checked={pick === it.type} onToggle={() => setPick(it.type)} />
        ))}
      </Choices>
      <div className="mt-24">
        <Banner tone="neutral" icon="clock" text="10일 안에 처리해 드려요" />
      </div>
      {err ? (
        <div className="mt-12">
          <ErrorLine>{err}</ErrorLine>
        </div>
      ) : null}
      <div className="mt-16 stack">
        {!pick ? (
          <p className="body-sm sub center" style={{ margin: 0 }}>
            요청할 일을 하나 골라 주세요
          </p>
        ) : null}
        <Button icon="phone" disabled={!pick} loading={submit.isPending} onClick={send}>
          {SUPPORT_PHONE ? '전화 걸기' : '요청 보내기'}
        </Button>
        <Button kind="ghost" onClick={onClose}>
          닫기
        </Button>
      </div>
    </Sheet>
  )
}

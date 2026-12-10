import { useEffect, useState } from 'react'
import { toApiFailure } from '@/services/api/apiError'
import { setChildLinkKey } from '@/services/api/child'
import { isValidPhone, digitsOf } from '../format'
import { useReissueLink } from '../hooks/useChild'
import { useChildStore } from '../store'
import { Banner, Btn, PhoneField, Result } from '../_parts/Controls'
import Screen from '../_parts/Screen'

/** 48 링크 만료. 부모님 이름 · 상태 등 아무 정보도 보이지 않고 [새 링크를 문자로 받기]만 둠 */
export default function Page48Expired() {
  const reissue = useReissueLink()
  const showToast = useChildStore((s) => s.showToast)
  const [phone, setPhone] = useState(() => useChildStore.getState().childPhone)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')

  // 만료된 열쇠는 더 쓰지 않음
  useEffect(() => setChildLinkKey(null), [])

  const send = (again: boolean) => {
    setError('')
    if (!isValidPhone(phone)) return setError('010으로 시작하는 11자리를 넣어 주세요')
    reissue.mutate(digitsOf(phone), {
      onSuccess: () => {
        setSent(true)
        if (again) showToast('새 링크를 한 번 더 보냈어요')
      },
      onError: (e) => setError(toApiFailure(e).message),
    })
  }

  return (
    <Screen
      title="링크 기한 지남"
      white
      cta={
        sent ? (
          <Btn kind="secondary" disabled={reissue.isPending} onClick={() => send(true)}>문자가 오지 않았어요</Btn>
        ) : (
          <Btn disabled={reissue.isPending} onClick={() => send(false)}>새 링크를 문자로 받기</Btn>
        )
      }
    >
      {sent ? (
        <Result icon="message" title="새 링크를 문자로 보냈어요" text="문자 속 새 링크를 눌러 주세요" />
      ) : (
        <>
          <Result icon="clock" tone="warn" title="링크 기한(72시간)이 지났어요" text="새 링크를 문자로 보내 드릴게요" />
          <div className="ch-mt-24">
            <PhoneField label="내 휴대폰 번호" value={phone} onChange={setPhone} help="처음 링크를 받은 내 번호를 넣어 주세요" />
          </div>
        </>
      )}
      {error && <div className="ch-mt-16"><Banner tone="warn" icon="alert">{error}</Banner></div>}
    </Screen>
  )
}

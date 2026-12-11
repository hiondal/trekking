import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Bullets, Button, Cta, ErrorLine, Headline, LoadError, Loading, ResultBlock, Screen, ScreenBody, TopBar } from '@/components/common'
import { useConnectionRequests, useRespondConnection } from '@/hooks/useMember'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import { useDeviceStore } from '@/store'
import { dateTimeLabel, josa } from '../../format'
import { P1 } from '../../paths'

/** 09 자녀 연결 요청. 엄마 · 아빠가 각자 정함. 수락 → 10(모두 꺼진 채), 거절 → 07 + '거절했어요' */
export default function ConnectionRequestPage() {
  const { requestId } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const me = useDeviceStore((s) => s.appellation)
  const list = useConnectionRequests()
  const respond = useRespondConnection()
  const [err, setErr] = useState<string | null>(null)
  const bar = <TopBar title="자녀 연결 요청" white />

  if (list.isPending) {
    return (
      <Screen tone="white">
        {bar}
        <Loading />
      </Screen>
    )
  }
  if (list.isError) {
    return (
      <Screen tone="white">
        {bar}
        <LoadError message={errorMessage(list.error)} onRetry={() => list.refetch()} />
      </Screen>
    )
  }
  const req = list.data.requests.find((r) => r.request_id === requestId)
  if (!req) {
    return (
      <Screen tone="white">
        {bar}
        <ScreenBody>
          <ResultBlock icon="info" title="이미 정한 요청이에요" text="수락하거나 거절한 요청은 다시 볼 수 없어요" />
        </ScreenBody>
        <Cta>
          <Button to={P1.main}>메인으로</Button>
        </Cta>
      </Screen>
    )
  }

  const who = `${req.child_appellation}(${req.child_name})`
  const answer = (accept: boolean) => {
    setErr(null)
    respond.mutate(
      { requestId: req.request_id, accept },
      {
        onSuccess: () => {
          if (accept) navigate(P1.visibility, { replace: true, state: { childName: req.child_name } })
          else {
            navigate(P1.main, { replace: true })
            toast('거절했어요')
          }
        },
        onError: (e) => setErr(errorMessage(e)),
      },
    )
  }

  return (
    <Screen tone="white">
      {bar}
      <ScreenBody>
        <Headline
          title={
            <>
              {josa(who, '이', '가')}
              <br />
              연결을 요청했어요
            </>
          }
          text={`${dateTimeLabel(req.requested_at)}에 요청했어요`}
        />
        <div className="card flat mt-24">
          <div className="label" style={{ marginBottom: 12 }}>
            수락하면 자녀가 할 수 있는 것
          </div>
          <Bullets items={['응원 한 줄 보내기', '두 분이 켜 둔 것만 보기']} />
        </div>
        <div className="card flat mt-12">
          <div className="label" style={{ marginBottom: 12 }}>
            수락해도 보이지 않는 것
          </div>
          <Bullets items={['지금 어디 있는지', '누가 먼저 쉬자고 했는지']} icon="eyeOff" muted />
        </div>
        <p className="body-sm muted" style={{ margin: '16px 4px 0' }}>
          이 요청은 {me ? `${me} ` : '이 '}휴대폰에서만 정해요. 배우자분은 배우자분 휴대폰에서 따로 정해요
        </p>
        {err ? (
          <div className="mt-12">
            <ErrorLine>{err}</ErrorLine>
          </div>
        ) : null}
      </ScreenBody>
      <Cta>
        <Button onClick={() => answer(true)} loading={respond.isPending && respond.variables?.accept === true} disabled={respond.isPending}>
          수락하기
        </Button>
        <Button kind="ghost" onClick={() => answer(false)} loading={respond.isPending && respond.variables?.accept === false} disabled={respond.isPending}>
          거절하기
        </Button>
      </Cta>
    </Screen>
  )
}

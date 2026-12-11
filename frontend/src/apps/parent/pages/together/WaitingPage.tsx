import { useCallback } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Banner, Button, Cta, Headline, LoadError, Loading, Screen, ScreenBody, SectionTitle, TopBar } from '@/components/common'
import { errorMessage } from '@/services/api'
import { useDeviceStore } from '@/store'
import { P1 } from '../../paths'
import { CourseRow, WhoRow } from './_parts/TogetherParts'
import { useAfter, useWatchedOuting } from './_parts/togetherHooks'

/** 16 함께 걷기 요청(먼저 시작한 분). 배우자가 [참여할게요]를 누르면 저절로 18로 넘어감 */
export default function WaitingPage() {
  const { outingId = '' } = useParams()
  const navigate = useNavigate()
  const me = useDeviceStore((s) => s.appellation) ?? '나'
  const outing = useWatchedOuting(outingId)
  const partner = outing.data?.participants.find((p) => p.relation === 'PARTNER')
  const joined = !!partner && partner.status !== 'INVITED'
  const next = useCallback(() => navigate(P1.locationConsent(outingId), { replace: true }), [navigate, outingId])
  useAfter(joined, 1500, next)

  const bar = <TopBar title="함께 걷기" back={P1.main} />
  if (outing.isPending) return <Screen>{bar}<Loading /></Screen>
  if (outing.isError) return <Screen>{bar}<LoadError message={errorMessage(outing.error)} onRetry={() => outing.refetch()} /></Screen>
  const o = outing.data
  const closed = o.status === 'ENDED' || o.status === 'STOPPED'
  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Headline
          title={joined ? '배우자도 함께 걷기로 했어요' : '배우자 휴대폰에 함께 걷자고 알렸어요'}
          text={joined ? '이제 각자 휴대폰에서 위치 사용을 확인해요' : undefined}
        />
        {closed ? (
          <div className="mt-12">
            <Banner tone="neutral" icon="info" text="이 나들이는 이미 끝났어요. 메인에서 다시 시작할 수 있어요" />
          </div>
        ) : null}
        <SectionTitle>준비 상태</SectionTitle>
        <div className="list check-list">
          <WhoRow name={me} state="ok" word="됨" />
          <WhoRow name="배우자" state={joined ? 'ok' : 'wait'} word={joined ? '됨' : '기다리는 중'} />
        </div>
        {joined ? null : <p className="body-sm sub mt-12" style={{ padding: '0 4px' }}>배우자가 [참여할게요]를 누르면 이 화면이 저절로 넘어가요</p>}
        <SectionTitle>함께 걸을 길</SectionTitle>
        <div className="list"><CourseRow courseId={o.course_id} name={o.course_name} /></div>
        {joined ? null : <p className="body-sm sub mt-12" style={{ padding: '0 4px' }}>기다리는 동안 코스를 보셔도 돼요</p>}
      </ScreenBody>
      <Cta>
        {joined ? (
          <Button icon="chevron" onClick={next}>다음</Button>
        ) : (
          <Button kind="secondary" to={P1.course(o.course_id)}>코스 다시 보기</Button>
        )}
      </Cta>
    </Screen>
  )
}

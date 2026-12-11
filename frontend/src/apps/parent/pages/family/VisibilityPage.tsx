import { useNavigate } from 'react-router-dom'
import { Bullets, Button, Cta, Headline, LoadError, Loading, ResultBlock, Screen, ScreenBody, SwitchRow, TopBar } from '@/components/common'
import { useUpdateVisibility, useVisibilitySettings } from '@/hooks/useMember'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import type { ChildVisibilitySetting, VisibilityItem } from '@/services/api/member'
import { josa } from '../../format'
import { P1 } from '../../paths'

const ITEM_TEXT: Record<VisibilityItem, (appellation: string) => { title: string; sub: string }> = {
  CHEER_RECEIVE: (a) => ({ title: '응원 받기', sub: `${josa(a, '이', '가')} 보낸 응원 한 줄을 받아요` }),
  OUTING_FINISHED: () => ({ title: '나들이를 마쳤는지', sub: '마친 날에만 알려요' }),
  REST_COUNT: () => ({ title: '끝난 뒤 쉰 횟수', sub: '나들이가 끝난 뒤에만 보여요' }),
}
const ITEM_ORDER: VisibilityItem[] = ['CHEER_RECEIVE', 'OUTING_FINISHED', 'REST_COUNT']

function ChildBlock({ child, onToggle, multiple }: { child: ChildVisibilitySetting; onToggle: (item: VisibilityItem, enabled: boolean) => void; multiple: boolean }) {
  const who = `${child.child_appellation}(${child.child_name})`
  // 같은 항목이 두 번 오면 하나만 보임
  const states = new Map(child.items.map((it) => [it.item, it.enabled]))
  return (
    <section className={multiple ? 'mt-24' : undefined} aria-label={`${who}에게 보이는 것`}>
      {multiple ? <h2 className="section-title">{who}</h2> : null}
      <div className="list mt-16">
        {ITEM_ORDER.filter((k) => states.has(k)).map((k) => {
          const t = ITEM_TEXT[k](child.child_appellation)
          return <SwitchRow key={k} title={t.title} sub={t.sub} checked={!!states.get(k)} onChange={(v) => onToggle(k, v)} />
        })}
      </div>
    </section>
  )
}

/** 10 자녀에게 보이는 것. 처음에는 모두 꺼짐, 바꾸면 바로 저장 + '저장했어요' */
export default function VisibilityPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const q = useVisibilitySettings()
  const update = useUpdateVisibility()
  const bar = <TopBar title="자녀에게 보이는 것" />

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
  const children = q.data.children
  const toggle = (childId: string) => (item: VisibilityItem, enabled: boolean) =>
    update.mutate(
      { child_id: childId, item, enabled },
      { onSuccess: () => toast('저장했어요'), onError: (e) => toast(errorMessage(e, '저장하지 못했어요. 다시 해 주세요'), 'alert') },
    )

  const first = children[0]
  return (
    <Screen>
      {bar}
      <ScreenBody>
        {children.length === 0 ? (
          <ResultBlock icon="users" title="아직 연결된 자녀가 없어요" text="자녀분이 연결을 요청하면 메인에 알려 드려요" />
        ) : (
          <>
            <Headline
              title={
                children.length === 1 ? (
                  <>
                    {first.child_appellation}에게 보일 것을
                    <br />
                    골라 주세요
                  </>
                ) : (
                  <>
                    자녀분께 보일 것을
                    <br />
                    골라 주세요
                  </>
                )
              }
              text="켠 것만 보여요. 바꾸면 바로 저장돼요"
            />
            {children.map((c) => (
              <ChildBlock key={c.child_id} child={c} multiple={children.length > 1} onToggle={toggle(c.child_id)} />
            ))}
          </>
        )}
        {q.data.always_hidden_notice.length > 0 ? (
          <div className="card flat mt-16">
            <div className="label" style={{ marginBottom: 12 }}>
              늘 보이지 않아요
            </div>
            <Bullets items={q.data.always_hidden_notice} icon="eyeOff" muted />
          </div>
        ) : null}
      </ScreenBody>
      <Cta>
        <Button onClick={() => navigate(P1.main, { replace: true })}>다 됐어요</Button>
      </Cta>
    </Screen>
  )
}

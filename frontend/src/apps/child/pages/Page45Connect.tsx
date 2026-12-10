import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import { useChildConnectionResults, useChildLinkView, useLinkErrorRedirect, useRequestConnection } from '../hooks/useChild'
import { useChildStore } from '../store'
import { Banner, Btn, Choice, Chips, ErrorLine, Headline, Loading, TextField } from '../_parts/Controls'
import Icon from '../_parts/Icon'
import Screen from '../_parts/Screen'

type Status = 'NONE' | 'PENDING' | 'ACCEPTED' | 'REJECTED'
const FROM_RESULT: Record<string, Status> = { CONNECTED: 'ACCEPTED', NOT_CONNECTED: 'REJECTED', WAITING: 'PENDING' }
const CALL_ITEMS = ['딸', '아들', '직접 쓰기'].map((c) => ({ value: c, label: c }))
const CUSTOM = '직접 쓰기'

const SUB: Record<Status, string> = {
  NONE: '아직 요청 전이에요',
  PENDING: '요청을 보냈어요 · 아직 고르지 않으셨어요',
  REJECTED: '연결되지 않았어요 · 다시 요청할 수 있어요',
  ACCEPTED: '연결됨',
}

/** 45 부모님 연결 요청. 연결 전에는 응원 · 부모님 정보에 들어갈 수 없음 */
export default function Page45Connect() {
  const view = useChildLinkView()
  const results = useChildConnectionResults()
  const request = useRequestConnection()
  const store = useChildStore()
  const [picked, setPicked] = useState<Record<string, boolean>>({})
  const [name, setName] = useState(store.senderName)
  const [call, setCall] = useState(store.senderCall && !['딸', '아들'].includes(store.senderCall) ? CUSTOM : store.senderCall)
  const [custom, setCustom] = useState(store.senderCall && !['딸', '아들'].includes(store.senderCall) ? store.senderCall : '')
  const [errors, setErrors] = useState({ name: '', call: '', pick: '' })
  const [failure, setFailure] = useState('')
  useLinkErrorRedirect(view.error ?? results.error, '45')

  const byResult = new Map((results.data?.results ?? []).map((r) => [r.parent_appellation, FROM_RESULT[r.status]]))
  const parents = (view.data?.parents ?? []).map((p) => ({ ...p, state: (byResult.get(p.appellation) ?? p.request_status) as Status }))
  const anyOn = parents.some((p) => p.state === 'ACCEPTED')
  const canAsk = parents.some((p) => p.state !== 'ACCEPTED')
  const isPicked = (id: string, s: Status) => picked[id] ?? (s === 'NONE' || s === 'REJECTED')
  const senderCall = call === CUSTOM ? custom.trim() : call

  const onAsk = () => {
    setFailure('')
    const ids = parents.filter((p) => p.state !== 'ACCEPTED' && isPicked(p.parent_id, p.state))
    const next = {
      pick: ids.length ? '' : '요청할 분을 골라 주세요',
      name: name.trim() ? '' : '내 이름을 적어 주세요',
      call: senderCall ? '' : '호칭을 골라 주세요',
    }
    setErrors(next)
    if (next.pick || next.name || next.call) return
    request.mutate(
      { parent_ids: ids.map((p) => p.parent_id), child_name: name.trim(), child_appellation: senderCall },
      {
        onSuccess: () => {
          store.setSender(name.trim(), senderCall)
          store.showToast(`${ids.map((p) => p.appellation).join(' · ')}께 요청을 보냈어요. 고르시면 문자로 알려 드려요`)
          setPicked({})
        },
        onError: (e) => setFailure(toApiFailure(e).message),
      },
    )
  }

  const cta = view.data ? (
    <>
      {failure && <Banner tone="warn" icon="alert">{failure}</Banner>}
      {canAsk ? (
        <Btn disabled={request.isPending} onClick={onAsk}>{request.isPending ? '보내는 중이에요' : '연결 요청 보내기'}</Btn>
      ) : (
        <Btn icon="heart" to="/c/46">응원 보내기</Btn>
      )}
      {canAsk && anyOn && <Btn kind="secondary" icon="heart" to="/c/46">응원 보내기</Btn>}
    </>
  ) : undefined

  return (
    <Screen title="부모님 연결 요청" back="/c/44" cta={cta}>
      {view.isPending && <Loading />}
      {view.isError && !view.data && <div className="ch-mt-16"><Banner tone="warn" icon="alert">{toApiFailure(view.error).message}</Banner></div>}
      {view.data && (
        <>
          <Headline title="부모님과 연결하면 나들이 응원을 보낼 수 있어요" sub="부모님이 앱에서 각자 고르세요" />
          <h2 className="ch-section-title">연결할 부모님</h2>
          <div className="ch-choices">
            {parents.map((p) =>
              p.state === 'ACCEPTED' ? (
                <div className="ch-choice ch-choice--static" key={p.parent_id}>
                  <span className="ch-dot-ok"><Icon name="check" /></span>
                  <span className="ch-choice-main">{p.appellation}<span className="ch-choice-sub">{SUB.ACCEPTED}</span></span>
                </div>
              ) : (
                <Choice key={p.parent_id} mode="check" label={p.appellation} sub={SUB[p.state]} checked={isPicked(p.parent_id, p.state)} onClick={() => setPicked({ ...picked, [p.parent_id]: !isPicked(p.parent_id, p.state) })} />
              ),
            )}
          </div>
          {errors.pick && <div className="ch-mt-8"><ErrorLine>{errors.pick}</ErrorLine></div>}
          {!canAsk && <p className="ch-note">두 분 모두 연결됐어요</p>}
          {canAsk && (
            <>
              <h2 className="ch-section-title">나를 알려 드려요</h2>
              <div className="ch-card">
                <TextField label="내 이름" value={name} error={errors.name} onChange={setName} />
                <div className="ch-label ch-mt-16">호칭</div>
                <div className="ch-mt-8"><Chips label="내 호칭" items={CALL_ITEMS} value={call} onPick={setCall} /></div>
                {call === CUSTOM && (
                  <div className="ch-mt-12"><TextField label="호칭 직접 쓰기" value={custom} maxLength={6} placeholder="예: 어머니" onChange={setCustom} /></div>
                )}
                {errors.call && <div className="ch-mt-8"><ErrorLine>{errors.call}</ErrorLine></div>}
              </div>
              <p className="ch-note ch-mt-12">같은 분께 다시 보내도 요청은 하나로 모여요</p>
            </>
          )}
          {anyOn && (
            <div className="ch-list ch-mt-24">
              <Link className="ch-row" to="/c/50">
                <span className="ch-ibox"><Icon name="unlink" /></span>
                <span className="ch-row-main">
                  <span className="ch-row-title">부모님 휴대폰 연결 끊기</span>
                  <span className="ch-row-sub">휴대폰을 잃어버리셨을 때</span>
                </span>
                <Icon name="chevron" />
              </Link>
            </div>
          )}
        </>
      )}
    </Screen>
  )
}

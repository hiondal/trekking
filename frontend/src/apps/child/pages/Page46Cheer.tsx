import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import { useChildConnectionResults, useChildLinkView, useConfigBundle, useLinkErrorRedirect, useSendCheer } from '../hooks/useChild'
import { useChildStore } from '../store'
import { Banner, Btn, Choice, Chips, Headline, Kv, Loading, Result, TextField } from '../_parts/Controls'
import Icon from '../_parts/Icon'
import Screen from '../_parts/Screen'

const CALL_ITEMS = ['딸', '아들', '직접 쓰기'].map((c) => ({ value: c, label: c }))
const CUSTOM = '직접 쓰기'
const WRITE = -1
const MAX_LINE = 40

/** 46 응원 보내기. 연결을 수락한 분께만 보냄. 돈 · 선물 칸 없음, 부모님 위치 · 쉬는 중 · 걸음은 이 화면에 없음 */
export default function Page46Cheer() {
  const navigate = useNavigate()
  const view = useChildLinkView()
  const results = useChildConnectionResults()
  const config = useConfigBundle()
  const send = useSendCheer()
  const store = useChildStore()
  const [chosen, setChosen] = useState<Record<string, boolean>>({})
  const [phrase, setPhrase] = useState<number | null>(null)
  const [line, setLine] = useState('')
  const [call, setCall] = useState(store.senderCall && !['딸', '아들'].includes(store.senderCall) ? CUSTOM : store.senderCall)
  const [custom, setCustom] = useState(['딸', '아들', ''].includes(store.senderCall) ? '' : store.senderCall)
  const [error, setError] = useState('')
  const [full, setFull] = useState(false)
  // 같은 응원을 다시 눌러도 한 번만 저장되도록 받는 분마다 요청 번호를 붙들어 둠
  const requestIds = useRef<Record<string, string>>({})
  useLinkErrorRedirect(view.error ?? results.error, '46')

  // 연결 결과가 가장 최신이므로 45 와 같이 결과 먼저, 없으면 링크 화면의 상태를 씀
  const connected = new Set((results.data?.results ?? []).filter((r) => r.status === 'CONNECTED').map((r) => r.parent_appellation))
  const isAccepted = (p: { appellation: string; request_status: string }) => connected.has(p.appellation) || p.request_status === 'ACCEPTED'
  const accepted = (view.data?.parents ?? []).filter(isAccepted)
  const phrases = config.data?.cheer_phrases ?? []
  const isChosen = (id: string) => chosen[id] ?? true
  const senderCall = call === CUSTOM ? custom.trim() : call
  const message = phrase === WRITE ? line.trim() : phrase != null ? phrases[phrase] ?? '' : ''
  const targets = accepted.filter((p) => isChosen(p.parent_id))

  const onSend = async () => {
    setError('')
    if (!targets.length) return setError('받는 분을 골라 주세요')
    if (!message) return setError(phrase === WRITE ? '한 줄을 적어 주세요' : '응원 문구를 골라 주세요')
    if (!senderCall) return setError('호칭을 골라 주세요')
    const done: string[] = []
    try {
      for (const p of targets) {
        const id = (requestIds.current[p.parent_id] ??= crypto.randomUUID())
        await send.mutateAsync({ request_id: id, recipient_parent_id: p.parent_id, message, sender_title: senderCall })
        done.push(p.appellation)
        delete requestIds.current[p.parent_id]
      }
    } catch (e) {
      const f = toApiFailure(e)
      if (f.status === 409) setFull(true)
      setError(f.message)
      return
    }
    store.setSender(store.senderName, senderCall)
    navigate('/c/47', { state: { to: done, from: senderCall } })
  }

  if (view.data && results.data && accepted.length === 0) {
    return (
      <Screen title="응원 보내기" back="/c/45" home white cta={<Btn to="/c/45">연결 요청하러 가기</Btn>}>
        <Result icon="users" title="아직 연결된 부모님이 없어요" text="부모님이 연결 요청을 고르시면 응원을 보낼 수 있어요" />
      </Screen>
    )
  }

  return (
    <Screen
      title="응원 보내기"
      back="/c/45"
      home
      cta={
        <>
          {error && <Banner tone="warn" icon="alert">{error}</Banner>}
          <Btn icon="send" disabled={!view.data || full || send.isPending} onClick={() => void onSend()}>
            {send.isPending ? '보내는 중이에요' : '보내기'}
          </Btn>
        </>
      }
    >
      {view.isPending && <Loading />}
      {view.data && (
        <>
          <Headline title="다음 나들이에서 쉴 때 열려요" sub="보낸 응원은 그때 부모님 휴대폰에 떠요" />
          <h2 className="ch-section-title">받는 분</h2>
          <div className="ch-choices" role="group" aria-label="받는 분">
            {accepted.map((p) => (
              <Choice key={p.parent_id} mode="check" label={p.appellation} sub="연결됨" checked={isChosen(p.parent_id)} onClick={() => setChosen({ ...chosen, [p.parent_id]: !isChosen(p.parent_id) })} />
            ))}
          </div>
          {view.data.parents.some((p) => !isAccepted(p)) && (
            <div className="ch-list ch-mt-12">
              {view.data.parents.filter((p) => !isAccepted(p)).map((p) => (
                <div className="ch-row" key={p.parent_id}>
                  <span className="ch-dot-no"><Icon name="clock" /></span>
                  <span className="ch-row-main">
                    <span className="ch-row-title">{p.appellation}</span>
                    <span className="ch-row-sub">아직 연결 전이에요</span>
                  </span>
                  <Link className="ch-link-btn" to="/c/45">연결 요청하기</Link>
                </div>
              ))}
            </div>
          )}
          <h2 className="ch-section-title">응원 고르기</h2>
          {config.isPending && <Loading />}
          {config.isError && <Banner tone="warn" icon="alert">응원 문구를 불러오지 못했어요. 직접 한 줄을 써서 보낼 수 있어요</Banner>}
          <div className="ch-choices" role="radiogroup" aria-label="응원 고르기">
            {phrases.map((t, i) => <Choice key={t} mode="radio" label={t} checked={phrase === i} onClick={() => setPhrase(i)} />)}
            <Choice mode="radio" label="직접 한 줄 쓰기" checked={phrase === WRITE} onClick={() => setPhrase(WRITE)} />
          </div>
          {phrase === WRITE && (
            <div className="ch-mt-12">
              <TextField label="내가 쓰는 한 줄" multiline value={line} maxLength={MAX_LINE} placeholder="예: 천천히 다녀오세요" onChange={setLine} />
              <div className="ch-help" style={{ textAlign: 'right' }}><span className="ch-num">{line.length}</span> / {MAX_LINE}자</div>
            </div>
          )}
          <div className="ch-card ch-card--flat ch-mt-24">
            {store.senderCall ? (
              <Kv rows={[['보내는 사람', senderCall || store.senderCall]]} />
            ) : (
              <>
                <div className="ch-label">보내는 사람 호칭</div>
                <div className="ch-mt-8"><Chips label="보내는 사람 호칭" items={CALL_ITEMS} value={call} onPick={setCall} /></div>
                {call === CUSTOM && <div className="ch-mt-12"><TextField label="호칭 직접 쓰기" value={custom} maxLength={6} placeholder="예: 어머니" onChange={setCustom} /></div>}
              </>
            )}
          </div>
          {full ? (
            <div className="ch-mt-12"><Banner tone="warn" icon="info">다음 나들이에 열릴 응원이 가득 찼어요. 나들이가 끝나면 다시 보낼 수 있어요</Banner></div>
          ) : (
            <p className="ch-note">다음 나들이에 열릴 응원은 개수에 한도가 있어요</p>
          )}
        </>
      )}
    </Screen>
  )
}

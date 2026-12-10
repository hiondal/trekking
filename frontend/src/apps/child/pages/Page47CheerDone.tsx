import { useLocation } from 'react-router-dom'
import bench from '../assets/rest-bench.jpg'
import { Btn, Kv } from '../_parts/Controls'
import Icon from '../_parts/Icon'
import Screen from '../_parts/Screen'

interface DoneState { to?: string[]; from?: string }

/** 47 응원 저장 완료. 완료 화면이라 [뒤로]가 없음 */
export default function Page47CheerDone() {
  const state = (useLocation().state ?? {}) as DoneState
  const rows: [string, string][] = []
  if (state.to?.length) rows.push(['받는 분', state.to.join(' · ')])
  if (state.from) rows.push(['보낸 사람', state.from])
  return (
    <Screen title="응원 저장 완료" home white cta={<Btn to="/c/46">응원 하나 더 보내기</Btn>}>
      <div className="ch-photo" role="img" aria-label="숲길 벤치" style={{ backgroundImage: `url(${bench})` }} />
      <div className="ch-result" style={{ paddingTop: 24 }}>
        <div className="ch-result-icon" style={{ width: 64, height: 64, borderRadius: 22, marginBottom: 16 }}><Icon name="heart" /></div>
        <h2 style={{ margin: 0, font: '700 28px/1.35 var(--font-sans)' }}>응원을 담았어요</h2>
        <p>다음 나들이에서 쉴 때 열려요</p>
      </div>
      {rows.length > 0 && <div className="ch-card ch-card--flat ch-mt-24"><Kv rows={rows} /></div>}
    </Screen>
  )
}

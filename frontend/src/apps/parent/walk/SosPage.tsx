/**
 * 25 119 · 내 위치 안내. [119]를 누르면 확인 창 없이 휴대폰 기본 전화(tel:119)가 뜨고 이 화면은 그 뒤에 열려 있음.
 * 휴대폰 안 값만 씀(서버 호출 0, 비행기 모드에서도 열림): 국가지점번호(UTM-K 계산) · 위도 경도 · 가까운 쉼터 · 마지막 위치 확인.
 * 주소 글자는 지도 서비스(역지오코딩) 없이 만들 수 없어 코스 이름 + 가까운 쉼터로 대신함(dev-plan 웹 대체)
 */
import { useParams } from 'react-router-dom'
import Banner from '@/components/common/Banner'
import Icon from '@/components/common/Icon'
import { Cta, KeyValue, LegalLine, SectionTitle } from '@/components/common/Text'
import { useUiStore } from '@/store'
import { clock, distanceText } from './_parts/format'
import { distanceM, nationalPointNumber } from './_parts/geo'
import { useWalkData } from './_parts/useWalkData'
import { useWalkEngine } from './_parts/useWalkEngine'
import { WalkTopBar } from './_parts/WalkParts'
import { useWalkStore } from './_parts/walkStore'

export default function SosPage() {
  const { outingId = '' } = useParams()
  const data = useWalkData(outingId)
  useWalkEngine(outingId, data)
  const signal = useWalkStore((s) => s.signal)
  const lastSentAt = useWalkStore((s) => s.lastSentAt)
  const showToast = useUiStore((s) => s.showToast)
  const { fix, model, courseName } = data

  // 가까운 쉼터: 지나온 · 남은 쪽 상관없이 지금 자리에서 가장 가까운 곳
  const nearest =
    fix && model
      ? model.shelters
          .map((s) => ({ s, d: distanceM(fix, s.shelter.location ?? s.pos.point) }))
          .sort((a, b) => a.d - b.d)[0] ?? null
      : null
  const nearText = nearest ? `${nearest.s.shelter.name}에서 ${distanceText(nearest.d)}` : '-'
  const lastText = clock(fix?.at ?? lastSentAt) ?? '-'
  const grid = fix ? nationalPointNumber(fix) : null

  return (
    <div className="scr" aria-label="119 · 내 위치">
      <WalkTopBar outingId={outingId} />
      <div className="scr-body">
        <div className="row-flex" style={{ padding: 4 }}>
          <span className="ibox danger lg">
            <Icon name="phone" />
          </span>
          <div>
            <h1 className="title-1 t-danger" style={{ margin: 0 }}>
              119에 전화하고 있어요
            </h1>
            <div className="body-sm sub">휴대폰 전화 화면이 먼저 떠요</div>
          </div>
        </div>
        {signal !== 'good' ? (
          <div className="mt-16">
            <Banner tone="warn" icon="signalLow" role="alert" title="전화가 안 되면 119에 문자로 알리세요" text="지금 전파가 약해요" />
          </div>
        ) : null}
        <SectionTitle>지금 내 위치</SectionTitle>
        <div className="card">
          {fix ? (
            <>
              <div style={{ font: '800 32px/1.3 var(--font-sans)', letterSpacing: '-0.02em', margin: '4px 0 12px' }}>
                {courseName ?? '걷는 길'}
                {nearest ? ` · ${nearest.s.shelter.name} 부근` : ''}
              </div>
              <KeyValue
                pairs={[
                  ['국가지점번호', <span className="num">{grid ?? '-'}</span>],
                  ['위도 · 경도', <span className="num">{`${fix.lat.toFixed(5)}, ${fix.lng.toFixed(5)}`}</span>],
                  ['가까운 쉼터', nearText],
                  ['마지막 위치 확인', lastText],
                ]}
              />
            </>
          ) : (
            <>
              <div className="title-2" style={{ margin: '4px 0 8px' }}>
                지금 위치를 찾지 못했어요
              </div>
              <KeyValue
                pairs={[
                  ['마지막 위치 확인', lastText],
                  ['걷는 길', courseName ?? '-'],
                ]}
              />
            </>
          )}
        </div>
        <div className="card flat row-flex mt-12" style={{ alignItems: 'flex-start' }}>
          <span className="ibox sm primary">
            <Icon name="pin" />
          </span>
          <span className="title-3">가까운 위치표지판 번호를 알려 주세요. 표지판이 없으면 위 위치 글자를 불러 주세요</span>
        </div>
        <div className="mt-24">
          <LegalLine />
        </div>
      </div>
      <Cta>
        <a className="btn btn-danger btn-block" href="tel:119" onClick={() => showToast('휴대폰 전화로 119를 걸어요', 'phone')}>
          <Icon name="phone" />
          <span>119에 다시 전화하기</span>
        </a>
      </Cta>
    </div>
  )
}

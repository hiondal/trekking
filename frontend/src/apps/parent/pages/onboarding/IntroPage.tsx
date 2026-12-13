import { useRef } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { Button, Cta, Icon, LegalLine, Screen, ScreenBody, TopBar } from '@/components/common'
import { useDeviceStore } from '@/store'
import { P1 } from '../../paths'

/** 소개 그림 3장(public/images). 글은 화면 설계서 01 그대로 */
const SLIDES = [
  { img: '/images/rest-bench.jpg', title: ['쉼터가 길에', '미리 들어 있어요'], text: ['누구도 먼저 쉬자고', '말하지 않아도 돼요'] },
  { img: '/images/couple-walk.jpg', title: ['두 분이 각자 휴대폰으로', '같은 길을 걸어요'], text: ['쉴 곳 알림도 두 분께', '똑같이 떠요'] },
  { img: '/images/memory-hands.jpg', title: ['함께 걸은 날이', '추억으로 남아요'], text: ['걸은 길 · 사진 · 한 줄 이야기를', '둘이 같이 봐요'] },
] as const

const Lines = ({ lines }: { lines: readonly string[] }) => (
  <>
    {lines.map((l, i) => (
      <span key={i}>
        {i > 0 ? <br /> : null}
        {l}
      </span>
    ))}
  </>
)

/** 01 앱 소개(처음 한 번). [건너뛰기]는 어느 장에서든 02로, 그림을 옆으로 밀어도 넘어감 */
export default function IntroPage() {
  const { slide } = useParams()
  const navigate = useNavigate()
  const setIntroSeen = useDeviceStore((s) => s.setIntroSeen)
  const deviceId = useDeviceStore((s) => s.deviceId)
  const x0 = useRef<number | null>(null)
  const i = slide === '3' ? 2 : slide === '2' ? 1 : 0
  const s = SLIDES[i]

  if (deviceId) return <Navigate to={P1.pin} replace />

  const goSlide = (k: number) => navigate(k === 0 ? P1.intro : `${P1.intro}/${k + 1}`, { replace: true })
  const done = () => {
    setIntroSeen(true)
    navigate(P1.connect)
  }

  const left =
    i > 0 ? (
      <button type="button" className="tb-btn" onClick={() => goSlide(i - 1)} aria-label="앞 장">
        <Icon name="back" />
        <span aria-hidden="true">앞 장</span>
      </button>
    ) : null
  const skip = (
    <button type="button" className="tb-btn" onClick={done} style={{ color: 'var(--ink-sub)' }}>
      <span>건너뛰기</span>
    </button>
  )

  return (
    <Screen tone="white">
      <TopBar white left={left} right={skip} />
      <ScreenBody column>
        <div
          className="intro-img"
          role="img"
          aria-label={`소개 그림 ${i + 1}`}
          style={{ backgroundImage: `url('${s.img}')`, margin: '4px 0 0', borderRadius: 'var(--radius-lg)', aspectRatio: '1 / 0.86', flex: 'none', touchAction: 'pan-y' }}
          onPointerDown={(e) => {
            x0.current = e.clientX
          }}
          onPointerUp={(e) => {
            if (x0.current == null) return
            const dx = e.clientX - x0.current
            x0.current = null
            if (dx < -40) {
              if (i < 2) goSlide(i + 1)
              else done()
            } else if (dx > 40 && i > 0) goSlide(i - 1)
          }}
        />
        <div className="center" style={{ padding: '28px 4px 0' }}>
          <h1 className="title-1" style={{ margin: 0 }}>
            <Lines lines={s.title} />
          </h1>
          <p className="body sub" style={{ margin: '10px 0 0' }}>
            <Lines lines={s.text} />
          </p>
        </div>
        <div className="spacer" style={{ minHeight: 20 }} />
        <div className="dots" role="img" aria-label={`3장 중 ${i + 1}장째`}>
          {[0, 1, 2].map((k) => (
            <i key={k} className={k === i ? 'on' : ''} />
          ))}
        </div>
      </ScreenBody>
      <Cta>
        <div style={{ padding: '4px 0 6px' }}>
          <LegalLine />
        </div>
        {i < 2 ? <Button onClick={() => goSlide(i + 1)}>다음</Button> : <Button onClick={done}>시작하기</Button>}
      </Cta>
    </Screen>
  )
}

/**
 * 28 한 줄 후기 쓰기(받는 사람 = 배우자). 한 줄이 비면 [남기기]를 누를 수 없음(별점만으로는 남기지 않음).
 * 한 사람 후기 1개 — 이미 쓴 분은 같은 화면이 고치기로 열림(PUT /reviews/me).
 * 남기면 온 곳(27 또는 32)으로 돌아가 서버 안내 문장을 잠깐 알림. 쓰다가 [메인]을 누르면 확인 창
 */
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import TopBar from '@/components/common/TopBar'
import { Badge, Cta, ErrorLine, Headline, SectionTitle } from '@/components/common/Text'
import { toApiFailure } from '@/services/api/apiError'
import { upsertMyReview } from '@/services/api/outing'
import { useUiStore } from '@/store'
import { Dialog } from '../walk/_parts/Overlay'
import { P1, P2 } from '../walk/_parts/paths'
import { useOutingLocal, useWalkStore } from '../walk/_parts/walkStore'
import { recordKeys, useMemoryDetail, usePartnerTitle } from './_parts/useRecord'

/** 한 줄 길이 한도(ReviewUpsertRequest.message, 화면 'n / 60자') */
const REVIEW_MAX_LENGTH = 60
const STARS = [1, 2, 3, 4, 5]

export default function ReviewPage() {
  const { outingId = '' } = useParams()
  const [sp] = useSearchParams()
  const fromMemory = sp.get('from') === 'memory'
  const navigate = useNavigate()
  const qc = useQueryClient()
  const showToast = useUiStore((s) => s.showToast)
  const local = useOutingLocal(outingId)
  const partner = usePartnerTitle()
  const detail = useMemoryDetail(outingId, local.leftReview || fromMemory)
  const mine = detail.data?.reviews.find((r) => r.writer === 'ME') ?? null
  const edit = !!mine || local.leftReview

  const [text, setText] = useState('')
  const [stars, setStars] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [leaving, setLeaving] = useState(false)
  const [busy, setBusy] = useState(false)
  const requestId = useRef(crypto.randomUUID())
  const filled = useRef(false)

  useEffect(() => {
    if (!mine || filled.current) return
    filled.current = true
    setText(mine.message)
    setStars(mine.rating ?? 0)
  }, [mine])

  const back = fromMemory ? P2.memory(outingId) : P2.result(outingId)
  const has = !!text.trim()

  const save = async () => {
    if (!has) {
      setError('한 줄을 써 주세요')
      return
    }
    setBusy(true)
    try {
      const res = await upsertMyReview(outingId, {
        request_id: requestId.current,
        message: text.trim(),
        rating: stars || null,
      })
      useWalkStore.getState().patch(outingId, { leftReview: true })
      void qc.invalidateQueries({ queryKey: recordKeys.memory(outingId) })
      void qc.invalidateQueries({ queryKey: recordKeys.points })
      navigate(back, { replace: true })
      showToast(res.message, res.created ? 'coin' : 'check')
    } catch (e) {
      const f = toApiFailure(e)
      setError(f.message)
    } finally {
      setBusy(false)
    }
  }

  const home = (
    <button
      type="button"
      className="tb-btn"
      aria-label="메인으로"
      onClick={() => (has && text !== (mine?.message ?? '') ? setLeaving(true) : navigate(P1.main))}
    >
      <Icon name="home" />
      <span aria-hidden="true">메인</span>
    </button>
  )

  return (
    <div className="scr white" aria-label="한 줄 후기">
      <TopBar title={edit ? '한 줄 후기 고치기' : '한 줄 후기'} white back={back} right={home} />
      <div className="scr-body">
        <Badge tone="primary" icon="heart">
          받는 사람 · {partner}
        </Badge>
        <Headline title={edit ? `${partner}에게 쓴 한 줄` : `${partner}에게 한 줄`} text="오늘 함께 걸은 마음을 짧게 남겨요" />
        <div className="field mt-16">
          <label htmlFor="rv-text" className="sr-only">
            한 줄 후기
          </label>
          <div className={`input-box${error ? ' error' : ''}`}>
            <textarea
              id="rv-text"
              rows={2}
              maxLength={REVIEW_MAX_LENGTH}
              placeholder="예: 쉬어 가자고 해 줘서 고마웠어요"
              value={text}
              aria-invalid={!!error}
              aria-describedby={error ? 'rv-err' : undefined}
              onChange={(e) => {
                setText(e.target.value)
                if (e.target.value.trim()) setError(null)
              }}
            />
          </div>
          <div className="row-flex">
            {error ? <ErrorLine id="rv-err">{error}</ErrorLine> : null}
            <span className="spacer" />
            <span className="f-help num">
              {text.length} / {REVIEW_MAX_LENGTH}자
            </span>
          </div>
        </div>
        <SectionTitle>
          별점{' '}
          <span className="body-sm sub" style={{ fontWeight: 400 }}>
            고르고 싶을 때만
          </span>
        </SectionTitle>
        <div className="stars" role="group" aria-label="별점">
          {STARS.map((n) => (
            <button
              key={n}
              type="button"
              className={n <= stars ? 'on' : ''}
              aria-label={`별 ${n}개`}
              aria-pressed={n <= stars}
              onClick={() => setStars(stars === n ? 0 : n)}
            >
              <Icon name="star" />
            </button>
          ))}
        </div>
        <p className="body-sm sub" style={{ margin: '8px 4px 0' }}>
          같은 별을 한 번 더 누르면 지워져요
        </p>
      </div>
      <Cta note={has ? undefined : '한 줄을 쓰면 남길 수 있어요'}>
        <Button disabled={!has} loading={busy} onClick={() => void save()}>
          {edit ? '고쳐서 남기기' : '남기기'}
        </Button>
      </Cta>

      {leaving ? (
        <Dialog label="쓰던 내용이 사라져요" onClose={() => setLeaving(false)}>
          <h2>쓰던 내용이 사라져요</h2>
          <p>메인으로 가면 쓰던 한 줄은 남지 않아요</p>
          <div className="stack">
            <Button onClick={() => setLeaving(false)}>계속 쓰기</Button>
            <Button kind="ghost" onClick={() => navigate(P1.main)}>
              메인으로 가기
            </Button>
          </div>
        </Dialog>
      ) : null}
    </div>
  )
}

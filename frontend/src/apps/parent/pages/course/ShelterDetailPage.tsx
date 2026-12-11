import { useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Badge, Banner, ErrorLine, Icon, KeyValue, LoadError, Loading, ResultBlock, Screen, ScreenBody, SectionTitle, TopBar } from '@/components/common'
import { SHELTER_META } from '@/components/common/shelterMeta'
import { useReportShelter } from '@/hooks/useCourse'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import type { ShelterReportRequest } from '@/services/api/course'
import { dateLabel } from '../../format'
import { shelterState } from './shelterState'
import { useCourseView } from './useCourseView'

type ReportType = ShelterReportRequest['report_type']

/**
 * 13 쉼터 상세. [잠겼어요] · [없어졌어요]는 운영자 목록에 접수만 함(쉼터 상태는 운영자가 확인한 뒤 바뀜).
 * 걷는 중에도 두 번 안에 누를 수 있게 단추를 위쪽에 둠
 */
export default function ShelterDetailPage() {
  const { courseId = '', shelterId = '' } = useParams()
  const toast = useToast()
  const v = useCourseView(courseId)
  const report = useReportShelter(courseId, shelterId)
  // 같은 제보를 다시 보내도 한 번만 세도록 종류마다 번호를 하나씩 둠(멱등 키)
  const ids = useRef<Record<ReportType, string>>({ LOCKED: crypto.randomUUID(), GONE: crypto.randomUUID() })
  const [reported, setReported] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  if (v.loading) {
    return (
      <Screen>
        <TopBar title="쉼터" />
        <Loading />
      </Screen>
    )
  }
  if (v.unavailable) {
    return (
      <Screen>
        <TopBar title="쉼터" />
        <LoadError message={errorMessage(v.detail.error)} onRetry={() => v.detail.refetch()} />
      </Screen>
    )
  }
  const s = v.shelters.find((x) => x.shelter_id === shelterId)
  if (!s) {
    return (
      <Screen>
        <TopBar title="쉼터" />
        <ScreenBody>
          <ResultBlock icon="help" tone="warn" title="이 쉼터를 찾지 못했어요" text="쉼터 목록에서 다시 골라 주세요" />
        </ScreenBody>
      </Screen>
    )
  }
  const m = SHELTER_META[s.shelter_type]
  const st = shelterState(s)
  const photo = s.photo_urls?.[0]
  const idx = v.shelters.indexOf(s)
  const where = s.is_off_course && s.access_walk_minutes != null ? `길에서 ${s.access_walk_minutes}분 들어가요` : `걷는 순서 ${idx + 1}번째`

  const send = (type: ReportType) => {
    setErr(null)
    report.mutate(
      { report_type: type, report_id: ids.current[type] },
      {
        onSuccess: () => {
          setReported(true)
          toast('알려 주셔서 고마워요')
        },
        onError: (e) => setErr(errorMessage(e)),
      },
    )
  }

  const checkVal =
    st === 'checking' ? (
      <>
        <Badge tone="warn">다시 확인 중</Badge> {dateLabel(s.last_checked_date ?? '', false)}
      </>
    ) : st === 'unknown' ? (
      <Badge>미확인</Badge>
    ) : (
      dateLabel(s.last_checked_date ?? '', false)
    )
  const pairs: [string, React.ReactNode][] = [['종류', m.label]]
  if (s.access_description) pairs.push(['가는 길', s.access_description])
  pairs.push(['마지막 확인', checkVal])

  return (
    <Screen>
      <TopBar title={s.name} />
      <ScreenBody>
        {reported ? (
          <div style={{ marginBottom: 12 }}>
            <Banner tone="success" icon="checkCircle" title="알려 주셔서 고마워요" text="쉬엄쉬엄이 현장을 확인한 뒤 바꿀게요" />
          </div>
        ) : null}
        <SectionTitle>가 보니 달랐나요?</SectionTitle>
        <div className="btn-row">
          <button type="button" className="btn btn-secondary" onClick={() => send('LOCKED')} disabled={report.isPending}>
            <Icon name="lock" />
            <span>잠겼어요</span>
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => send('GONE')} disabled={report.isPending}>
            <Icon name="x" />
            <span>없어졌어요</span>
          </button>
        </div>
        {err ? (
          <div className="mt-12">
            <ErrorLine>{err}</ErrorLine>
          </div>
        ) : null}
        <p className="body-sm sub mt-12" style={{ padding: '0 4px' }}>
          다음에 오는 분이 헛걸음하지 않게 알려 주세요. 쉬엄쉬엄이 확인한 뒤 바꿔요.
        </p>

        <div className="mt-24">
          {photo && st === 'ok' ? (
            <div className="photo" style={{ backgroundImage: `url('${photo}')`, aspectRatio: '2 / 1', borderRadius: 'var(--radius-lg)' }} role="img" aria-label={`${s.name} 사진`} />
          ) : (
            <div className="card flat center" style={{ padding: '28px 20px' }}>
              <span className={`ibox lg ${m.tone}`} style={{ margin: '0 auto 12px' }}>
                <Icon name={m.icon} />
              </span>
              <p className="body-sm sub" style={{ margin: 0 }}>
                사진은 현장 확인 때 찍어 올려요
              </p>
            </div>
          )}
        </div>
        <div className="mt-16" style={{ padding: '0 4px' }}>
          <Badge tone={m.tone} icon={m.icon}>
            {m.label}
            {s.shelter_type === 'BENCH' ? ' 쉼터' : ''}
          </Badge>
          <h1 className="title-1" style={{ margin: '10px 0 0' }}>
            {s.name}
          </h1>
          <p className="body sub" style={{ margin: '4px 0 0' }}>
            {where}
          </p>
        </div>
        <div className="card mt-16">
          <KeyValue pairs={pairs} />
          <p className="body-sm sub" style={{ margin: '4px 0 0' }}>
            {st === 'unknown' ? '아직 쉬엄쉬엄이 현장에서 보지 못했어요' : st === 'checking' ? '마지막으로 현장에서 확인한 날이에요' : '쉬엄쉬엄 운영자가 현장에서 확인했어요'}
          </p>
        </div>
        {st === 'checking' ? (
          <div className="mt-12">
            <Banner tone="warn" icon="refresh" text="확인한 지 6개월이 지나 다시 확인하고 있어요. 그사이 달라졌을 수 있어요" />
          </div>
        ) : null}
        {st === 'unknown' ? (
          <div className="mt-12">
            <Banner tone="neutral" icon="help" text="아직 현장에서 확인하지 못했어요. 열려 있는지 알 수 없어요" />
          </div>
        ) : null}
        {s.availability === 'UNAVAILABLE' ? (
          <div className="mt-12">
            <Banner tone="warn" icon="alert" text="지금은 쓸 수 없는 곳이에요. 다른 쉼터를 이용해 주세요" />
          </div>
        ) : null}
      </ScreenBody>
    </Screen>
  )
}

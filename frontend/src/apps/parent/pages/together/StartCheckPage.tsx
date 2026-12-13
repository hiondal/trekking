import { useCallback, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Banner, Button, Cta, ErrorLine, Headline, LegalLine, LoadError, Loading, Screen, ScreenBody, SwitchRow, TopBar } from '@/components/common'
import { ControlBlock } from '../course/CourseParts'
import { useCourseDownloadStatus } from '@/hooks/useBundles'
import { useMarkOutingReady } from '@/hooks/useOutingStart'
import { useGeolocationPermission } from '@/hooks/usePermissions'
import { errorMessage } from '@/services/api'
import { hasUnfinishedCourseDownload } from '@/services/offline/bundleDb'
import { useDeviceStore, useUiStore } from '@/store'
import { P1 } from '../../paths'
import { P2 } from '../walk/_parts/paths'
import { isCourseControlStale, useCourseView } from '../course/useCourseView'
import { CourseRow, SunsetCard, WhoRow } from './_parts/TogetherParts'
import { useAfter, useWatchedOuting } from './_parts/togetherHooks'

/** 19 시작 확인. 두 분 모두 준비되면 같은 시각에 20으로. 통제 중 · 통제 정보 오래됨은 시작을 막고, 특보는 한 번 더 물음 */
export default function StartCheckPage() {
  const { outingId = '' } = useParams()
  const navigate = useNavigate()
  const outing = useWatchedOuting(outingId)
  const ready = useMarkOutingReady(outingId)
  const consentVersion = useDeviceStore((s) => s.locationConsentVersion)
  const offline = useUiStore((s) => s.offline)
  const geo = useGeolocationPermission()
  const [visible, setVisible] = useState(false)
  const [warnOk, setWarnOk] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const courseId = outing.data?.course_id
  const view = useCourseView(courseId)
  const downloadStatus = useCourseDownloadStatus(courseId)
  const [openedAt] = useState(() => Date.now())

  const started = outing.data?.status === 'IN_PROGRESS'
  const go = useCallback(() => navigate(P2.walk(outingId), { replace: true }), [navigate, outingId])
  useAfter(started, 400, go)

  const bar = <TopBar title="시작 확인" back={P1.locationConsent(outingId)} />
  if (outing.isPending) return <Screen>{bar}<Loading /></Screen>
  if (outing.isError) return <Screen>{bar}<LoadError message={errorMessage(outing.error)} onRetry={() => outing.refetch()} /></Screen>
  const o = outing.data
  const partner = o.participants.find((p) => p.relation === 'PARTNER')
  const mine = o.participants.find((p) => p.relation === 'ME')
  const myReady = mine?.status === 'READY' || mine?.status === 'WALKING'
  const partnerReady = !!partner && (partner.status === 'READY' || partner.status === 'WALKING')
  const permitted = geo.state === 'granted' && !!consentVersion
  const control = view.control
  const stale = isCourseControlStale(control?.status_checked_at, openedAt)
  const controlled = control?.control_status === 'CONTROLLED'
  const noBundle = !view.stored
  const partial = downloadStatus.data === true
  const blocked = controlled || partial || stale || !permitted || downloadStatus.isPending || downloadStatus.isError
  const warn = o.weather_warning && !warnOk
  const expected = view.detail.data?.summary.expected_walk_minutes
  const expectedMin = expected?.verification_status === 'CONFIRMED' ? expected.value : null

  const start = async () => {
    setErr(null)
    if (blocked || warn || !consentVersion) return
    try {
      if (await hasUnfinishedCourseDownload(o.course_id)) {
        void downloadStatus.refetch()
        return
      }
    } catch {
      setErr('받아 둔 길 정보를 확인하지 못했어요. 다시 눌러 주세요')
      return
    }
    ready.mutate(
      { location_consent_version: consentVersion, permissions_granted: permitted, location_visible_to_partner: visible },
      { onSuccess: (r) => r.status === 'IN_PROGRESS' && go(), onError: (e) => setErr(errorMessage(e)) },
    )
  }

  const waitingPartner = myReady && !partnerReady
  const download = P1.download(o.course_id, outingId)
  let cta
  if (controlled) cta = <Button onClick={() => navigate(P1.main)}>다른 길 보기</Button>
  else if (partial) {
    cta = (
      <>
        <Button icon="download" to={download}>이어 받기</Button>
        {warn ? <Button kind="secondary" icon="calendar" to={P1.save(o.course_id)}>다른 날 갈래요</Button> : null}
      </>
    )
  } else if (stale) cta = <Button icon="refresh" to={download}>길 정보 새로 받기</Button>
  else if (downloadStatus.isPending) cta = <Button disabled>길 정보를 확인하고 있어요</Button>
  else if (downloadStatus.isError) cta = <Button onClick={() => void downloadStatus.refetch()}>길 정보 다시 확인</Button>
  else if (!permitted) cta = <Button to={P1.locationConsent(outingId)}>위치 동의하러 가기</Button>
  else if (waitingPartner || ready.isSuccess && !started) cta = <Button disabled icon="clock">배우자 준비 기다림</Button>
  else if (warn) {
    cta = (
      <>
        <Button icon="calendar" to={P1.save(o.course_id)}>다른 날 갈래요</Button>
        <Button kind="secondary" onClick={() => setWarnOk(true)}>그래도 시작</Button>
      </>
    )
  } else cta = <Button icon="walk" loading={ready.isPending} onClick={() => void start()}>함께 걷기 시작</Button>

  return (
    <Screen>
      {bar}
      <ScreenBody>
        <Headline
          title={partnerReady || myReady ? (partnerReady ? '두 분 모두 준비됐어요' : '배우자 준비를 기다려요') : '시작할 준비를 확인해요'}
          text={waitingPartner ? '두 분 모두 준비되면 함께 시작해요' : undefined}
        />
        <div className="list check-list mt-16">
          <WhoRow name="나" state={permitted ? 'ok' : 'todo'} word={permitted ? '됨' : '덜 됨'} />
          <WhoRow name="배우자" state={partnerReady ? 'ok' : 'wait'} word={partnerReady ? '됨' : '기다리는 중'} />
        </div>
        <div className="mt-12">
          {controlled && control ? <ControlBlock control={control} /> : null}
          {!controlled && partial ? <Banner tone="warn" icon="download" title="길 정보를 마저 받아 주세요" text="반쯤 받은 길 정보로는 시작할 수 없어요" /> : null}
          {!controlled && !partial && stale ? <Banner tone="warn" icon="alert" title="출입 통제 정보를 확인한 지 오래됐어요" text="길 정보를 새로 받은 뒤 시작할 수 있어요" /> : null}
          {!controlled && !stale && warn ? (
            <div className="card rest" style={{ padding: '18px 20px' }}>
              <div className="title-3">오늘은 쉬어 가요</div>
              <p className="card-text" style={{ color: 'var(--rest-ink)' }}>기상 특보가 있어요. 다른 날 가는 건 어떨까요?</p>
            </div>
          ) : null}
          {!controlled && !partial && !stale && !warn && noBundle && !myReady ? (
            offline ? (
              <Banner tone="info" icon="signalLow" title="길 정보를 받지 않았어요" text="전파가 없으면 안내가 늦을 수 있어요" />
            ) : (
              <Banner
                tone="info"
                icon="wifi"
                title="길 정보를 아직 받지 않았어요"
                text="받아 두면 전파가 없어도 길을 볼 수 있어요"
                action={<Link className="link-btn" style={{ color: 'inherit' }} to={download}>길 정보 받기</Link>}
              />
            )
          ) : null}
        </div>
        <div className="mt-12"><SunsetCard courseId={courseId} expectedMinutes={expectedMin} /></div>
        <div className="list mt-12">
          <SwitchRow
            title="배우자에게 내 위치 보임"
            sub="켜면 걷는 동안 배우자 화면에 내 위치가 보여요. 처음엔 꺼져 있어요"
            checked={myReady ? (mine?.location_visible_to_partner ?? false) : visible}
            onChange={setVisible}
            disabled={myReady}
          />
        </div>
        <div className="list mt-12"><CourseRow courseId={courseId} name={o.course_name} /></div>
        <div className="mt-16" style={{ padding: '0 4px' }}><LegalLine /></div>
        {err ? <div className="mt-12"><ErrorLine>{err}</ErrorLine></div> : null}
      </ScreenBody>
      <Cta note={blocked || warn || waitingPartner ? undefined : '시작하면 두 분 휴대폰 모두 걷는 화면으로 바뀌어요'}>{cta}</Cta>
    </Screen>
  )
}

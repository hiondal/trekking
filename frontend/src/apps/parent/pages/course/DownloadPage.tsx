import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Banner, Button, CheckItem, Cta, Headline, Icon, Progress, Screen, ScreenBody, SectionTitle, TopBar, type CheckState } from '@/components/common'
import { useBundleDownload, type DownloadPhase } from '@/hooks/useBundles'
import { useGeolocationPermission, useNotificationPermission, type PermState } from '@/hooks/usePermissions'
import { useToast } from '@/hooks/useToast'
import { useDeviceStore } from '@/store'
import { dateLabel, mbLabel } from '../../format'
import { P1 } from '../../paths'
import { isCourseControlStale, useCourseView } from './useCourseView'

const HELP = {
  loc: '다음 쉼터까지 남은 시간을 알려 드리는 데 써요. 위치 동의는 함께 걷기 시작 직전에 따로 받아요',
  noti: '"곧 쉼터예요. 잠깐 쉬어 가요" 알림을 받으려면 필요해요',
  bat: '휴대폰이 배터리를 아끼느라 알림을 늦추지 않게 해요',
  data: '산에서 전파가 없어도 길과 쉼터, 해 지는 시각을 볼 수 있어요',
}

const stateText = (st: CheckState) =>
  st === 'ok' ? <span className="label t-primary">됨</span> : st === 'wait' ? <span className="label sub">받는 중</span> : <span className="label t-warn">덜 됨</span>

const permState = (p: PermState): CheckState => (p === 'granted' ? 'ok' : 'todo')

/** 준비 한 칸: 이름 · 상태 글자 · [고치러 가기] · 왜 필요한지 */
function Prep({ state, name, help, fix }: { state: CheckState; name: string; help: string; fix?: { label: string; onClick: () => void } }) {
  return (
    <CheckItem state={state} title={name} right={stateText(state)}>
      {fix && state === 'todo' ? (
        <button type="button" className="link-btn" onClick={fix.onClick}>
          {fix.label}
        </button>
      ) : null}
      <details>
        <summary className="link-btn" style={{ listStyle: 'none', color: 'var(--ink-sub)' }}>
          이게 왜 필요해요?
        </summary>
        <small>{help}</small>
      </details>
    </CheckItem>
  )
}

const phaseLabel = (phase: DownloadPhase, loaded: number, total: number, savedAt: string | null) => {
  if (phase === 'outdated') return `${savedAt ? `${dateLabel(savedAt, false)}에 받음 · ` : ''}${mbLabel(total)}`
  if (phase === 'checking') return '길 정보를 확인하고 있어요'
  if (phase === 'downloading') return `받는 중 · ${mbLabel(loaded)} / ${mbLabel(total)}`
  if (phase === 'done') return `다 받았어요 · ${mbLabel(total)}`
  if (phase === 'stopped') return `멈춤 · ${mbLabel(loaded)} / ${mbLabel(total)}`
  return '받지 못했어요'
}

/**
 * 15 길 정보 내려받기. 받아 둔 길 정보가 없으면 열자마자 받기 시작, 새 판이 나왔으면 [새로 받기]로 받음.
 * 받다가 멈추면 [이어 받기] · [처음부터 받기]. 휴대폰 준비 네 칸을 됨 / 덜 됨으로 보여 줌(위치 동의는 여기서 받지 않음).
 */
export default function DownloadPage() {
  const { courseId = '' } = useParams()
  const [search] = useSearchParams()
  const navigate = useNavigate()
  const outingId = search.get('outingId') ?? ''
  const fromStart = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(outingId)
  const returnTo = fromStart ? P1.startCheck(outingId) : P1.course(courseId)
  const goBack = () => navigate(returnTo, { replace: true })
  const toast = useToast()
  const view = useCourseView(courseId)
  const { state, start, stop } = useBundleDownload(courseId)
  const loc = useGeolocationPermission()
  const noti = useNotificationPermission()
  const battery = useDeviceStore((s) => s.batteryExceptionConfirmed)
  const setBattery = useDeviceStore((s) => s.setBatteryExceptionConfirmed)
  const [openedAt] = useState(() => Date.now())

  useEffect(() => {
    void start('auto')
    return stop
  }, [start, stop])

  const { phase, loaded, total, message, upToDate, savedAt } = state
  const pct = phase === 'done' || phase === 'outdated' ? 100 : total > 0 ? Math.min(100, Math.round((loaded / total) * 100)) : 0
  const dataState: CheckState = phase === 'done' || phase === 'outdated' ? 'ok' : phase === 'checking' || phase === 'downloading' ? 'wait' : 'todo'
  const batteryState: CheckState = battery ? 'ok' : 'todo'
  const locState = permState(loc.state)
  const notiState = permState(noti.state)
  const staleControl = phase === 'done' && isCourseControlStale(view.stored?.data.control?.status_checked_at, openedAt)
  const retry = phase === 'stopped' || phase === 'failed' || phase === 'nospace' || phase === 'mismatch'

  const alert =
    phase === 'stopped' ? (
      <Banner tone="warn" icon="pause" title="받다가 멈췄어요" text="반쯤 받은 길 정보로는 걷기를 시작할 수 없어요. 이어 받아 주세요" />
    ) : phase === 'failed' ? (
      <Banner tone="warn" icon="alert" title="길 정보를 받지 못했어요" text={message ?? '와이파이가 잘 되는 곳에서 다시 받아 주세요'} />
    ) : phase === 'mismatch' ? (
      <Banner tone="warn" icon="alert" title="받은 길 정보가 맞지 않아요" text="이전에 받아 둔 길 정보는 그대로 두었어요. 잠시 뒤 다시 받아 주세요" />
    ) : phase === 'outdated' ? (
      <Banner tone="info" icon="refresh" title="길 정보를 새로 받아 주세요" text="새 길 정보가 나왔어요. 받아 두면 출입 통제 정보도 새로 확인해요" />
    ) : phase === 'nospace' ? (
      <Banner tone="warn" icon="alert" title="휴대폰 공간이 모자라요" text="안 쓰는 사진이나 앱을 지운 뒤 다시 받아 주세요" />
    ) : staleControl ? (
      <Banner tone="warn" icon="alert" title="출입 통제 정보를 확인한 지 오래됐어요" text="길 정보를 새로 받고 출발 전에 다시 확인해 주세요" />
    ) : phase === 'done' && dataState === 'ok' && batteryState === 'ok' && locState === 'ok' && notiState === 'ok' ? (
      <Banner tone="success" icon="checkCircle" title="준비가 다 됐어요" text="전파가 없어도 길과 쉼터를 볼 수 있어요" />
    ) : null

  const finish = () => {
    const left = [locState, notiState, batteryState].filter((s) => s !== 'ok').length
    goBack()
    toast(left > 0 ? '덜 된 칸은 출발 전에 한 번 더 봐 주세요' : upToDate ? '이미 최신 길 정보를 받아 두었어요' : '길 정보를 받아 뒀어요')
  }

  return (
    <Screen>
      <TopBar
        title="길 정보 받기"
        left={fromStart ? (
          <button type="button" className="tb-btn" onClick={goBack} aria-label="뒤로">
            <Icon name="back" />
            <span aria-hidden="true">뒤로</span>
          </button>
        ) : undefined}
      />
      <ScreenBody>
        <Headline title="산에서 전파가 약해도 길과 쉼터를 볼 수 있게 받아 둬요" text="와이파이에서 받으면 좋아요(5MB 이하)" />
        <div className="card mt-16">
          <div className="row-flex" style={{ justifyContent: 'space-between', alignItems: 'flex-end' }}>
            <div className="flex1">
              <div className="label">{view.name ?? '이 길'}</div>
              <div className="body-sm sub">{phaseLabel(phase, loaded, total, savedAt)}</div>
            </div>
            <div className="title-1 num" style={{ margin: 0 }}>
              {pct}%
            </div>
          </div>
          <Progress value={pct} label="길 정보 받기 진행" />
          <p className="body-sm sub" style={{ margin: '12px 0 0' }}>
            길 선 · 쉼터 · 화장실 위치 · 쉼터 사이 시간 · 해 지는 시각을 받아요
          </p>
        </div>
        {alert ? <div className="mt-12">{alert}</div> : null}
        <SectionTitle>휴대폰 준비</SectionTitle>
        <div className="list check-list">
          <Prep state={locState} name="위치 사용" help={HELP.loc} fix={{ label: '허용하러 가기', onClick: () => void loc.request() }} />
          <Prep state={notiState} name="알림 받기" help={HELP.noti} fix={{ label: '허용하러 가기', onClick: () => void noti.request() }} />
          <Prep
            state={batteryState}
            name="배터리 절약 예외"
            help={HELP.bat}
            fix={{
              label: '휴대폰 설정에서 바꿨어요',
              onClick: () => {
                setBattery(true)
                toast('휴대폰 설정에서 바꾸고 돌아왔어요')
              },
            }}
          />
          <Prep state={dataState} name="길 정보" help={HELP.data} />
        </div>
      </ScreenBody>
      <Cta>
        {phase === 'checking' || phase === 'downloading' ? (
          <Button kind="secondary" icon="pause" onClick={stop}>
            받기 멈추기
          </Button>
        ) : phase === 'outdated' || staleControl ? (
          <>
            <Button icon="download" onClick={() => void start(staleControl ? 'fresh' : 'resume')}>
              새로 받기
            </Button>
            {staleControl ? (
              <Button kind="secondary" onClick={goBack}>{fromStart ? '시작 확인으로 돌아가기' : '코스로 돌아가기'}</Button>
            ) : null}
          </>
        ) : retry ? (
          <>
            <Button icon="refresh" onClick={() => void start('resume')}>
              {phase === 'stopped' ? '이어 받기' : '다시 받기'}
            </Button>
            {phase === 'stopped' ? (
              <Button kind="secondary" onClick={() => void start('fresh')}>
                처음부터 받기
              </Button>
            ) : null}
          </>
        ) : (
          <Button onClick={finish} disabled={phase !== 'done'}>다 됐어요</Button>
        )}
      </Cta>
    </Screen>
  )
}

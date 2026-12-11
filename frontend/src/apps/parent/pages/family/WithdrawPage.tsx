import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Bullets, Button, Cta, Dialog, ErrorLine, Headline, Icon, Screen, ScreenBody, SectionTitle, TopBar } from '@/components/common'
import { useSubmitRightsRequest } from '@/hooks/useMember'
import { errorMessage } from '@/services/api'
import { useAuthStore, useDeviceStore } from '@/store'
import { P1 } from '../../paths'

/** 이 휴대폰에 받아 둔 길 정보 · 위치 대기열(IndexedDB) 지움 */
function deleteLocalDatabases(names: string[]) {
  return Promise.all(
    names.map(
      (name) =>
        new Promise<void>((resolve) => {
          const req = indexedDB.deleteDatabase(name)
          req.onsuccess = req.onerror = req.onblocked = () => resolve()
        }),
    ),
  )
}
const LOCAL_DATABASES = ['swieom-offline', 'swieom-walk']

/** 36 탈퇴하기. 한 번 더 묻고, 접수되면 이 휴대폰 안 값을 지우고 01 앱 소개로 */
export default function WithdrawPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const submit = useSubmitRightsRequest()
  const clearDevice = useDeviceStore((s) => s.clearDevice)
  const clearAuth = useAuthStore((s) => s.clearAuth)
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const leave = () => {
    setErr(null)
    setBusy(true)
    submit.mutate(
      { request_type: 'WITHDRAWAL' },
      {
        onSuccess: async () => {
          await deleteLocalDatabases(LOCAL_DATABASES)
          clearAuth()
          clearDevice()
          useDeviceStore.getState().setIntroSeen(false)
          qc.clear()
          navigate(P1.intro, { replace: true })
        },
        onError: (e) => {
          setBusy(false)
          setAsking(false)
          setErr(errorMessage(e, '탈퇴를 받지 못했어요. 다시 눌러 주세요'))
        },
      },
    )
  }

  return (
    <Screen>
      <TopBar title="탈퇴하기" />
      <ScreenBody>
        <Headline title="정말 그만두시겠어요?" text="탈퇴하면 아래처럼 돼요" />
        <SectionTitle>남는 것</SectionTitle>
        <div className="card">
          <Bullets items={["함께 쓴 후기 · 사진(쓴 사람은 '탈퇴한 분'으로 보여요)"]} icon="check" />
        </div>
        <SectionTitle>지우는 것</SectionTitle>
        <div className="card">
          <Bullets items={['내 위치 기록 · 내 정보', '이 휴대폰에 받아 둔 길 정보']} icon="trash" muted />
        </div>
        {err ? (
          <div className="mt-16">
            <ErrorLine>{err}</ErrorLine>
          </div>
        ) : null}
      </ScreenBody>
      <Cta>
        <Button onClick={() => navigate(-1)}>되돌아가기</Button>
        <Button kind="danger-text" style={{ boxShadow: 'inset 0 0 0 1.5px var(--danger)' }} onClick={() => setAsking(true)}>
          탈퇴할게요
        </Button>
      </Cta>
      {asking && !busy ? (
        <Dialog onClose={() => setAsking(false)} labelledBy="leave-title">
          <h2 id="leave-title">한 번 더 여쭤봐요. 탈퇴할까요?</h2>
          <p>내 위치 기록과 내 정보가 지워지고, 되살릴 수 없어요</p>
          <div className="stack">
            <Button kind="danger" onClick={leave}>
              탈퇴하기
            </Button>
            <Button kind="secondary" onClick={() => setAsking(false)}>
              아니요
            </Button>
          </div>
        </Dialog>
      ) : null}
      {busy ? (
        <Dialog onClose={() => undefined} labelledBy="leave-busy">
          <div className="center">
            <span className="ibox lg" style={{ margin: '0 auto 14px' }}>
              <Icon name="clock" />
            </span>
          </div>
          <h2 className="center" id="leave-busy" role="status">
            탈퇴하는 중이에요
          </h2>
          <p className="center" style={{ marginBottom: 4 }}>
            잠시만 기다려 주세요
          </p>
        </Dialog>
      ) : null}
    </Screen>
  )
}

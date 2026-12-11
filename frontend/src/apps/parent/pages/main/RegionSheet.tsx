import { useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { Button, Choice, Choices, ErrorLine, Sheet } from '@/components/common'
import { useLatestConfigBundle } from '@/hooks/useBundles'
import { useUpdateRegion } from '@/hooks/useMember'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import { P1 } from '../../paths'

/** 08 지역 고르기(메인 위 아래 창). 위치 권한을 묻지 않음. 목록은 설정 묶음(regions) */
export default function RegionSheet() {
  const navigate = useNavigate()
  const toast = useToast()
  const { regionCode } = useOutletContext<{ regionCode: string | null }>()
  const config = useLatestConfigBundle()
  const update = useUpdateRegion()
  const [pick, setPick] = useState<string | null>(regionCode)
  const [err, setErr] = useState<string | null>(null)
  const close = () => navigate(P1.main, { replace: true })

  const regions = config.data?.regions ?? []
  const save = () => {
    const chosen = regions.find((r) => r.region_code === pick)
    if (!chosen) {
      setErr('지역을 하나 골라 주세요')
      return
    }
    update.mutate(chosen.region_code, {
      onSuccess: () => {
        close()
        toast(`${chosen.label} 길을 골라 드릴게요`)
      },
      onError: (e) => setErr(errorMessage(e)),
    })
  }

  return (
    <Sheet onClose={close} labelledBy="region-title">
      <h2 id="region-title">어느 쪽에서 걸을까요?</h2>
      <p className="sheet-text">고른 지역은 다음에도 그대로 써요</p>
      {config.isPending ? (
        <p className="body sub" role="status">
          지역 목록을 불러오고 있어요
        </p>
      ) : config.isError ? (
        <ErrorLine>{errorMessage(config.error, '지역 목록을 불러오지 못했어요. 잠시 뒤 다시 해 주세요')}</ErrorLine>
      ) : (
        <Choices label="지역">
          {regions.map((r) => (
            <Choice key={r.region_code} title={r.label} checked={pick === r.region_code} onToggle={() => setPick(r.region_code)} />
          ))}
        </Choices>
      )}
      {err ? (
        <div className="mt-12">
          <ErrorLine>{err}</ErrorLine>
        </div>
      ) : null}
      <div className="mt-24 stack">
        <Button onClick={save} loading={update.isPending} disabled={!regions.length}>
          이 지역으로
        </Button>
        <Button kind="ghost" onClick={close}>
          닫기
        </Button>
      </div>
    </Sheet>
  )
}

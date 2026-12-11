import { useCallback, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useBundleManifest, useCourseBundle } from '@/hooks/useBundles'
import { useStartOuting } from '@/hooks/useOutingStart'
import { errorMessage } from '@/services/api'
import { getBundleManifest } from '@/services/api/course'
import { useAuthStore } from '@/store'
import { personIdFromToken } from '../../format'
import { P1 } from '../../paths'

/**
 * 11 [함께 걷기 시작]. 두 분이 거의 같이 눌러도 서버가 나들이 하나로 합침(JOINED_EXISTING).
 * 특보 날이면 서버가 한 번 더 물음(WEATHER_WARNING_CONFIRM_REQUIRED) → [그래도 시작]은 같은 요청 번호로 다시 보냄
 */
export function useStartTogether(courseId: string) {
  const navigate = useNavigate()
  const start = useStartOuting()
  const stored = useCourseBundle(courseId)
  const manifest = useBundleManifest()
  const accessToken = useAuthStore((s) => s.accessToken)
  const requestId = useRef<string>(crypto.randomUUID())
  const [warning, setWarning] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = useCallback(
    async (acknowledged: boolean) => {
      setError(null)
      const pacesetter = personIdFromToken(accessToken)
      if (!pacesetter) {
        setError('함께 걷기를 시작할 정보를 확인하지 못했어요. 앱을 다시 열어 간편 핀을 넣어 주세요')
        return
      }
      let version = stored.data?.version ?? manifest.data?.courses.find((c) => c.course_id === courseId)?.version
      if (version == null) {
        try {
          version = (await getBundleManifest()).courses.find((c) => c.course_id === courseId)?.version
        } catch (e) {
          setError(errorMessage(e))
          return
        }
      }
      if (version == null) {
        setError('이 길의 길 정보가 아직 없어요. 잠시 뒤 다시 해 주세요')
        return
      }
      start.mutate(
        {
          course_id: courseId,
          bundle_version: version,
          start_request_id: requestId.current,
          pacesetter_person_id: pacesetter,
          weather_warning_acknowledged: acknowledged,
        },
        {
          onSuccess: (res) => {
            if (res.result === 'WEATHER_WARNING_CONFIRM_REQUIRED') {
              setWarning(res.message)
              return
            }
            setWarning(null)
            if (!res.outing_id) {
              setError(res.message)
              return
            }
            requestId.current = crypto.randomUUID()
            // 이미 배우자가 시작한 나들이에 합쳐지면 바로 위치 동의로
            navigate(res.result === 'JOINED_EXISTING' ? P1.locationConsent(res.outing_id) : P1.waiting(res.outing_id))
          },
          onError: (e) => setError(errorMessage(e)),
        },
      )
    },
    [accessToken, stored.data, manifest.data, courseId, start, navigate],
  )

  return {
    start: () => run(false),
    startAnyway: () => run(true),
    dismissWarning: () => setWarning(null),
    warning,
    error,
    pending: start.isPending,
  }
}

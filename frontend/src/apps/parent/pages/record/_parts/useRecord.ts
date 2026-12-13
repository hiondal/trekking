/** 27 ~ 33 이 함께 쓰는 조회 훅 */
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useDisconnectableDevices, useMyInfo } from '@/hooks/useMember'
import {
  getMemoryDetail,
  getMemorySummary,
  getOutingResult,
  getPointHistory,
  getUnseenLocationNotices,
  isRecordPending,
  type OutingResultResponse,
  type PointHistoryItem,
  type RecordPendingResponse,
} from '@/services/api/outing'
import { useDeviceStore } from '@/store'

export const recordKeys = {
  result: (id: string) => ['outing', id, 'result'] as const,
  memory: (id: string) => ['memory', id] as const,
  summary: ['memory', 'summary'] as const,
  points: ['points', 'history'] as const,
  outingPoints: (id: string) => ['points', 'history', 'outing', id] as const,
  notices: ['outing', 'location-notices'] as const,
}

/** 한 번에 받는 포인트 이력 줄 수(33 '최근 몇 줄 + 더 보기') */
export const POINT_PAGE_SIZE = 5

/** 202를 받은 뒤 점차 늘리는 조회 간격의 상한 */
const PENDING_MAX_DELAY_MS = 30_000
/** 다시 조회 최대 횟수(상한 간격으로 약 2시간 — 서버가 약 70분 안에 자동 중단으로 닫음) */
const PENDING_MAX_POLLS = 240

/** n번째 다시 조회 간격: 서버가 알려 준 시간에서 시작해 1.5배씩 늘리고 30초에서 멈춤 */
function pendingDelayMs(retryAfterSeconds: number, polls: number): number {
  const base = Math.max(1, retryAfterSeconds) * 1000
  return Math.min(PENDING_MAX_DELAY_MS, Math.round(base * 1.5 ** Math.max(0, polls - 1)))
}

/**
 * 27 결과: 200이면 data, 202(기록 저장 중 · 배우자가 아직 걷는 중)면 pending에 서버 안내 문장을 담고
 * 알려 준 시간 뒤부터 점점 간격을 늘려 다시 조회(화면이 뒤로 가면 멈춤). 두 분 모두 마쳐 200이 오면 멈춤
 */
export function useOutingResult(outingId: string) {
  const q = useQuery<OutingResultResponse | RecordPendingResponse>({
    queryKey: recordKeys.result(outingId),
    queryFn: () => getOutingResult(outingId),
    enabled: !!outingId,
    staleTime: 0,
    refetchInterval: (query) => {
      const d = query.state.data
      if (!d || !isRecordPending(d)) return false
      const polls = query.state.dataUpdateCount
      return polls > PENDING_MAX_POLLS ? false : pendingDelayMs(d.retry_after_seconds, polls)
    },
  })
  const d = q.data
  const pending = d && isRecordPending(d) ? d : null
  const data = d && !isRecordPending(d) ? d : undefined
  return { data, pending, isFetching: q.isFetching, isError: q.isError, refetch: q.refetch }
}

export function useMemoryDetail(outingId: string, enabled = true) {
  return useQuery({
    queryKey: recordKeys.memory(outingId),
    queryFn: () => getMemoryDetail(outingId),
    enabled: !!outingId && enabled,
    retry: false,
  })
}

export function useMemorySummary() {
  return useQuery({ queryKey: recordKeys.summary, queryFn: () => getMemorySummary() })
}

export function usePointHistory(size = POINT_PAGE_SIZE) {
  return useInfiniteQuery({
    queryKey: [...recordKeys.points, size],
    queryFn: ({ pageParam }) => getPointHistory({ page: pageParam, size }),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.has_next ? last.page + 1 : undefined),
  })
}

/** 이 나들이에서 받은 포인트. 적립 요청을 방금 보내 남은 사유가 있으면 최대 세 번 더 확인 */
export function useOutingPointHistory(outingId: string, expected: PointHistoryItem['reason'][]) {
  return useQuery({
    queryKey: recordKeys.outingPoints(outingId),
    queryFn: async ({ signal }) => {
      let current = await getPointHistory({ outing_id: outingId, page: 0 }, signal)
      const items = [...current.items]
      while (current.has_next) {
        current = await getPointHistory({ outing_id: outingId, page: current.page + 1 }, signal)
        items.push(...current.items)
      }
      return items
    },
    enabled: !!outingId,
    staleTime: 0,
    refetchInterval: ({ state }) => {
      const items = state.data
      return items && state.dataUpdateCount < 4 && expected.some((reason) => !items.some((item) => item.reason === reason))
        ? 3000
        : false
    },
  })
}

export function useLocationNotices() {
  return useQuery({ queryKey: recordKeys.notices, queryFn: getUnseenLocationNotices })
}

/**
 * 배우자 호칭: 연결된 휴대폰 목록에서 내 호칭이 아닌 쪽. 알 수 없으면 '배우자'
 * (이름 · 전화번호는 화면에 쓰지 않음)
 */
export function usePartnerTitle(): string {
  const mineStored = useDeviceStore((s) => s.appellation)
  const info = useMyInfo()
  const devices = useDisconnectableDevices()
  const mine = info.data?.appellation ?? mineStored
  const other = devices.data?.devices.find((d) => d.owner_appellation !== mine)?.owner_appellation
  return other ?? '배우자'
}

export function useMyTitle(): string | null {
  const mineStored = useDeviceStore((s) => s.appellation)
  const info = useMyInfo()
  return info.data?.appellation ?? mineStored
}

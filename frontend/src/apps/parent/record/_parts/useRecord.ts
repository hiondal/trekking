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
} from '@/services/api/outing'
import { useDeviceStore } from '@/store'

export const recordKeys = {
  result: (id: string) => ['outing', id, 'result'] as const,
  memory: (id: string) => ['memory', id] as const,
  summary: ['memory', 'summary'] as const,
  points: ['points', 'history'] as const,
  notices: ['outing', 'location-notices'] as const,
}

/** 한 번에 받는 포인트 이력 줄 수(33 '최근 몇 줄 + 더 보기') */
export const POINT_PAGE_SIZE = 5

class RecordSaving extends Error {
  constructor(readonly retryAfterSeconds: number) {
    super('SAVING')
  }
}

/** 27 결과: 202(기록 저장 중)면 알려 준 시간 뒤 다시 조회 */
export function useOutingResult(outingId: string) {
  return useQuery<OutingResultResponse>({
    queryKey: recordKeys.result(outingId),
    queryFn: async () => {
      const r = await getOutingResult(outingId)
      if (isRecordPending(r)) throw new RecordSaving(r.retry_after_seconds)
      return r
    },
    enabled: !!outingId,
    retry: (count, err) => err instanceof RecordSaving && count < 10,
    retryDelay: (_n, err) => (err instanceof RecordSaving ? err.retryAfterSeconds * 1000 : 2000),
  })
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

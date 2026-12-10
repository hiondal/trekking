/**
 * 함께 걷기 시작 묶음(16 · 17 · 19)과 메인(07)이 쓰는 나들이 조회 훅.
 * API 함수는 데브-프론트 B의 services/api/outing.ts(operationId 이름)를 씀
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  getMemorySummary,
  getOuting,
  getPendingInvitations,
  listOutingNotifications,
  markOutingReady,
  startOuting,
  type OutingReadyRequest,
  type OutingStartRequest,
} from '@/services/api/outing'

export const outingStartKeys = {
  invitations: ['outing', 'invitations'] as const,
  outing: (outingId: string) => ['outing', 'status', outingId] as const,
  notifications: (outingId: string) => ['outing', 'notifications', outingId] as const,
  memorySummary: ['outing', 'memory-summary'] as const,
}

export function usePendingInvitations(enabled = true) {
  return useQuery({ queryKey: outingStartKeys.invitations, queryFn: getPendingInvitations, enabled })
}

export function useMemorySummary(enabled = true) {
  return useQuery({ queryKey: outingStartKeys.memorySummary, queryFn: () => getMemorySummary(), enabled })
}

/** 나들이 상태. pollMs를 주면 화면이 켜진 동안 그 간격으로 다시 읽음(웹 푸시 대체) */
export function useOuting(outingId: string | undefined, pollMs?: number | false) {
  return useQuery({
    queryKey: outingStartKeys.outing(outingId ?? ''),
    queryFn: () => getOuting(outingId ?? ''),
    enabled: !!outingId,
    refetchInterval: pollMs || false,
  })
}

/** 나에게 온 나들이 알림(웹 푸시 대체). 다음 조회 간격은 서버 poll_interval_seconds를 따름 */
export function useOutingNotifications(outingId: string | undefined) {
  return useQuery({
    queryKey: outingStartKeys.notifications(outingId ?? ''),
    queryFn: () => listOutingNotifications(outingId ?? ''),
    enabled: !!outingId,
    refetchInterval: (q) => (q.state.data?.poll_interval_seconds ? q.state.data.poll_interval_seconds * 1000 : false),
  })
}

export function useStartOuting() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: OutingStartRequest) => startOuting(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: outingStartKeys.invitations }),
  })
}

export function useMarkOutingReady(outingId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: OutingReadyRequest) => markOutingReady(outingId, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: outingStartKeys.outing(outingId) }),
  })
}

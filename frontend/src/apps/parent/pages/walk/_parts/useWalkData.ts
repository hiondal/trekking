/**
 * 걷는 화면(20 ~ 26)이 함께 쓰는 값: 나들이 상태 · 코스 묶음 · 설정 묶음 · 계산 모델 · 지금 내 자리.
 * 묶음은 데브-프론트 A 의 useBundles(휴대폰 안 저장본)를 씀 → 전파 없이도 계산됨
 */
import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useConfigBundle, useCourseBundle } from '@/hooks/useBundles'
import { getOuting } from '@/services/api/outing'
import { distanceM, locateOnRoute, type RoutePosition } from './geo'
import { buildRouteModel, nextShelter, minutesToShelter, type PlacedShelter, type RouteModel, type WalkPolicy } from './routeModel'
import { useWalkStore, type Fix } from './walkStore'

export const outingKey = (id: string) => ['outing', id] as const

export function useOutingStatus(outingId: string) {
  return useQuery({
    queryKey: outingKey(outingId),
    queryFn: () => getOuting(outingId),
    enabled: !!outingId,
    staleTime: 30_000,
  })
}

export interface WalkData {
  courseId: string | null
  courseName: string | null
  model: RouteModel | null
  policy: WalkPolicy | null
  fix: Fix | null
  me: RoutePosition | null
  next: PlacedShelter | null
  nextMinutes: number | null
  /** 다음 쉴곳까지 거리(m) */
  nextDistanceM: number | null
  /** 묶음이 아직 휴대폰에 없음(내려받기 필요) */
  bundleMissing: boolean
  loading: boolean
}

export function useWalkData(outingId: string): WalkData {
  const outing = useOutingStatus(outingId)
  const courseId = outing.data?.course_id ?? null
  const course = useCourseBundle(courseId ?? undefined)
  const config = useConfigBundle()
  const fix = useWalkStore((s) => s.fix)
  const policy = config.data?.data.walk_policy ?? null
  const bundle = course.data?.data ?? null

  const model = useMemo(() => (bundle ? buildRouteModel(bundle, policy) : null), [bundle, policy])
  const me = useMemo(() => (model && fix ? locateOnRoute(model.route, fix) : null), [model, fix])
  const passRadius = policy?.arrival_radius_m ?? 0
  const next = useMemo(() => (model && me ? nextShelter(model, me, passRadius) : null), [model, me, passRadius])
  const nextMinutes = model && me && next ? Math.max(0, Math.round(minutesToShelter(model, me, next))) : null

  return {
    courseId,
    courseName: outing.data?.course_name ?? bundle?.course_name ?? null,
    model,
    policy,
    fix,
    me,
    next,
    nextMinutes,
    nextDistanceM: fix && next ? distanceM(fix, next.shelter.location ?? next.pos.point) : null,
    bundleMissing: !!courseId && !course.isLoading && !bundle,
    loading: outing.isLoading || course.isLoading,
  }
}

import { useMemo } from 'react'
import { decodePolyline, type GeoPoint, type MapMarker } from '@/components/common'
import { SHELTER_META } from '@/components/common/shelterMeta'
import { useCourseBundle } from '@/hooks/useBundles'
import { useCourseDetail } from '@/hooks/useCourse'
import type { ShelterItem } from '@/services/api/course'

/**
 * 코스 화면(11 · 12 · 13 · 19) 공통: 서버 상세를 먼저 쓰고, 전파가 없어 못 받으면 휴대폰에 받아 둔 묶음으로 그림
 */
export function useCourseView(courseId: string | undefined) {
  const detail = useCourseDetail(courseId)
  const bundle = useCourseBundle(courseId)
  const b = bundle.data?.data ?? null

  const shelters: ShelterItem[] = useMemo(() => {
    const list = detail.data?.shelters ?? b?.shelters ?? []
    return [...list].sort((x, y) => x.order - y.order)
  }, [detail.data, b])

  const route: GeoPoint[] = useMemo(() => {
    if (b?.route_points?.length) return b.route_points
    if (detail.data?.route_polyline) return decodePolyline(detail.data.route_polyline)
    return []
  }, [detail.data, b])

  const markers: MapMarker[] = useMemo(() => {
    const ms: MapMarker[] = []
    if (route.length > 1) {
      ms.push({ type: 'start', point: route[0] })
      ms.push({ type: 'end', point: route[route.length - 1] })
    }
    shelters.forEach((s, i) =>
      ms.push({ type: SHELTER_META[s.shelter_type].marker, point: s.location ?? null, at: (i + 1) / (shelters.length + 1) }),
    )
    return ms
  }, [route, shelters])

  const name = detail.data?.course_name ?? b?.course_name ?? null
  const control = detail.data?.control_notice ?? b?.control ?? null
  const attributions = detail.data?.attributions ?? b?.attributions ?? []
  /** 서버 상세도 묶음도 없을 때만 '불러오지 못함' */
  const unavailable = detail.isError && !b && !bundle.isPending
  const loading = detail.isPending && (bundle.isPending || !b)

  return { detail, bundle, stored: bundle.data ?? null, shelters, route, markers, name, control, attributions, unavailable, loading }
}

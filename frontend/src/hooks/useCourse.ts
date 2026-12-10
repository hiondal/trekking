import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  getCourseDetail,
  getMainRecommendations,
  getSavedCourses,
  recordPassInterest,
  reportShelter,
  saveCourse,
  type ShelterReportRequest,
} from '@/services/api/course'

export const courseKeys = {
  recommendations: ['course', 'recommendations'] as const,
  saved: ['course', 'saved'] as const,
  detail: (courseId: string) => ['course', 'detail', courseId] as const,
}

/** 07 메인 추천 카드(3초 기한, 재시도 없음 → 화면이 기본 추천 안내) */
export function useMainRecommendations(enabled = true) {
  return useQuery({ queryKey: courseKeys.recommendations, queryFn: getMainRecommendations, enabled, retry: false })
}

export function useSavedCourses(enabled = true) {
  return useQuery({ queryKey: courseKeys.saved, queryFn: getSavedCourses, enabled })
}

export function useCourseDetail(courseId: string | undefined) {
  return useQuery({
    queryKey: courseKeys.detail(courseId ?? ''),
    queryFn: () => getCourseDetail(courseId ?? ''),
    enabled: !!courseId,
  })
}

export function useSaveCourse(courseId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (plannedDate: string | null) => saveCourse(courseId, plannedDate),
    onSuccess: () => qc.invalidateQueries({ queryKey: courseKeys.saved }),
  })
}

/** 13 [잠겼어요] · [없어졌어요]. 같은 report_id로 다시 보내도 한 번만 셈(멱등) */
export function useReportShelter(courseId: string, shelterId: string) {
  return useMutation({
    mutationFn: (body: ShelterReportRequest) => reportShelter(courseId, shelterId, body),
    retry: 2,
  })
}

export function usePassInterest() {
  return useMutation({ mutationFn: (featureCode: string) => recordPassInterest(featureCode) })
}

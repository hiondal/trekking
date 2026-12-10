import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  adminService,
  type AdminLocationRequest,
  type ControlCheckRequest,
  type CourseRegistrationRequest,
  type PhotoUploadKey,
  type RightsResolutionRequest,
  type ShelterRecheckRequest,
} from '@/services/api/admin'

const KEYS = {
  rights: ['admin', 'rights'] as const,
  control: ['admin', 'control'] as const,
  recheck: ['admin', 'recheck'] as const,
  config: ['admin', 'config'] as const,
}
const NOW = { networkMode: 'always' as const }

export function useLogin() {
  return useMutation({ ...NOW, mutationFn: (v: { id: string; code: string }) => adminService.loginOperatorLocal(v.id, v.code) })
}
export function useRightsRequests() {
  return useQuery({ queryKey: KEYS.rights, queryFn: () => adminService.listRightsRequests('RECEIVED'), retry: false, staleTime: 0 })
}
export function useResolveRights() {
  const qc = useQueryClient()
  return useMutation({
    ...NOW,
    mutationFn: (v: { id: string; body: RightsResolutionRequest }) => adminService.resolveRightsRequest(v.id, v.body),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEYS.rights }),
  })
}
export function useLocationRequest() {
  return useMutation({ ...NOW, mutationFn: (b: AdminLocationRequest) => adminService.processAdminLocationRequest(b) })
}
export function useRegionOptions() {
  return useQuery({ queryKey: KEYS.config, queryFn: adminService.getConfigBundle, staleTime: 1000 * 60 * 60 })
}
export function usePhotoUpload() {
  return useMutation({
    ...NOW,
    /** 올리기 열쇠를 받아 사진을 저장소에 올리고, 파일 순서대로 사진 키를 돌려줌 */
    mutationFn: async (files: File[]): Promise<string[]> => {
      const keysByFile = new Map<File, PhotoUploadKey>()
      for (const type of ['image/jpeg', 'image/png'] as const) {
        const group = files.filter((f) => f.type === type)
        if (!group.length) continue
        const res = await adminService.issuePhotoUploadKeys(group.length, type)
        group.forEach((f, i) => keysByFile.set(f, res.keys[i]))
      }
      for (const [file, key] of keysByFile) await adminService.uploadPhoto(key, file)
      return files.map((f) => keysByFile.get(f)?.photo_key ?? '')
    },
  })
}
export function useRegisterCourse() {
  return useMutation({ ...NOW, mutationFn: (v: { gpx: File; payload: CourseRegistrationRequest }) => adminService.registerCourse(v.gpx, v.payload) })
}
export function useControlOverview() {
  return useQuery({ queryKey: KEYS.control, queryFn: adminService.getControlStatusOverview, retry: false, staleTime: 0 })
}
export function useRegisterControlCheck() {
  const qc = useQueryClient()
  return useMutation({
    ...NOW,
    mutationFn: (v: { courseId: string; body: ControlCheckRequest }) => adminService.registerControlCheck(v.courseId, v.body),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEYS.control }),
  })
}
export function useShelterRecheckList() {
  return useQuery({ queryKey: KEYS.recheck, queryFn: adminService.getShelterRecheckList, retry: false, staleTime: 0 })
}
export function useRegisterShelterRecheck() {
  const qc = useQueryClient()
  return useMutation({
    ...NOW,
    mutationFn: (v: { shelterId: string; body: ShelterRecheckRequest }) => adminService.registerShelterRecheck(v.shelterId, v.body),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEYS.recheck }),
  })
}

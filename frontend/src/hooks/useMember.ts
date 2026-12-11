import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  connectFirstDevice,
  disconnectDevice,
  getConsentForm,
  getCurrentConsentDocument,
  getMyInfo,
  getVisibilitySettings,
  listDisconnectableDevices,
  listMyConnectionRequests,
  loginWithPin,
  respondConnectionRequest,
  setupPin,
  submitConsent,
  submitRightsRequest,
  updateCoupleRegion,
  updateVisibilitySetting,
  type ConsentSubmitRequest,
  type FirstConnectionRequest,
  type RightsRequestSubmitRequest,
  type VisibilitySettingUpdateRequest,
  type VisibilitySettingsResponse,
} from '@/services/api/member'
import { useAuthStore, useDeviceStore } from '@/store'

export const memberKeys = {
  consentForm: ['member', 'consent-form'] as const,
  connectionRequests: ['member', 'connection-requests'] as const,
  visibility: ['member', 'visibility'] as const,
  myInfo: ['member', 'my-info'] as const,
  devices: ['member', 'devices'] as const,
}

/* ───────── 첫 연결 · 간편 핀 ───────── */

/** 02 시작번호 연결. 성공하면 기기 번호 · 연결 단계 토큰을 둠 */
export function useConnectFirstDevice() {
  const setDevice = useDeviceStore((s) => s.setDevice)
  const setRefreshToken = useDeviceStore((s) => s.setRefreshToken)
  const setSetupToken = useAuthStore((s) => s.setSetupToken)
  return useMutation({
    mutationFn: (body: FirstConnectionRequest) => connectFirstDevice(body),
    onSuccess: (res) => {
      setDevice(res.device_id)
      setRefreshToken(null)
      setSetupToken(res.setup_token)
    },
  })
}

/** 05 간편 핀 설정 → 첫 로그인 완료(토큰 2종) */
export function useSetupPin() {
  const setAuth = useAuthStore((s) => s.setAuth)
  const setSetupToken = useAuthStore((s) => s.setSetupToken)
  const setRefreshToken = useDeviceStore((s) => s.setRefreshToken)
  const setIntroSeen = useDeviceStore((s) => s.setIntroSeen)
  return useMutation({
    mutationFn: (pin: string) => setupPin(pin),
    onSuccess: (res) => {
      setAuth('parent', res.access_token)
      setRefreshToken(res.refresh_token)
      setSetupToken(null)
      setIntroSeen(true)
    },
  })
}

/** 06 간편 핀 로그인 */
export function useLoginWithPin() {
  const setAuth = useAuthStore((s) => s.setAuth)
  const setRefreshToken = useDeviceStore((s) => s.setRefreshToken)
  return useMutation({
    mutationFn: ({ deviceId, pin }: { deviceId: string; pin: string }) => loginWithPin(deviceId, pin),
    onSuccess: (res) => {
      setAuth('parent', res.access_token)
      setRefreshToken(res.refresh_token)
    },
  })
}

/* ───────── 동의 ───────── */

export function useConsentForm(enabled = true) {
  return useQuery({ queryKey: memberKeys.consentForm, queryFn: getConsentForm, enabled, staleTime: Infinity })
}

export function useLocationConsentDocument(enabled = true) {
  return useQuery({ queryKey: ['member', 'consent-document', 'LOCATION'], queryFn: () => getCurrentConsentDocument('LOCATION'), enabled, staleTime: Infinity })
}

/** 개인정보 처리방침(개인정보 동의 문서 현재 판). 위치 동의 화면의 '개인정보 처리방침' 링크용 */
export function usePersonalConsentDocument(enabled = true) {
  return useQuery({ queryKey: ['member', 'consent-document', 'PERSONAL_INFO'], queryFn: () => getCurrentConsentDocument('PERSONAL_INFO'), enabled, staleTime: Infinity })
}

export function useSubmitConsent() {
  return useMutation({ mutationFn: (body: ConsentSubmitRequest) => submitConsent(body) })
}

/* ───────── 자녀 연결 · 공개 범위 ───────── */

export function useConnectionRequests(enabled = true) {
  return useQuery({ queryKey: memberKeys.connectionRequests, queryFn: listMyConnectionRequests, enabled })
}

export function useRespondConnection() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ requestId, accept }: { requestId: string; accept: boolean }) => respondConnectionRequest(requestId, accept),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: memberKeys.connectionRequests })
      qc.invalidateQueries({ queryKey: memberKeys.visibility })
    },
  })
}

export function useVisibilitySettings() {
  return useQuery({ queryKey: memberKeys.visibility, queryFn: getVisibilitySettings })
}

/** 10 스위치: 바로 화면에 반영(낙관적), 실패하면 되돌림 */
export function useUpdateVisibility() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: VisibilitySettingUpdateRequest) => updateVisibilitySetting(body),
    onMutate: async (body) => {
      await qc.cancelQueries({ queryKey: memberKeys.visibility })
      const prev = qc.getQueryData<VisibilitySettingsResponse>(memberKeys.visibility)
      if (prev) {
        qc.setQueryData<VisibilitySettingsResponse>(memberKeys.visibility, {
          ...prev,
          children: prev.children.map((c) =>
            c.child_id !== body.child_id
              ? c
              : { ...c, items: c.items.map((it) => (it.item === body.item ? { ...it, enabled: body.enabled } : it)) },
          ),
        })
      }
      return { prev }
    },
    onError: (_e, _b, ctx) => {
      if (ctx?.prev) qc.setQueryData(memberKeys.visibility, ctx.prev)
    },
  })
}

/* ───────── 지역 · 내 정보 · 기기 ───────── */

export function useUpdateRegion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (regionCode: string) => updateCoupleRegion(regionCode),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['course', 'recommendations'] })
      qc.invalidateQueries({ queryKey: ['course', 'saved'] })
    },
  })
}

export function useMyInfo() {
  return useQuery({ queryKey: memberKeys.myInfo, queryFn: getMyInfo })
}

export function useSubmitRightsRequest() {
  return useMutation({ mutationFn: (body: RightsRequestSubmitRequest) => submitRightsRequest(body) })
}

export function useDisconnectableDevices() {
  return useQuery({ queryKey: memberKeys.devices, queryFn: listDisconnectableDevices })
}

export function useDisconnectDevice() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (deviceId: string) => disconnectDevice(deviceId),
    onSuccess: () => qc.invalidateQueries({ queryKey: memberKeys.devices }),
  })
}

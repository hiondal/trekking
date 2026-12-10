import { useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import {
  childService,
  setChildLinkKey,
  type ChildConnectionRequest,
  type CheerSendRequest,
  type CoupleProfileRequest,
  type ParentRegistrationRequest,
} from '@/services/api/child'

const KEYS = {
  config: ['child', 'config-bundle'] as const,
  nickname: ['child', 'nickname'] as const,
  startStatus: ['child', 'start-status'] as const,
  linkView: ['child', 'link-view'] as const,
  results: ['child', 'connection-results'] as const,
  devices: ['child', 'devices'] as const,
}

/** 설정 묶음(지역 목록 · 응원 문구). 자주 안 바뀌어 오래 보관 */
export function useConfigBundle() {
  return useQuery({ queryKey: KEYS.config, queryFn: childService.getConfigBundle, staleTime: 1000 * 60 * 60 })
}

export function useNicknameSuggestion() {
  return useQuery({
    queryKey: KEYS.nickname,
    queryFn: childService.suggestCoupleNickname,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  })
}

export function useStartMessageStatus() {
  return useQuery({ queryKey: KEYS.startStatus, queryFn: childService.getStartMessageStatus, retry: false })
}

export function useChildLinkView() {
  return useQuery({ queryKey: KEYS.linkView, queryFn: childService.openChildLink, retry: false, staleTime: 0 })
}

export function useChildConnectionResults() {
  return useQuery({ queryKey: KEYS.results, queryFn: childService.getChildConnectionResults, retry: false, staleTime: 0 })
}

export function useDisconnectableDevices() {
  return useQuery({ queryKey: KEYS.devices, queryFn: childService.listDisconnectableDevices, retry: false, staleTime: 0 })
}

// 산속에서 전파가 끊겨도 '보내기'가 말없이 멈추지 않게, 보낼 수 없으면 바로 오류를 받음(networkMode always)
const NOW = { networkMode: 'always' as const }

export function useRegisterParents() {
  return useMutation({ ...NOW, mutationFn: (b: ParentRegistrationRequest) => childService.registerParentNumbers(b) })
}
export function useResendVerification() {
  return useMutation({ ...NOW, mutationFn: (phone: string) => childService.resendVerificationCode(phone) })
}
export function useConfirmVerification() {
  return useMutation({ ...NOW, mutationFn: (v: { phone: string; code: string }) => childService.confirmVerificationCode(v.phone, v.code) })
}
export function usePrepareProfile() {
  return useMutation({ ...NOW, mutationFn: (b: CoupleProfileRequest) => childService.prepareCoupleProfile(b) })
}
export function useResendStartMessage() {
  const qc = useQueryClient()
  return useMutation({
    ...NOW,
    mutationFn: (phone: string) => childService.resendStartMessage(phone),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEYS.startStatus }),
  })
}
export function useRequestConnection() {
  const qc = useQueryClient()
  return useMutation({
    ...NOW,
    mutationFn: (b: ChildConnectionRequest) => childService.requestChildConnection(b),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: KEYS.linkView })
      void qc.invalidateQueries({ queryKey: KEYS.results })
    },
  })
}
export function useReissueLink() {
  return useMutation({ ...NOW, mutationFn: (phone: string) => childService.reissueChildLink(phone) })
}
export function useVerifyDevice() {
  return useMutation({ ...NOW, mutationFn: (code: string) => childService.verifyChildDevice(code) })
}
/** 확인번호 다시 받기: 링크 화면 열기를 다시 부르면 서버가 자녀 번호로 새 확인번호를 보냄 */
export function useRequestDeviceCode() {
  return useMutation({ ...NOW, mutationFn: () => childService.openChildLink() })
}
export function useDisconnectDevice() {
  const qc = useQueryClient()
  return useMutation({
    ...NOW,
    mutationFn: (deviceId: string) => childService.disconnectDevice(deviceId),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEYS.devices }),
  })
}
export function useSendCheer() {
  return useMutation({ ...NOW, mutationFn: (b: CheerSendRequest) => childService.sendChildCheer(b) })
}

/**
 * 링크 열쇠 문제 처리.
 * 만료 · 열쇠 없음 → 48(새 링크 받기), 처음 연 휴대폰과 다름 → 49(내 번호 확인)
 */
export function useLinkErrorRedirect(error: unknown, from: string) {
  const navigate = useNavigate()
  useEffect(() => {
    if (!error) return
    const f = toApiFailure(error)
    if (f.status !== 401) return
    if (f.code === 'CHILD_DEVICE_VERIFICATION_REQUIRED') {
      navigate('/c/49', { replace: true, state: { from } })
    } else {
      setChildLinkKey(null)
      navigate('/c/48', { replace: true })
    }
  }, [error, from, navigate])
}

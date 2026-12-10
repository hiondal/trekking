import axios, { type AxiosInstance } from 'axios'
import { getRuntimeConfig } from '@/config/runtime'
import type { components as Member } from '@/types/generated/member'
import type { components as Course } from '@/types/generated/course'
import type { components as Outing } from '@/types/generated/outing'
import { API_CONFIG, getServiceBaseUrl } from './config'

/**
 * 자녀 문자 링크 화면 전용 창구.
 * 자녀 링크 열쇠(72시간)는 문자 속 주소로 오고, 이 모듈이 탭 저장소(sessionStorage)에만 보관함.
 * 휴대폰 번호 · 응답 내용은 저장하지 않음.
 */
type M = Member['schemas']
export type ParentRegistrationRequest = M['ParentRegistrationRequest']
export type ParentRegistrationResponse = M['ParentRegistrationResponse']
export type VerificationConfirmResponse = M['VerificationConfirmResponse']
export type ResendAcceptedResponse = M['ResendAcceptedResponse']
export type CoupleProfileRequest = M['CoupleProfileRequest']
export type CoupleProfileResponse = M['CoupleProfileResponse']
export type StartMessageStatusResponse = M['StartMessageStatusResponse']
export type ChildLinkViewResponse = M['ChildLinkViewResponse']
export type ChildConnectionRequest = M['ChildConnectionRequest']
export type ChildConnectionRequestResponse = M['ChildConnectionRequestResponse']
export type ChildConnectionResultResponse = M['ChildConnectionResultResponse']
export type DisconnectableDeviceListResponse = M['DisconnectableDeviceListResponse']
export type DeviceDisconnectResponse = M['DeviceDisconnectResponse']
export type AgeBand = M['AgeBand']
export type WalkingPaceOption = M['WalkingPaceOption']
export type ConfigBundle = Course['schemas']['ConfigBundle']
export type BundleManifest = Course['schemas']['BundleManifest']
export type CheerSendRequest = Outing['schemas']['CheerSendRequest']
export type CheerSendResponse = Outing['schemas']['CheerSendResponse']

const KEY_STORE = 'swieom.child.link-key'
const MARKER_STORE = 'swieom.child.device-marker'

export function getChildLinkKey(): string | null {
  return sessionStorage.getItem(KEY_STORE)
}
export function setChildLinkKey(key: string | null): void {
  if (key) sessionStorage.setItem(KEY_STORE, key)
  else sessionStorage.removeItem(KEY_STORE)
}

/** 이 휴대폰을 알아보는 표시값. 처음 한 번 만들어 이 휴대폰 저장소에 둠(번호 · 이름 없음) */
export function getDeviceMarker(): string {
  let m = localStorage.getItem(MARKER_STORE)
  if (!m) {
    m = `dm_${crypto.randomUUID().replace(/-/g, '').slice(0, 16)}`
    localStorage.setItem(MARKER_STORE, m)
  }
  return m
}

function createClient(service: 'member' | 'outing'): AxiosInstance {
  const client = axios.create({ ...API_CONFIG, baseURL: getServiceBaseUrl(service) })
  client.interceptors.request.use((cfg) => {
    cfg.headers['X-Request-Id'] = crypto.randomUUID()
    cfg.headers['X-Device-Marker'] = getDeviceMarker()
    const key = getChildLinkKey()
    if (key) cfg.headers.Authorization = `Bearer ${key}`
    return cfg
  })
  return client
}

const member = createClient('member')
const outing = createClient('outing')

export const childService = {
  registerParentNumbers: (body: ParentRegistrationRequest) =>
    member.post<ParentRegistrationResponse>('/signup/registrations', body).then((r) => r.data),
  resendVerificationCode: (phone_number: string) =>
    member.post<ResendAcceptedResponse>('/signup/verifications/resend', { phone_number }).then((r) => r.data),
  confirmVerificationCode: (phone_number: string, verification_code: string) =>
    member
      .post<VerificationConfirmResponse>('/signup/verifications/confirm', { phone_number, verification_code })
      .then((r) => r.data),
  suggestCoupleNickname: () =>
    member.get<M['NicknameSuggestionResponse']>('/signup/nickname-suggestion').then((r) => r.data),
  prepareCoupleProfile: (body: CoupleProfileRequest) =>
    member.post<CoupleProfileResponse>('/signup/couple-profile', body).then((r) => r.data),
  getStartMessageStatus: () =>
    member.get<StartMessageStatusResponse>('/signup/start-messages').then((r) => r.data),
  resendStartMessage: (phone_number: string) =>
    member.post<ResendAcceptedResponse>('/signup/start-messages/resend', { phone_number }).then((r) => r.data),
  openChildLink: () => member.get<ChildLinkViewResponse>('/child-link').then((r) => r.data),
  verifyChildDevice: (verification_code: string) =>
    member
      .post<M['ChildDeviceVerificationResponse']>('/child-link/device-verification', { verification_code })
      .then((r) => r.data),
  requestChildConnection: (body: ChildConnectionRequest) =>
    member.post<ChildConnectionRequestResponse>('/child-link/connection-requests', body).then((r) => r.data),
  getChildConnectionResults: () =>
    member.get<ChildConnectionResultResponse>('/child-link/connection-requests').then((r) => r.data),
  reissueChildLink: (child_phone_number: string) =>
    member.post<M['AcceptedResponse']>('/child-link/reissue', { child_phone_number }).then((r) => r.data),
  listDisconnectableDevices: () =>
    member.get<DisconnectableDeviceListResponse>('/devices/disconnectable').then((r) => r.data),
  disconnectDevice: (deviceId: string) =>
    member.post<DeviceDisconnectResponse>(`/devices/${encodeURIComponent(deviceId)}/disconnect`).then((r) => r.data),
  sendChildCheer: (body: CheerSendRequest) =>
    outing.post<CheerSendResponse>('/child-link/cheers', body).then((r) => r.data),
  /** 설정 묶음(지역 목록 · 응원 문구). 목록 파일에서 최신 판 경로를 읽어 받음 */
  getConfigBundle: async (): Promise<ConfigBundle> => {
    const base = getRuntimeConfig().CDN_BASE.replace(/\/$/, '')
    const manifest = await axios.get<BundleManifest>(`${base}/bundles/manifest.json`, { timeout: API_CONFIG.timeout })
    const path = manifest.data.config.path.replace(/^\//, '')
    const res = await axios.get<ConfigBundle>(`${base}/${path}`, { timeout: API_CONFIG.timeout })
    return res.data
  },
}

/**
 * 회원 서비스(member) API 함수 — 부모님 앱이 부르는 창구. 함수 이름은 설계서 operationId 그대로.
 * 계약: docs/design/api/member-service-api.yaml · 타입: src/types/generated/member.ts
 * 결과는 응답 본문(res.data)을 돌려줌
 */
import type { components } from '@/types/generated/member'
import { memberApi } from './client'

type S = components['schemas']

export type AgeBand = S['AgeBand']
export type WalkingPaceOption = S['WalkingPaceOption']
export type ConsentType = S['ConsentType']
export type VisibilityItem = S['VisibilityItem']
export type DeviceInfo = S['DeviceInfo']
export type FirstConnectionRequest = S['FirstConnectionRequest']
export type FirstConnectionResponse = S['FirstConnectionResponse']
export type PinSetupResponse = S['PinSetupResponse']
export type TokenResponse = S['TokenResponse']
export type ConsentDocument = S['ConsentDocument']
export type MyPreparedProfile = S['MyPreparedProfile']
export type ConsentFormResponse = S['ConsentFormResponse']
export type ConsentSubmitRequest = S['ConsentSubmitRequest']
export type ConsentSubmitResponse = S['ConsentSubmitResponse']
export type ProfileCorrection = S['ProfileCorrection']
export type ConnectedDevice = S['ConnectedDevice']
export type DisconnectableDeviceListResponse = S['DisconnectableDeviceListResponse']
export type DeviceDisconnectResponse = S['DeviceDisconnectResponse']
export type ConnectionRequestItem = S['ConnectionRequestItem']
export type ConnectionRequestListResponse = S['ConnectionRequestListResponse']
export type ConnectionResponseResult = S['ConnectionResponseResult']
export type ChildVisibilitySetting = S['ChildVisibilitySetting']
export type VisibilitySettingsResponse = S['VisibilitySettingsResponse']
export type VisibilitySettingUpdateRequest = S['VisibilitySettingUpdateRequest']
export type RegionUpdateResponse = S['RegionUpdateResponse']
export type MyInfoResponse = S['MyInfoResponse']
export type ConsentHistoryItem = S['ConsentHistoryItem']
export type RightsRequestType = S['RightsRequestType']
export type RightsRequestSubmitRequest = S['RightsRequestSubmitRequest']
export type RightsRequestSubmitResponse = S['RightsRequestSubmitResponse']

const enc = encodeURIComponent

/* ───────── Auth(첫 연결 · 간편 핀 · 토큰 갱신) ───────── */

/** 시작번호로 휴대폰 첫 연결(400 틀림 · 410 만료 · 423 잠김) */
export const connectFirstDevice = (body: FirstConnectionRequest) =>
  memberApi.post<FirstConnectionResponse>('/auth/first-connection', body).then((r) => r.data)

/** 간편 핀 설정(연결 단계 토큰) → 토큰 2종 */
export const setupPin = (pin: string) => memberApi.post<PinSetupResponse>('/auth/pin', { pin }).then((r) => r.data)

/** 간편 핀 로그인(400 틀림 · 401 끊긴 기기 · 423 잠김) */
export const loginWithPin = (deviceId: string, pin: string) =>
  memberApi.post<TokenResponse>('/auth/pin-login', { device_id: deviceId, pin }).then((r) => r.data)

/** 접근 토큰 갱신. 보통은 client.ts가 401 때 저절로 부름 */
export const refreshAccessToken = (deviceId: string, refreshToken: string) =>
  memberApi
    .post<TokenResponse>('/auth/token/refresh', { device_id: deviceId, refresh_token: refreshToken })
    .then((r) => r.data)

/* ───────── Consent(동의 · 본인 정보 확인 · 위치 동의) ───────── */

export const getConsentForm = () => memberApi.get<ConsentFormResponse>('/consents/form').then((r) => r.data)

/** 로그인한 부모님이 가입 뒤에 받는 동의 문서(위치 동의 등). 동의 기록은 하지 않음 */
export interface CurrentConsentDocument {
  consent_type: string
  version: string
  title: string
  summary: string
  document_url?: string | null
  effective_at?: string
}
export const getCurrentConsentDocument = (consentType: 'PERSONAL_INFO' | 'FITNESS_INFO' | 'OPTIONAL' | 'LOCATION') =>
  memberApi.get<CurrentConsentDocument>(`/consent-documents/${consentType}`).then((r) => r.data)

export const submitConsent = (body: ConsentSubmitRequest) =>
  memberApi.post<ConsentSubmitResponse>('/consents', body).then((r) => r.data)

/* ───────── Device(잃어버린 휴대폰 연결 끊기) ───────── */

export const listDisconnectableDevices = () =>
  memberApi.get<DisconnectableDeviceListResponse>('/devices/disconnectable').then((r) => r.data)

export const disconnectDevice = (deviceId: string) =>
  memberApi.post<DeviceDisconnectResponse>(`/devices/${enc(deviceId)}/disconnect`).then((r) => r.data)

/* ───────── ChildConnection(자녀 연결 수락 · 공개 범위) ───────── */

export const listMyConnectionRequests = () =>
  memberApi.get<ConnectionRequestListResponse>('/me/connection-requests').then((r) => r.data)

export const respondConnectionRequest = (requestId: string, accept: boolean) =>
  memberApi
    .post<ConnectionResponseResult>(`/me/connection-requests/${enc(requestId)}/response`, { accept })
    .then((r) => r.data)

export const getVisibilitySettings = () =>
  memberApi.get<VisibilitySettingsResponse>('/me/visibility-settings').then((r) => r.data)

export const updateVisibilitySetting = (body: VisibilitySettingUpdateRequest) =>
  memberApi.patch<ChildVisibilitySetting>('/me/visibility-settings', body).then((r) => r.data)

/* ───────── Couple · MyInfo ───────── */

export const updateCoupleRegion = (regionCode: string) =>
  memberApi.put<RegionUpdateResponse>('/couples/me/region', { region_code: regionCode }).then((r) => r.data)

export const getMyInfo = () => memberApi.get<MyInfoResponse>('/me/info').then((r) => r.data)

export const submitRightsRequest = (body: RightsRequestSubmitRequest) =>
  memberApi.post<RightsRequestSubmitResponse>('/me/rights-requests', body).then((r) => r.data)

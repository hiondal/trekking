/**
 * 나들이 서비스(outing) API 함수. 함수 이름은 설계서 operationId 그대로 씀.
 * 계약: docs/design/api/outing-service-api.yaml · 타입: src/types/generated/outing.ts
 * 주소는 runtime-env.js 의 OUTING_HOST 만 바꾸면 Mock(Prism) → 실제 서버로 넘어감
 */
import type { components, operations } from '@/types/generated/outing'
import { outingApi } from './client'

type S = components['schemas']

export type OutingStatus = S['OutingStatus']
export type ParticipantStatus = S['ParticipantStatus']
export type FinishType = S['FinishType']
export type OutingStartRequest = S['OutingStartRequest']
export type OutingStartResponse = S['OutingStartResponse']
export type PendingInvitation = S['PendingInvitation']
export type PendingInvitationListResponse = S['PendingInvitationListResponse']
export type OutingReadyRequest = S['OutingReadyRequest']
export type OutingReadyResponse = S['OutingReadyResponse']
export type OutingStatusResponse = S['OutingStatusResponse']
export type OutingParticipantView = S['OutingParticipantView']
export type OutingNotification = S['OutingNotification']
export type OutingNotificationType = OutingNotification['notification_type']
export type OutingNotificationListResponse = S['OutingNotificationListResponse']
export type LocationPoint = S['LocationPoint']
export type LocationBatchRequest = S['LocationBatchRequest']
export type LocationBatchAcceptedResponse = S['LocationBatchAcceptedResponse']
export type LocationPauseRequest = S['LocationPauseRequest']
export type LocationPauseResponse = S['LocationPauseResponse']
export type RestAlertRequest = S['RestAlertRequest']
export type RestAlertAcceptedResponse = S['RestAlertAcceptedResponse']
export type RestAlertAckResponse = S['RestAlertAckResponse']
export type RestSignalRequest = S['RestSignalRequest']
export type RestSignalResponse = S['RestSignalResponse']
export type RestStartRequest = S['RestStartRequest']
export type RestStartAcceptedResponse = S['RestStartAcceptedResponse']
export type StillWalkingResponse = S['StillWalkingResponse']
export type OutingFinishRequest = S['OutingFinishRequest']
export type OutingFinishResponse = S['OutingFinishResponse']
export type MeasuredValues = S['MeasuredValues']
export type LocationNotice = S['LocationNotice']
export type LocationNoticeListResponse = S['LocationNoticeListResponse']
export type MemoryMapEnableResponse = S['MemoryMapEnableResponse']
export type OutingResultResponse = S['OutingResultResponse']
export type RecordPendingResponse = S['RecordPendingResponse']
export type ReviewUpsertRequest = S['ReviewUpsertRequest']
export type ReviewUpsertResponse = S['ReviewUpsertResponse']
export type PhotoUploadKeyRequest = S['PhotoUploadKeyRequest']
export type PhotoUploadKeyResponse = S['PhotoUploadKeyResponse']
export type PhotoRegisterRequest = S['PhotoRegisterRequest']
export type PhotoRegisterResponse = S['PhotoRegisterResponse']
export type SurveyAnswerRequest = S['SurveyAnswerRequest']
export type SurveyAnswerResponse = S['SurveyAnswerResponse']
export type MemoryCard = S['MemoryCard']
export type MemorySummaryResponse = S['MemorySummaryResponse']
export type MemoryDetailResponse = S['MemoryDetailResponse']
export type MemoryRouteResponse = S['MemoryRouteResponse']
export type ReviewItem = S['ReviewItem']
export type PhotoItem = S['PhotoItem']
export type CheerItem = S['CheerItem']
export type CourseLikeResponse = S['CourseLikeResponse']
export type RestCheerResponse = S['RestCheerResponse']
export type PointHistoryItem = S['PointHistoryItem']
export type PointHistoryResponse = S['PointHistoryResponse']
export type CheerSendRequest = S['CheerSendRequest']
export type CheerSendResponse = S['CheerSendResponse']
export type AdminLocationRequest = S['AdminLocationRequest']
export type AdminLocationResult = S['AdminLocationResult']
export type RecordedResponse = S['RecordedResponse']

const enc = encodeURIComponent

/* ───────── 걷기 묶음 ───────── */

/** 함께 걷기 시작 요청(201 만듦 · 200 배우자 나들이로 안내 또는 특보 확인 필요) */
export const startOuting = (body: OutingStartRequest) =>
  outingApi.post<OutingStartResponse>('/outings', body).then((r) => r.data)

export const getPendingInvitations = () =>
  outingApi.get<PendingInvitationListResponse>('/outings/invitations').then((r) => r.data)

export const getOuting = (outingId: string) =>
  outingApi.get<OutingStatusResponse>(`/outings/${enc(outingId)}`).then((r) => r.data)

/** 웹 푸시 대체: 화면이 켜진 동안 poll_interval_seconds 간격으로 부름 */
export const listOutingNotifications = (outingId: string, params?: { after?: string; limit?: number }) =>
  outingApi
    .get<OutingNotificationListResponse>(`/outings/${enc(outingId)}/notifications`, { params })
    .then((r) => r.data)

export const markOutingReady = (outingId: string, body: OutingReadyRequest) =>
  outingApi.post<OutingReadyResponse>(`/outings/${enc(outingId)}/readiness`, body).then((r) => r.data)

export const submitLocationBatch = (outingId: string, body: LocationBatchRequest) =>
  outingApi
    .post<LocationBatchAcceptedResponse>(`/outings/${enc(outingId)}/locations`, body)
    .then((r) => r.data)

export const toggleLocationPause = (outingId: string, body: LocationPauseRequest) =>
  outingApi.post<LocationPauseResponse>(`/outings/${enc(outingId)}/location-pause`, body).then((r) => r.data)

export const submitRestAlert = (outingId: string, body: RestAlertRequest) =>
  outingApi.post<RestAlertAcceptedResponse>(`/outings/${enc(outingId)}/rest-alerts`, body).then((r) => r.data)

export const acknowledgeRestAlert = (outingId: string, alertId: string, acknowledgedAt: string) =>
  outingApi
    .post<RestAlertAckResponse>(`/outings/${enc(outingId)}/rest-alerts/${enc(alertId)}/ack`, {
      acknowledged_at: acknowledgedAt,
    })
    .then((r) => r.data)

export const recordNotificationReceipt = (notificationId: string, receivedAt: string) =>
  outingApi
    .post<RecordedResponse>(`/notifications/${enc(notificationId)}/receipt`, { received_at: receivedAt })
    .then((r) => r.data)

/** '우리 쉼' 신호(늘 무료). 누른 사람 · 까닭은 보내지 않음 */
export const sendRestSignal = (outingId: string, body: RestSignalRequest) =>
  outingApi.post<RestSignalResponse>(`/outings/${enc(outingId)}/rest-signals`, body).then((r) => r.data)

export const startRest = (outingId: string, body: RestStartRequest) =>
  outingApi.post<RestStartAcceptedResponse>(`/outings/${enc(outingId)}/rests`, body).then((r) => r.data)

export const confirmStillWalking = (outingId: string) =>
  outingApi.post<StillWalkingResponse>(`/outings/${enc(outingId)}/still-walking`).then((r) => r.data)

export const finishOuting = (outingId: string, body: OutingFinishRequest) =>
  outingApi.post<OutingFinishResponse>(`/outings/${enc(outingId)}/finish`, body).then((r) => r.data)

export const getUnseenLocationNotices = () =>
  outingApi.get<LocationNoticeListResponse>('/outings/location-notices').then((r) => r.data)

export const markLocationNoticeSeen = (outingId: string) =>
  outingApi.post<RecordedResponse>(`/outings/${enc(outingId)}/location-notice/seen`).then((r) => r.data)

export const enableMemoryMap = (outingId: string) =>
  outingApi.post<MemoryMapEnableResponse>(`/outings/${enc(outingId)}/memory-map`).then((r) => r.data)

/* ───────── 기록 묶음 ───────── */

/** 200 결과 또는 202 기록 저장 중(잠시 뒤 다시 조회) */
export const getOutingResult = (outingId: string) =>
  outingApi
    .get<OutingResultResponse | RecordPendingResponse>(`/outings/${enc(outingId)}/result`)
    .then((r) => r.data)

export function isRecordPending(v: OutingResultResponse | RecordPendingResponse): v is RecordPendingResponse {
  return (v as RecordPendingResponse).status === 'SAVING'
}

export const upsertMyReview = (outingId: string, body: ReviewUpsertRequest) =>
  outingApi.put<ReviewUpsertResponse>(`/outings/${enc(outingId)}/reviews/me`, body).then((r) => r.data)

export const issuePhotoUploadKey = (outingId: string, body: PhotoUploadKeyRequest) =>
  outingApi
    .post<PhotoUploadKeyResponse>(`/outings/${enc(outingId)}/photos/upload-keys`, body)
    .then((r) => r.data)

export const registerPhoto = (outingId: string, body: PhotoRegisterRequest) =>
  outingApi.post<PhotoRegisterResponse>(`/outings/${enc(outingId)}/photos`, body).then((r) => r.data)

export const submitSurveyAnswer = (outingId: string, body: SurveyAnswerRequest) =>
  outingApi.post<SurveyAnswerResponse>(`/outings/${enc(outingId)}/survey-answers`, body).then((r) => r.data)

export const getMemorySummary = (limit?: number) =>
  outingApi.get<MemorySummaryResponse>('/memories', { params: { limit } }).then((r) => r.data)

export const getMemoryDetail = (outingId: string) =>
  outingApi.get<MemoryDetailResponse>(`/memories/${enc(outingId)}`).then((r) => r.data)

export const getMemoryRoute = (outingId: string) =>
  outingApi.get<MemoryRouteResponse>(`/memories/${enc(outingId)}/route`).then((r) => r.data)

export const likeCourse = (outingId: string) =>
  outingApi.post<CourseLikeResponse>(`/outings/${enc(outingId)}/likes`).then((r) => r.data)

/* ───────── 응원포인트 묶음 ───────── */

export const getRestCheer = (outingId: string, restId: string) =>
  outingApi
    .get<RestCheerResponse>(`/outings/${enc(outingId)}/rests/${enc(restId)}/cheers`)
    .then((r) => r.data)

export const getPointHistory = (params?: operations['getPointHistory']['parameters']['query'], signal?: AbortSignal) =>
  outingApi.get<PointHistoryResponse>('/points/history', { params, signal }).then((r) => r.data)

/* ───────── 자녀 링크 · 운영자 ───────── */

export const sendChildCheer = (body: CheerSendRequest) =>
  outingApi.post<CheerSendResponse>('/child-link/cheers', body).then((r) => r.data)

export const processAdminLocationRequest = (body: AdminLocationRequest) =>
  outingApi.post<AdminLocationResult>('/admin/location-requests', body).then((r) => r.data)

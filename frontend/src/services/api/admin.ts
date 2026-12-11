import axios, { type AxiosInstance } from 'axios'
import { getRuntimeConfig } from '@/config/runtime'
import type { components as Member } from '@/types/generated/member'
import type { components as Course } from '@/types/generated/course'
import type { components as Outing } from '@/types/generated/outing'
import { API_CONFIG, getServiceBaseUrl } from './config'

/**
 * 운영자 웹 전용 창구. 운영자 접근 토큰은 탭 저장소(sessionStorage)에만 둠(탭을 닫으면 사라짐).
 * 로그인은 로컬 대체 로그인(시드 계정). 외부 인증(Cognito)은 '나중에 설정'이라 VITE_OPS_AUTH_MODE=oidc 에서 바꿈.
 */
export type OperatorRole = Member['schemas']['OperatorRole']
export type OperatorTokenResponse = Member['schemas']['OperatorTokenResponse']
export type RightsRequestSummary = Member['schemas']['RightsRequestSummary']
export type RightsRequestType = Member['schemas']['RightsRequestType']
export type RightsResolutionRequest = Member['schemas']['RightsResolutionRequest']
export type RightsResolutionResponse = Member['schemas']['RightsResolutionResponse']
export type AdminLocationRequest = Outing['schemas']['AdminLocationRequest']
export type AdminLocationResult = Outing['schemas']['AdminLocationResult']
export type CourseRegistrationRequest = Course['schemas']['CourseRegistrationRequest']
export type CourseRegistrationResponse = Course['schemas']['CourseRegistrationResponse']
export type CourseDeficiency = Course['schemas']['CourseDeficiency']
export type ShelterType = Course['schemas']['ShelterType']
export type Season = Course['schemas']['Season']
export type ControlSourceType = Course['schemas']['ControlSourceType']
export type ControlStatus = Course['schemas']['ControlStatus']
export type ControlStatusOverview = Course['schemas']['ControlStatusOverviewResponse']
export type ControlCheckRequest = Course['schemas']['ControlCheckRequest']
export type ControlCheckResponse = Course['schemas']['ControlCheckResponse']
export type ShelterRecheckList = Course['schemas']['ShelterRecheckListResponse']
export type ShelterRecheckRequest = Course['schemas']['ShelterRecheckRequest']
export type ShelterRecheckResponse = Course['schemas']['ShelterRecheckResponse']
export type PhotoUploadKey = Course['schemas']['PhotoUploadKey']
export type ConfigBundle = Course['schemas']['ConfigBundle']
export type BundleManifest = Course['schemas']['BundleManifest']

const SESSION_STORE = 'swieom.admin.session'

export interface OperatorSession {
  accessToken: string
  operatorId: string
  roles: OperatorRole[]
  /** 만료 시각(밀리초) */
  expiresAt: number
}

export function getOperatorSession(): OperatorSession | null {
  const raw = sessionStorage.getItem(SESSION_STORE)
  if (!raw) return null
  try {
    const s = JSON.parse(raw) as OperatorSession
    if (s.expiresAt <= Date.now()) {
      sessionStorage.removeItem(SESSION_STORE)
      return null
    }
    return s
  } catch {
    sessionStorage.removeItem(SESSION_STORE)
    return null
  }
}
export function setOperatorSession(s: OperatorSession | null): void {
  if (s) sessionStorage.setItem(SESSION_STORE, JSON.stringify(s))
  else sessionStorage.removeItem(SESSION_STORE)
}

function createClient(service: 'member' | 'course' | 'outing'): AxiosInstance {
  const client = axios.create({ ...API_CONFIG, baseURL: getServiceBaseUrl(service) })
  client.interceptors.request.use((cfg) => {
    cfg.headers['X-Request-Id'] = crypto.randomUUID()
    const s = getOperatorSession()
    if (s) cfg.headers.Authorization = `Bearer ${s.accessToken}`
    return cfg
  })
  client.interceptors.response.use(
    (res) => res,
    (error) => {
      // 토큰이 만료되었거나 거부되면 로그인 화면으로 돌아가도록 세션을 비움
      if (axios.isAxiosError(error) && error.response?.status === 401 && getOperatorSession()) {
        setOperatorSession(null)
        window.dispatchEvent(new Event('swieom:admin-signed-out'))
      }
      return Promise.reject(error)
    },
  )
  return client
}

const member = createClient('member')
const course = createClient('course')
const outing = createClient('outing')

export const adminService = {
  loginOperatorLocal: (operator_id: string, access_code: string) =>
    member.post<OperatorTokenResponse>('/admin/auth/local-login', { operator_id, access_code }).then((r) => r.data),
  listRightsRequests: (status?: 'RECEIVED' | 'COMPLETED') =>
    member
      .get<Member['schemas']['RightsRequestListResponse']>('/admin/rights-requests', { params: { status } })
      .then((r) => r.data),
  resolveRightsRequest: (requestId: string, body: RightsResolutionRequest) =>
    member
      .post<RightsResolutionResponse>(`/admin/rights-requests/${encodeURIComponent(requestId)}/resolution`, body)
      .then((r) => r.data),
  processAdminLocationRequest: (body: AdminLocationRequest) =>
    outing.post<AdminLocationResult>('/admin/location-requests', body).then((r) => r.data),

  issuePhotoUploadKeys: (file_count: number, content_type: 'image/jpeg' | 'image/png') =>
    course.post<Course['schemas']['PhotoUploadKeyResponse']>('/admin/photos/upload-keys', { file_count, content_type }).then((r) => r.data),
  /** 올리기 열쇠(미리 서명한 주소)로 사진을 저장소에 직접 올림. 서비스 인증 머리말은 붙이지 않음 */
  uploadPhoto: (key: PhotoUploadKey, file: File) =>
    axios.put(key.upload_url, file, { headers: { 'Content-Type': file.type }, timeout: 60_000 }),
  /**
   * 명세(multipart, payload=application/json)대로 본문을 직접 조립함.
   * FormData에 Blob을 넣으면 payload가 파일 조각(filename 붙음)이 되어 서버가 글자 값으로 읽지 못함.
   * payload 조각은 filename 없이 Content-Type: application/json 으로 보냄.
   */
  registerCourse: async (gpx: File, payload: CourseRegistrationRequest) => {
    const boundary = `----trekking${Math.random().toString(16).slice(2)}${Date.now().toString(16)}`
    const gpxName = gpx.name.replace(/["\r\n]/g, '_')
    const body = new Blob([
      `--${boundary}\r\nContent-Disposition: form-data; name="payload"\r\nContent-Type: application/json\r\n\r\n`,
      JSON.stringify(payload),
      `\r\n--${boundary}\r\nContent-Disposition: form-data; name="gpx_file"; filename="${gpxName}"\r\n` +
        `Content-Type: ${gpx.type || 'application/gpx+xml'}\r\n\r\n`,
      gpx,
      `\r\n--${boundary}--\r\n`,
    ])
    return course
      .post<CourseRegistrationResponse>('/admin/courses', body, {
        headers: { 'Content-Type': `multipart/form-data; boundary=${boundary}` },
        timeout: 60_000,
      })
      .then((r) => r.data)
  },
  getControlStatusOverview: () => course.get<ControlStatusOverview>('/admin/control-status').then((r) => r.data),
  registerControlCheck: (courseId: string, body: ControlCheckRequest) =>
    course.post<ControlCheckResponse>(`/admin/courses/${encodeURIComponent(courseId)}/control-checks`, body).then((r) => r.data),
  getShelterRecheckList: () => course.get<ShelterRecheckList>('/admin/shelters/recheck-list').then((r) => r.data),
  registerShelterRecheck: (shelterId: string, body: ShelterRecheckRequest) =>
    course
      .post<ShelterRecheckResponse>(`/admin/shelters/${encodeURIComponent(shelterId)}/rechecks`, body)
      .then((r) => r.data),
  /** 지역 목록은 설정 묶음에서 받음(하드코딩하지 않음) */
  getConfigBundle: async (): Promise<ConfigBundle> => {
    const base = getRuntimeConfig().CDN_BASE.replace(/\/$/, '')
    const manifest = await axios.get<BundleManifest>(`${base}/bundles/manifest.json`, { timeout: API_CONFIG.timeout })
    const path = manifest.data.config.path.replace(/^\//, '')
    const res = await axios.get<ConfigBundle>(`${base}/${path}`, { timeout: API_CONFIG.timeout })
    return res.data
  },
}

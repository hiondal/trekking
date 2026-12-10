import axios, { isAxiosError, type AxiosError, type AxiosInstance, type InternalAxiosRequestConfig } from 'axios'
import type { ServiceName } from '@/config/runtime'
import { useAuthStore, useDeviceStore } from '@/store'
import type { ApiError } from '@/types/api'
import type { components } from '@/types/generated/member'
import { API_CONFIG, getServiceBaseUrl } from './config'

type TokenResponse = components['schemas']['TokenResponse']

function newRequestId(): string {
  return crypto.randomUUID()
}

/* ───────── 접근 토큰 갱신(G-7) ─────────
   부모님 토큰이 만료돼 401이 오면 갱신 토큰으로 한 번만 새 토큰을 받고 원래 요청을 다시 보냄.
   여러 요청이 동시에 401을 받아도 갱신은 한 번만(같은 약속을 나눠 씀). 갱신 토큰은 한 번만 쓰는 교체 방식 */
let refreshing: Promise<string | null> | null = null

/** 갱신 창구 자체 · 로그인 창구는 다시 시도하지 않음 */
const NO_RETRY_PATHS = ['/auth/token/refresh', '/auth/pin-login', '/auth/first-connection', '/auth/pin']

function refreshAccessTokenOnce(): Promise<string | null> {
  const { deviceId, refreshToken } = useDeviceStore.getState()
  if (!deviceId || !refreshToken) return Promise.resolve(null)
  if (!refreshing) {
    refreshing = axios
      .post<TokenResponse>(
        `${getServiceBaseUrl('member')}/auth/token/refresh`,
        { device_id: deviceId, refresh_token: refreshToken },
        { ...API_CONFIG, headers: { ...API_CONFIG.headers, 'X-Request-Id': newRequestId() } },
      )
      .then((res) => {
        useAuthStore.getState().setAuth('parent', res.data.access_token)
        useDeviceStore.getState().setRefreshToken(res.data.refresh_token)
        return res.data.access_token
      })
      .catch(() => {
        // 갱신 토큰이 폐기 · 만료 · 재사용 감지면 이 기기의 갱신 토큰을 버림 → 간편 핀(06)으로
        useDeviceStore.getState().setRefreshToken(null)
        return null
      })
      .finally(() => {
        refreshing = null
      })
  }
  return refreshing
}

const retried = new WeakSet<InternalAxiosRequestConfig>()

/** 서비스(회원 · 코스 · 나들이 · AI)마다 하나씩 만드는 클라이언트 */
export function createServiceClient(service: ServiceName): AxiosInstance {
  const client = axios.create({ ...API_CONFIG, baseURL: getServiceBaseUrl(service) })

  client.interceptors.request.use((cfg) => {
    cfg.headers['X-Request-Id'] = newRequestId()
    const { accessToken, setupToken } = useAuthStore.getState()
    // 핀 설정 전(동의 · 핀 만들기)에는 연결 단계 토큰을 씀
    const token = accessToken ?? setupToken
    if (token && !cfg.headers.Authorization) cfg.headers.Authorization = `Bearer ${token}`
    return cfg
  })

  client.interceptors.response.use(
    (res) => res,
    async (error: AxiosError<ApiError>) => {
      const cfg = error.config
      const status = error.response?.status
      if (status !== 401 || !cfg) return Promise.reject(error)
      const auth = useAuthStore.getState()
      const path = cfg.url ?? ''
      const canRetry = auth.role === 'parent' && !retried.has(cfg) && !NO_RETRY_PATHS.some((p) => path.startsWith(p))
      if (canRetry) {
        retried.add(cfg)
        const token = await refreshAccessTokenOnce()
        if (token) {
          cfg.headers.Authorization = `Bearer ${token}`
          return client(cfg)
        }
      }
      // 갱신 실패 또는 자녀 · 운영자 토큰 만료: 인증 정보만 비움(화면이 06 · 02 · 새 링크 받기로 보냄)
      if (!NO_RETRY_PATHS.some((p) => path.startsWith(p))) auth.clearAuth()
      return Promise.reject(error)
    },
  )
  return client
}

export const memberApi = createServiceClient('member')
export const courseApi = createServiceClient('course')
export const outingApi = createServiceClient('outing')

/** 서버 공통 오류(ErrorResponse) 꺼내기. 회원 서비스는 remaining_attempts · unlock_at도 실음 */
export type ApiErrorBody = ApiError & { remaining_attempts?: number; unlock_at?: string }

export function apiErrorOf(err: unknown): { status: number | null; body: ApiErrorBody | null } {
  if (isAxiosError<ApiErrorBody>(err)) {
    const data = err.response?.data
    const body = data && typeof data === 'object' && 'message' in data ? data : null
    return { status: err.response?.status ?? null, body }
  }
  return { status: null, body: null }
}

/** 화면에 크게 보일 안내 문장. 서버 message를 그대로 쓰고, 없으면 상황별 기본 문장 */
export function errorMessage(err: unknown, fallback = '잠시 뒤 다시 해 주세요'): string {
  const { status, body } = apiErrorOf(err)
  if (body?.message) return body.message
  if (status === null && typeof navigator !== 'undefined' && !navigator.onLine) return '전파가 약해요. 전파가 잡히면 다시 해 주세요'
  if (isAxiosError(err) && err.code === 'ECONNABORTED') return '응답이 늦어요. 잠시 뒤 다시 해 주세요'
  return fallback
}

import { getRuntimeConfig, getServiceHost, type ServiceName } from '@/config/runtime'

export const API_CONFIG = {
  timeout: 10_000,
  headers: { 'Content-Type': 'application/json' },
}

/** 메인 추천은 3초 안에 못 받으면 '지금은 기본 추천' 안내로 바꿈(NFR-P01 응답 예산) */
export const MAIN_RECOMMENDATION_TIMEOUT_MS = 3_000

/** 길 정보 묶음(5MB 이하) 내려받기 기한. 산속 · 약한 전파를 생각해 길게 둠 */
export const BUNDLE_DOWNLOAD_TIMEOUT_MS = 120_000

/** 서비스별 API 기본 주소. 하드코딩하지 않고 runtime-env.js 값만 씀 */
export function getServiceBaseUrl(service: ServiceName): string {
  return `${getServiceHost(service)}${getRuntimeConfig().API_GROUP}`
}

/** 코스 · 설정 묶음(정적 파일) 기준 주소(CDN_BASE). 목록 파일의 path는 이 주소에서의 상대 경로 */
export function getBundleBaseUrl(): string {
  return getRuntimeConfig().CDN_BASE
}

/**
 * 런타임 환경 설정. public/runtime-env.js(window.__runtime_config__)에서 읽음.
 * 배포 환경에서는 이 파일만 바꿔 끼우면 다시 빌드하지 않고 주소를 바꿀 수 있음.
 */
export type ServiceName = 'member' | 'course' | 'outing' | 'ai'

export interface RuntimeConfig {
  APP_ENV: string
  /** 서비스 주소 뒤에 붙는 공통 경로. 설계서 경로가 '/'부터 시작하므로 기본은 빈 문자열 */
  API_GROUP: string
  MEMBER_HOST: string
  COURSE_HOST: string
  OUTING_HOST: string
  AI_HOST: string
  /** 코스 · 설정 묶음(정적 파일) 기준 주소 */
  CDN_BASE: string
  MOCK_MODE: boolean // ALLOW: Prism 모의 서버 전환 설정값(샘플 데이터 아님)
  OPS_AUTH_MODE: string
  /** 통제 정보를 확인한 지 이 시간이 넘으면 걷기 시작을 막음(코스 서비스 control_stale_after_hours 와 같은 값, 기본 72) */
  CONTROL_STALE_HOURS: number
}

declare global {
  interface Window {
    __runtime_config__?: Partial<RuntimeConfig>
  }
}

// 환경 파일이 없을 때 쓰는 마지막 대체값(개발 프록시 경로)
const FALLBACK: RuntimeConfig = {
  APP_ENV: 'development',
  API_GROUP: '',
  MEMBER_HOST: '/api/member',
  COURSE_HOST: '/api/course',
  OUTING_HOST: '/api/outing',
  AI_HOST: '',
  CDN_BASE: '/api/course',
  MOCK_MODE: false, // ALLOW: Prism 모의 서버 전환 기본값(샘플 데이터 아님)
  OPS_AUTH_MODE: 'local',
  CONTROL_STALE_HOURS: 72,
}

export function getRuntimeConfig(): RuntimeConfig {
  return { ...FALLBACK, ...(window.__runtime_config__ ?? {}) }
}

export function getServiceHost(service: ServiceName): string {
  const key = `${service.toUpperCase()}_HOST` as keyof RuntimeConfig
  return String(getRuntimeConfig()[key] ?? '')
}

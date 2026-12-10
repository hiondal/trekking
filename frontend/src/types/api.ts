/** 서버 공통 오류 응답(설계서 ErrorResponse): code · message · details · trace_id */
export interface ApiError {
  code: string
  message: string
  details?: unknown
  trace_id?: string
}

/** 목록 응답 공통 모양(서비스별 실제 필드는 openapi-typescript로 만든 타입을 우선 사용) */
export interface PageInfo {
  next_cursor?: string | null
}

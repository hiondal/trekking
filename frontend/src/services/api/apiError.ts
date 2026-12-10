import axios from 'axios'
import type { components } from '@/types/generated/member'

export type ErrorResponse = components['schemas']['ErrorResponse']

/** 화면에서 쓰기 좋게 줄인 오류 모양. message 는 서버가 준 쉬운 문장을 그대로 씀 */
export interface ApiFailure {
  /** 응답 상태 번호. 응답 자체가 없으면(전파 끊김) 0 */
  status: number
  code: string
  message: string
  remainingAttempts?: number
  unlockAt?: string
  /** 칸별 고칠 곳(서버 details) */
  details: { field: string; reason: string }[]
  /** 응답 본문 전체(코스 등록 탈락의 deficiencies 같은 서비스 고유 필드를 읽을 때) */
  body?: unknown
}

export const NETWORK_MESSAGE = '전파가 약해서 보내지 못했어요. 잠시 뒤에 다시 눌러 주세요'
const FALLBACK_MESSAGE = '잠시 문제가 생겼어요. 조금 뒤에 다시 해 주세요'

export function toApiFailure(err: unknown): ApiFailure {
  if (axios.isAxiosError<ErrorResponse>(err)) {
    const res = err.response
    if (!res) return { status: 0, code: 'NETWORK', message: NETWORK_MESSAGE, details: [] }
    const b = res.data
    return {
      status: res.status,
      code: b?.code ?? 'UNKNOWN',
      message: b?.message ?? FALLBACK_MESSAGE,
      remainingAttempts: b?.remaining_attempts,
      unlockAt: b?.unlock_at,
      details: b?.details ?? [],
      body: b,
    }
  }
  return { status: -1, code: 'UNKNOWN', message: FALLBACK_MESSAGE, details: [] }
}

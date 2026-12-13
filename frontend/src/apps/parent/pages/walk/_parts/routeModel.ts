/**
 * 코스 묶음 → 걷는 중 계산 모델. 다음 쉴곳 · 걸리는 시간 · 화장실 길 · 내려가는 길 · 일몰.
 * 표준시간은 운영자가 현장에서 잰 구간 시간(segments.standard_minutes)을 코스 거리 비율로 나눠 씀.
 * 예상 시간 = 표준시간 × (1 + 가중치). 휴대폰은 판정 기준 분의 체력 단계를 모르므로
 * 설정 묶음 가중치 가운데 가장 큰 값(가장 느린 걸음 기준)을 씀 — 둘 중 약한 쪽 기준 원칙
 */
import walkSafety from '@/config/walkSafety.json'
import type { components as CourseC } from '@/types/generated/course'
import {
  cumulativeM,
  distanceM,
  locateOnRoute,
  positionToM,
  sliceRoute,
  type LatLng,
  type RoutePosition,
} from './geo'

export type CourseBundle = CourseC['schemas']['CourseBundle']
export type ConfigBundle = CourseC['schemas']['ConfigBundle']
export type WalkPolicy = CourseC['schemas']['WalkPolicy']
export type BundleShelter = CourseC['schemas']['CourseBundleShelter']
export type ShelterType = CourseC['schemas']['ShelterType']

export interface PlacedShelter {
  shelter: BundleShelter
  /** 코스 위 갈림 자리(코스 밖 시설은 접근로 시작점) */
  pos: RoutePosition
  /** 코스 처음부터의 거리(m) */
  atM: number
}

export interface RouteModel {
  bundle: CourseBundle
  route: LatLng[]
  cum: number[]
  totalM: number
  /** 코스 처음부터 각 점까지 표준 시간(분) */
  minuteAt: number[]
  shelters: PlacedShelter[]
  weight: number
}

/** 가장 느린 걸음 기준 가중치(설정 묶음이 없으면 0, 표준시간 그대로) */
export function slowestWeight(policy?: WalkPolicy | null): number {
  if (!policy) return 0
  const vals = Object.values(policy.fitness_weights ?? {})
  return vals.length ? Math.max(0, ...vals) : 0
}

export function buildRouteModel(bundle: CourseBundle, policy?: WalkPolicy | null): RouteModel {
  const route = bundle.route_points
  const cum = cumulativeM(route)
  const totalM = cum.length ? cum[cum.length - 1] : 0
  // 구간 표준시간을 구간 안 거리 비율로 점마다 나눔
  const minuteAt = new Array<number>(route.length).fill(0)
  const segs = [...bundle.segments].sort((a, b) => a.order - b.order)
  let base = 0
  let lastIdx = 0
  for (const s of segs) {
    const i0 = Math.max(0, Math.min(s.route_start_index, route.length - 1))
    const i1 = Math.max(i0, Math.min(s.route_end_index, route.length - 1))
    const len = cum[i1] - cum[i0]
    for (let i = i0; i <= i1; i++) {
      minuteAt[i] = base + (len > 0 ? ((cum[i] - cum[i0]) / len) * s.standard_minutes : 0)
    }
    base += s.standard_minutes
    lastIdx = i1
  }
  for (let i = lastIdx + 1; i < route.length; i++) minuteAt[i] = base
  const shelters: PlacedShelter[] = bundle.shelters
    .map((shelter) => {
      const anchor = shelter.access_path?.points?.[0] ?? shelter.location
      const pos = anchor ? locateOnRoute(route, anchor) : null
      return pos ? { shelter, pos, atM: positionToM(cum, pos) } : null
    })
    .filter((x): x is PlacedShelter => x !== null)
    .sort((a, b) => a.atM - b.atM)
  return { bundle, route, cum, totalM, minuteAt, shelters, weight: slowestWeight(policy) }
}

/** 코스 위 자리의 표준 시간(분, 처음부터) */
export function minuteOf(m: RouteModel, pos: RoutePosition): number {
  const a = m.minuteAt[pos.index] ?? 0
  const b = m.minuteAt[Math.min(pos.index + 1, m.minuteAt.length - 1)] ?? a
  return a + (b - a) * pos.t
}

/** 두 자리 사이 예상 시간(분, 가중치 반영) */
export function walkMinutes(m: RouteModel, from: RoutePosition, to: RoutePosition): number {
  return Math.abs(minuteOf(m, to) - minuteOf(m, from)) * (1 + m.weight)
}

/** 쉼터 · 화장실까지 예상 시간(코스 위 + 접근로) */
export function minutesToShelter(m: RouteModel, me: RoutePosition, s: PlacedShelter): number {
  const access = s.shelter.is_off_course ? (s.shelter.access_path?.walk_minutes ?? 0) * (1 + m.weight) : 0
  return walkMinutes(m, me, s.pos) + access
}

/** 앞으로 만날 다음 쉴곳(지금 자리보다 앞, 이용 가능한 곳 먼저) */
export function nextShelter(m: RouteModel, me: RoutePosition, passRadiusM: number): PlacedShelter | null {
  const meM = positionToM(m.cum, me)
  const ahead = m.shelters.filter(
    (s) => s.atM > meM + passRadiusM && s.shelter.availability !== 'UNAVAILABLE',
  )
  return ahead[0] ?? null
}

/** 쉼터까지 실제로 걷는 길(코스 위 + 접근로). 코스 밖인데 접근로가 없으면 null(직선 0건) */
export function pathToShelter(m: RouteModel, me: RoutePosition, s: PlacedShelter): LatLng[] | null {
  if (s.shelter.is_off_course && !s.shelter.access_path?.points?.length) return null
  const onCourse = sliceRoute(m.route, me, s.pos)
  return s.shelter.is_off_course ? onCourse.concat(s.shelter.access_path?.points ?? []) : onCourse
}

/** 가장 가까운 코스 끝(출발점 · 도착점)으로 내려가는 길 */
export function pathDown(m: RouteModel, me: RoutePosition): { pts: LatLng[]; minutes: number; toEnd: boolean } {
  const start: RoutePosition = { index: 0, t: 0, point: m.route[0], offsetM: 0 }
  const lastI = Math.max(0, m.route.length - 2)
  const end: RoutePosition = { index: lastI, t: 1, point: m.route[m.route.length - 1], offsetM: 0 }
  const toStart = walkMinutes(m, me, start)
  const toEnd = walkMinutes(m, me, end)
  return toEnd <= toStart
    ? { pts: sliceRoute(m.route, me, end), minutes: toEnd, toEnd: true }
    : { pts: sliceRoute(m.route, me, start), minutes: toStart, toEnd: false }
}

/** 오늘 해 지는 시각(묶음 일몰 표, 'HH:MM'). 오늘 칸이 없으면 가장 가까운 날 */
export function sunsetFor(bundle: CourseBundle, now: Date): string | null {
  const t = bundle.sunset_table
  if (!t?.length) return null
  const ymd = toYmd(now)
  const exact = t.find((e) => e.date === ymd)
  if (exact) return exact.sunset_time
  const target = now.getTime()
  const nearest = [...t].sort(
    (a, b) => Math.abs(Date.parse(a.date) - target) - Math.abs(Date.parse(b.date) - target),
  )[0]
  return nearest.sunset_time
}

/** 해 지기까지 남은 분 */
export function minutesUntil(hhmm: string, now: Date): number {
  const [h, mi] = hhmm.split(':').map(Number)
  const d = new Date(now)
  d.setHours(h, mi, 0, 0)
  return (d.getTime() - now.getTime()) / 60000
}

/** UFR-WALK-100의 일몰 1시간 알림과 30분 하산 여유를 판정 */
export function sunsetAdvisory(model: RouteModel, me: RoutePosition | null, now: Date) {
  const sunset = sunsetFor(model.bundle, now)
  if (!sunset) return null
  const left = minutesUntil(sunset, now)
  if (!Number.isFinite(left)) return null
  const descent = me && model.route.length > 1 && model.minuteAt.some((minutes) => minutes > 0) ? pathDown(model, me).minutes : null
  const remaining = Math.max(0, Math.ceil(left))
  const afterSunset = left <= 0
  const tooLate = descent != null && descent >= left
  const { sunsetNoticeMinutes, descentBufferMinutes } = walkSafety
  const goDown = left <= descentBufferMinutes || (descent != null && left - descent < descentBufferMinutes)
  const message = afterSunset ? '해가 졌어요'
    : tooLate ? '해 지기 전에 내려가기 어려워요'
    : goDown ? '해 지기 전에 내려가요'
    : left <= sunsetNoticeMinutes ? `해 지기까지 ${remaining}분`
    : null
  return { sunset, descent, goDown, message }
}

export function toYmd(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/** 도착점 가까이인지 */
export function nearEnd(m: RouteModel, p: LatLng, radiusM: number): boolean {
  const end = m.route[m.route.length - 1]
  return !!end && distanceM(end, p) <= radiusM
}

/**
 * 휴대폰 안 계산(전파 없이 동작): 거리 · 코스 위 자리 · 걸리는 시간 · 국가지점번호.
 * 입력은 코스 묶음(route_points · segments · shelters)뿐이며 서버를 부르지 않음
 */
export interface LatLng {
  lat: number
  lng: number
}

const R = 6371008.8 // 지구 평균 반지름(m)
const rad = (d: number) => (d * Math.PI) / 180

/** 두 점 사이 거리(m) */
export function distanceM(a: LatLng, b: LatLng): number {
  const dLat = rad(b.lat - a.lat)
  const dLng = rad(b.lng - a.lng)
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)))
}

/** 선 하나의 길이(m) */
export function polylineLengthM(pts: LatLng[]): number {
  let s = 0
  for (let i = 1; i < pts.length; i++) s += distanceM(pts[i - 1], pts[i])
  return s
}

/** 점에서 가장 가까운 코스 위 자리(구간 안 비율까지) */
export interface RoutePosition {
  /** 앞 점 번호 */
  index: number
  /** index → index+1 구간 안 비율(0 ~ 1) */
  t: number
  /** 코스 위 자리 좌표 */
  point: LatLng
  /** 코스에서 떨어진 거리(m) */
  offsetM: number
}

export function locateOnRoute(route: LatLng[], p: LatLng): RoutePosition | null {
  if (route.length === 0) return null
  if (route.length === 1) return { index: 0, t: 0, point: route[0], offsetM: distanceM(route[0], p) }
  // 좁은 범위라 평면 근사로 구간 투영 후 실제 거리로 비교
  const kx = Math.cos(rad(p.lat))
  let best: RoutePosition | null = null
  for (let i = 0; i < route.length - 1; i++) {
    const a = route[i]
    const b = route[i + 1]
    const ax = a.lng * kx
    const bx = b.lng * kx
    const px = p.lng * kx
    const dx = bx - ax
    const dy = b.lat - a.lat
    const len2 = dx * dx + dy * dy
    const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (p.lat - a.lat) * dy) / len2))
    const point = { lat: a.lat + (b.lat - a.lat) * t, lng: a.lng + (b.lng - a.lng) * t }
    const offsetM = distanceM(point, p)
    if (!best || offsetM < best.offsetM) best = { index: i, t, point, offsetM }
  }
  return best
}

/** 코스 처음부터 각 점까지 쌓인 거리(m) */
export function cumulativeM(route: LatLng[]): number[] {
  const out = [0]
  for (let i = 1; i < route.length; i++) out.push(out[i - 1] + distanceM(route[i - 1], route[i]))
  return out
}

/** 코스 위 자리를 처음부터 잰 거리(m)로 */
export function positionToM(cum: number[], pos: RoutePosition): number {
  if (cum.length === 0) return 0
  const next = cum[Math.min(pos.index + 1, cum.length - 1)]
  return cum[pos.index] + (next - cum[pos.index]) * pos.t
}

/** 코스 위 두 자리 사이의 점들(가는 방향 순서) */
export function sliceRoute(route: LatLng[], from: RoutePosition, to: RoutePosition): LatLng[] {
  const forward = from.index + from.t <= to.index + to.t
  const out: LatLng[] = [from.point]
  if (forward) {
    for (let i = from.index + 1; i <= to.index; i++) out.push(route[i])
  } else {
    for (let i = from.index; i > to.index; i--) out.push(route[i])
  }
  out.push(to.point)
  return out
}

/* ───────── 국가지점번호(UTM-K, GRS80) ───────── */

const A = 6378137
const F = 1 / 298.257222101
const E2 = F * (2 - F)
const K0 = 0.9996
const LAT0 = rad(38)
const LON0 = rad(127.5)
const FE = 1000000
const FN = 2000000

function meridionalArc(phi: number): number {
  const e4 = E2 * E2
  const e6 = e4 * E2
  return (
    A *
    ((1 - E2 / 4 - (3 * e4) / 64 - (5 * e6) / 256) * phi -
      ((3 * E2) / 8 + (3 * e4) / 32 + (45 * e6) / 1024) * Math.sin(2 * phi) +
      ((15 * e4) / 256 + (45 * e6) / 1024) * Math.sin(4 * phi) -
      ((35 * e6) / 3072) * Math.sin(6 * phi))
  )
}

/** 위경도 → UTM-K 좌표(m) */
export function toUtmK(p: LatLng): { x: number; y: number } {
  const phi = rad(p.lat)
  const lam = rad(p.lng)
  const ep2 = E2 / (1 - E2)
  const N = A / Math.sqrt(1 - E2 * Math.sin(phi) ** 2)
  const T = Math.tan(phi) ** 2
  const C = ep2 * Math.cos(phi) ** 2
  const Aa = (lam - LON0) * Math.cos(phi)
  const M = meridionalArc(phi)
  const M0 = meridionalArc(LAT0)
  const x =
    FE +
    K0 * N * (Aa + ((1 - T + C) * Aa ** 3) / 6 + ((5 - 18 * T + T * T + 72 * C - 58 * ep2) * Aa ** 5) / 120)
  const y =
    FN +
    K0 *
      (M -
        M0 +
        N *
          Math.tan(phi) *
          ((Aa * Aa) / 2 +
            ((5 - T + 9 * C + 4 * C * C) * Aa ** 4) / 24 +
            ((61 - 58 * T + T * T + 600 * C - 330 * ep2) * Aa ** 6) / 720))
  return { x, y }
}

const GRID_LETTERS = ['가', '나', '다', '라', '마', '바', '사']
const GRID_X0 = 700000
const GRID_Y0 = 1300000
const GRID_SIZE = 100000

/** 국가지점번호(예: '다사 5487 6213'). 우리나라 범위를 벗어나면 null */
export function nationalPointNumber(p: LatLng): string | null {
  const { x, y } = toUtmK(p)
  const ix = Math.floor((x - GRID_X0) / GRID_SIZE)
  const iy = Math.floor((y - GRID_Y0) / GRID_SIZE)
  if (ix < 0 || iy < 0 || ix >= GRID_LETTERS.length || iy >= GRID_LETTERS.length) return null
  const ex = Math.floor((x - GRID_X0 - ix * GRID_SIZE) / 10)
  const ny = Math.floor((y - GRID_Y0 - iy * GRID_SIZE) / 10)
  const pad = (n: number) => String(n).padStart(4, '0')
  return `${GRID_LETTERS[ix]}${GRID_LETTERS[iy]} ${pad(ex)} ${pad(ny)}`
}

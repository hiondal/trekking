import { useId } from 'react'
import { ICON_PATHS } from './icons'
import type { MarkerKind } from './shelterMeta'

/** 위도 · 경도 한 점 */
export interface GeoPoint {
  lat: number
  lng: number
}

export interface MapMarker {
  type: MarkerKind
  /** 실제 좌표(있으면 우선) */
  point?: GeoPoint | null
  /** 좌표가 없을 때 경로 위 비율(0 ~ 1) */
  at?: number
  label?: string
  labelPos?: 'above' | 'below'
  /** 흐리게(지나간 쉼터) */
  dim?: boolean
}

export interface MapLine {
  points: GeoPoint[]
  /** toilet 화장실 가는 길 · exit 내려가는 길 · back 코스로 돌아가는 길(점선) */
  kind: 'toilet' | 'exit' | 'back'
}

interface SimpleMapProps {
  route: GeoPoint[]
  markers?: MapMarker[]
  /** 걸은 비율(0 ~ 1). 지나간 길은 회색 점선 */
  done?: number
  lines?: MapLine[]
  label?: string
}

type XY = [number, number]

const VIEW_W = 400
const VIEW_H = 300
const PAD = 44

const MCOL: Record<MarkerKind, string> = {
  toilet: 'var(--toilet)',
  bench: 'var(--rest)',
  shade: 'var(--primary)',
  cafe: 'var(--rest)',
  start: 'var(--ink)',
  end: 'var(--ink)',
  me: 'var(--map-me)',
  partner: 'var(--rest)',
  exit: 'var(--map-exit)',
}
const MICON: Partial<Record<MarkerKind, keyof typeof ICON_PATHS>> = {
  toilet: 'toilet',
  bench: 'bench',
  shade: 'shade',
  cafe: 'cafe',
  exit: 'flag',
}

/** Google 인코딩 경로 문자열(route_polyline) → 좌표 목록 */
export function decodePolyline(encoded: string): GeoPoint[] {
  const pts: GeoPoint[] = []
  let index = 0
  let lat = 0
  let lng = 0
  while (index < encoded.length) {
    let result = 0
    let shift = 0
    let b: number
    do {
      b = encoded.charCodeAt(index++) - 63
      result |= (b & 0x1f) << shift
      shift += 5
    } while (b >= 0x20 && index < encoded.length)
    lat += result & 1 ? ~(result >> 1) : result >> 1
    result = 0
    shift = 0
    do {
      b = encoded.charCodeAt(index++) - 63
      result |= (b & 0x1f) << shift
      shift += 5
    } while (b >= 0x20 && index < encoded.length)
    lng += result & 1 ? ~(result >> 1) : result >> 1
    pts.push({ lat: lat / 1e5, lng: lng / 1e5 })
  }
  return pts
}

/** 좌표를 그림 칸(400 × 300)에 맞춤. 위도에 따라 경도 폭을 줄여 모양이 찌그러지지 않게 */
function makeProjector(all: GeoPoint[]) {
  if (all.length === 0) return (p: GeoPoint): XY => [p.lng, p.lat]
  const midLat = all.reduce((s, p) => s + p.lat, 0) / all.length
  const k = Math.cos((midLat * Math.PI) / 180)
  const xs = all.map((p) => p.lng * k)
  const ys = all.map((p) => p.lat)
  const minX = Math.min(...xs)
  const maxX = Math.max(...xs)
  const minY = Math.min(...ys)
  const maxY = Math.max(...ys)
  const w = Math.max(maxX - minX, 1e-9)
  const h = Math.max(maxY - minY, 1e-9)
  const scale = Math.min((VIEW_W - PAD * 2) / w, (VIEW_H - PAD * 2) / h)
  const offX = (VIEW_W - w * scale) / 2
  const offY = (VIEW_H - h * scale) / 2
  return (p: GeoPoint): XY => [offX + (p.lng * k - minX) * scale, VIEW_H - (offY + (p.lat - minY) * scale)]
}

function lengths(pts: XY[]) {
  const segs: number[] = []
  let total = 0
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    segs.push(d)
    total += d
  }
  return { segs, total }
}

/** 경로 위 비율 t 지점 */
export function pointOnRoute(pts: XY[], t: number): XY {
  if (pts.length === 0) return [VIEW_W / 2, VIEW_H / 2]
  if (pts.length === 1) return pts[0]
  const { segs, total } = lengths(pts)
  let target = Math.max(0, Math.min(1, t)) * total
  for (let i = 0; i < segs.length; i++) {
    if (target <= segs[i]) {
      const r = segs[i] ? target / segs[i] : 0
      return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * r, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * r]
    }
    target -= segs[i]
  }
  return pts[pts.length - 1]
}

function splitAt(pts: XY[], t: number): [XY[], XY[]] {
  const p = pointOnRoute(pts, t)
  const { segs, total } = lengths(pts)
  const target = t * total
  const a: XY[] = [pts[0]]
  const b: XY[] = [p]
  let acc = 0
  for (let i = 1; i < pts.length; i++) {
    acc += segs[i - 1]
    if (acc < target) a.push(pts[i])
    else b.push(pts[i])
  }
  a.push(p)
  return [a, b]
}

const poly = (pts: XY[]) => pts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')

function Line({ pts, color, width, dash }: { pts: XY[]; color: string; width: number; dash?: string }) {
  return (
    <>
      <polyline points={poly(pts)} fill="none" stroke="#fff" strokeWidth={width + 6} strokeLinecap="round" strokeLinejoin="round" />
      <polyline points={poly(pts)} fill="none" stroke={color} strokeWidth={width} strokeDasharray={dash} strokeLinecap="round" strokeLinejoin="round" />
    </>
  )
}

/**
 * 단순 그림 지도(SVG). 지도 SDK 없이 운영자가 확인한 길 좌표만 그림(전파 없이도 그려짐).
 * 쉼터 아이콘 모양 + 글자로 종류를 구분해 색에만 기대지 않음
 */
export default function SimpleMap({ route, markers = [], done, lines = [], label = '코스 그림 지도' }: SimpleMapProps) {
  const uid = useId()
  const all = [...route, ...markers.flatMap((m) => (m.point ? [m.point] : [])), ...lines.flatMap((l) => l.points)]
  const proj = makeProjector(all)
  const pts = route.map(proj)

  let routeSvg = null
  if (pts.length > 1) {
    if (done != null && done > 0) {
      const [a, b] = splitAt(pts, done)
      routeSvg = (
        <>
          <Line pts={a} color="var(--map-done)" width={7} dash="2 11" />
          <Line pts={b} color="var(--map-route)" width={7} />
        </>
      )
    } else {
      routeSvg = <Line pts={pts} color="var(--map-route)" width={7} />
    }
  }

  return (
    <svg viewBox={`0 0 ${VIEW_W} ${VIEW_H}`} preserveAspectRatio="xMidYMid slice" role="img" aria-label={label}>
      <rect x="-200" y="-200" width="800" height="700" fill="var(--map-ground)" />
      <path d="M-20 60 C 60 20, 140 40, 170 90 S 120 180, 30 170 Z" fill="var(--map-park)" />
      <path d="M230 200 C 300 160, 420 190, 430 260 L 430 320 L 210 320 Z" fill="var(--map-park)" />
      <path d="M260 -10 C 300 40, 330 50, 420 40 L 420 -10 Z" fill="var(--map-park)" opacity=".8" />
      <path d="M-10 300 C 60 270, 90 290, 150 320" fill="none" stroke="var(--map-water)" strokeWidth="14" strokeLinecap="round" />
      {routeSvg}
      {lines.map((l, i) => (
        <Line
          key={`${uid}-l${i}`}
          pts={l.points.map(proj)}
          color={l.kind === 'exit' ? 'var(--map-exit)' : l.kind === 'back' ? 'var(--ink-sub)' : 'var(--toilet)'}
          width={6}
          dash="12 8"
        />
      ))}
      {markers.map((m, i) => {
        const [x, y] = m.point ? proj(m.point) : pointOnRoute(pts, m.at ?? 0)
        const col = MCOL[m.type]
        const dy = m.labelPos === 'above' ? -56 : m.labelPos === 'below' ? 34 : m.type === 'me' ? -52 : 34
        const labelEl = m.label ? (
          <g transform={`translate(${x},${y + dy})`}>
            <rect x={-(m.label.length * 10 + 12)} y={-4} width={m.label.length * 20 + 24} height={28} rx={14} fill="#fff" opacity=".95" />
            <text x={0} y={17} textAnchor="middle" fontSize={21} fontWeight={700} fill={col} fontFamily="var(--font-sans)">
              {m.label}
            </text>
          </g>
        ) : null
        let shape
        if (m.type === 'me') {
          shape = (
            <g>
              <circle cx={x} cy={y} r={22} fill="var(--map-me)" opacity=".18" />
              <circle cx={x} cy={y} r={11} fill="var(--map-me)" stroke="#fff" strokeWidth={4} />
            </g>
          )
        } else if (m.type === 'partner') {
          shape = <path d={`M${x} ${y - 13} L${x + 12} ${y + 9} L${x - 12} ${y + 9}Z`} fill="var(--rest)" stroke="#fff" strokeWidth={3} strokeLinejoin="round" />
        } else if (m.type === 'start' || m.type === 'end') {
          shape = (
            <g>
              <circle cx={x} cy={y} r={13} fill="#fff" stroke={col} strokeWidth={4} />
              {m.type === 'end' ? <circle cx={x} cy={y} r={5} fill={col} /> : null}
            </g>
          )
        } else {
          const ic = ICON_PATHS[MICON[m.type] ?? 'info']
          shape = (
            <g opacity={m.dim ? 0.55 : undefined}>
              <circle cx={x} cy={y} r={21} fill="#fff" stroke={col} strokeWidth={3.5} />
              <g
                transform={`translate(${x - 12},${y - 12})`}
                stroke={col}
                fill="none"
                strokeWidth={2.2}
                strokeLinecap="round"
                strokeLinejoin="round"
                dangerouslySetInnerHTML={{ __html: ic }}
              />
            </g>
          )
        }
        return (
          <g key={`${uid}-m${i}`}>
            {shape}
            {labelEl}
          </g>
        )
      })}
    </svg>
  )
}

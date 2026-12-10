/**
 * 단순 그림 지도(SVG). 지도 SDK 없이 코스 묶음 좌표만으로 그림(전파 없이 동작).
 * 프로토타입 core.js ui.map 과 같은 선 · 표시 모양(흰 테두리 선 + 색 선, 지나온 길은 회색 점선)
 */
import { ICON_PATHS } from '@/components/common/icons'
import type { LatLng, RoutePosition } from './geo'
import type { ShelterType } from './routeModel'

export type MarkerType = 'toilet' | 'bench' | 'shade' | 'cafe' | 'start' | 'end' | 'me'

export interface MapMarker {
  p: LatLng
  type: MarkerType
  label?: string
  dim?: boolean
}

export interface MapExtra {
  pts: LatLng[]
  kind: 'toilet' | 'exit' | 'back'
}

interface WalkMapProps {
  route: LatLng[]
  /** 지금 자리로 지나온 길(회색 점선)과 남은 길을 나눔 */
  split?: RoutePosition | null
  markers?: MapMarker[]
  extra?: MapExtra[]
  /** 이 점들이 보이게 화면을 맞춤(없으면 코스 전체) */
  focus?: LatLng[]
  label?: string
}

export const SHELTER_MARKER: Record<ShelterType, MarkerType> = {
  TOILET: 'toilet',
  BENCH: 'bench',
  SHADE: 'shade',
  TEAHOUSE: 'cafe',
}
const ICON_OF: Record<string, keyof typeof ICON_PATHS> = { toilet: 'toilet', bench: 'bench', shade: 'shade', cafe: 'cafe' }
const COLOR: Record<MarkerType, string> = {
  toilet: 'var(--toilet)',
  bench: 'var(--rest)',
  shade: 'var(--primary)',
  cafe: 'var(--rest)',
  start: 'var(--ink)',
  end: 'var(--ink)',
  me: 'var(--map-me)',
}
const EXTRA_COLOR = { toilet: 'var(--toilet)', exit: 'var(--map-exit)', back: 'var(--ink-sub)' }

const W = 400
const H = 300
const PAD = 40

function projector(pts: LatLng[]) {
  const lats = pts.map((p) => p.lat)
  const lngs = pts.map((p) => p.lng)
  const minLat = Math.min(...lats)
  const maxLat = Math.max(...lats)
  const minLng = Math.min(...lngs)
  const maxLng = Math.max(...lngs)
  const kx = Math.cos(((minLat + maxLat) / 2) * (Math.PI / 180))
  const spanX = Math.max((maxLng - minLng) * kx, 1e-6)
  const spanY = Math.max(maxLat - minLat, 1e-6)
  const scale = Math.min((W - PAD * 2) / spanX, (H - PAD * 2) / spanY)
  const ox = (W - spanX * scale) / 2
  const oy = (H - spanY * scale) / 2
  return (p: LatLng): [number, number] => [ox + (p.lng - minLng) * kx * scale, oy + (maxLat - p.lat) * scale]
}

export default function WalkMap({ route, split, markers = [], extra = [], focus, label = '코스 그림 지도' }: WalkMapProps) {
  const basis = focus && focus.length ? focus : route
  if (!basis.length) return <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} />
  const proj = projector(basis)
  const line = (pts: LatLng[]) =>
    pts
      .map((p) => proj(p))
      .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
      .join(' ')
  const donePts = split ? [...route.slice(0, split.index + 1), split.point] : null
  const remaining = split ? [split.point, ...route.slice(split.index + 1)] : route

  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" role="img" aria-label={label}>
      <rect x={-W} y={-H} width={W * 3} height={H * 3} fill="var(--map-ground)" />
      {donePts && donePts.length > 1 ? (
        <>
          <polyline points={line(donePts)} fill="none" stroke="#fff" strokeWidth={13} strokeLinecap="round" strokeLinejoin="round" />
          <polyline points={line(donePts)} fill="none" stroke="var(--map-done)" strokeWidth={7} strokeDasharray="2 11" strokeLinecap="round" />
        </>
      ) : null}
      <polyline points={line(remaining)} fill="none" stroke="#fff" strokeWidth={13} strokeLinecap="round" strokeLinejoin="round" />
      <polyline points={line(remaining)} fill="none" stroke="var(--map-route)" strokeWidth={7} strokeLinecap="round" strokeLinejoin="round" />
      {extra.map((e, i) => (
        <g key={`x${i}`}>
          <polyline points={line(e.pts)} fill="none" stroke="#fff" strokeWidth={11} strokeLinecap="round" strokeLinejoin="round" />
          <polyline
            points={line(e.pts)}
            fill="none"
            stroke={EXTRA_COLOR[e.kind]}
            strokeWidth={6}
            strokeDasharray="12 8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      ))}
      {markers.map((m, i) => {
        const [x, y] = proj(m.p)
        const col = COLOR[m.type]
        const labelY = m.type === 'me' ? y - 52 : y + 34
        const tag = m.label ? (
          <g transform={`translate(${x},${labelY})`}>
            <rect x={-(m.label.length * 10 + 12)} y={-4} width={m.label.length * 20 + 24} height={28} rx={14} fill="#fff" opacity={0.95} />
            <text x={0} y={17} textAnchor="middle" fontSize={21} fontWeight={700} fill={col} fontFamily="var(--font-sans)">
              {m.label}
            </text>
          </g>
        ) : null
        if (m.type === 'me') {
          return (
            <g key={`m${i}`}>
              <circle cx={x} cy={y} r={22} fill="var(--map-me)" opacity={0.18} />
              <circle cx={x} cy={y} r={11} fill="var(--map-me)" stroke="#fff" strokeWidth={4} />
              {tag}
            </g>
          )
        }
        if (m.type === 'start' || m.type === 'end') {
          return (
            <g key={`m${i}`}>
              <circle cx={x} cy={y} r={13} fill="#fff" stroke={col} strokeWidth={4} />
              {m.type === 'end' ? <circle cx={x} cy={y} r={5} fill={col} /> : null}
              {tag}
            </g>
          )
        }
        return (
          <g key={`m${i}`} opacity={m.dim ? 0.55 : 1}>
            <circle cx={x} cy={y} r={21} fill="#fff" stroke={col} strokeWidth={3.5} />
            <g
              transform={`translate(${x - 12},${y - 12})`}
              stroke={col}
              fill="none"
              strokeWidth={2.2}
              strokeLinecap="round"
              strokeLinejoin="round"
              dangerouslySetInnerHTML={{ __html: ICON_PATHS[ICON_OF[m.type]] }}
            />
            {tag}
          </g>
        )
      })}
    </svg>
  )
}

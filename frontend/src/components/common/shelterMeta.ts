import type { components } from '@/types/generated/course'
import type { IconName } from './icons'

type ShelterType = components['schemas']['ShelterType']

/** 쉼터 종류 → 아이콘 · 색 · 글자(색 없이도 아이콘 모양 + 글자로 구분) */
export const SHELTER_META: Record<ShelterType, { icon: IconName; tone: 'toilet' | 'rest' | 'primary'; label: string; marker: MarkerKind }> = {
  TOILET: { icon: 'toilet', tone: 'toilet', label: '화장실', marker: 'toilet' },
  BENCH: { icon: 'bench', tone: 'rest', label: '벤치', marker: 'bench' },
  SHADE: { icon: 'shade', tone: 'primary', label: '그늘', marker: 'shade' },
  TEAHOUSE: { icon: 'cafe', tone: 'rest', label: '찻집', marker: 'cafe' },
}

export type MarkerKind = 'toilet' | 'bench' | 'shade' | 'cafe' | 'start' | 'end' | 'me' | 'partner' | 'exit'

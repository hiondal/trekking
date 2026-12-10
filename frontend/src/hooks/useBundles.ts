import { useCallback, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '@/services/api'
import {
  downloadBundleFile,
  getBundleManifest,
  getConfigBundle,
  type BundleFileRef,
  type ConfigBundle,
  type CourseBundle,
} from '@/services/api/course'
import {
  CONFIG_BUNDLE_KEY,
  courseBundleKey,
  freeBytes,
  readConfigBundle,
  readCourseBundle,
  sha256Hex,
  writeBundle,
  type StoredBundle,
} from '@/services/offline/bundleDb'

export const bundleKeys = {
  manifest: ['bundle', 'manifest'] as const,
  course: (courseId: string) => ['bundle', 'course', courseId] as const,
  config: ['bundle', 'config'] as const,
  latestConfig: ['bundle', 'config', 'latest'] as const,
}

/** 휴대폰에 저장한 코스 묶음(전파 없이도 읽힘). 받은 적 없으면 data = null */
export function useCourseBundle(courseId: string | undefined) {
  return useQuery({
    queryKey: bundleKeys.course(courseId ?? ''),
    queryFn: () => readCourseBundle(courseId ?? ''),
    enabled: !!courseId,
    networkMode: 'always',
    staleTime: Infinity,
  })
}

/** 휴대폰에 저장한 설정 묶음. 받은 적 없으면 data = null */
export function useConfigBundle() {
  return useQuery({
    queryKey: bundleKeys.config,
    queryFn: readConfigBundle,
    networkMode: 'always',
    staleTime: Infinity,
  })
}

/** 묶음 목록(판 번호 · sha256). 길 정보 새 판 확인 · 함께 걷기 시작 판 번호에 씀 */
export function useBundleManifest(enabled = true) {
  return useQuery({ queryKey: bundleKeys.manifest, queryFn: getBundleManifest, enabled })
}

/**
 * 지역 목록 · 질문 문구처럼 '지금 판' 설정이 필요할 때: 전파가 있으면 목록의 최신 판을 받고,
 * 없으면 휴대폰에 저장한 판을 씀
 */
export function useLatestConfigBundle() {
  return useQuery({
    queryKey: bundleKeys.latestConfig,
    queryFn: async (): Promise<ConfigBundle | null> => {
      try {
        const manifest = await getBundleManifest()
        return await getConfigBundle(manifest.config.version)
      } catch (err) {
        const stored = await readConfigBundle()
        if (stored) return stored.data
        throw err
      }
    },
    networkMode: 'always',
  })
}

export type DownloadPhase = 'idle' | 'checking' | 'downloading' | 'done' | 'stopped' | 'failed' | 'nospace' | 'mismatch'

export interface DownloadState {
  phase: DownloadPhase
  loaded: number
  total: number
  message: string | null
  /** 이미 최신 판을 갖고 있어 받지 않음 */
  upToDate: boolean
}

const INITIAL: DownloadState = { phase: 'idle', loaded: 0, total: 0, message: null, upToDate: false }

function sameRef<T>(stored: StoredBundle<T> | null, ref: BundleFileRef) {
  return !!stored && stored.version === ref.version && stored.sha256 === ref.sha256
}

/**
 * 길 정보 내려받기(15). 목록 → 설정 묶음 → 코스 묶음 순서로 받아 sha256을 확인한 뒤 판째로 저장.
 * 멈추면(stop) 받은 만큼 버리고, [이어 받기]는 아직 저장 못 한 파일부터 다시 받음(저장한 파일은 다시 받지 않음)
 */
export function useBundleDownload(courseId: string | undefined) {
  const qc = useQueryClient()
  const [state, setState] = useState<DownloadState>(INITIAL)
  const ctrl = useRef<AbortController | null>(null)

  const stop = useCallback(() => {
    ctrl.current?.abort()
  }, [])

  const start = useCallback(async () => {
    if (!courseId) return
    ctrl.current?.abort()
    const ac = new AbortController()
    ctrl.current = ac
    setState({ ...INITIAL, phase: 'checking' })
    try {
      const manifest = await getBundleManifest()
      qc.setQueryData(bundleKeys.manifest, manifest)
      const courseRef = manifest.courses.find((c) => c.course_id === courseId)
      if (!courseRef) {
        setState({ ...INITIAL, phase: 'failed', message: '이 길의 길 정보가 아직 없어요. 다음에 다시 받아 주세요' })
        return
      }
      const [storedCourse, storedConfig] = await Promise.all([readCourseBundle(courseId), readConfigBundle()])
      const needConfig = !sameRef(storedConfig, manifest.config)
      const needCourse = !sameRef(storedCourse, courseRef)
      const total = (needConfig ? manifest.config.size_bytes : 0) + (needCourse ? courseRef.size_bytes : 0)
      if (!needConfig && !needCourse) {
        setState({ phase: 'done', loaded: courseRef.size_bytes, total: courseRef.size_bytes, message: null, upToDate: true })
        return
      }
      const free = await freeBytes()
      if (free != null && free < total) {
        setState({ ...INITIAL, phase: 'nospace', total, message: null })
        return
      }
      setState({ phase: 'downloading', loaded: 0, total, message: null, upToDate: false })

      let base = 0
      const fetchVerified = async <T,>(ref: BundleFileRef, key: string) => {
        const buf = await downloadBundleFile(
          ref.path,
          (loaded) => setState((s) => ({ ...s, loaded: Math.min(base + loaded, total) })),
          ac.signal,
        )
        const sum = await sha256Hex(buf)
        if (sum !== ref.sha256.toLowerCase()) return false
        const data = JSON.parse(new TextDecoder().decode(buf)) as T
        await writeBundle<T>({ key, version: ref.version, sha256: ref.sha256, sizeBytes: buf.byteLength, savedAt: new Date().toISOString(), data })
        base += ref.size_bytes
        return true
      }

      if (needConfig) {
        const ok = await fetchVerified<ConfigBundle>(manifest.config, CONFIG_BUNDLE_KEY)
        if (!ok) {
          setState((s) => ({ ...s, phase: 'mismatch' }))
          return
        }
        qc.invalidateQueries({ queryKey: bundleKeys.config })
      }
      if (needCourse) {
        const ok = await fetchVerified<CourseBundle>(courseRef, courseBundleKey(courseId))
        if (!ok) {
          setState((s) => ({ ...s, phase: 'mismatch' }))
          return
        }
        qc.invalidateQueries({ queryKey: bundleKeys.course(courseId) })
      }
      setState({ phase: 'done', loaded: total, total, message: null, upToDate: false })
    } catch (err) {
      if (ac.signal.aborted) {
        setState((s) => ({ ...s, phase: 'stopped' }))
        return
      }
      setState((s) => ({ ...s, phase: 'failed', message: errorMessage(err, '와이파이가 잘 되는 곳에서 다시 받아 주세요') }))
    }
  }, [courseId, qc])

  return { state, start, stop }
}

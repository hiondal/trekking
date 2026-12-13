import { useCallback, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '@/services/api'
import { useUiStore } from '@/store'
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
  beginCourseDownload,
  clearCourseDownload,
  courseBundleKey,
  freeBytes,
  hasUnfinishedCourseDownload,
  readConfigBundle,
  readCourseBundle,
  sha256Hex,
  writeBundle,
  type StoredBundle,
} from '@/services/offline/bundleDb'

export const bundleKeys = {
  manifest: ['bundle', 'manifest'] as const,
  course: (courseId: string) => ['bundle', 'course', courseId] as const,
  download: (courseId: string) => ['bundle', 'download', courseId] as const,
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

/** 출발 전 확인. 인터넷 연결과 관계없이 이 휴대폰에서 완료하지 못한 받기를 확인 */
export function useCourseDownloadStatus(courseId: string | undefined) {
  return useQuery({
    queryKey: bundleKeys.download(courseId ?? ''),
    queryFn: () => hasUnfinishedCourseDownload(courseId ?? ''),
    enabled: !!courseId,
    networkMode: 'always',
    staleTime: 0,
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
  return useQuery({ queryKey: bundleKeys.manifest, queryFn: () => getBundleManifest(), enabled })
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

export type DownloadPhase =
  | 'idle'
  | 'checking'
  | 'downloading'
  | 'done'
  | 'stopped'
  | 'failed'
  | 'nospace'
  | 'mismatch'
  /** 받아 둔 길 정보보다 새 판이 있음 → [새로 받기] */
  | 'outdated'

/**
 * 받기 방식
 * - auto: 화면을 열 때. 받아 둔 길 정보가 없거나 이전에 받다가 멈췄으면 바로 받음. 그 외 새 판은 'outdated'로 알림
 * - resume: [이어 받기] · [다시 받기] · [새로 받기]. 저장을 마친 파일은 다시 받지 않음
 * - fresh: [처음부터 받기]. 받아 둔 판과 같아도 전부 다시 받음
 */
export type DownloadMode = 'auto' | 'resume' | 'fresh'

export interface DownloadState {
  phase: DownloadPhase
  loaded: number
  total: number
  message: string | null
  /** 이미 최신 판을 갖고 있어 받지 않음 */
  upToDate: boolean
  /** 받아 둔 길 정보를 저장한 시각(outdated일 때 'n월 n일에 받음') */
  savedAt: string | null
}

const INITIAL: DownloadState = { phase: 'idle', loaded: 0, total: 0, message: null, upToDate: false, savedAt: null }

/** 받는 도중 끊긴 것(전파 없음 · 응답 없음)인지: 서버가 답한 오류(4xx · 5xx)는 '받지 못함' */
function isConnectionLoss(err: unknown): boolean {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return true
  const e = err as { isAxiosError?: boolean; response?: unknown; code?: string } | null
  // 응답 없이 끊긴 연결만(ERR_NETWORK). 시간 초과 · 코드 오류는 '받지 못함'으로 둠
  return !!e?.isAxiosError && !e.response && e.code === 'ERR_NETWORK'
}

function sameRef<T>(stored: StoredBundle<T> | null, ref: BundleFileRef) {
  return !!stored && stored.version === ref.version && stored.sha256 === ref.sha256
}

/**
 * 길 정보 내려받기(15). 목록 → 설정 묶음 → 코스 묶음 순서로 받아 sha256을 확인한 뒤 판째로 저장.
 * 멈추면(stop · 받는 도중 전파 끊김) 'stopped'가 되고 받은 만큼 버림. [이어 받기]는 아직 저장 못 한 파일부터 다시 받고
 * (저장한 파일은 다시 받지 않음), [처음부터 받기]는 전부 다시 받음. 받는 도중 휴대폰이 'offline'이 되면 바로 멈춤
 */
export function useBundleDownload(courseId: string | undefined) {
  const qc = useQueryClient()
  const [state, setState] = useState<DownloadState>(INITIAL)
  const ctrl = useRef<AbortController | null>(null)
  /** 이 화면이 받기를 지켜보는 중인지. 화면을 떠나도 받기는 끊지 않고 끝까지 받은 뒤 알림만 띄움 */
  const attached = useRef(true)

  /** 받기 멈춤(전파 끊김 · 사용자가 멈춤). 'stopped'가 됨 */
  const stop = useCallback(() => {
    ctrl.current?.abort()
  }, [])

  /**
   * 화면 정리(이탈 · 개발 모드 이중 실행): 받기를 끊지 않고 조용히 손을 뗌.
   * 진행 중 받기는 이어서 저장되고, 다 받으면 알림으로 알려 줌. 다시 열면 새 start가 이전 받기를 정리함
   */
  const release = useCallback(() => {
    attached.current = false
  }, [])

  const start = useCallback(async (mode: DownloadMode = 'resume') => {
    if (!courseId) return
    ctrl.current?.abort()
    const ac = new AbortController()
    ctrl.current = ac
    attached.current = true
    const attemptId = crypto.randomUUID()
    const pendingKey = bundleKeys.download(courseId)
    const clearPending = async () => {
      const remains = await clearCourseDownload(courseId, attemptId)
      ac.signal.throwIfAborted()
      qc.setQueryData(pendingKey, remains)
    }
    let receiving = false
    const onOffline = () => {
      if (receiving) ac.abort()
    }
    window.addEventListener('offline', onOffline)
    setState({ ...INITIAL, phase: 'checking' })
    try {
      // 화면이 붙었다 바로 정리되는 개발 모드 검사는 실제 받기 시도로 남기지 않음
      await Promise.resolve()
      ac.signal.throwIfAborted()
      qc.setQueryData(pendingKey, true)
      const hadUnfinished = await beginCourseDownload(courseId, attemptId)
      ac.signal.throwIfAborted()
      const manifest = await getBundleManifest(ac.signal)
      ac.signal.throwIfAborted()
      qc.setQueryData(bundleKeys.manifest, manifest)
      const courseRef = manifest.courses.find((c) => c.course_id === courseId)
      if (!courseRef) {
        if (!hadUnfinished) await clearPending()
        setState({ ...INITIAL, phase: 'failed', message: '이 길의 길 정보가 아직 없어요. 다음에 다시 받아 주세요' })
        return
      }
      const [storedCourse, storedConfig] = await Promise.all([readCourseBundle(courseId), readConfigBundle()])
      ac.signal.throwIfAborted()
      const fresh = mode === 'fresh'
      const needConfig = fresh || !sameRef(storedConfig, manifest.config)
      const needCourse = fresh || !sameRef(storedCourse, courseRef)
      if (mode === 'auto' && storedCourse && needCourse && !hadUnfinished) {
        await clearPending()
        setState({ ...INITIAL, phase: 'outdated', total: storedCourse.sizeBytes, savedAt: storedCourse.savedAt })
        return
      }
      const total = (needConfig ? manifest.config.size_bytes : 0) + (needCourse ? courseRef.size_bytes : 0)
      if (!needConfig && !needCourse) {
        await clearPending()
        setState({ ...INITIAL, phase: 'done', loaded: courseRef.size_bytes, total: courseRef.size_bytes, upToDate: true })
        return
      }
      const free = await freeBytes()
      ac.signal.throwIfAborted()
      if (free != null && free < total) {
        setState({ ...INITIAL, phase: 'nospace', total, message: null })
        return
      }
      setState({ ...INITIAL, phase: 'downloading', total })
      receiving = true

      let base = 0
      const fetchVerified = async <T,>(ref: BundleFileRef, key: string) => {
        const buf = await downloadBundleFile(
          ref.path,
          (loaded) => {
            if (!ac.signal.aborted) setState((s) => ({ ...s, loaded: Math.min(base + loaded, total) }))
          },
          ac.signal,
        )
        const sum = await sha256Hex(buf)
        ac.signal.throwIfAborted()
        if (sum !== ref.sha256.toLowerCase()) return false
        const data = JSON.parse(new TextDecoder().decode(buf)) as T
        await writeBundle<T>({ key, version: ref.version, sha256: ref.sha256, sizeBytes: buf.byteLength, savedAt: new Date().toISOString(), data })
        ac.signal.throwIfAborted()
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
      await clearPending()
      setState({ ...INITIAL, phase: 'done', loaded: total, total })
      if (!attached.current && ctrl.current === ac) useUiStore.getState().showToast('길 정보를 다 받았어요')
    } catch (err) {
      if (ctrl.current !== ac) return
      if (ac.signal.aborted || (receiving && isConnectionLoss(err))) {
        setState((s) => ({ ...s, phase: 'stopped' }))
        return
      }
      setState((s) => ({ ...s, phase: 'failed', message: errorMessage(err, '와이파이가 잘 되는 곳에서 다시 받아 주세요') }))
    } finally {
      receiving = false
      window.removeEventListener('offline', onOffline)
      void qc.invalidateQueries({ queryKey: pendingKey })
    }
  }, [courseId, qc])

  return { state, start, stop, release }
}

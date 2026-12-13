import { lazy, type ComponentType } from 'react'

/**
 * 새 판 배포 뒤 옛 화면 조각 받기 실패 대응.
 * 배포하면 화면 조각 파일 이름(해시)이 바뀌어, 배포 전에 열어 둔 화면이 옛 이름으로 요청하면 404가 남.
 * 이때 한 번만 새로고침해 새 판을 받음. 짧은 시간 안에 또 실패하면 새로고침을 멈추고 오류 화면으로 넘김(무한 새로고침 방지)
 */
const RELOAD_KEY = 'swieom-chunk-reload-at'
const RELOAD_WINDOW_MS = 30_000

let reloading = false

/** 화면 조각(동적 import) · 미리 받기 실패인지. 브라우저마다 문구가 다름 */
export function isChunkLoadError(err: unknown): boolean {
  const text = err instanceof Error ? `${err.name} ${err.message}` : String(err)
  return /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS|ChunkLoadError/i.test(
    text,
  )
}

/** 새로고침을 시작했으면 true. 최근에 이미 새로고침했거나 저장소를 못 쓰면 false */
export function reloadForNewVersion(): boolean {
  if (reloading) return true
  try {
    const last = Number(sessionStorage.getItem(RELOAD_KEY) ?? 0)
    if (Date.now() - last < RELOAD_WINDOW_MS) return false
    sessionStorage.setItem(RELOAD_KEY, String(Date.now()))
  } catch {
    // 저장소를 못 쓰면 반복 새로고침을 막을 수 없으므로 새로고침하지 않음
    return false
  }
  reloading = true
  window.location.reload()
  return true
}

/** 조각 받기 실패면 새로고침하고 끝나지 않는 약속을 돌려줌(새로고침 전 오류 화면이 깜박이지 않게) */
export function withChunkReload<T>(factory: () => Promise<T>): Promise<T> {
  return factory().catch((err: unknown) => {
    if (isChunkLoadError(err) && reloadForNewVersion()) return new Promise<T>(() => {})
    throw err
  })
}

/** React.lazy 대신 쓰는 화면 지연 로딩. 새 판 배포 뒤 옛 조각 404면 한 번 새로고침 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function lazyPage<T extends ComponentType<any>>(factory: () => Promise<{ default: T }>) {
  return lazy(() => withChunkReload(factory))
}

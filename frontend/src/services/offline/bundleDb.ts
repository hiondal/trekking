/**
 * 길 정보 묶음(코스 묶음 · 설정 묶음) 휴대폰 안 저장소(IndexedDB).
 * - 받은 파일은 목록(manifest)의 sha256과 같을 때만 저장(다르면 이전 판 그대로 둠, TC-16)
 * - 판 하나는 한 번의 쓰기(트랜잭션)로 통째로 바꿈 → 반쯤 받은 판이 남지 않음
 * - 산에서 전파가 없어도 화면 12 · 13 · 20 · 23 · 24가 이 값으로 그림
 */
import type { ConfigBundle, CourseBundle } from '@/services/api/course'

const DB_NAME = 'swieom-offline'
const DB_VERSION = 1
const STORE = 'bundles'

export interface StoredBundle<T> {
  key: string
  version: number
  sha256: string
  sizeBytes: number
  /** 휴대폰에 저장한 시각(ISO) */
  savedAt: string
  data: T
}

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: 'key' })
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function withStore<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  const db = await openDb()
  try {
    return await new Promise<T | undefined>((resolve, reject) => {
      const tx = db.transaction(STORE, mode)
      const req = fn(tx.objectStore(STORE))
      tx.oncomplete = () => resolve(req ? (req.result as T) : undefined)
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error)
    })
  } finally {
    db.close()
  }
}

export const courseBundleKey = (courseId: string) => `course:${courseId}`
export const CONFIG_BUNDLE_KEY = 'config'
const courseDownloadKey = (courseId: string) => `download:${courseId}`

interface PendingDownload {
  key: string
  attemptId: string
}

/** 실제 묶음과 분리해 둔 받기 상태. 화면을 닫거나 전파가 끊겨도 남음 */
export async function hasUnfinishedCourseDownload(courseId: string): Promise<boolean> {
  return !!(await withStore<PendingDownload>('readonly', (s) => s.get(courseDownloadKey(courseId))))
}

/** 이번 시도를 기록하고 앞서 완료하지 못한 시도가 있었는지 확인 */
export async function beginCourseDownload(courseId: string, attemptId: string): Promise<boolean> {
  const key = courseDownloadKey(courseId)
  const previous = await withStore<PendingDownload>('readwrite', (s) => {
    const req = s.get(key)
    req.onsuccess = () => s.put({ key, attemptId } satisfies PendingDownload)
    return req
  })
  return !!previous
}

/** 지금 시도에 해당하는 표시만 지움. 다른 받기 상태가 남았으면 true */
export async function clearCourseDownload(courseId: string, attemptId: string): Promise<boolean> {
  const key = courseDownloadKey(courseId)
  const previous = await withStore<PendingDownload>('readwrite', (s) => {
    const req = s.get(key)
    req.onsuccess = () => {
      const current = req.result as PendingDownload | undefined
      if (current?.attemptId === attemptId) s.delete(key)
    }
    return req
  })
  return !!previous && previous.attemptId !== attemptId
}

export async function readBundle<T>(key: string): Promise<StoredBundle<T> | null> {
  const v = await withStore<StoredBundle<T>>('readonly', (s) => s.get(key))
  return v ?? null
}

export async function writeBundle<T>(record: StoredBundle<T>): Promise<void> {
  await withStore('readwrite', (s) => {
    s.put(record)
  })
}

/** 코스 묶음 읽기(받은 적 없으면 null) */
export const readCourseBundle = (courseId: string) => readBundle<CourseBundle>(courseBundleKey(courseId))

/** 설정 묶음 읽기(받은 적 없으면 null) */
export const readConfigBundle = () => readBundle<ConfigBundle>(CONFIG_BUNDLE_KEY)

/** 끊긴 기기 · 탈퇴 때 내려받은 길 정보 모두 지움 */
export async function clearBundles(): Promise<void> {
  await withStore('readwrite', (s) => {
    s.clear()
  })
}

/** 받은 바이트의 sha256(16진수 소문자) */
export async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', buf)
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

/** 휴대폰 남은 공간(알 수 없으면 null) */
export async function freeBytes(): Promise<number | null> {
  if (!navigator.storage?.estimate) return null
  const { quota, usage } = await navigator.storage.estimate()
  if (quota == null || usage == null) return null
  return quota - usage
}

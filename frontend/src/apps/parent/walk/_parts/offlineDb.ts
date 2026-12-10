/**
 * 휴대폰 안 대기열(IndexedDB). 전파가 끊겨도 위치 점 · 보낼 일 · 사진을 모아 두었다가
 * 전파가 돌아오면 보냄. 보낸 몫은 바로 지움(서버가 202를 준 뒤)
 */
import type { LocationPoint } from '@/services/api/outing'

const DB_NAME = 'swieom-walk'
const DB_VERSION = 1
export const STORE_POINTS = 'points'
export const STORE_ACTIONS = 'actions'
export const STORE_PHOTOS = 'photos'

export interface QueuedPoint {
  key?: number
  outingId: string
  point: LocationPoint
}

/** 전파가 없을 때 미뤄 둔 요청('우리 쉼' · 위치 멈춤 · 마치기 · 쉼 시작 · 쉬어가자) */
export interface QueuedAction {
  id: string
  outingId: string
  kind: 'REST_SIGNAL' | 'LOCATION_PAUSE' | 'FINISH' | 'REST_START' | 'REST_ALERT'
  body: unknown
  createdAt: string
}

export interface QueuedPhoto {
  photoId: string
  outingId: string
  blob: Blob
  createdAt: string
  status: 'WAITING' | 'UPLOADING' | 'DONE'
  previewUrl?: string
}

let dbPromise: Promise<IDBDatabase> | null = null

function openDb(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise
  dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE_POINTS)) {
        db.createObjectStore(STORE_POINTS, { keyPath: 'key', autoIncrement: true }).createIndex('outingId', 'outingId')
      }
      if (!db.objectStoreNames.contains(STORE_ACTIONS)) {
        db.createObjectStore(STORE_ACTIONS, { keyPath: 'id' }).createIndex('outingId', 'outingId')
      }
      if (!db.objectStoreNames.contains(STORE_PHOTOS)) {
        db.createObjectStore(STORE_PHOTOS, { keyPath: 'photoId' }).createIndex('outingId', 'outingId')
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
  return dbPromise
}

function done<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function tx(store: string, mode: IDBTransactionMode) {
  const db = await openDb()
  return db.transaction(store, mode).objectStore(store)
}

export async function putItem<T>(store: string, value: T): Promise<void> {
  await done((await tx(store, 'readwrite')).put(value))
}

export async function listByOuting<T>(store: string, outingId: string): Promise<T[]> {
  const s = await tx(store, 'readonly')
  return done(s.index('outingId').getAll(IDBKeyRange.only(outingId))) as Promise<T[]>
}

export async function listAll<T>(store: string): Promise<T[]> {
  return done((await tx(store, 'readonly')).getAll()) as Promise<T[]>
}

export async function deleteKeys(store: string, keys: IDBValidKey[]): Promise<void> {
  if (!keys.length) return
  const db = await openDb()
  const t = db.transaction(store, 'readwrite')
  const s = t.objectStore(store)
  keys.forEach((k) => s.delete(k))
  await new Promise<void>((resolve, reject) => {
    t.oncomplete = () => resolve()
    t.onerror = () => reject(t.error)
  })
}

/** 탈퇴 · 연결 끊김 때 휴대폰 안 대기열을 모두 지움 */
export async function clearAll(): Promise<void> {
  const db = await openDb()
  const names = [STORE_POINTS, STORE_ACTIONS, STORE_PHOTOS]
  const t = db.transaction(names, 'readwrite')
  names.forEach((n) => t.objectStore(n).clear())
  await new Promise<void>((resolve, reject) => {
    t.oncomplete = () => resolve()
    t.onerror = () => reject(t.error)
  })
}

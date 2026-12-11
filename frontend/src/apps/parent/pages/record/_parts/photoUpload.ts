/**
 * 29 사진 올리기: 휴대폰 안에서 줄이고(EXIF 위치 정보는 다시 그리면서 빠짐) → 대기열(IndexedDB) →
 * 올리기 주소 발급 → 주소로 PUT → 등록. 전파가 없으면 대기열에 남기고 전파가 돌아오면 다시 올림
 */
import axios from 'axios'
import { toApiFailure } from '@/services/api/apiError'
import { issuePhotoUploadKey, registerPhoto } from '@/services/api/outing'
import { deleteKeys, listByOuting, putItem, STORE_PHOTOS, type QueuedPhoto } from '../../walk/_parts/offlineDb'

/** 올리는 사진 한 장 크기 한도(NFR-P10 '1MB 이하', PhotoUploadKeyRequest.file_size_bytes) */
export const MAX_UPLOAD_BYTES = 1024 * 1024
/** 줄일 때 긴 변 길이 시작값(px) — 한도를 넘으면 단계마다 줄임 */
const LONG_EDGE_STEPS = [2048, 1600, 1280, 1024, 800]
const QUALITY_STEPS = [0.85, 0.75, 0.65, 0.55]
const CONTENT_TYPE = 'image/jpeg'

function canvasBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob((b) => resolve(b), CONTENT_TYPE, quality))
}

/** 사진을 다시 그려 JPEG 로 줄임(사진 속 위치 · 촬영 정보는 남지 않음) */
export async function shrinkPhoto(file: Blob): Promise<Blob> {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
  try {
    for (const edge of LONG_EDGE_STEPS) {
      const k = Math.min(1, edge / Math.max(bmp.width, bmp.height))
      const canvas = document.createElement('canvas')
      canvas.width = Math.round(bmp.width * k)
      canvas.height = Math.round(bmp.height * k)
      canvas.getContext('2d')?.drawImage(bmp, 0, 0, canvas.width, canvas.height)
      for (const q of QUALITY_STEPS) {
        const blob = await canvasBlob(canvas, q)
        if (blob && blob.size <= MAX_UPLOAD_BYTES) return blob
      }
    }
  } finally {
    bmp.close()
  }
  throw new Error('사진을 줄이지 못했어요')
}

export function newPhotoId(): string {
  return `pho_${crypto.randomUUID().replace(/-/g, '').slice(0, 16)}`
}

export async function queuePhoto(outingId: string, blob: Blob): Promise<QueuedPhoto> {
  const item: QueuedPhoto = { photoId: newPhotoId(), outingId, blob, createdAt: new Date().toISOString(), status: 'WAITING' }
  await putItem<QueuedPhoto>(STORE_PHOTOS, item)
  return item
}

export const listQueuedPhotos = (outingId: string) => listByOuting<QueuedPhoto>(STORE_PHOTOS, outingId)

export type UploadOutcome =
  | { kind: 'done'; photoId: string; message: string; registeredCount: number }
  | { kind: 'offline'; photoId: string }
  | { kind: 'rejected'; photoId: string; message: string; code: string | null }

/** 대기열 사진 한 장 올리기. 전파 문제면 대기열에 남기고, 서버가 거절하면 지움 */
export async function uploadOne(item: QueuedPhoto): Promise<UploadOutcome> {
  try {
    const key = await issuePhotoUploadKey(item.outingId, {
      photo_id: item.photoId,
      file_size_bytes: item.blob.size,
      content_type: CONTENT_TYPE,
    })
    const put = await fetch(key.upload_url, { method: 'PUT', body: item.blob, headers: { 'Content-Type': CONTENT_TYPE } })
    if (!put.ok) throw new Error(`upload ${put.status}`)
    const reg = await registerPhoto(item.outingId, { photo_id: item.photoId, photo_key: key.photo_key })
    await deleteKeys(STORE_PHOTOS, [item.photoId])
    return { kind: 'done', photoId: item.photoId, message: reg.message, registeredCount: reg.registered_count }
  } catch (e) {
    const offline = (axios.isAxiosError(e) && !e.response) || e instanceof TypeError || !navigator.onLine
    if (offline) return { kind: 'offline', photoId: item.photoId }
    if (axios.isAxiosError(e) && e.response) {
      await deleteKeys(STORE_PHOTOS, [item.photoId])
      const f = toApiFailure(e)
      return { kind: 'rejected', photoId: item.photoId, message: f.message, code: f.code ?? null }
    }
    // 올리기 주소 PUT 실패(기한 지남 등)는 대기열에 남겨 다음에 새 주소로 다시 올림
    return { kind: 'offline', photoId: item.photoId }
  }
}

/** 대기 중 사진을 모두 올려 봄(27 · 29 · 32 를 열 때, 전파가 돌아올 때) */
export async function flushPhotos(outingId: string): Promise<UploadOutcome[]> {
  const items = await listQueuedPhotos(outingId)
  const out: UploadOutcome[] = []
  for (const it of items) {
    const r = await uploadOne(it)
    out.push(r)
    if (r.kind === 'offline') break
  }
  return out
}

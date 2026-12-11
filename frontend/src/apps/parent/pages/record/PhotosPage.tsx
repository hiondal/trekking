/**
 * 29 사진 남기기. 두 분 휴대폰 사진이 같은 나들이 하나에 모임.
 * 사진은 휴대폰 안에서 다시 그려 1MB 아래로 줄이고(사진 속 위치 정보 없음) 대기열에 먼저 둠 →
 * 전파가 있으면 바로, 없으면 '대기 중'으로 두었다가 전파가 돌아오면 저절로 올림.
 * 최대 장수는 서버 설정값 — 넘으면 서버 안내 문장(409)을 그대로 보여 줌
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import Banner from '@/components/common/Banner'
import Button from '@/components/common/Button'
import Icon from '@/components/common/Icon'
import ListRow from '@/components/common/ListRow'
import TopBar from '@/components/common/TopBar'
import { Cta, Headline, SectionTitle } from '@/components/common/Text'
import { useUiStore } from '@/store'
import { P2 } from '../walk/_parts/paths'
import { useWalkStore } from '../walk/_parts/walkStore'
import { listQueuedPhotos, queuePhoto, shrinkPhoto, uploadOne, type UploadOutcome } from './_parts/photoUpload'
import { recordKeys } from './_parts/useRecord'

type CellState = 'done' | 'up' | 'wait'
interface Cell {
  photoId: string
  url: string
  state: CellState
}

export default function PhotosPage() {
  const { outingId = '' } = useParams()
  const [sp] = useSearchParams()
  const fromMemory = sp.get('from') === 'memory'
  const navigate = useNavigate()
  const qc = useQueryClient()
  const showToast = useUiStore((s) => s.showToast)
  const [cells, setCells] = useState<Cell[]>([])
  const [limitMsg, setLimitMsg] = useState<string | null>(null)
  const [lastMsg, setLastMsg] = useState<string | null>(null)
  const [registered, setRegistered] = useState<number | null>(null)
  const [preparing, setPreparing] = useState(false)
  const [offline, setOffline] = useState(!navigator.onLine)
  const camRef = useRef<HTMLInputElement>(null)
  const galRef = useRef<HTMLInputElement>(null)
  const urls = useRef<string[]>([])
  const running = useRef(false)


  const apply = useCallback((r: UploadOutcome) => {
    if (r.kind === 'done') {
      setCells((cs) => cs.map((c) => (c.photoId === r.photoId ? { ...c, state: 'done' } : c)))
      setRegistered(r.registeredCount)
      setLastMsg(r.message)
      setOffline(false)
    } else if (r.kind === 'offline') {
      setCells((cs) => cs.map((c) => (c.photoId === r.photoId ? { ...c, state: 'wait' } : c)))
      setOffline(true)
    } else {
      setCells((cs) => cs.filter((c) => c.photoId !== r.photoId))
      setLimitMsg(r.message)
    }
  }, [])

  /** 대기열 사진을 차례로 올림(한 번에 하나) */
  const pump = useCallback(async () => {
    if (running.current) return
    running.current = true
    try {
      for (;;) {
        const items = await listQueuedPhotos(outingId)
        const next = items.find((i) => i.status !== 'DONE')
        if (!next) break
        setCells((cs) => cs.map((c) => (c.photoId === next.photoId ? { ...c, state: 'up' } : c)))
        const r = await uploadOne(next)
        apply(r)
        if (r.kind === 'offline') break
      }
    } finally {
      running.current = false
    }
  }, [outingId, apply])

  // 전파가 없을 때도 [다 골랐어요] 뒤 화면(27 · 32)으로 넘어갈 수 있게 미리 받아 둠
  useEffect(() => {
    void import('./ResultPage')
    void import('./MemoryPage')
  }, [])

  // 이전에 대기 중으로 남은 사진을 불러와 이어 올림
  useEffect(() => {
    let alive = true
    void listQueuedPhotos(outingId).then((items) => {
      if (!alive) return
      const restored = items.map((i) => {
        const url = URL.createObjectURL(i.blob)
        urls.current.push(url)
        return { photoId: i.photoId, url, state: 'wait' as const }
      })
      setCells((cs) => [...restored.filter((r) => !cs.some((c) => c.photoId === r.photoId)), ...cs])
      void pump()
    })
    const onOnline = () => void pump()
    window.addEventListener('online', onOnline)
    const list = urls.current
    return () => {
      alive = false
      window.removeEventListener('online', onOnline)
      list.forEach((u) => URL.revokeObjectURL(u))
    }
  }, [outingId, pump])

  const addFiles = async (files: FileList | null) => {
    if (!files?.length) return
    setPreparing(true)
    try {
      for (const f of Array.from(files)) {
        try {
          const blob = await shrinkPhoto(f)
          const item = await queuePhoto(outingId, blob)
          const url = URL.createObjectURL(blob)
          urls.current.push(url)
          setCells((cs) => [...cs, { photoId: item.photoId, url, state: 'wait' }])
        } catch {
          showToast('이 사진은 올릴 수 없어요', 'alert')
        }
      }
    } finally {
      setPreparing(false)
    }
    void pump()
  }

  const finish = () => {
    if (cells.some((c) => c.state === 'done') || registered) {
      useWalkStore.getState().patch(outingId, { leftPhoto: true })
    }
    void qc.invalidateQueries({ queryKey: recordKeys.memory(outingId) })
    void qc.invalidateQueries({ queryKey: recordKeys.points })
    navigate(fromMemory ? P2.memory(outingId) : P2.result(outingId), { replace: true })
    const waiting = cells.filter((c) => c.state !== 'done').length
    if (waiting) showToast(`${waiting}장은 전파가 돌아오면 올려요`, 'clock')
    else if (lastMsg) showToast(lastMsg, 'coin')
  }

  const doneN = cells.filter((c) => c.state === 'done').length
  const upN = cells.filter((c) => c.state === 'up').length
  const waitN = cells.filter((c) => c.state === 'wait').length
  let status: { icon: 'checkCircle' | 'upload' | 'clock'; text: string } | null = null
  if (cells.length) {
    if (!upN && !waitN) status = { icon: 'checkCircle', text: `${doneN}장 모두 올렸어요` }
    else if (upN) status = { icon: 'upload', text: `올리는 중 ${doneN + upN}/${cells.length}${waitN ? ` · ${waitN}장 대기 중` : ''}` }
    else status = { icon: 'clock', text: `${waitN}장 대기 중 · 전파가 돌아오면 올려요` }
  }

  return (
    <div className="scr" aria-label="사진 남기기">
      <TopBar title="사진 남기기" back={fromMemory ? P2.memory(outingId) : P2.result(outingId)} />
      <div className="scr-body">
        <Headline title="오늘 사진을 모아요" text="두 분 사진이 한 나들이에 모여요" />
        <input
          ref={camRef}
          type="file"
          accept="image/*"
          capture="environment"
          hidden
          onChange={(e) => {
            void addFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <input
          ref={galRef}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => {
            void addFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <div className="list mt-16">
          <ListRow icon="camera" tone="primary" title="카메라로 지금 찍기" onClick={() => camRef.current?.click()} />
          <ListRow
            icon="image"
            tone="primary"
            title="사진첩에서 고르기"
            sub="여러 장을 한 번에 골라도 돼요"
            onClick={() => galRef.current?.click()}
          />
        </div>
        {offline && waitN ? (
          <div className="mt-16">
            <Banner tone="warn" icon="signalLow" title="전파가 없어 휴대폰에 먼저 모아 둬요" text="전파가 돌아오면 저절로 올려요" />
          </div>
        ) : null}
        {limitMsg ? (
          <div className="mt-16">
            <Banner tone="info" icon="info" role="alert" text={limitMsg} />
          </div>
        ) : null}
        <SectionTitle>
          고른 사진{' '}
          <span className="body-sm sub num" style={{ fontWeight: 600 }}>
            {cells.length}장{registered != null ? ` · 이 나들이 ${registered}장` : ''}
          </span>
        </SectionTitle>
        <div className="photo-grid" style={{ gap: 8 }}>
          {cells.map((c) =>
            c.state === 'done' ? (
              <div
                key={c.photoId}
                className="photo"
                role="img"
                aria-label="올린 사진"
                style={{ backgroundImage: `url('${c.url}')`, backgroundSize: 'cover', backgroundPosition: 'center' }}
              />
            ) : (
              <div
                key={c.photoId}
                role="img"
                aria-label={c.state === 'up' ? '올리는 중인 사진' : '대기 중인 사진'}
                style={{ position: 'relative', aspectRatio: '1', borderRadius: 'var(--radius-md)', overflow: 'hidden', background: 'var(--surface)' }}
              >
                <div
                  style={{
                    position: 'absolute',
                    inset: 0,
                    opacity: 0.5,
                    backgroundImage: `url('${c.url}')`,
                    backgroundSize: 'cover',
                    backgroundPosition: 'center',
                  }}
                />
                <span style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <span className="ibox sm" style={{ background: 'var(--surface)', color: 'var(--ink-sub)' }}>
                    <Icon name={c.state === 'up' ? 'upload' : 'clock'} />
                  </span>
                </span>
              </div>
            ),
          )}
          <button type="button" className="photo-add" disabled={preparing} onClick={() => galRef.current?.click()}>
            <Icon name="plus" />
            <span>{preparing ? '준비 중' : '더하기'}</span>
          </button>
        </div>
        {status ? (
          <p className="row-flex body-sm sub" role="status" style={{ margin: '12px 4px 0', gap: 8 }}>
            <Icon name={status.icon} />
            <span>{status.text}</span>
          </p>
        ) : null}
        <p className="legal-line mt-24">
          <Icon name="info" />
          <span>사진 속 위치 정보는 지우고 올려요</span>
        </p>
      </div>
      <Cta note={cells.length ? undefined : '사진을 하나 넣어 주세요'}>
        <Button disabled={!cells.length} onClick={finish}>
          다 골랐어요
        </Button>
      </Cta>
    </div>
  )
}

import { useEffect, useState } from 'react'
import { formatRemain } from '../format'

/** 풀리는 시각까지 남은 시간을 1초마다 줄여 보임. 0이 되면 onEnd */
export default function Countdown({ until, onEnd }: { until: number; onEnd: () => void }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])
  const left = Math.max(0, Math.round((until - now) / 1000))
  useEffect(() => {
    if (left === 0) onEnd()
  }, [left, onEnd])
  return <div className="ch-sub ch-num" style={{ paddingLeft: 30, font: '400 18px/1.5 var(--font-sans)' }}>{formatRemain(left)} 남음</div>
}

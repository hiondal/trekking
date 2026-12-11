import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Button, Choice, Choices, ErrorLine, Sheet } from '@/components/common'
import { useSaveCourse, useSavedCourses } from '@/hooks/useCourse'
import { useToast } from '@/hooks/useToast'
import { errorMessage } from '@/services/api'
import { dateLabel, isoDate } from '../../format'
import { P1 } from '../../paths'
import { useCourseView } from './useCourseView'

type When = 'week' | 'next' | 'pick' | 'none'

const DAY = 86_400_000

/** 이번 주말 · 다음 주말(토요일. 주말 중이면 오늘이 이번 주말) 날짜 */
export function weekendDates(today: Date): { week: string; next: string } {
  const t = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  const dow = t.getDay()
  const week = dow === 0 || dow === 6 ? t : new Date(t.getTime() + (6 - dow) * DAY)
  const after = new Date(week.getTime() + DAY)
  const next = new Date(after.getTime() + ((6 - after.getDay() + 7) % 7) * DAY)
  return { week: isoDate(week), next: isoDate(next) }
}

/** 14 다음에 갈 길 담기(코스 상세 위 아래 창). 같은 길을 다시 담으면 날짜만 바뀜 */
export default function SaveSheet() {
  const { courseId = '' } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const view = useCourseView(courseId)
  const saved = useSavedCourses()
  const save = useSaveCourse(courseId)
  const today = new Date()
  const { week, next } = weekendDates(today)
  const existing = saved.data?.items.find((c) => c.course_id === courseId)
  const again = !!existing
  const [touched, setTouched] = useState<When | null>(null)
  const [picked, setPicked] = useState('')
  const [err, setErr] = useState<string | null>(null)

  const initial: When = !existing ? 'week' : !existing.planned_date ? 'none' : existing.planned_date === week ? 'week' : existing.planned_date === next ? 'next' : 'pick'
  const when = touched ?? initial
  const pickedDate = picked || (when === 'pick' && existing?.planned_date ? existing.planned_date : '')
  const close = () => navigate(P1.course(courseId), { replace: true })

  const submit = () => {
    const date = when === 'week' ? week : when === 'next' ? next : when === 'pick' ? pickedDate : null
    if (when === 'pick' && !date) {
      setErr('날짜를 골라 주세요')
      return
    }
    if (date && date < isoDate(today)) {
      setErr('지난 날은 고를 수 없어요')
      return
    }
    setErr(null)
    save.mutate(date, {
      onSuccess: () => {
        close()
        toast(again ? '날짜를 바꿨어요. 메인에서 두 분 모두 볼 수 있어요' : '담았어요. 메인에서 두 분 모두 볼 수 있어요')
      },
      onError: (e) => setErr(errorMessage(e, '담지 못했어요. 다시 눌러 주세요')),
    })
  }

  return (
    <Sheet onClose={close} labelledBy="save-title">
      <h2 id="save-title">언제 갈까요?</h2>
      <p className="sheet-text">{again ? '이미 담은 길이에요. 날짜만 바꿀게요' : `${view.name ?? '이 길'}을 다음에 갈 길로 담아요`}</p>
      <Choices label="언제 갈지">
        <Choice title="이번 주말" sub={dateLabel(week)} checked={when === 'week'} onToggle={() => setTouched('week')} />
        <Choice title="다음 주말" sub={dateLabel(next)} checked={when === 'next'} onToggle={() => setTouched('next')} />
        <Choice title="날짜 고르기" sub={pickedDate ? `${dateLabel(pickedDate)} 고름` : '달력에서 골라요'} checked={when === 'pick'} onToggle={() => setTouched('pick')} />
        <Choice title="날짜 없이 담기" sub="날짜는 나중에 정해요" checked={when === 'none'} onToggle={() => setTouched('none')} />
      </Choices>
      {when === 'pick' ? (
        <div className="field mt-12">
          <label className="label" htmlFor="save-date">
            가고 싶은 날(지난 날은 고를 수 없어요)
          </label>
          <div className="input-box">
            <input id="save-date" type="date" min={isoDate(today)} value={pickedDate} onChange={(e) => setPicked(e.target.value)} />
          </div>
        </div>
      ) : null}
      {err ? (
        <div className="mt-12">
          <ErrorLine>{err}</ErrorLine>
        </div>
      ) : null}
      <div className="mt-24 stack">
        <Button icon="bookmark" loading={save.isPending} onClick={submit}>
          {again ? '날짜 바꾸기' : '담기'}
        </Button>
        <Button kind="ghost" onClick={close}>
          닫기
        </Button>
      </div>
    </Sheet>
  )
}

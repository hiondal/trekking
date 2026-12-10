import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toApiFailure } from '@/services/api/apiError'
import { setChildLinkKey } from '@/services/api/child'
import { digitsOf, isValidPhone, maskPhone } from '../format'
import { useRegisterParents } from '../hooks/useChild'
import { useChildStore, type ParentEntry } from '../store'
import { Badge, Banner, Btn, Chips, CtaNote, Choice, Dialog, Headline, PhoneField, Steps, TextField } from '../_parts/Controls'
import Icon from '../_parts/Icon'
import Screen from '../_parts/Screen'

const CALLS = ['엄마', '아빠', '직접 쓰기']
const CUSTOM = '직접 쓰기'
const CALL_ITEMS = CALLS.map((c) => ({ value: c, label: c }))
const ORDER = ['첫째 분', '둘째 분']

interface Errors {
  phones: [string, string]
  calls: [string, string]
  me: string
}
const NO_ERRORS: Errors = { phones: ['', ''], calls: ['', ''], me: '' }

/** 40 부모님 번호 등록. 번호를 보내기 전 번호마다 41(아래 창)에서 한 번 더 확인함 */
export default function Page40Register() {
  const navigate = useNavigate()
  const register = useRegisterParents()
  const setSignup = useChildStore((s) => s.setSignup)
  const [calls, setCalls] = useState<[string, string]>(['엄마', '아빠'])
  const [customs, setCustoms] = useState<[string, string]>(['', ''])
  const [phones, setPhones] = useState<[string, string]>(['', ''])
  const [mePhone, setMePhone] = useState('')
  const [agreeMine, setAgreeMine] = useState(false)
  const [agreeNotice, setAgreeNotice] = useState(false)
  const [errors, setErrors] = useState<Errors>(NO_ERRORS)
  const [sheet, setSheet] = useState<'none' | 'agree' | 'confirm'>('none')
  const [confirmIdx, setConfirmIdx] = useState(0)
  const [failure, setFailure] = useState('')

  const appellation = (i: number) => (calls[i] === CUSTOM ? customs[i].trim() : calls[i])
  const setAt = <T,>(arr: [T, T], i: number, v: T): [T, T] => (i === 0 ? [v, arr[1]] : [arr[0], v])
  const ready = agreeMine && agreeNotice

  const validate = (): boolean => {
    const next: Errors = { phones: ['', ''], calls: ['', ''], me: '' }
    const bad = '010으로 시작하는 11자리를 넣어 주세요'
    for (const i of [0, 1]) {
      if (!isValidPhone(phones[i])) next.phones[i] = bad
      if (!appellation(i)) next.calls[i] = '호칭을 적어 주세요'
    }
    if (!next.phones[0] && !next.phones[1] && digitsOf(phones[0]) === digitsOf(phones[1])) {
      next.phones[1] = '두 분 번호가 같아요. 다시 확인해 주세요'
    }
    if (!isValidPhone(mePhone)) next.me = bad
    setErrors(next)
    return ![...next.phones, ...next.calls, next.me].some(Boolean)
  }

  const onNext = () => {
    setFailure('')
    if (!validate()) return
    setConfirmIdx(0)
    setSheet('confirm')
  }

  const submit = () => {
    setSheet('none')
    register.mutate(
      {
        parents: [0, 1].map((i) => ({ phone_number: digitsOf(phones[i]), appellation: appellation(i) })),
        child_phone_number: digitsOf(mePhone),
        child_phone_consent: agreeMine,
        parents_notified: agreeNotice,
      },
      {
        onSuccess: (res) => {
          const parents: ParentEntry[] = res.results.map((r, i) => ({
            appellation: r.appellation,
            phone: digitsOf(phones[i]),
            status: r.status,
            confirmed: false,
          }))
          setChildLinkKey(res.child_link_key)
          setSignup(parents, digitsOf(mePhone))
          if (parents.every((p) => p.status === 'ALREADY_REGISTERED')) {
            setErrors({
              phones: parents.map(() => '이미 가입되어 있어요') as [string, string],
              calls: ['', ''],
              me: '',
            })
            return
          }
          navigate('/c/42')
        },
        onError: (e) => setFailure(toApiFailure(e).message),
      },
    )
  }

  const confirmCall = appellation(confirmIdx)
  const note = !ready ? '아래 두 칸을 모두 고르면 다음으로 갈 수 있어요' : ''

  return (
    <Screen
      title="부모님 번호 등록"
      cta={
        <>
          {note && <CtaNote>{note}</CtaNote>}
          {failure && <Banner tone="warn" icon="alert">{failure}</Banner>}
          <Btn disabled={!ready || register.isPending} onClick={onNext}>
            {register.isPending ? '보내는 중이에요' : '다음'}
          </Btn>
        </>
      }
    >
      <Steps now={1} total={4} />
      <Headline title="부모님 두 분 번호를 넣어 주세요" sub="두 분이 각자 휴대폰으로 써요" />
      <div className="ch-stack ch-mt-16">
        {[0, 1].map((i) => (
          <div className="ch-card" key={i}>
            <div className="ch-card-title">{ORDER[i]}</div>
            <div className="ch-label ch-mt-12">호칭</div>
            <div className="ch-mt-8">
              <Chips label={`${ORDER[i]} 호칭`} items={CALL_ITEMS} value={calls[i]} onPick={(v) => setCalls(setAt(calls, i, v))} />
            </div>
            {calls[i] === CUSTOM && (
              <div className="ch-mt-12">
                <TextField
                  label="호칭 직접 쓰기"
                  value={customs[i]}
                  maxLength={6}
                  placeholder="예: 어머니"
                  error={errors.calls[i]}
                  onChange={(v) => setCustoms(setAt(customs, i, v))}
                />
              </div>
            )}
            <div className="ch-mt-16">
              <PhoneField
                label="휴대폰 번호"
                value={phones[i]}
                error={errors.phones[i]}
                help={errors.phones[i] === '이미 가입되어 있어요' ? '이 번호는 여기서 멈춰요' : undefined}
                onChange={(v) => setPhones(setAt(phones, i, v))}
              />
            </div>
          </div>
        ))}
        <div className="ch-card">
          <div className="ch-card-title">내 번호</div>
          <div className="ch-mt-12">
            <PhoneField
              label="내 휴대폰 번호"
              value={mePhone}
              error={errors.me}
              help="부모님 연결 요청과 응원 안내 문자에만 써요"
              onChange={setMePhone}
            />
          </div>
        </div>
      </div>
      <h2 className="ch-section-title">넣기 전에 확인해 주세요</h2>
      <div className="ch-choices" role="group" aria-label="넣기 전에 확인">
        <Choice mode="check" label="내 휴대폰 번호를 모으고 쓰는 데 동의해요" sub="꼭 골라야 해요" checked={agreeMine} onClick={() => setAgreeMine(!agreeMine)} />
        <Choice mode="check" label="부모님께 알리고 넣는 정보예요" sub="부모님께 미리 말씀드렸어요" checked={agreeNotice} onClick={() => setAgreeNotice(!agreeNotice)} />
      </div>
      <button type="button" className="ch-link-btn ch-mt-8" onClick={() => setSheet('agree')}>
        내 번호를 어디에 쓰는지 보기 <Icon name="chevron" />
      </button>

      <Dialog open={sheet === 'agree'} onClose={() => setSheet('none')} variant="sheet" labelledBy="agree-title">
        <h2 id="agree-title">내 번호는 이렇게 써요</h2>
        <p className="ch-sheet-text">부모님 번호와 따로, 내 번호를 쓰는 데 동의를 받아요</p>
        <ul className="ch-bullets">
          {['부모님 연결 요청과 응원 안내 문자를 보낼 때만 써요', '광고 문자는 보내지 않아요', '동의한 때를 기록해 둬요. 부모님 동의와는 따로 남아요'].map((t) => (
            <li key={t}><Icon name="check" /><span>{t}</span></li>
          ))}
        </ul>
        <div className="ch-mt-24"><Btn onClick={() => setSheet('none')}>확인했어요</Btn></div>
      </Dialog>

      <Dialog open={sheet === 'confirm'} onClose={() => setSheet('none')} variant="sheet" labelledBy="confirm-title">
        <div className="ch-row-flex" style={{ justifyContent: 'space-between' }}>
          <span className="ch-label">번호 다시 확인</span>
          <Badge tone="primary">{confirmIdx + 1} / 2</Badge>
        </div>
        <h2 id="confirm-title" className="ch-mt-12">{confirmCall} 번호가 맞나요?</h2>
        <div className="ch-big-number" aria-label={`${confirmCall} 번호 ${maskPhone(phones[confirmIdx]).replace(/\*/g, '별표')}`}>
          {maskPhone(phones[confirmIdx])}
        </div>
        <p className="ch-sheet-text" style={{ textAlign: 'center' }}>맞으면 이 번호로 확인 문자를 보내요</p>
        <div className="ch-stack">
          <Btn onClick={() => (confirmIdx === 0 ? setConfirmIdx(1) : submit())}>맞아요</Btn>
          <Btn kind="secondary" onClick={() => setSheet('none')}>아니에요, 고칠게요</Btn>
        </div>
      </Dialog>
    </Screen>
  )
}

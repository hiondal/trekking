import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { getRuntimeConfig } from '@/config/runtime'
import { toApiFailure } from '@/services/api/apiError'
import { useLogin } from '../hooks/useAdmin'
import { useAdminStore } from '../store'
import { Banner, Btn, Field } from '../_parts/Controls'

/** 60 운영자 로그인. 지금은 로컬 대체 로그인(시드 계정). 외부 인증(Cognito)은 '나중에 설정' */
export default function Page60Login() {
  const navigate = useNavigate()
  const session = useAdminStore((s) => s.session)
  const signIn = useAdminStore((s) => s.signIn)
  const login = useLogin()
  const [id, setId] = useState('')
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const local = getRuntimeConfig().OPS_AUTH_MODE === 'local'

  if (session) return <Navigate to={session.roles.includes('COURSE_MANAGER') ? '/admin/61' : '/admin/64'} replace />

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (!id.trim() || !code) return setError('운영자 번호와 접속 암호를 넣어 주세요')
    login.mutate(
      { id: id.trim(), code },
      {
        onSuccess: (res) => {
          if (res.roles.length === 0) return setError('이 계정에는 받은 역할이 없어요. 관리자에게 요청해 주세요')
          signIn({ accessToken: res.access_token, operatorId: res.operator_id, roles: res.roles, expiresAt: Date.now() + res.access_token_expires_in * 1000 })
          navigate(res.roles.includes('COURSE_MANAGER') ? '/admin/61' : '/admin/64', { replace: true })
        },
        onError: (err) => setError(toApiFailure(err).message),
      },
    )
  }

  return (
    <main id="main" className="ad-login">
      <section className="ad-login-box" aria-labelledby="login-title">
        <h1 className="ad-title" id="login-title">쉬엄쉬엄 운영</h1>
        {error && <Banner tone="danger">{error}</Banner>}
        {local ? (
          <form className="ad-stack" onSubmit={onSubmit} noValidate>
            <Field label="운영자 번호" value={id} autoComplete="username" onChange={(e) => setId(e.target.value)} />
            <Field label="접속 암호" type="password" value={code} autoComplete="current-password" onChange={(e) => setCode(e.target.value)} />
            <Btn type="submit" disabled={login.isPending}>{login.isPending ? '확인 중이에요' : '로그인'}</Btn>
            <p className="ad-hint" style={{ margin: 0 }}>개발 · 시험용 로그인이에요. 회사 계정 로그인은 나중에 설정해요</p>
          </form>
        ) : (
          <Banner tone="info">회사 계정 로그인은 아직 설정되지 않았어요. 관리자에게 문의해 주세요</Banner>
        )}
        <hr style={{ border: 0, borderTop: '1px solid var(--line)', width: '100%' }} />
        <div className="ad-stack" style={{ gap: 'var(--space-2)' }}>
          <p style={{ margin: 0, fontWeight: 700 }}>역할에 따라 보이는 메뉴가 달라요</p>
          <ul className="ad-roles">
            <li>코스 관리: 코스 등록 · 쉼터 확인 · 통제 정보</li>
            <li>개인정보 열람: 권리 요청</li>
          </ul>
        </div>
      </section>
    </main>
  )
}

/** 화면 20 ~ 37 경로(routes.part2.tsx 와 같은 모양) + 이 화면들이 가는 다른 화면 경로 */
const e = encodeURIComponent

export const P2 = {
  walk: (id: string) => `/outings/${e(id)}/walk`, // 20
  finish: (id: string) => `/outings/${e(id)}/walk/finish`, // 26
  rest: (id: string, restId: string) => `/outings/${e(id)}/rest/${e(restId)}`, // 21
  signal: (id: string) => `/outings/${e(id)}/signal`, // 22
  toilet: (id: string) => `/outings/${e(id)}/toilet`, // 23
  path: (id: string, kind: PathKind, target?: string) =>
    `/outings/${e(id)}/path/${kind}${target ? `?to=${e(target)}` : ''}`, // 24
  sos: (id: string) => `/outings/${e(id)}/sos`, // 25
  result: (id: string) => `/outings/${e(id)}/result`, // 27
  review: (id: string) => `/outings/${e(id)}/review`, // 28
  photos: (id: string) => `/outings/${e(id)}/photos`, // 29
  survey: (id: string) => `/outings/${e(id)}/survey`, // 30
  done: (id: string) => `/outings/${e(id)}/done`, // 31
  memory: (id: string) => `/memories/${e(id)}`, // 32
  points: () => '/points', // 33
  me: () => '/me', // 34
  requests: () => '/me/requests', // 35
  withdraw: () => '/me/withdraw', // 36
  disconnect: () => '/me/disconnect', // 37
} as const

/** 24 걷는 길 보기 종류: 쉼터 · 화장실 가는 길, 내려가는 길, 코스로 돌아가는 길 */
export type PathKind = 'shelter' | 'down' | 'back'

/** 데브-프론트 A 화면(01 ~ 19) 가운데 이 화면들에서 가는 곳 */
export const P1 = {
  main: '/', // 07 메인
  intro: '/intro', // 01 앱 소개(탈퇴 뒤)
  visibility: '/visibility', // 10 자녀에게 보이는 것
  connect: '/connect', // 02 휴대폰 연결
} as const

/** 부모님 앱 화면 01 ~ 19 경로(데브-프론트 A). 20 ~ 37은 walk/_parts/paths.ts(P2) */
const e = encodeURIComponent

export const P1 = {
  intro: '/intro', // 01
  connect: '/connect', // 02
  consent: '/consent', // 03
  profile: '/consent/profile', // 04
  pinNew: '/pin/new', // 05
  pin: '/pin', // 06
  main: '/', // 07
  region: '/region', // 08(메인 위 아래 창)
  connection: (requestId: string) => `/connections/${e(requestId)}`, // 09
  visibility: '/visibility', // 10
  course: (courseId: string) => `/courses/${e(courseId)}`, // 11
  shelters: (courseId: string) => `/courses/${e(courseId)}/shelters`, // 12
  shelter: (courseId: string, shelterId: string) => `/courses/${e(courseId)}/shelters/${e(shelterId)}`, // 13
  save: (courseId: string) => `/courses/${e(courseId)}/save`, // 14(코스 상세 위 아래 창)
  download: (courseId: string, outingId?: string) => `/courses/${e(courseId)}/download${outingId ? `?outingId=${e(outingId)}` : ''}`, // 15
  waiting: (outingId: string) => `/outings/${e(outingId)}/waiting`, // 16
  invitation: (outingId: string) => `/invitations/${e(outingId)}`, // 17
  locationConsent: (outingId: string) => `/outings/${e(outingId)}/location-consent`, // 18
  startCheck: (outingId: string) => `/outings/${e(outingId)}/start`, // 19
  // 20 ~ 37(데브-프론트 B)
  walk: (outingId: string) => `/outings/${e(outingId)}/walk`,
  memory: (outingId: string) => `/memories/${e(outingId)}`,
  points: '/points',
  me: '/me',
  requests: '/me/requests', // 35(내 정보 위 아래 창)
  withdraw: '/me/withdraw', // 36
  disconnect: '/me/disconnect', // 37
} as const

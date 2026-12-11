# 프로토타입 커버리지 사전 점검 결과 (Phase 3 / Step 1 PREV_ACTION)

> 작성: 가디언(QA) / 작성일: 2026-12-11  
> 범위: 가이드 `prototype-coverage.md`의 '사전 점검 모드'(절차 1 · 3 · 4 · 7, 화면만). 기능 동작 · 연결성은 전체 검증(Step 4) 몫  
> 검증자는 코드 수정 없이 리포트만 작성함

## 요약

- 프로토타입 경로: `docs/plan/design/uiux/prototype-v2/` (부모님 · 자녀 48화면, `index.html` 하나에 `#/번호` 방식)  
  + 운영자 5화면은 v2에 없어 v1 `docs/plan/design/uiux/prototype/60 ~ 64-*.html` 사용(dev-plan 5장 결정과 동일)
- 검증 모드: 사전 점검 (프론트 dev 서버 3000 + Prism 4011 ~ 4013 프록시, 환경변수로만 지정)
- 화면 커버리지: **53 / 53 (100%)** — MISSING 0건
- UI 비교: 레이아웃 · 네비게이션 DIFF **0건**, 그 밖의 DIFF(Minor) 6건, 시각 확인 불가 3건(08 · 41 · 49, 사유 아래)
- 판정: **통과** (화면 커버리지 100% + 레이아웃 · 네비게이션 DIFF 0)
- 한계(정직한 기록):  
  - 데이터 값은 비교 대상 아님. 개발 화면은 Prism 예시 응답을 받으므로 목록 길이 · 문구 · 상태 분기가 시안과 다른 것은 DIFF로 세지 않음  
  - 화면마다 기본 상태 1컷씩만 비교함(상태 변형 약 230개는 Step 4 기능 대조에서 확인)  
  - 인증은 브라우저에서 저장소(store)에 시험 토큰을 주입해 통과시킴(실제 로그인 흐름 아님)

## 제외 파일

| 파일 | 제외 사유 |
|------|-----------|
| `prototype-v2/index.html` | 시안 보는 틀(왼쪽 화면 목록 · 휴대폰 틀 · 오른쪽 설명). 화면 자체 아님 |
| `prototype-v2/css/*.css` | 스타일 파일 3개(tokens · app · shell) |
| `prototype-v2/js/core.js` · `icons.js` · `shell.js` | 공통 스크립트. 화면 목록 · 이동 · 부품 정의 |
| `prototype-v2/images/*.jpg` | 그림 8장 |
| `prototype-v2/README.md` · `개발규칙.md` | 안내 문서 |
| `flow-script.html` | v2에 없음(v1 폴더에만 있어 사전 점검 대상 아님) |

화면 정의 위치: `js/screens/{onboarding,main,course,walk,record,me,child}.js`의 `App.define('번호')` 48개 +  
`core.js`의 `App.catalog`(48개)로 일치 확인함.  
참고: v2 화면 번호는 01 ~ 37 · 40 ~ 50(38 · 39 없음). 운영자 60 ~ 64는 v1 html 5개.

## 1. 화면 인벤토리

### 1.1 화면 (53개)

| 그룹 | 화면 ID | 화면명 | 화면 상태(하위 ID, 시안 variants 기준) |
|------|---------|--------|-----------------------------------------|
| 부모님 처음 | SCR-01 | 앱 소개 | 1 · 2 · 3장 |
| | SCR-02 | 휴대폰 연결 | 자동 채움 · 틀림 · 잠김 · 만료 · 끊긴 휴대폰 · 다시 받기(아래 창) |
| | SCR-03 | 개인정보 동의 | 체크 · 자세히 · 체크 없이 누름 · 동의 안 함(확인 창) |
| | SCR-04 | 내 정보 확인 | 고칠게요 · 이름 규칙 안내 · 체크 없이 누름 |
| | SCR-05 | 간편 핀 만들기 | 입력 중 · 다시 넣기 · 불일치 · 쉬운 숫자 |
| | SCR-06 | 간편 핀 입력 | 입력 중 · 틀림 · 잠김 3단계 |
| 메인 · 코스 | SCR-07 | 메인 | 특보 · 연결 요청 · 예정 코스 · 한 분만 연결 · 날씨 실패 · 지역 미설정 · 첫 나들이 전 |
| | SCR-08 | 지역 고르기 | (메인 위 아래 창) |
| | SCR-09 | 자녀 연결 요청 | - |
| | SCR-10 | 자녀에게 보이는 것 | 응원만 켬 · 셋 다 켬 |
| | SCR-11 | 코스 상세 | 통제 중 · 통제 정보 실패 · 배우자 기다림 · 특보 |
| | SCR-12 | 쉼터 목록 | 다시 확인 중 · 미확인 |
| | SCR-13 | 쉼터 상세 | 벤치 · 화장실 · 그늘막 · 찻집 · 도착점 · 다시 확인 · 미확인 · 제보 뒤 |
| | SCR-14 | 다음에 갈 길 담기 | (코스 상세 위 아래 창) 날짜 고르기 · 이미 담음 |
| | SCR-15 | 길 정보 내려받기 | 받는 중 · 덜 됨 · 완료 · 멈춤 · 실패 · 공간 부족 · 새로 받기 |
| 함께 걷기 | SCR-16 ~ 19 | 함께 걷기 요청 · 참여 요청 · 위치 동의 · 시작 확인 | 각 2 ~ 10개 상태 |
| | SCR-20 | 함께 걷기 | 곧 쉼터 · 늦은 알림 · 하산 · 길 벗어남 · 전파 약함 · 위치 멈춤 · 배우자 위치 · 지나침 · 설정 창 |
| | SCR-21 ~ 26 | 쉬는 중 · 우리 쉼 · 가까운 쉼터 · 걷는 길 · 119 · 마치기 확인 | 각 3 ~ 8개 상태 |
| 남기기 · 추억 | SCR-27 ~ 33 | 나들이 결과 · 후기 · 사진 · 세 가지 질문 · 남기기 완료 · 추억 상세 · 포인트 이력 | 각 3 ~ 9개 상태 |
| 내 정보 | SCR-34 | 내 정보 | 아빠 휴대폰 · 위치 동의 안 함 |
| | SCR-35 | 전화로 요청하기 | (내 정보 위 아래 창) 항목 고름 · 요청 받음 |
| | SCR-36 | 탈퇴하기 | 확인 창 · 진행 중 |
| | SCR-37 | 배우자 휴대폰 연결 끊기 | 확인 창 · 진행 중 · 완료 · 이미 끊음 |
| 자녀 링크 | SCR-40 | 부모님 번호 등록 | 입력 오류 · 같은 번호 · 이미 가입 · 번호 쓰는 곳 보기 |
| | SCR-41 | 번호 다시 확인 | (40 위 아래 창) 엄마 번호 · 아빠 번호 |
| | SCR-42 ~ 44 | 확인번호 넣기 · 두 분 정보 준비 · 시작 문자 결과 | 각 3 ~ 6개 상태 |
| | SCR-45 ~ 47 | 부모님 연결 요청 · 응원 보내기 · 응원 저장 완료 | 각 1 ~ 5개 상태 |
| | SCR-48 ~ 50 | 링크 만료 · 내 번호 확인 · 부모님 휴대폰 연결 끊기 | 각 2 ~ 5개 상태 |
| 운영자(v1) | SCR-60 | 운영자 로그인 | 시험용 상태 바꾸기 |
| | SCR-61 | 코스 등록 | 〃 |
| | SCR-62 | 쉼터 확인 목록 | 〃 |
| | SCR-63 | 통제 정보 관리 | 〃 |
| | SCR-64 | 권리 요청 목록 | 〃 |

합계: 부모님 37 + 자녀 11(40 ~ 50) + 운영자 5 = 53.  
아래 창 · 확인 창으로 뜨는 화면(08 · 14 · 35 · 41)은 별도 화면 ID로 등록함(시안 App.catalog 기준).

### 1.2 공통 요소 (`common.js` 대응)

v2에는 Web Components가 없고 `core.js`의 `App.ui.*` 함수 부품으로 대체됨. 공통 요소로 등록함.

| 공통 요소 ID | 시안 정의(`App.ui.*` / app.css) | 개발 대응(`frontend/src/components/common`) | 비고 |
|--------------|-------------------------------|---------------------------------------------|------|
| COM-01 | topbar(뒤로 · 제목 · 메인) | `TopBar.tsx` | 스크린샷에서 동일 확인 |
| COM-02 | btn(주 · 보조 · 위험) + cta(하단 고정) | `Button.tsx` · `Screen.tsx` | 동일 |
| COM-03 | choice(하나 · 여러 개) · chips | `Choice.tsx` | 동일 |
| COM-04 | switchRow(스위치) | `SwitchRow.tsx` | 동일(10에서 확인) |
| COM-05 | sheet(아래 창) · dialog(확인 창) | `Overlay.tsx`(Sheet · Dialog) | 14 · 35 · 26 화면에서 동일 확인 |
| COM-06 | 핀 숫자판 | `PinPad.tsx` | 05 · 06 동일 |
| COM-07 | 지도 표시(SVG 그림 지도) | `SimpleMap.tsx` · `WalkMap` | 20 · 21 · 22는 길 정보가 없는 응답이라 지도가 비어 보임(이슈 P-04) |
| COM-08 | 걷는 중 큰 단추 넷(`App.walk.grid`) | `walk/_parts` 쪽 | 20 · 21 · 22 · 26에서 위치 · 크기 동일 |
| COM-09 | 상태 줄(위치 · 전파) | 20 · 21 상단 줄 | 동일 구성 |
| COM-10 | 전파 약함 띠 · 잠깐 알림 | `OfflineBanner.tsx` · `Toast.tsx` | 20에서 알림 표시 확인 |

## 2. 화면 매핑

라우터: `frontend/src/router/index.tsx`(3그룹 지연 로딩), `apps/parent/routes.tsx` · `routes-walk.tsx`, `apps/child/routes.tsx`,  
`apps/admin/routes.tsx`

| 화면 ID | 화면명 | 개발 라우트 | 페이지 컴포넌트 | 매핑 | UI 비교 | 비고 |
|---------|--------|-------------|-----------------|------|---------|------|
| SCR-01 | 앱 소개 | `/intro` · `/intro/:slide` | IntroPage | MAPPED | MATCH | |
| SCR-02 | 휴대폰 연결 | `/connect` | ConnectPage | MAPPED | MATCH | |
| SCR-03 | 개인정보 동의 | `/consent` | ConsentPage | MAPPED | DIFF(Minor) P-01 | 동의 항목 문구는 API 응답 구동 |
| SCR-04 | 내 정보 확인 | `/consent/profile` | ProfilePage | MAPPED | DIFF(Minor) P-01 | 03에서 동의 후 이동 상태(location.state)가 있어야 열림 |
| SCR-05 | 간편 핀 만들기 | `/pin/new` | PinSetupPage | MAPPED | MATCH | |
| SCR-06 | 간편 핀 입력 | `/pin` | PinLoginPage | MAPPED | MATCH | 기기 연결됨 + 토큰 없음 상태에서 확인 |
| SCR-07 | 메인 | `/` | MainPage | MAPPED | MATCH | 목록 구성 동일(지역 · 날씨 · 연결 요청 · 다가오는 나들이 · 오늘 길) |
| SCR-08 | 지역 고르기 | `/region`(메인 하위 아래 창) | RegionSheet | MAPPED | 확인 불가 P-07 | 코드 · 경로 존재. Prism 응답에 기다리는 요청이 있어 메인이 17로 이동시킴 |
| SCR-09 | 자녀 연결 요청 | `/connections/:requestId` | ConnectionRequestPage | MAPPED | MATCH(구조) | 예시 응답이 '이미 정한 요청' 상태 |
| SCR-10 | 자녀에게 보이는 것 | `/visibility` | VisibilityPage | MAPPED | DIFF(Minor) P-01 | 스위치 줄 수는 API 항목 구동(시안 3개, 개발 1개). C 기능 일부 제외 화면(dev-plan 5장) |
| SCR-11 | 코스 상세 | `/courses/:courseId` | CourseDetailPage | MAPPED | MATCH(구조) | 지도 · 요약 · 수치 · 이유 · 하단 단추 구성 동일 |
| SCR-12 | 쉼터 목록 | `/courses/:courseId/shelters` | SheltersPage | MAPPED | MATCH | |
| SCR-13 | 쉼터 상세 | `/courses/:courseId/shelters/:shelterId` | ShelterDetailPage | MAPPED | MATCH(오류 상태만 확인) | 예시 쉼터 번호가 없어 '찾지 못했어요' 상태가 열림. 정상 상태는 Step 4 |
| SCR-14 | 다음에 갈 길 담기 | `/courses/:courseId/save` | SaveSheet | MAPPED | MATCH | 아래 창 4항목 · 단추 동일 |
| SCR-15 | 길 정보 내려받기 | `/courses/:courseId/download` | DownloadPage | MAPPED | MATCH | |
| SCR-16 | 함께 걷기 요청 | `/outings/:id/waiting` | WaitingPage | MAPPED | MATCH | |
| SCR-17 | 함께 걷기 참여 요청 | `/invitations/:id` | InvitationPage | MAPPED | MATCH | 예시 번호는 '요청 없음' 상태가 열림 |
| SCR-18 | 위치 동의 | `/outings/:id/location-consent` | LocationConsentPage | MAPPED | MATCH | |
| SCR-19 | 시작 확인 | `/outings/:id/start` | StartCheckPage | MAPPED | MATCH | |
| SCR-20 | 함께 걷기 | `/outings/:id/walk` | WalkPage | MAPPED | DIFF(Minor) P-04 | 지도 자리 비어 있음(길 정보 없는 응답) |
| SCR-21 | 쉬는 중 | `/outings/:id/rest/:restId` | RestPage | MAPPED | DIFF(Minor) P-04 | 〃 |
| SCR-22 | '우리 쉼' 보냄 | `/outings/:id/signal` | SignalPage | MAPPED | DIFF(Minor) P-04 | 〃 |
| SCR-23 | 가까운 쉼터 · 화장실 길 | `/outings/:id/toilet` | NearToiletPage | MAPPED | MATCH(구조) | 길 정보 없음 안내 상태로 열림 |
| SCR-24 | 걷는 길 보기 | `/outings/:id/path/:kind` | PathPage | MAPPED | MATCH(구조) | 〃 |
| SCR-25 | 119 | `/outings/:id/sos` | SosPage | MAPPED | MATCH | 위치 없음 상태 문구로 열림 |
| SCR-26 | 마치기 확인 | `/outings/:id/walk/finish` | WalkPage(finishDialog) | MAPPED | MATCH | 확인 창 문구 · 단추 동일 |
| SCR-27 | 나들이 결과 | `/outings/:id/result` | ResultPage | MAPPED | MATCH | |
| SCR-28 | 한 줄 후기 쓰기 | `/outings/:id/review` | ReviewPage | MAPPED | MATCH | |
| SCR-29 | 사진 남기기 | `/outings/:id/photos` | PhotosPage | MAPPED | MATCH | 빈 상태(0장)로 열림 |
| SCR-30 | 세 가지 질문 | `/outings/:id/survey` | SurveyPage | MAPPED | DIFF(Minor) P-02 | 질문 수 1개(시안 3개), 질문 목록은 API 구동 |
| SCR-31 | 남기기 완료 | `/outings/:id/done` | LeaveDonePage | MAPPED | DIFF(Minor) P-03 | '받은 포인트' 줄 없음(남긴 것 0 상태와 같음) |
| SCR-32 | 추억 상세 | `/memories/:id` | MemoryPage | MAPPED | MATCH(구조) | 사진 없음 상태 |
| SCR-33 | 포인트 이력 | `/points` | PointsPage | MAPPED | MATCH | |
| SCR-34 | 내 정보 | `/me` | MyInfoPage | MAPPED | MATCH | |
| SCR-35 | 전화로 요청하기 | `/me/requests` | MyInfoPage(requestSheet) | MAPPED | MATCH | 아래 창 항목 8개 순서 동일 |
| SCR-36 | 탈퇴하기 | `/me/withdraw` | WithdrawPage | MAPPED | MATCH | |
| SCR-37 | 배우자 휴대폰 연결 끊기 | `/me/disconnect` | DisconnectPage | MAPPED | MATCH | |
| SCR-40 | 부모님 번호 등록 | `/c/40` | Page40Register | MAPPED | MATCH | |
| SCR-41 | 번호 다시 확인 | `/c/40` 위 아래 창(`/c/41`은 40으로 이동) | Page40Register(Dialog confirm) | MAPPED | 확인 불가 P-07 | 코드에 아래 창 존재(Page40Register.tsx 182행). 자동 입력으로 창을 열지 못함 |
| SCR-42 | 문자 확인번호 넣기 | `/c/42` | Page42Verify | MAPPED | MATCH | 가입 상태(store)가 있어야 열림 |
| SCR-43 | 두 분 정보 준비 | `/c/43` | Page43Profile | MAPPED | MATCH | 〃 |
| SCR-44 | 시작 문자 결과 | `/c/44` | Page44StartResult | MAPPED | MATCH | |
| SCR-45 | 부모님 연결 요청 | `/c/45` | Page45Connect | MAPPED | MATCH | |
| SCR-46 | 응원 보내기 | `/c/46` | Page46Cheer | MAPPED | MATCH | |
| SCR-47 | 응원 저장 완료 | `/c/47` | Page47CheerDone | MAPPED | DIFF(Minor) P-03 | 요약 카드는 46에서 넘긴 상태(location.state)가 있을 때만 보임 |
| SCR-48 | 링크 만료 | `/c/48` | Page48Expired | MAPPED | MATCH | |
| SCR-49 | 내 번호 확인 | `/c/49` | Page49DeviceCheck | MAPPED | 확인 불가 P-07 | 예시 응답이 '확인됨'이라 45로 이동. 코드 · 경로 존재 |
| SCR-50 | 부모님 휴대폰 연결 끊기 | `/c/50` | Page50Disconnect | MAPPED | MATCH(구조) | 연결된 부모님 0명 상태 |
| SCR-60 | 운영자 로그인 | `/admin/60` | Page60Login | MAPPED | 범위 결정 | 시안은 '회사 계정으로 로그인' 단추, 개발은 번호 + 암호 시험용 로그인(dev-plan: 운영자 Cognito는 나중에 설정, 로컬 대체) |
| SCR-61 | 코스 등록 | `/admin/61` | Page61Course | MAPPED | MATCH | 머리줄 · 왼쪽 메뉴 · 본문 구성 동일. 개발 쪽 입력칸이 더 많음 |
| SCR-62 | 쉼터 확인 목록 | `/admin/62` | Page62Shelters | MAPPED | MATCH | |
| SCR-63 | 통제 정보 관리 | `/admin/63` | Page63Control | MAPPED | MATCH | |
| SCR-64 | 권리 요청 목록 | `/admin/64` | Page64Rights | MAPPED | MATCH | |

MAPPED 53 / MISSING 0 / N/A 0 → 화면 커버리지 = 53 / 53 = **100%**.

### EXTRA (개발에만 있는 라우트, 정보성이라 판정에 미반영)

| 개발 라우트 | 설명 |
|-------------|------|
| `/intro/:slide` | 앱 소개 슬라이드 번호 직접 열기 |
| `/c/41` | 40으로 이동시키는 자리(41은 아래 창이라 따로 화면 없음) |
| `/`(index) · `/c`(index) · `/admin`(index) | 각각 메인 · 40 · 60으로 이동시키는 입구 |
| `*`(NotFound) × 3 | 없는 주소 안내 화면 |

## 3. UI 비교 (390 × 844, 운영자 1280 × 800)

방법: 시안은 `index.html#/번호`를 Node Playwright로 열어 휴대폰 틀만 캡처, 개발은 `localhost:3000`(Prism 연결)에서 캡처.  
스크립트: `.temp/pw/coverage-precheck.js` · `coverage-pass2.js` · `coverage-pass3.js`.  
스크린샷: `.temp/coverage/SCR-{번호}-proto.png` · `SCR-{번호}-dev.png`(53쌍. 시안 쪽 휴대폰 틀의 시계 줄 · 둥근 모서리는 비교에서 제외).  
참고용 나란히 보기 모음: `.temp/coverage/_sheets/*.jpg`

비교 항목별 종합(레이아웃 영역 · 섹션 순서 · 네비게이션 라벨 · 컴포넌트 유형 · 색 · 글자):

| 항목 | 결과 |
|------|------|
| 머리줄 규칙(뒤로 · 제목 · 메인, 01 ~ 06은 메인 없음, 20 · 21 상태 줄, 22 ~ 26 '걷는 화면으로', 자녀 화면 머리) | 시안 · 개발 일치 |
| 하단 고정 단추 영역(주 단추 1개 규칙, 큰 단추 넷 자리) | 일치 |
| 색 · 글자 크기(토큰 값, 18px 이상 느낌) | 육안 일치. 수치 검사는 Step 4 |
| 섹션 순서(메인 · 코스 상세 · 걷는 중 · 결과 · 내 정보 등) | 일치 |
| 운영자 화면 머리줄 + 왼쪽 메뉴 + 본문 | 일치(권리 요청 메뉴는 역할이 있을 때만 보이는 규칙대로) |

### 판정 요약

| 판정 | 화면 수 | 화면 ID |
|------|---------|---------|
| MATCH(구조 일치 포함) | 40 | 01 02 05 06 07 09 11 12 13 14 15 16 17 18 19 23 24 25 26 27 28 29 32 33 34 35 36 37 40 42 43 44 45 46 48 50 61 62 63 64 |
| DIFF(Minor) | 9 | 03 04 10 20 21 22 30 31 47 |
| 확인 불가(상태가 열리지 않음) | 3 | 08 41 49 |
| 범위 결정(DIFF 아님) | 1 | 60 |

정리: 레이아웃 · 네비게이션 DIFF 0건 / Minor DIFF 9화면(원인 5종, 이슈 목록 P-01 ~ P-05).

## 4. 이슈 목록

| 이슈 ID | 대상 ID | 심각도 | 내용 | 담당 | 조치 |
|---------|---------|--------|------|------|------|
| P-01 | SCR-03 · 04 · 10 | Minor | 동의 문구(03 · 04)와 스위치 줄 수(10)가 시안과 다름. 개발은 API 응답(동의 문서 · 노출 항목)에서 그려 Prism 예시 값에 좌우됨. 구조(제목 · 목록 · 단추)는 같음 | 프론트 확인 | 실제 API 연동 뒤 Step 4에서 재확인. 문구 원문이 시안(개인정보 이용 동의 / 걸음 빠르기 정보)과 같은지 데이터 쪽 대조 |
| P-02 | SCR-30 | Minor | 세 가지 질문이 1개만 나옴(질문 1/1, 시안은 1/3). 질문 목록이 API 응답 구동 | 프론트 + 백엔드(데이터) | 시드 데이터에 질문 3개가 들어가는지 Step 4에서 확인 |
| P-03 | SCR-31 · 47 | Minor | 31의 '받은 포인트 · +N점' 줄, 47의 요약 카드(받는 분 · 보낸 사람)가 직접 주소로 열면 안 보임. 앞 화면에서 넘기는 상태 · 응답 값에 의존 | 프론트 | 정상 흐름(27 → 31, 46 → 47)에서 보이는지 Step 4 연결성 확인 |
| P-04 | SCR-20 · 21 · 22 | Minor | 지도 자리가 빈 회색. 길 정보(묶음)가 없는 응답 상태라 지도를 그리지 않음('길 정보를 아직 받지 않았어요' 안내는 20에서 표시됨). 시안은 그림 지도 · 쉼터 표시가 항상 보임. 웹 대체 결정(네이버 지도 SDK 대신 SimpleMap)은 범위 결정이므로 DIFF 아님 | 프론트 | 21 · 22에는 안내 문구가 없음. 길 정보가 없을 때의 자리 표시(회색 상자만 남음)를 20처럼 안내 문구로 통일할지 검토 |
| P-05 | SCR-61 | Minor(정보) | 개발 코스 등록 폼에 시안(v1)에 없는 입력(구별 이름 · 잰 계절 · 위도 · 경도 · 코스 밖 · 접근로 분)이 더 있음. 시안 v1이 오래된 판이라 설계에 맞춘 확장으로 추정 | 서비스 기획 확인 | 조치 불필요 가능성 높음. 시안 갱신 여부만 확인 |
| P-06 | SCR-60 ~ 64 | 정보 | 시안 v1 머리의 서비스 이름이 '같이걷길 운영', 개발은 '쉬엄쉬엄 운영'. 시안 쪽이 옛 이름 | - | DIFF 아님(개발이 최신 이름) |
| P-07 | SCR-08 · 41 · 49 | 확인 불가 | 아래 창 · 상태 분기라 사전 점검(Prism 고정 응답)에서 화면을 직접 열지 못함. 08: 예시 응답에 기다리는 요청이 있어 메인이 17로 이동시킴 / 41: 번호 두 개 입력 후 아래 창, 자동 입력으로 열지 못함 / 49: 예시 응답이 '확인됨'이라 45로 이동. 세 화면 모두 라우트 · 컴포넌트는 존재(MAPPED) | QA | Step 4(실제 연동 · 시드 데이터)에서 기능 대조로 확인 |

Critical 0 · Major 0 · Minor 5(P-01 ~ P-05) · 정보 1 · 확인 불가 1(3화면).

## 5. 부수 관찰 (판정 미반영)

- 개발 화면 콘솔 오류는 `ERR_NAME_NOT_RESOLVED` 뿐이며, 원인은 Prism 예시 응답의 가짜 이미지 주소(`cdn.example.com`, `photos.example.com`).  
  실제 연동 때는 사라질 것으로 보임(07 · 16 · 19 · 32 · 06 화면에서 발생). HTTP 4xx · 5xx 응답은 운영자 화면 4개를 포함해 0건
- 운영자 로그인 전 직접 주소(`/admin/61` 등)는 60으로 이동함(권한 가드 정상)
- 자녀 링크 화면은 링크 열쇠(`?k=`)가 없으면 48로 이동함. 42 · 43 · 49는 가입 상태 없이 직접 열면 40 · 45로 이동함(가드 정상)
- 07 메인 지역 이름이 시안은 '서울 북부', 개발은 '서울 동북권'(데이터 값, 비교 대상 아님)

## 6. 수정 요청 (프론트엔드)

| 번호 | 파일 | 화면 | 내용 | 우선순위 |
|------|------|------|------|----------|
| F-1 | `frontend/src/apps/parent/pages/walk/RestPage.tsx` · `SignalPage.tsx` | 21 · 22 | 길 정보가 없을 때 지도 자리가 빈 회색 상자로만 남음. 20과 같은 '이 길 정보를 아직 받지 않았어요' 안내 띠 추가 검토 | 낮음(Minor) |
| F-2 | (확인만) `ConsentPage.tsx` · `VisibilityPage.tsx` · `SurveyPage.tsx` | 03 · 10 · 30 | API 구동 화면이므로 코드 수정 없음. 시드 · 응답 값이 시안 문구 · 개수와 맞는지 Step 4 대조 | 확인 |

레이아웃 · 네비게이션 수정 요청: **없음**.

## 7. 통과 여부

| 기준 | 결과 |
|------|------|
| 화면 커버리지 100% | 충족 (53 / 53) |
| 레이아웃 · 네비게이션 DIFF 0건 | 충족 (0건) |
| 판정 | **통과** (수정 루프 0회 사용 / 상한 2회) |

## 8. 실행 기록

- 서비스: 프론트는 `DEV_PROXY_MEMBER=http://localhost:4011 DEV_PROXY_COURSE=http://localhost:4012 DEV_PROXY_OUTING=http://localhost:4013`  
  환경변수로 Vite를 3000에 직접 띄움(`.env` 수정 없음). 시안은 임시 정적 서버(8799) + v1 운영자 html은 `file://`. 둘 다 점검 후 종료함.  
  Prism · 백엔드 프로세스는 건드리지 않음
- Playwright MCP 대신 Node Playwright(`.temp/pw`, Chrome 채널)로 일괄 처리함(작업 지시 허용 방식)
- 개발 화면의 인증 통과: 저장소(zustand)에 시험 토큰 · 기기 번호 · 자녀 가입 상태 · 운영자 세션을 브라우저에서 주입.  
  경로 이동은 `history.pushState` + `popstate`로 앱 안에서 이동(새로고침 없음)
- 코드 · `.env` · 서비스 파일 수정 없음. 새로 만든 파일: 이 리포트, `.temp/coverage/*`, `.temp/pw/coverage-*.js`

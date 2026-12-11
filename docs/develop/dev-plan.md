# 종합 개발 계획서

> 작성: 아키(통합 리뷰) / 분담 초안: 데브-백(백엔드) · 데브-프론트(프론트엔드) · 마법사(AI) / 2026-12-11  
> 단계: NPD develop Phase 1 / Step 1-1(종합 개발 계획 수립)  
> 근거: `docs/design/high-level-architecture.md`(이하 HLA) 6 · 8 · 11 · 13 · 14.1 · 16.5, `logical-architecture.md`,  
> `sequence/outer/*.puml` 11개 · `sequence/inner/*.puml` 53개, `api/*.yaml` 4개, `class/package-structure.md`,  
> `database/*.md`, `external-integrations.md`, `ai-service-design.md`, `docs/plan/design/userstory.md`,  
> 프로토타입 `docs/plan/design/uiux/prototype-v2/`, `AGENTS.md > ### develop`  
> 지원 변수: BACKEND_STACK = PYTHON, PLATFORM = REACT(Vite), TEST_MODE = AUTO, FRONTEND_PORT = 3000

---

## 0. 개발 범위

- **선택된 개발 단계**(HLA 14.1)  
  - Phase 1-0 준비(앱 부분만): 운영자 로그인 · 역할(로컬 대체 인증), 설정 표 — 운영자 역할 2개  
  - Phase 1-1 바깥 · 폴백: 바깥 연결 부품(ACL + 차단기 + 재시도 + 요청 제한 + 제한 시간), 코스 규칙 필터 · 규칙 순서 ·  
    문장 틀, 날씨 Cache-Aside — 바깥 하나씩 멈춰도 멈춘 화면 0, AI 없이 메인 완성  
  - Phase 1-2 AI · 묶음: AI 추천(사건 구독 · 재계산 대기열 · 사본 · 밤 문장 · RAG 색인), 코스 묶음 · 설정 묶음 발행,  
    사진 · 자녀 링크 열쇠(Valet Key) — 메인 AI · LLM 0회, AI 정지 시 규칙 폴백, 묶음 5MB 이하  
  - Phase 1-3 걷기 핵심: 위치 대기열 · 멱등, 예약 표 · 작업자, 나들이 안 아웃박스 — 재기동 예약 유실 0, 중복 알림 0  
- **범위 요약**: 서비스 4개(회원 · 코스 · 나들이 · AI 추천)와 화면 53개(부모님 37 · 자녀 링크 11 · 운영자 5)를  
  로컬 환경(MariaDB 11.4 + moto 서버)에서 동작시킴. 유저스토리 Must 67개를 기준으로 시험  
- **제외 범위**  
  - Phase 1-0의 클라우드 바탕: IaC · EKS · RDS · CI/CD · ArgoCD · 배포 게이트 · 권한 부여 Lambda(`authorizer/`)  
    (deploy · 물리 설계 몫). 로컬은 서비스가 토큰을 직접 검증(10-3)  
  - Phase 1-0 휴대폰 3종 기술 시험 · 앱 서명 · 권한 심사 자료(앱을 웹으로 대체해 해당 없음)  
  - Phase 1-4 안정화 · 출시(부하 · 장애 연습, 앱 장터 심사, 관측 · 경보 완성, 당번표)  
  - Phase 1-5 C 스토리('이 길 좋았어요' · 자녀 마침 문자 · 추억 지도 등 Could 9개): **계약 틀 + 단위 시험까지만**  
    (사건 E-6 발행 · 구독, E-5의 자녀 마침 문자 처리, `enableMemoryMap` · `getMemoryRoute` · `likeCourse`).  
    화면은 틀만 두고 동작은 막음  
  - Phase 2 · 3(Redis · KEDA · Gateway Aggregation · 학습 순위 · CQRS 등)  
- **화면 구현 방식(클로니 결정)**: 부모님 앱(설계 ADR-013 React Native)을 이번 개발에서는 React(Vite) 모바일 웹으로 구현.  
  자녀 링크 웹 · 운영자 웹과 한 프로젝트(`frontend/`)에 경로 3그룹으로 둠(7장 A안)  
- **웹 대체 한계**(Final Report에 그대로 옮김)

| 설계(앱) | 이번 개발(웹) 대체 | 한계 · 영향 |
|---------|------------------|-----------|
| 배경 위치 · 지오펜스 · 포그라운드 서비스 | Geolocation `watchPosition`(화면 켜져 있을 때만) + Screen Wake Lock, 지오펜스 없이 휴대폰 안 계산 | **화면 꺼짐 중 위치 수집 불가**, 화면 꺼짐 중 '10분 전' 쉬어가자 판정 불가. 20번 화면에 '화면을 켜 두세요' 상시 안내 |
| 앱 푸시(FCM) | 화면 안 알림(띠 · 아래 창 · `navigator.vibrate` · 소리) + 알림 조회 창구 짧은 간격 조회(G-2) | **화면 꺼짐 · 브라우저 닫힘 중 알림 수신 불가**, 상대 알림 지연 = 조회 간격(설정값, 기본 10초) |
| 네이버 지도 SDK | 코스 묶음 좌표로 직접 그리는 단순 그림(SVG, 지도 포트 뒤) | 지도 타일 · 주변 지형 없음(EXT-05 미설정이라 원래도 대체 그림) |
| 휴대폰 보안 저장소 | 접근 토큰은 메모리 + `sessionStorage`, 기기 번호 · 대기열은 IndexedDB, 위치 좌표는 Web Crypto(AES-GCM) | 웹 저장소라 보안 강도 낮음. 6시간 삭제 · 로그아웃 시 전부 지움은 동일 적용 |
| 앱 설치 · 심사 · 비행기 모드 5분 | 설치 없는 웹(홈 화면 추가 안내), 서비스 워커 + IndexedDB로 오프라인 동작 | 휴대폰 3종 실기기 시험 · 앱 장터 심사 범위 밖. 오프라인은 브라우저 '오프라인' 흉내로만 시험 |

---

## 1. 마이크로서비스 목록

논리 아키텍처(`logical-architecture.md`)의 서비스 4개와 같음. 설계서 밖 서비스 추가 없음.

| 서비스명 | 설명 | 주요 API 수 | 의존 서비스 | 아키텍처 패턴 | 포트 |
|---------|------|------------|-----------|-------------|------|
| member-service | 자녀 대리가입 · 첫 연결 · 간편 핀 · 토큰 · 동의 · 기기 · 자녀 연결 · 공개 설정 · 권리 요청 · 문자 | 34개(설계 30 + 보완 4) | 동기 호출 없음(S-1 · S-3 제공), 사건 E-5 구독 | Layered (DIP) | 8081 (컨테이너 8000) |
| course-service | 코스 모델 · 안전 필터 · 메인 · 상세 · 규칙 폴백 · 날씨 · 통제 · 묶음 발행 · 운영자 코스 · 쉼터 | 18개(설계 12 + 보완 6, 정적 묶음 3 포함) | member(S-1), 사건 E-2 · E-6 · E-7 · E-8 · E-9 구독 | Layered (DIP) | 8082 (컨테이너 8000) |
| outing-service | 함께 걷기 · 위치 대기열 · 쉬어가자 · 예약 · '우리 쉼' · 마침 · 기록 · 추억 · 응원 · 포인트 · 위치 운영 | 32개(설계 28 + 보완 4) | course(S-2), member(S-3), 사건 E-2 구독 | Layered (DIP) | 8083 (컨테이너 8000) |
| ai-recommend-service | 규칙 점수 순위 · 이유 문장(RAG 근거) · 출력 검사 · 사본 사건 발행. 화면 경로 없음 | 4개(설계 4) | 동기 호출 없음, 사건 E-1 ~ E-6 구독 | Layered (DIP) | 8084 (컨테이너 8000) |

- 엔드포인트 수는 yaml 실측값(2026-12-11, `paths` 아래 동작 수): 설계 74개(회원 30 · 코스 12 · 나들이 28 · AI 4,  
  HLA 4.3.1과 같음) → 개발 중 계약 보완 14개 추가 → **구현 대상 88개**(11장 '설계 대비 변경')  
- 실행 프로세스(같은 이미지, 실행 명령만 다름, 패키지 구조도 기준)  
  - member: `run_api` · `run_event_consumer` · `run_outbox_relay_worker` · `run_pending_cleanup_job`  
  - course: `run_api` · `run_course_event_consumer` · `run_outbox_relay_worker` · `run_scheduled_jobs`  
  - outing: `run_api` · `run_event_consumer` · `run_inner_event_consumer` · `run_location_queue_consumer` ·  
    `run_outbox_relay_worker` · `run_schedule_worker`  
  - ai-recommend: `run_api` · `run_event_consumer` · `run_recompute_worker` · `run_outbox_relay_worker` ·  
    `run_nightly_job` · `run_rag_index`(일회성 CLI)  
  - 로컬은 서비스마다 API 1개 + 작업자 묶음 실행기(`run_worker_bundle`, 여러 루프를 스레드로) 1개로 띄움(H-10)  
- 저장소 구조: `member/` · `course/` · `outing/` · `ai-recommend/` · `frontend/` ·  
  `infra/local/`. 서비스마다 `pyproject.toml` · `uv.lock`, 서비스 사이 import 0

### 1.1 로컬 포트표(H-10 정리, 모든 값은 환경변수로 바꿀 수 있음)

| 구성 | 로컬 포트 | 컨테이너 안 | 설정 변수 | 비고 |
|------|----------|-----------|----------|------|
| frontend(Vite 개발 서버) | 3000 | - | `FRONTEND_PORT` | `/api/member` · `/api/course` · `/api/outing` 프록시 |
| member-service | 8081 | 8000 | `APP_PORT` | yaml servers 반영 |
| course-service | 8082 | 8000 | `APP_PORT` | 정적 묶음 `/bundles/**` 함께 내어 줌(로컬만) |
| outing-service | 8083 | 8000 | `APP_PORT` | yaml servers에 로컬 직접 주소 추가 |
| ai-recommend-service | 8084 | 8000 | `APP_PORT` | 내부 창구만 |
| MariaDB 11.4 | 3306 | 3306 | `MARIADB_PORT` · `DB_PORT` | `127.0.0.1`만 열림 |
| moto 서버(SNS · SQS · S3 · KMS) | 5000 | 5000 | `AWS_ENDPOINT_URL` | 메모리 저장, 기동 뒤 초기화 스크립트 필수 |
| Prism 모의 서버(선택) | 4011 ~ 4014 | - | `DEV_PROXY_*` | 회원 4011 · 코스 4012 · 나들이 4013 · AI 4014 |

### 1.2 서비스 실행 순서

1. `infra/local/mariadb` 기동(시간대 `+00:00`, H-14) → 서비스별 DB 4개 · 계정 3종 초기화 스크립트  
2. moto 서버 기동 → `tools/backing/bootstrap_messaging.py`(주제 · 대기열 · DLQ · 구독 · 버킷 생성)  
3. 서비스별 `uv sync` → Alembic 마이그레이션 4벌 → 시드(합성값: 설정 표 · 시범 코스 · 운영자 계정)  
4. member → course → ai-recommend → outing 순서로 API 기동(5초 간격, `run-backend.py --delay 5`),  
   이어서 서비스별 작업자 묶음 실행기  
5. frontend 기동(`run-frontend.py start`, 포트 3000)

- 순서 근거: 동기 호출 받는 쪽 먼저(member ← course ← outing). 사건은 대기열이 쌓아 두므로 순서 제약 없음

---

## 2. 서비스 간 의존관계

근거: 논리 아키텍처 S-1 ~ S-3 · E-1 ~ E-9, 외부 시퀀스 01 ~ 11, 패키지 구조도 7.1 · 7.2.

```mermaid
graph LR
  FE[frontend] -->|REST| MEM[member-service]
  FE -->|REST · 정적 묶음| CRS[course-service]
  FE -->|REST · 알림 조회| OUT[outing-service]
  OUT -->|S-2 출발 가능 여부| CRS
  OUT -->|S-3 알림 주소 · 가명 번호| MEM
  CRS -->|S-1 걷기 조건| MEM
  MEM -.->|E-1 프로필 · E-2 철회| AIR[ai-recommend-service]
  MEM -.->|E-2| CRS
  MEM -.->|E-2| OUT
  CRS -.->|E-3 후보 · E-4 날씨 구간| AIR
  OUT -.->|E-5 나들이 마침| AIR
  OUT -.->|E-5| MEM
  OUT -.->|E-6 좋았어요, C 틀만| AIR
  OUT -.->|E-6, C 틀만| CRS
  AIR -.->|E-7 순위 · E-8 삭제 · E-9 문장| CRS
```

- 실선 = 동기 REST(JSON, 제한 1초 · 차단기 · 폴백, 재시도 없음, 내부 서비스 JWT). 점선 = 사건(아웃박스 → SNS 주제 → SQS)  
- 화면은 AI 추천 서비스를 직접 부르지 않음(코스 서비스 사본 경유, ADR-009)

| 번호 | 방향 | 용도 | 호출 시점 | 실패 때 대체 동작 |
|------|------|------|----------|------------------|
| S-1 | 코스 → 회원 | 부부 걷기 조건(약한 쪽 체력 단계 · 연령대 · 추천 지역 · 가명 번호 · 프로필 판) | 메인 · 상세 · 후보 계산 | 지역 기본 · 가장 보수적 체력 단계 기준 규칙 순서(FR-017) |
| S-2 | 나들이 → 코스 | 출발 가능 여부 · 통제 · 확인 기한 · 특보 | 함께 걷기 시작 때 1회 | `departure_check=UNVERIFIED`, 휴대폰 묶음 통제 상태로 판정 |
| S-3 | 나들이 → 회원 | 두 사람 알림 주소 · 가명 번호 · 자녀 공개 설정 | 함께 걷기 시작 때 1회, 나들이에 고정 | "잠시 뒤 다시" 안내, 걷는 중 회원 호출 없음 |

| 사건 | 이름 | 발행 | 구독 | 이번 범위 |
|------|------|------|------|----------|
| E-1 | CoupleProfileChanged | member | ai-recommend | 구현(동의 뒤에만 발행) |
| E-2 | CoupleConsentWithdrawn | member | ai-recommend · course · outing | 구현(삭제 전파, DA-13 3분류) |
| E-3 | CourseCandidatesPublished | course | ai-recommend | 구현 |
| E-4 | WeatherBandChanged | course | ai-recommend | 구현 |
| E-5 | OutingFinished | outing | ai-recommend · member | 구현. member 쪽 자녀 마침 문자(C)는 계약 틀 + 단위 시험만 |
| E-6 | CourseLiked | outing | ai-recommend · course | C: 계약 틀 + 단위 시험만 |
| E-7 | RecommendationComputed | ai-recommend | course | 구현('최신 계산이 이김') |
| E-8 | RecommendationDeleted | ai-recommend | course | 구현 |
| E-9 | ReasonSentencePublished | ai-recommend | course | 구현 |

- 순환 의존 없음: 동기 호출은 outing → course → member, outing → member 한 방향. AI → course 되돌이는 사건뿐  
- 나들이 안쪽 사건(WalkEnded 등)은 같은 DB 아웃박스(`INNER_EVENT`) → `run_inner_event_consumer`, 대기열 안 씀  
- 백엔드 · 프론트 · AI 세 초안의 의존 순서 대조 결과 충돌 없음: 프론트 화면 순서(자녀 가입 → 첫 연결 → 운영자 → 메인 →  
  걷기)가 백엔드 순서(member → course → outing)를 앞지르는 구간은 Prism 모의 서버로 메움

---

## 3. 백킹서비스 요구사항

| 백킹서비스 | 종류 | 용도 | 사용 서비스 |
|-----------|------|------|-----------|
| 데이터베이스 | MariaDB 11.4(InnoDB, utf8mb4_unicode_ci, UTC) | 서비스별 DB 4개: member_db(표 15) · course_db(21) · outing_db(20) · ai_recommend_db(12) = 68개, FK · 조인은 서비스 안만 | 4개 서비스 |
| 위치 저장 칸 | outing_db `location_point`(전용 계정, 월 RANGE 파티션, 트리거, 앱 암호화 좌표) | 위치 기록 | outing |
| 설정 표 | 서비스 DB마다 설정 표 1개(11장 C-11, 개발 반영) | 정책 숫자 · 가중치 · 금칙어 · 묶음 원본 값(External Configuration Store) | 4개 서비스 |
| 캐시 | 없음(MVP, ADR-011) | 프로세스 안 캐시 + DB 저장값. Redis는 2단계, DB 번호만 예약 | - |
| MQ | SNS 주제 + SQS 구독 대기열(로컬 moto 서버) | 사건 E-1 ~ E-9, 위치 대기열, AI 재계산 대기열, 각 DLQ | 4개 서비스 |
| 객체 저장소 | S3(로컬 moto) + 미리 서명 주소 | 사진(나들이 · 운영자 코스), 묶음 발행 원본 | outing · course |
| 정적 배포 | CDN(S3 + CloudFront) → 로컬은 코스 서비스 `/bundles/**` | 코스 묶음 · 설정 묶음 · 목록 파일(G-1) | course(발행), frontend(받기) |
| RAG 색인 | Chroma 영구 저장 + bm25s, 로컬 폴더 `rag-index` | 이유 문장 근거 검색 | ai-recommend |
| 비밀 · 키 | 운영 Secrets Manager + KMS → 로컬 서비스 `.env` 개발용 키, KMS는 로컬 대칭 키 가짜 구현 | 토큰 서명 · 칸 암호 · 위치 암호 | 4개 서비스 |

- **비동기 통신(MQ) 필요 여부: 필요(O)**. 외부 시퀀스 01 ~ 11에서 사건 9종이 서비스 사이 비동기로 오가고, 위치(05)와  
  AI 재계산(03)이 몰림을 대기열로 흡수함. 이벤트 스토어 없음, 각 서비스 `outbox` · `processed_event` 표로 저장 뒤 보냄 · 멱등 소비  
- **로컬 메시지 대체(클로니 결정)**: moto 서버 모드 1컨테이너(`motoserver/moto`, 5000)로 SNS · SQS · S3 · KMS 제공.  
  LocalStack은 기동 인증 토큰 · 이용 조건 미확인으로 사용 안 함(HLA 6.3.1), ElasticMQ는 SNS가 없어 단독 불가  
  - 한계: 메모리 저장이라 재기동하면 사라짐 → `tools/backing/bootstrap_messaging.py`가 주제 · 대기열 · DLQ · 구독  
    (`RawMessageDelivery=true` · `event_type` 필터) · 버킷을 다시 만듦(여러 번 실행해도 결과 같음)  
  - 첫 계약 시험: 원본 전달 + 메시지 속성 필터가 moto에서 구독 대기열까지 실제로 도달하는지 실행 확인(미확인, Q-1).  
    안 되면 발행 어댑터 한 곳에 로컬 전용 우회(구독 대기열 직접 전송)를 두고 결과를 기록  
  - 로컬 이름: 주제 `trekking-events`, 구독 대기열 `member-sub` · `course-sub` · `outing-sub` · `ai-sub`,  
    위치 `location-queue`, AI 재계산 `ai-recompute`, 각 `*-dlq`(최대 수신 5회). 버킷 `trekking-photo` · `trekking-bundle`

---

## 4. AI 서비스 범위

- **포함 여부: 포함**(AI SKIP 아님). 2단계 확인 — ① `docs/design/ai-service-design.md` 존재 ② 내용 확인: 모델 선정 ·  
  프롬프트 · RAG 설계 · 구현 순서 등 19개 장, '해당 없음' 장(Function Calling · MCP · MAS · 멀티턴 · 멀티모달 · 웹검색 ·  
  Local LLM)은 근거 있음. `AGENTS.md` 서비스 구성(AI 추천 서비스 분리, ADR-004)과 일치  
- **하는 일**: 안전 필터를 통과한 후보 안에서 부부별 규칙 점수 순위(`rule-score-v1`), 이유 문장 미리 만들기  
  (RAG 근거 인용 · 출력 검사 · 틀 폴백), 결과를 사건 E-7 · E-9로 코스 서비스에 보냄. 화면을 여는 순간 AI · LLM 호출 0회  
- **엔드포인트**(`ai-recommend-service-api.yaml` 실측 4개, 모두 내부 전용 · API Gateway 미경유)

| 메서드 · 경로 | operationId | 용도 | 인증 | 개발 순서 |
|--------------|-------------|------|------|----------|
| GET `/health` | getHealth | 살아 있음 | 없음(내부망) | A4 |
| GET `/ready` | getReadiness | DB · 재계산 대기열 확인(LLM 제외) | 없음(내부망) | A4 |
| POST `/internal/recompute` | requestRecompute | 운영자 전체 · 지역 · 부부 재계산 요청(대기열 적재, 접수 응답) | 서비스 JWT | A6 |
| GET `/internal/metrics` | getMetrics | LLM 사용량 · 지연 · 차단기 · 문장 종류 · 대기열 | 서비스 JWT | A6 |

- **사건 계약**(경로 없음, `components/schemas`): 구독 E-1 ~ E-6, 발행 E-7 `RecommendationComputedEvent` ·  
  E-8 `RecommendationDeletedEvent` · E-9 `ReasonSentencePublishedEvent`  
- **사용 모델**: 이유 문장 Groq `openai/gpt-oss-20b`(구조화 출력, `GROQ_MODEL`), 임베딩 OpenAI `text-embedding-3-small`  
  (1536차원, `EMBEDDING_MODEL`), 순위는 LLM 아님(`RankingPort` 뒤 규칙 점수), 실패 시 문장 틀 `TemplateReason` 9값  
- **RAG**: hybrid 0.6 : 0.4 · 후보 20 · Top-K 5 · 재작성 2회 · 인용 검증, 지시문 판 `reason-rag-v1`.  
  원본(두루누비 코스 · 길 소개 공개 수집, 공공누리 1유형 안전 안내 1건, 가상 합성 운영자 메모 · 안전 수칙)은 미확보 →  
  develop Phase 2 / Step 4에서 `rag-source/` · `test-data/rag/`에 준비. 두루누비 수집이 막히면 합성 문서 기준으로 평가하고 표시  
- **작업자 · 진입점**: API 외 작업자 4개(`event_consumer` · `recompute_worker` · `outbox_relay_worker` · `nightly_job`) +  
  색인 CLI 1개(`run_rag_index`). 규모: 클래스 129개 · 파일 51개 · 포트 16개 · 서비스 7개 · 표 12개

---

## 5. 프론트엔드 범위

- **프로토타입 경로(`{PROTOTYPE_DIR}`)**: `docs/plan/design/uiux/prototype-v2/`(하위 모든 파일 참조)  
  - 선택 근거: `prototype`으로 시작하는 폴더 2개(`prototype`, `prototype-v2`) 중 판 번호 최대(이름에 final · 최종 없음)  
  - v2는 화면 48개를 `index.html` 하나에서 `#/화면번호`로 보는 시안(화면별 html 없음). 화면 정의는 `js/screens/*.js`  
  - 운영자 5개(60 ~ 64)는 v2에 없어 v1 `docs/plan/design/uiux/prototype/60 ~ 64-*.html`을 참고  
  - 디자인 토큰은 `prototype-v2/css/tokens.css` · `app.css`를 옮겨 씀(새 색 값 금지), 글자 18px · 누를 곳 44px 이상  
- **앱 구성(A안, 클로니 승인)**: React 프로젝트 1개 `frontend/`, 경로 `/` 부모님 · `/c` 자녀 링크 · `/admin` 운영자,  
  경로별 지연 로딩(부모님 묶음에 운영자 코드 안 실림), `src/apps/{parent,child,admin}` 사이 import 금지(ESLint 규칙)  
- **화면 수**: 53개 = 부모님 37 + 자녀 링크 11 + 운영자 5. 범위 밖 화면 0개, C 기능 일부만 빠지는 화면 5개  
  (10 · 20 · 27 · 28 · 32)  
- 범례: 우선순위 P0 = Must, P1 = Should. 연동 API는 operationId. '묶음'은 G-1 정적 파일(getBundleManifest ·  
  getCourseBundle · getConfigBundle). 부모님 화면 공통으로 접근 토큰 만료 때 refreshAccessToken(G-7)

### 5.1 부모님 앱(경로 `/`) — 37개

| 페이지 | 프로토타입 화면 | 주요 기능 | 연동 API | 우선순위 |
|-------|---------------|----------|---------|---------|
| 01 앱 소개 | `index.html#/01` (`onboarding.js`) | 그림 3장 · 건너뛰기 · 의료 아님 고정 | (없음) | P1 |
| 02 휴대폰 연결 | `index.html#/02` (`onboarding.js`) | 시작번호 6칸 · 5회 틀림 잠김 · 만료 안내 | connectFirstDevice | P0 |
| 03 개인정보 동의 | `index.html#/03` (`onboarding.js`) | 동의 1칸 · 자세히 · 동의 안 함 길 | getConsentForm, submitConsent | P0 |
| 04 내 정보 확인 | `index.html#/04` (`onboarding.js`) | 자녀 준비 정보 '맞아요' · 체력 동의 따로 | getConsentForm, submitConsent | P0 |
| 05 간편 핀 만들기 | `index.html#/05` (`onboarding.js`) | 6자리 두 번 · 큰 숫자판 | setupPin | P0 |
| 06 간편 핀 입력 | `index.html#/06` (`onboarding.js`) | 6자리 · 잠김(5 · 10 · 15회) | loginWithPin, refreshAccessToken | P0 |
| 07 메인 | `index.html#/07` (`main.js`) | 큰 추천 카드 · 특보 띠 · 연결 요청 띠 · 다음에 갈 길 · 지난 나들이 · 포인트 | getMainRecommendations, getSavedCourses, getMemorySummary, listMyConnectionRequests, getPendingInvitations | P0 |
| 08 지역 고르기 | `index.html#/08` (`main.js`) | 아래 창 · 권역 선택 | updateCoupleRegion, getConfigBundle(지역 목록) | P0 |
| 09 자녀 연결 요청 | `index.html#/09` (`onboarding.js`) | 수락 · 거절 | listMyConnectionRequests, respondConnectionRequest | P0 |
| 10 자녀에게 보이는 것 | `index.html#/10` (`onboarding.js`) | 스위치 3개 · 늘 안 보이는 4개('끝난 뒤 쉼 횟수' 동작은 C라 안내만) | getVisibilitySettings, updateVisibilitySetting | P0 |
| 11 코스 상세 | `index.html#/11` (`main.js`) | 지도 · 쉼터 · 이유 문장 · 통제 안내 · 출처 · 담기 · 길 정보 받기 · 이용권 관심 · 시작 | getCourseDetail, saveCourse, recordPassInterest | P0 |
| 12 쉼터 목록 | `index.html#/12` (`course.js`) | 순서 · 걸리는 시간 · 확인 날짜 · 다시 확인 중 · 미확인 | getCourseDetail(shelters), 묶음 | P0 |
| 13 쉼터 상세 | `index.html#/13` (`course.js`) | 사진 · 종류 · 마지막 확인 · 잠겼어요 · 없어졌어요 제보 | getCourseDetail(G-6 photo_urls · access_description), reportShelter | P0 |
| 14 다음에 갈 길 담기 | `index.html#/14` (`course.js`) | 아래 창 · 주말 · 날짜 | saveCourse | P1 |
| 15 길 정보 내려받기 | `index.html#/15` (`course.js`) | 진행률 · 준비 칸 넷 · 이어 받기 · sha256 검증 | getBundleManifest, getCourseBundle, getConfigBundle | P0 |
| 16 함께 걷기 요청 | `index.html#/16` (`course.js`) | 배우자 기다림 카드 · 코스 보기 | startOuting, getOuting, listOutingNotifications | P0 |
| 17 함께 걷기 참여 요청 | `index.html#/17` (`course.js`) | 같은 코스 · [참여할게요] | getPendingInvitations, markOutingReady | P0 |
| 18 위치 동의 | `index.html#/18` (`course.js`) | 목적 · 90일 · 보이는 범위 · 브라우저 위치 권한 안내 | submitConsent(위치 동의) | P0 |
| 19 시작 확인 | `index.html#/19` (`course.js`) | 준비 상태 · 일몰 · 특보 · [그래도 시작] | markOutingReady, getOuting | P0 |
| 20 함께 걷기 | `index.html#/20` (`walk.js`) | 상태 줄 · 지도 · 다음 쉴곳 · 큰 단추 넷 · 쉬어가자 띠 · 하산 띠 · 위치 멈추기(쉴곳 지나침 · 걷는 중 특보 띠는 C) | submitLocationBatch, toggleLocationPause, submitRestAlert, acknowledgeRestAlert, recordNotificationReceipt, listOutingNotifications, getOuting | P0 |
| 21 쉬는 중 | `index.html#/21` (`walk.js`) | 머무름 감지 · 응원 열림 · 다음 쉴곳 시간 | startRest, getRestCheer, listOutingNotifications | P0 |
| 22 '우리 쉼' 보냄 | `index.html#/22` (`walk.js`) | 진동 · 3초 되돌리기 · 화장실 급해요 | sendRestSignal, listOutingNotifications | P0 |
| 23 가까운 쉼터 · 화장실 길 | `index.html#/23` (`walk.js`) | 가장 가까운 화장실 · 내 걸음 시간 · 길 보기(휴대폰 안 계산, 남기지 않음) | 묶음(getCourseBundle) | P0 |
| 24 걷는 길 보기 | `index.html#/24` (`walk.js`) | 운영자 확인 길 · 예상 시간 | 묶음(getCourseBundle) | P0 |
| 25 119 | `index.html#/25` (`walk.js`) | `tel:119` · 위치 글자 · 국가지점번호 | (없음) | P0 |
| 26 마치기 확인 | `index.html#/26` (`walk.js`) | 여기서 마칠까요 · 아직 걷고 계세요 | finishOuting, confirmStillWalking | P0 |
| 27 나들이 결과 | `index.html#/27` (`record.js`) | 코스 · 시간 · 거리 · 후기 · 사진 · 나중에 · 위치 제공 통보('추억 지도로 남기기'는 C) | getOutingResult, getUnseenLocationNotices, markLocationNoticeSeen | P0 |
| 28 한 줄 후기 쓰기 | `index.html#/28` (`record.js`) | 한 줄 · 별점(고르는 문구 · 말로 쓰기는 C) | upsertMyReview | P0 |
| 29 사진 남기기 | `index.html#/29` (`record.js`) | 찍기 · 고르기 · 1MB 줄이기 · EXIF 제거 · 대기 중 | issuePhotoUploadKey, registerPhoto | P0 |
| 30 세 가지 질문 | `index.html#/30` (`record.js`) | 한 화면 1질문 · 건너뛰기 | submitSurveyAnswer, getConfigBundle(질문 문구) | P0 |
| 31 남기기 완료 | `index.html#/31` (`record.js`) | 받은 포인트 · 메인으로 | getOutingResult | P1 |
| 32 추억 상세 | `index.html#/32` (`record.js`) | 코스 · 날짜 · 사진 · 부부 메시지 · 자녀 응원(추억 지도 · 다시 가기는 C) | getMemoryDetail | P0 |
| 33 포인트 이력 | `index.html#/33` (`record.js`) | 누적 · 최근순 · 돈 아님 안내 | getPointHistory | P1 |
| 34 내 정보 | `index.html#/34` (`me.js`) | 호칭 · 연령대 · 동의 내역 · 메뉴 | getMyInfo | P0 |
| 35 전화로 요청하기 | `index.html#/35` (`me.js`) | 요청 항목 · 10일 안내 | submitRightsRequest | P0 |
| 36 탈퇴하기 | `index.html#/36` (`me.js`) | 남는 것 · 지우는 것 · 한 번 더 | submitRightsRequest | P0 |
| 37 배우자 휴대폰 연결 끊기 | `index.html#/37` (`me.js`) | 확인 창 · 새 휴대폰 안내 | listDisconnectableDevices, disconnectDevice | P0 |

### 5.2 자녀 문자 링크(경로 `/c`) — 11개

| 페이지 | 프로토타입 화면 | 주요 기능 | 연동 API | 우선순위 |
|-------|---------------|----------|---------|---------|
| 40 부모님 번호 등록 | `index.html#/40` (`child.js`) | 두 분 번호 · 동의 2칸 · 이미 가입 안내 | registerParentNumbers | P0 |
| 41 번호 다시 확인 | `index.html#/41` (`child.js`) | 아래 창 · 번호마다 확인 | (없음, 화면 안 확인) | P0 |
| 42 문자 확인번호 넣기 | `index.html#/42` (`child.js`) | 부모님별 6칸 · 3회 틀림 · 재발송 | confirmVerificationCode, resendVerificationCode | P0 |
| 43 두 분 정보 준비 | `index.html#/43` (`child.js`) | 닉네임 추천 · 연령대 · 걸음 빠르기 · 지역 | suggestCoupleNickname, prepareCoupleProfile, getConfigBundle(지역 목록) | P0 |
| 44 시작 문자 결과 | `index.html#/44` (`child.js`) | 발송 결과 · 다시 보내기(부모님 시작 알림은 C) | getStartMessageStatus, resendStartMessage | P0 |
| 45 부모님 연결 요청 | `index.html#/45` (`child.js`) | 부모님 고르기 · 연결 상태 | openChildLink, requestChildConnection, getChildConnectionResults | P0 |
| 46 응원 보내기 | `index.html#/46` (`child.js`) | 수락한 분 · 문구 · 남은 개수 | openChildLink, sendChildCheer, getConfigBundle(응원 문구) | P0 |
| 47 응원 저장 완료 | `index.html#/47` (`child.js`) | 다음 나들이 안내 | (없음) | P0 |
| 48 링크 만료 | `index.html#/48` (`child.js`) | 새 링크 문자로 받기 | reissueChildLink | P0 |
| 49 내 번호 확인 | `index.html#/49` (`child.js`) | 다른 휴대폰 자녀 확인 | verifyChildDevice | P0 |
| 50 부모님 휴대폰 연결 끊기 | `index.html#/50` (`child.js`) | 수락 부모님만 · 확인 창 | listDisconnectableDevices, disconnectDevice | P0 |

### 5.3 운영자 웹(경로 `/admin`) — 5개

| 페이지 | 프로토타입 화면 | 주요 기능 | 연동 API | 우선순위 |
|-------|---------------|----------|---------|---------|
| 60 운영자 로그인 | v1 `60-운영자로그인.html` | 로컬 로그인(시드 계정) · 역할별 메뉴. Cognito는 '나중에 설정' | loginOperatorLocal | P0 |
| 61 코스 등록 | v1 `61-코스등록.html` | GPX 올리기 · 쉼터 · 표준시간 · 40분 넘는 구간 막기 | issuePhotoUploadKeys, registerCourse | P0 |
| 62 쉼터 확인 목록 | v1 `62-쉼터확인목록.html` | 제보 맨 위 · 재확인 등록 · 사진 필수 | getShelterRecheckList, registerShelterRecheck, issuePhotoUploadKeys | P0 |
| 63 통제 정보 관리 | v1 `63-통제정보관리.html` | 출처별 마지막 성공 시각 · 3일 넘음 표시 · 코스별 통제 상태 · 수기 등록 | getControlStatusOverview, registerControlCheck | P0 |
| 64 권리 요청 목록 | v1 `64-권리요청목록.html` | 기한 임박 · 처리 등록 · 위치 기록 삭제 | listRightsRequests, resolveRightsRequest, processAdminLocationRequest | P0 |

- **대응 프로토타입이 없는 것**: v2 `index.html`의 왼쪽 목록 · 오른쪽 설명 틀(`shell.css` · `shell.js`)은 시안 보기용이라  
  제품에 넣지 않음. 화면 번호 38 · 39는 원래 없음  
- **화면이 쓰지 않는 API**: `/internal/*`(S-1 · S-2 · S-3), AI 추천 4개, `/health` · `/ready` 3개, C 기능  
  (`enableMemoryMap` · `getMemoryRoute` · `likeCourse`, 틀만)  
- **공통 응답 규칙**: 오류는 `ErrorResponse(code, message, details, trace_id)`, `message`를 큰 글씨 안내로 그대로 보임,  
  요청마다 `X-Request-Id` 생성, 메인 3초 무응답이면 '지금은 기본 추천' 대체 문구(NFR-P01)

---

## 6. 개발 순서 (Phase별)

### Phase 1: 환경 구성

- **백킹서비스**  
  - `infra/local/mariadb` compose 시간대 `+00:00`(H-14), 서비스별 DB 4개 · 계정 3종(런타임 · 마이그레이션 · 위치) 초기화  
  - moto 서버 compose 추가 + `bootstrap_messaging.py`(주제 · 대기열 6 · DLQ 6 · 구독 필터 · 버킷 2)  
  - moto 원본 전달 + 필터 동작 실행 확인(Q-1), 공공데이터 3종 재시험 1회씩(EXT-06 · 07 · 09)  
- **백엔드**  
  - 서비스 4개 뼈대: uv(Python 3.14) · `pyproject.toml` · `uv.lock`, 계층 폴더, `create_app()`, pydantic-settings  
    (`../.env` 공통 + 서비스 `.env`), `/health` · `/ready`, ruff · mypy · import-linter · pytest 설정  
  - 공통 규약 4벌(ErrorResponse · EventEnvelope · OutboxRecord · 시계 · 작업 단위)을 각자 `application/models`에 정의  
  - Alembic 서비스별 `migrations/`(본문은 `*-schema.md` DDL 원본 SQL, `op.execute`), 설정 표 마이그레이션(C-11)  
  - 로컬 인증 의존성(`AUTH_MODE=local_jwt`): 부모님 · 자녀 · 운영자 · 서비스 JWT 검증 후 클레임 주입(10-3)  
  - H-10 반영: 수신 핸들러 서명 `handle_message(message: dict)` 통일, 위치 파티션 작업 담당(나들이 `run_scheduled_jobs`),  
    위치 키 seq 부여 · 충돌 격리, 예약 임대 칸, 철회 표지 · 저장 전 철회 대조, S-1 응답 프로필 판, 칸 암호 키 버전,  
    작업자 묶음 실행기, 동기 호출 포트 이름(`MemberClientPort` · `CourseClientPort`)  
- **프론트엔드**  
  - `frontend/` Vite + React + TypeScript strict, 포트 3000, 경로 3그룹 지연 로딩, `src/apps` 경계 ESLint 규칙  
  - 디자인 토큰 이식, 공통 부품(머리줄 · 큰 단추 · 선택 행 · 아래 창 · 확인 창 · 큰 숫자판 · 상태 띠 · `WalkGrid`)  
  - API 클라이언트(openapi-typescript로 yaml 4개 → 타입), 오류 문구표, `X-Request-Id`, 3초 대체 문구  
  - Vite `server.proxy`: `/api/member` → 8081, `/api/course` → 8082(정적 묶음 포함), `/api/outing` → 8083  
    (경로 앞부분 제거, 대상 주소는 `DEV_PROXY_*`), Prism 모의 서버 선택 사용  
  - 시험 기반: Vitest · Playwright(Chrome) · axe · 글자 18px · 누를 곳 44px 자동 점검(`check-v2.js` 규칙 이식)  
- **AI**  
  - `ai-recommend/` 뼈대(패키지 구조도 6절), `Settings` · `settings_loader`, 가짜 포트 묶음 `tests/fakes.py`  
  - Alembic 표 12개, `GROQ_API_KEY` · `OPENAI_API_KEY` 존재만 점검하는 확인 스크립트(값 읽지 않음)  
  - 3.14 환경 chromadb 1.5.9 · kiwipiepy 0.25.1 · bm25s 0.3.17 설치 · import는 클로니 실측 완료 → `uv.lock` 고정만

### Phase 2: API 계약 기반 병렬 개발

- **백엔드 서비스 개발 순서**: member → (course ∥ ai-recommend) → outing

| 순서 | 서비스 | 범위(HLA 단계) | 병렬 | 핵심 완료 기준 |
|-----|--------|---------------|------|---------------|
| 1 | member | 대리가입 · 핀 · 토큰 갱신(G-7) · 동의 · 기기 · 문자(가짜 + SENS 어댑터) · 운영자 로컬 로그인(G-4) · 권리 요청, S-1 · S-3 응답, E-1 · E-2 발행(1-0 · 1-1) | 시작점 | 동의 전 E-1 0건, 핀 4 · 5 · 6회 경계, 멱등 |
| 2 | course | 코스 모델 · 안전 필터 · 메인(S-1 + 폴백) · 규칙 순서 · 문장 틀 · 날씨 · 통제(G-5) · 묶음 발행(G-1) · 운영자 코스 · 쉼터(G-6), S-2 응답, E-3 · E-4 발행(1-1 · 1-2) | member 계약 확정 뒤, AI와 병렬 | AI 없이 메인 완성, 바깥 하나씩 멈춰도 멈춘 화면 0, 묶음 5MB 이하 |
| 3 | ai-recommend | A1 ~ A10(아래) | course · outing과 병렬(사건 계약 기반) | 메인 LLM 0회, 정지 시 규칙 폴백 |
| 4 | outing | 함께 걷기 · 상태 조회(G-3) · 위치 대기열 · 예약 · 아웃박스 · 알림(웹 피드 G-2 + FCM 어댑터) · 기록 · 사진 · 응원 · 포인트 · 위치 운영(1-2 일부 · 1-3), S-2 · S-3 호출, E-5 발행 | S-2 · S-3 응답 구현 뒤(가짜 HTTP 서버로 선행 가능) | 재기동 예약 유실 0, 중복 알림 0, 철회 경합 통과 |

- 서비스 안 순서: domain → application(포트 · 서비스, 가짜 포트 단위 시험) → infrastructure(MariaDB testcontainers ·  
  moto 계약 시험) → presentation(라우터 · 작업자). 테스트 없는 코드 없음  
- **프론트엔드 페이지 개발 순서**

| 순서 | 묶음 | 화면 | 이유 |
|------|------|------|------|
| 1 | 자녀 대리가입 | 40 ~ 44, 48, 49 | 부모님 연결의 선행(UFR-MEMB-010 ~ 030) |
| 2 | 부모님 첫 연결 | 01 ~ 06 | 토큰 없이는 다른 화면 불가 |
| 3 | 운영자(병행) | 60 ~ 63 | 코스 · 쉼터 자료 투입이 메인 추천의 선행 |
| 4 | 메인 · 코스 | 07, 08, 11 ~ 15 | 핵심 가치: 약한 쪽 기준 추천 |
| 5 | 함께 걷기 시작 | 16 ~ 19 | 걷기 전 단계 |
| 6 | 걷는 중 | 20 ~ 26 | 안전 직결, 가장 먼저 시험 |
| 7 | 남기기 · 추억 | 27 ~ 33 | 나들이 완결 뒤 |
| 8 | 연결 · 내 정보 | 09, 10, 34 ~ 37, 45 ~ 47, 50, 64 | 마무리 |

- **AI 서비스 개발 순서**: A1 도메인 규칙(문장 틀 · 출력 검사 · 40자) → A2 규칙 점수 순위 ∥ A3 사건 입구(E-1 ~ E-6,  
  E-2 3분류) → A4 아웃박스 · 중계 · E-7 · E-8 · health ∥ A5 Groq 게이트웨이(허용 목록 · 차단기 · 요청 제한 · 비용 한도) ·  
  E-9 → A6 비교 묶음 · 내부 창구 · 서비스 JWT → A7 RAG 어댑터 · 색인 CLI(원본 준비와 병렬) → A8 인용 검증 · 재작성 →  
  A9 밤 작업 · 보관 기간 정리 → A10 평가셋 vector · hybrid 비교 기록

### Phase 3: 통합 연동

- 프론트엔드 실제 API 연동: Prism → 실제 서비스(환경변수만 교체), G-1 ~ G-7 화면 재연결,  
  Playwright 브라우저 2개로 부부 시나리오(시작 · 쉬어가자 · '우리 쉼' · 마침)  
- 서비스 간 동기 호출 실연동(S-1 ~ S-3, 서비스 JWT, 1초 제한 · 차단기), 사건 계약 시험(발행 스키마 ↔ 구독 DTO 자동 대조)  
- 백엔드-AI 연동(사건 기반): ① 회원 E-1 → AI 순위 저장 ② 코스 E-3 · E-4 → E-7 · E-9 → 코스 사본 ③ E-2 철회 3분류 →  
  E-8 · 삭제 ④ LLM 장애 주입 → 틀 폴백 E-9(`sentence_type=TEMPLATE`) ⑤ 메인 열 때 AI 호출 0회 확인(외부 시퀀스 03)  
- DLQ 이동 · 재처리, 바깥 장애 대체 동작 표(HLA 12.7) 하나씩 멈춤 시험  
- 외부 실호출: Groq · OpenAI 소량(색인 1회 + 문장 수 건), 공공데이터 3종(재시험 결과에 따름). SENS · FCM · 지도 · Cognito는  
  미설정이라 실호출 시험 생략으로 기록(어댑터 코드 + 가짜 대체로 시험)

### Phase 4: 테스트 및 QA

- 유저스토리 Must 67개 기준 9장 시나리오, 외부 시퀀스 01 ~ 11 끝에서 끝으로  
- 필수 시험(HLA 6.3.1, 누락 시 병합 금지): 동의 전 추천 0건 · E-2 삭제 전파 · 철회 경합 · LLM 허용 목록 · 로그 마스킹 ·  
  위치 열람 기록 · 멱등  
- 화면: variant 전수 렌더 + axe 위반 0 + 글자 18px · 누를 곳 44px · 가로 넘침 0, 금지 단어 점검(uiux.md 1.2),  
  오프라인 흉내(위치 대기열 쌓기 → 복귀 전송, 사진 대기 → 자동 전송, 묶음으로 20 ~ 24 동작)  
- AI: 위반 견본 30건 100% 차단, 인용 견본 9건, 평가셋 22문항(recall@5 0.8 · 범위 밖 1.0 · 인용 통과 0.9 · 범위 누수 0)  
- 커버리지 시작 목표 domain · application 80%(가정, 가디언 합의 뒤 확정)

---

## 7. 아키텍처 결정사항 (ADR 요약)

설계 ADR(HLA 13.1) 중 이번 개발에 직접 걸리는 것 + develop 결정.

| 결정 | 선택지 | 결정 사유 | 영향 범위 |
|------|--------|----------|----------|
| ADR-001 언어 · 실행 모델 | Python 3.14 + FastAPI 동기 / async / 3.15 | 클래스 설계가 동기, async 라이브러리 정체, onnxruntime cp315 바퀴 없음 | 4개 서비스 |
| ADR-002 서비스 내부 구조 | Layered(DIP) / Clean / Hexagonal | Python 스택 규칙, 포트 뒤 어댑터로 바깥 7종 · AI 교체 자리 | 4개 서비스 |
| ADR-004 서비스 수 | AI 추천 분리(4개) / 코스에 포함(3개) | 사용자 결정, LLM 격리 · 학습 모델 교체 자리 | ai-recommend · course |
| ADR-007 DB | MariaDB 11.4 · DB 4개 · 계정 분리 / 서비스별 서버 | 로컬과 같은 판, 비용 | 4개 서비스 |
| ADR-008 비동기 | 아웃박스 + SNS + SQS / Kafka · RabbitMQ | 저장 · 보내기 원자성, 최소 한 번 + 멱등 | 4개 서비스 |
| ADR-009 추천 | 미리 계산 + 사본 + 규칙 폴백 / 화면 때 AI 호출 | 메인 p95 2초, AI 멈춤 무해 | course · ai-recommend |
| ADR-010 LLM · RAG | Groq 문장만 + OpenAI 임베딩 · Chroma · BM25 / LangChain 체인 | 근거 있는 문장, 작은 규모 내장 색인 | ai-recommend |
| ADR-011 캐시 | Redis 없음 / Redis | 사본 표 · CDN으로 목표 충족 | 전체 |
| ADR-012 판정 위치 | 휴대폰 안 판정 + 판 번호 정적 묶음 / 서버 판정 | 산속 전파 · 배터리 | course · frontend |
| D-1 앱 구성(develop) | **A안** 한 프로젝트 3경로 / B안 패키지 3개 | 한 번 설치 · 한 번 시험, 토큰 · API 클라이언트 공유, ESLint 경계로 나중 분리 비용 낮음(클로니 승인) | frontend |
| D-2 부모님 앱(develop) | React 모바일 웹 / React Native | develop 플랫폼 제약 · 자동 브라우저 시험(클로니 결정). 웹 대체 한계는 0장 | frontend · outing |
| D-3 로컬 메시지(develop) | **moto 서버 1컨테이너** / LocalStack / ElasticMQ | 무료, SNS · SQS · S3 한 번에, 어댑터 코드 동일(`endpoint_url`). LocalStack 인증 토큰 문제(클로니 결정) | 4개 서비스 |
| D-4 로컬 인증(develop) | 서비스가 JWT 직접 검증(`AUTH_MODE=local_jwt`) / 로컬 게이트웨이 | 권한 부여 Lambda는 범위 밖. 운영은 `gateway_claims`로 클레임 헤더만 읽음, 라우터 코드는 같음 | 4개 서비스 |
| D-5 웹 알림(develop) | 아웃박스 `DELIVERY_JOB` 읽는 알림 조회 창구(G-2) / 웹 푸시(Service Worker Push) | 표 추가 없음, 서버 키 · 구독 관리 불필요, FCM 설정 뒤에도 놓친 알림 보충으로 유지 | outing · frontend |
| D-6 묶음 배포(develop) | 코스 서비스 정적 경로 `/bundles/**`(로컬만) / 별도 정적 서버 | 포트 · 프로세스 1개 줄임, 운영 CDN과 같은 상대 경로 | course · frontend |
| D-7 시간대(develop) | DB UTC(`+00:00`) / KST | HLA 6.3.1 규약, 운영 RDS와 일치(H-14, 클로니 결정) | 4개 서비스 |
| D-8 설정 저장소(develop) | 서비스 DB 설정 표 / 설정 파일만 | HLA 1-0 '설정 표' · NFR-COMM-070a(운영 중 값 변경). 표 추가는 C-11(확인 필요 Q-3) | 4개 서비스 |
| D-9 외부 어댑터 전환 | `*_MODE` 환경변수로 실제 · 가짜 선택 / 코드 분기 | 미설정 연동(SENS · FCM · Cognito)도 실제 어댑터 코드 + 폴백 유지, 하드코딩 없음 | 4개 서비스 |

### 7.1 설계 ADR 15개 한 줄 요약 (HLA 13.1 전체)

위 표는 이번 개발에 직접 걸리는 결정만 담음. 아래는 HLA 13.1의 ADR 15개를 빠짐없이 한 줄씩 옮긴 것이며,  
상세 근거 · 대안은 `docs/design/high-level-architecture.md` 13.2 ~ 13.16 참조. 이번 개발 영향 열에 '로컬 범위 밖'은  
로컬 구성에서 실제로 만들지 않고 어댑터 · 설정만 두는 결정을 뜻함.  

| ID | 한 줄 요약 | HLA 상태 | 이번 개발(로컬) 영향 |
|----|-----------|---------|--------------------|
| ADR-001 | 전 서비스 Python 3.14 + FastAPI 동기 모델 | 승인 | 4개 서비스 공통 스택 |
| ADR-002 | 서비스 내부는 Layered Architecture(DIP), 포트 뒤 어댑터 | 승인 | 4개 서비스 폴더 구조 |
| ADR-003 | AWS 단일 클라우드 · 서울 리전 | 승인 | 로컬 범위 밖(배포 단계) |
| ADR-004 | 서비스 4개(회원 · 코스 · 나들이 · AI 추천 분리) | 승인 | 서비스 목록(1장) |
| ADR-005 | 컨테이너 플랫폼 Amazon EKS(조건부, 시범 4주차 재평가) | 조건부 제안 | 로컬 범위 밖(물리 설계 확정) |
| ADR-006 | 진입점 CloudFront + WAF + API Gateway HTTP API + Lambda 권한 부여 | 제안 | 로컬 범위 밖, 로컬은 D-4(`local_jwt`) |
| ADR-007 | MariaDB 11.4 인스턴스 1개 · DB 4개 · 계정 분리 | 승인 | 로컬 MariaDB 11.4 |
| ADR-008 | 서비스 간 비동기 = 아웃박스 + SNS 주제 + SQS 구독 대기열 | 승인 | 로컬은 D-3(moto 서버) |
| ADR-009 | 추천 = 미리 계산 + 사본 + 규칙 폴백(메인 AI 0회) | 승인 | course · ai-recommend 계약 |
| ADR-010 | LLM Groq(문장만) + RAG(OpenAI 임베딩 · Chroma · BM25) | 제안 | ai-recommend 4장 범위 |
| ADR-011 | MVP 공유 캐시(Redis) 없음 | 승인 | Redis 컨테이너 없음 |
| ADR-012 | 휴대폰 안 판정 + 판 번호 정적 묶음(CDN) | 승인 | 로컬은 D-6(`/bundles/**`) |
| ADR-013 | 프론트엔드 React Native(Expo) + React(Vite), TypeScript | 제안 | 로컬은 D-2(React 모바일 웹) |
| ADR-014 | CI GitHub Actions + CD ArgoCD(Helm, GitOps), 수동 배포 금지 | 제안 | 로컬 범위 밖(배포 단계) |
| ADR-015 | 위치 수집 = 나들이 입구 → SQS 위치 대기열 → 멱등 저장 | 승인 | outing 위치 경로 |

---

## 8. 서비스별 입력 파일 매핑

경로는 `docs/design/` 기준. 행위 계약 테스트 폴더는 develop Phase 1 / Step 2에서 만듦(현재 없음).

| 서비스 | API 명세 | DB 설계 | 패키지 구조 | 행위 계약 테스트 |
|--------|---------|---------|-----------|----------------|
| member-service | `api/member-service-api.yaml` | `database/member.md` · `member-schema.md` · `member-erd.puml` | `class/package-structure.md` #3 회원 서비스, `class/member.puml` | `test/design-contract/member/` |
| course-service | `api/course-service-api.yaml` | `database/course.md` · `course-schema.md` · `course-erd.puml` | `class/package-structure.md` #4 코스 서비스, `class/course.puml` | `test/design-contract/course/` |
| outing-service | `api/outing-service-api.yaml` | `database/outing.md` · `outing-schema.md` · `outing-erd.puml` | `class/package-structure.md` #5 나들이 서비스, `class/outing.puml` | `test/design-contract/outing/` |
| ai-recommend-service | `api/ai-recommend-service-api.yaml` | `database/ai-recommend.md` · `ai-recommend-schema.md` · `ai-recommend-erd.puml` | `class/package-structure.md` #6 AI 추천 서비스, `class/ai-recommend.puml`, `ai-service-design.md` | `test/design-contract/ai-recommend/` |
| frontend | yaml 4개(openapi-typescript 타입 생성) | - | 6.1.2 · 6.3.2(HLA), 7장 D-1 | `test/design-contract/frontend/`(화면 · 접근성) |

- 공통 규약 기준: `class/common-base.puml`, 캐시: `database/cache-db-design.md`, 외부 연동: `external-integrations.md`

---

## 9. 테스트 시나리오 (유저스토리 기반)

Must 67개 전부를 아래 TC가 덮음(TC당 여러 스토리). '로컬 대체'는 이번 범위에서 줄여서 시험하는 항목.

| TC-ID | 유저스토리 | 시나리오 | 검증 포인트 | 관련 시퀀스 |
|-------|-----------|---------|-----------|-----------|
| TC-01 | UFR-MEMB-010 | 자녀가 부모님 두 번호 등록 · 문자 확인번호 3회 틀림 · 재발송 | 번호별 확인, 3회 틀림 막힘, 문자 가짜 어댑터 기록 | outer/01-자녀대리가입, inner/member-부모님번호확인 |
| TC-02 | UFR-MEMB-020 | 두 분 정보 준비 뒤 동의 없이 7일 경과 | 임시 보관 7일 자동 삭제(시계 주입), 동의 전 E-1 0건 | outer/01, inner/member-부부정보준비 · member-미동의정보정리 |
| TC-03 | UFR-MEMB-030 | 개인별 시작 문자 발송 · 실패 뒤 다시 보내기 | 발송 상태 조회, 하루 한도 | inner/member-시작문자발송 |
| TC-04 | UFR-MEMB-070 | 시작번호 첫 연결 → 핀 설정 → 핀 로그인 4 · 5 · 6회 틀림 → 토큰 만료 뒤 갱신(G-7) | 5회 10분 잠김, 갱신 토큰 재사용 시 401 · 폐기 | outer/02-첫실행로그인시작설정, inner/member-휴대폰첫연결 · member-간편핀로그인 |
| TC-05 | UFR-MEMB-080 | 부모님 각자 동의 · 본인 정보 '맞아요' · 체력 동의 따로 | 동의 판 기록, 동의 뒤에만 E-1 발행 | outer/02, inner/member-동의기록 |
| TC-06 | UFR-MEMB-090 | 배우자 앱 · 자녀 링크에서 잃어버린 휴대폰 끊기 | 끊긴 기기 다음 요청 401, 31 · 61초 경계 | inner/member-기기연결끊기 |
| TC-07 | UFR-MEMB-100, UFR-MEMB-110 | 자녀 연결 요청 → 부모님별 수락 · 거절 | 수락한 부모님만 범위, 결과 조회 | outer/11-자녀연결요청수락, inner/member-자녀연결요청 · member-자녀연결수락 |
| TC-08 | UFR-MEMB-120 | 자녀에게 보이는 범위 스위치 변경 | 늘 안 보이는 4개 고정, S-3 응답 반영 | inner/member-공개범위설정 · member-알림주소조회 |
| TC-09 | UFR-MEMB-130, AFR-MEMB-010 | 내 정보 보기 → 전화로 요청 · 탈퇴 → 운영자 처리 | 10일 기한 표시, 처리 결과 기록, 탈퇴 시 E-2 | inner/member-내정보요청 · member-권리요청처리 |
| TC-10 | UFR-CRSE-010, UFR-CRSE-020 | 한 분만 들어온 부부 메인 · 체력 차이 큰 부부 메인 | 약한 쪽 기준 순서, 통제 길 제외, S-1 실패 시 보수 단계 | outer/03-메인화면보기, inner/course-메인추천조회 · member-걷기조건조회 |
| TC-11 | UFR-CRSE-030a | 문장 틀 · 출력 검사기에 위반 견본 30건 투입 | 100% 차단, 40자 · 금지어 | inner/ai-recommend-이유문장만들기 |
| TC-12 | UFR-CRSE-030b | 밤 문장 미리 만들기 · 비용 한도 79 · 80 · 81% | 메인 LLM 0회, 80% 경보 · 100% 중지 · 틀 폴백 | inner/ai-recommend-이유문장만들기 · course-추천결과사본저장 |
| TC-13 | UFR-CRSE-040 | 특보 날 · AI 정지 상태로 메인 열기 | 기본 추천 · 특보 띠, 멈춘 화면 0 | outer/03, inner/course-날씨정기갱신 |
| TC-14 | UFR-CRSE-060, UFR-CRSE-070 | 코스 상세 → 쉼터 목록 → 쉼터 상세(G-6) | 미확인 수치 '미확인', 확인 날짜 100%, 6개월 넘으면 '다시 확인 중' | outer/04-코스고르고쉼터확인, inner/course-코스상세조회 |
| TC-15 | UFR-CRSE-080, AFR-CRSE-030 | 통제 정기 갱신 실패 3일 경과 · 수기 확인 등록 · 화면 63 조회(G-5) | 71 · 72 · 73시간 경계, 통제 의심 길 추천 제외, 출처별 시각 | inner/course-통제정보정기갱신 |
| TC-16 | UFR-CRSE-100 | 길 정보 내려받기(목록 → 코스 묶음 · 설정 묶음, G-1), 50% 중단 · 변조 파일 | sha256 불일치면 이전 판 유지, 묶음 5MB 이하, 걷는 중 교체 금지 | outer/04, inner/course-코스묶음발행 |
| TC-17 | AFR-CRSE-010 | 운영자가 GPX · 쉼터 · 표준시간으로 시범 코스 등록 | 40분 넘는 구간 막힘, 확인 사람 · 날짜 필수, 조작 기록 | inner/course-코스등록 |
| TC-18 | AFR-CRSE-020 | 쉼터 확인 기한 매일 점검 · 제보 · 현장 재확인 | 제보 맨 위, 사진 필수, 상태는 운영자 확인 뒤만 바뀜 | inner/course-쉼터확인기한관리 · course-쉼터제보접수 |
| TC-19 | UFR-WALK-010 | 함께 걷기 시작 → 배우자 참여 → 위치 동의 → 두 분 준비(G-3 상태 조회) | 같은 시작 시각, 설정 판 고정, S-2 실패 시 UNVERIFIED | outer/05-함께걷기, inner/outing-함께걷기시작 · course-출발가능여부확인 |
| TC-20 | UFR-WALK-020, UFR-WALK-300 | 걷는 중 화면 큰 단추 넷 · 모든 화면 [메인으로] | 단추 자리 · 크기 고정, 메인으로 100% | outer/05 |
| TC-21 | UFR-WALK-030a, UFR-WALK-030b | 위치 모으기 · 오프라인 보관 · 복귀 묶음 전송, 같은 묶음 2회 · 동시 3건 | 위치 대기열 멱등(한 번 저장), 6시간 보관 뒤 삭제 | outer/05, inner/outing-위치받기저장 |
| TC-22 | UFR-WALK-040, UFR-WALK-050a | 다음 쉴곳 이동시간 · '10분 전' 쉬어가자(휴대폰 안 계산, 화면 켜짐) | 약한 쪽 가중치 · 골든 시험 자료 일치, 로컬 알림 1초 | outer/05, inner/outing-쉬어가자알림접수 |
| TC-23 | UFR-WALK-050b, UFR-WALK-060 | 떨어짐 보정 · 상대 알림(G-2 조회) · 5분 미확인 재알림, 작업자 강제 종료 | 4분 59초 · 5분 · 5분 1초, 재기동 유실 0, 중복 알림 0 | inner/outing-떨어짐보정위치전달 · outing-미확인재알림 |
| TC-24 | UFR-WALK-080, UFR-WALK-090 | 쉼터 머무름 감지 → 쉼 시작 → 자녀 응원 열림 | 응원 열림 알림, 응원 포인트 적립 | inner/outing-쉼시작응원열림 · outing-포인트적립 |
| TC-25 | UFR-WALK-100, UFR-WALK-110 | 일몰 ±1분 경계 하산 안내 · 길 벗어남 · 119 화면 | 묶음 일몰 계산, `tel:119` · 위치 글자 · 국가지점번호 | outer/05 |
| TC-26 | UFR-WALK-120a, UFR-WALK-120b, UFR-WALK-130 | 도착점 마침 · 중간 마침 · 응답 없음 중단 | 위치 수집 멈춤, 기록 자동 저장, E-5 1회 발행 | inner/outing-나들이마치기 · outing-무응답확인중단 |
| TC-27 | UFR-WALK-140, UFR-WALK-150 | 가까운 이용 가능한 화장실 찾기 | 실제 걷는 길(접근로)만, 직선 거리 0건, 서버 기록 0건 | outer/06-가까운화장실찾기 |
| TC-28 | UFR-WALK-160, UFR-WALK-170 | '우리 쉼' 보내기 · 연타 · 실패 다시 보내기 · 상대 수신(G-2) | 누른 사람 · 까닭 미저장, 연타 묶기, 멱등 | outer/07-우리쉼신호, inner/outing-우리쉼신호보내기 |
| TC-29 | UFR-WALK-180, UFR-WALK-190, UFR-WALK-210 | 결과 먼저 → 한 줄 후기 · 별점 → 사진 올리기(대기 → 자동 전송) | 나중에 남기기, 사진 1MB · EXIF 제거, 미리 서명 주소 기한 | outer/08-후기사진포인트쌓기, inner/outing-후기남기기 · outing-사진남기기 |
| TC-30 | UFR-WALK-220, UFR-WALK-230 | 후기 · 사진 포인트 적립 · 세 가지 질문 | 포인트 중복 0, 질문 건너뛰기 | inner/outing-포인트적립 · outing-세가지질문답하기 |
| TC-31 | UFR-WALK-270 | 추억 상세 보기 | 사진 · 부부 메시지 · 자녀 응원, C 기능 막힘 | outer/09-추억과포인트이력보기, inner/outing-추억이력조회 |
| TC-32 | UFR-WALK-310a, UFR-WALK-310b, NFR-COMM-050, NFR-COMM-060 | 위치 저장 칸 · 암호 · 만료일 · 보유 고지 · 운영자 열람 · 삭제 | 좌표 암호문만 저장, 열람 기록 자동 100%, 확인자료 자동 기록 | inner/outing-위치기록삭제 |
| TC-33 | UFR-WALK-330 | 자녀 응원 미리 보내기 · 남은 개수 | 수락 부모님만, 링크 열쇠 범위 | outer/10-자녀응원보내기, inner/outing-자녀응원미리보내기 |
| TC-34 | NFR-COMM-010, NFR-COMM-020 | 화면 53개 variant 전수 렌더 | axe 위반 0, 18px · 44px · 대비 4.5 : 1, 금지어 0 | 해당 없음(화면) |
| TC-35 | NFR-COMM-030a, NFR-COMM-030b | 바깥 7종(문자 · 푸시 · 날씨 · LLM · 공공데이터 · 지도 · 사진) 하나씩 멈춤 | 차단기 열림 · 폴백, 멈춘 화면 0(HLA 12.7) | outer/03 · 05 |
| TC-36 | NFR-COMM-040, NFR-COMM-110 | `/health` · `/ready` · 작업자 하트비트 · 로컬 점검 묶음(ruff · mypy · import-linter · pytest) | DB · 대기열 끊으면 503, 점검 통과. 로컬 대체: 배포 게이트 · 주말 금지는 deploy 몫 | 해당 없음(운영) |
| TC-37 | NFR-COMM-070a | 설정 표 값 변경 → 프로세스 안 캐시 만료 뒤 반영, 설정 묶음 새 판 | 재배포 없이 반영, 나들이 중 판 고정 | inner/course-코스묶음발행 |
| TC-38 | NFR-COMM-070b | 위치 묶음 동시 투입(로컬 대체: 소규모) | 유실 0 · 중복 0. 본 부하 합격 기준은 Phase 1-4 범위 밖 | inner/outing-위치받기저장 |
| TC-39 | NFR-COMM-080a, NFR-COMM-080b | 카드 5장 문장 종류 · 탈락 사유 · 측정 사건 기록 | 기록 칸 100%, 지표 조회(`/internal/metrics`) | inner/ai-recommend-운영상태확인 |
| TC-40 | NFR-COMM-090 | 로컬 대체: 브라우저 2개 부부 시나리오 + 오프라인 흉내 | 실기기 3종 시험은 웹 대체로 범위 밖(0장) | outer/05 · 07 |
| TC-41 | NFR-COMM-100 | 동의 · 위치 보유 고지 · 의료 아님 문구 표시 | 문구 화면 표시 100%(약관 본문은 법률 자문 몫) | outer/02 |
| TC-42 | AFR-COMM-010 | 운영자 로컬 로그인(G-4) · 역할 2개 · 조작 기록 | 역할 밖 경로 403, 운영 설정에서 404, 모든 조작 기록 | 해당 없음(운영자) |
| TC-43 | UFR-CRSE-020, UFR-WALK-310a(필수 시험) | E-2 철회 직후 위치 100건 · 늦은 E-7 투입 | 저장 0건 · 사본 미생성, 서비스별 삭제 대상 일치 | inner/course-부부정보삭제 · ai-recommend-부부추천결과삭제 |

---

## 10. 환경 구성 정보 (Step 2 가이드용)

### 10-1. 공통 모듈 구성

| 컴포넌트 | 위치 (서비스별) | 설명 |
|----------|----------------|------|
| 공통 응답 · 오류 모델 | `{service-name}/app/application/models/`(나들이는 이미 분리, 회원 · 코스 · AI도 `models/` 패키지로 나눔) | ErrorResponse(code · message · details · trace_id), 응답 DTO(pydantic) |
| 사건 봉투 · 아웃박스 모델 | 같은 위치 | EventEnvelope(사건 번호 · 종류 · 판 · 발생 시각 · 실림), OutboxRecord |
| 예외 처리기 · 요청 번호 | `{service-name}/app/presentation/api.py` | `create_app()`에서 예외 → ErrorResponse, `X-Request-Id` 전파 · 생성 |
| 인증 의존성 | `{service-name}/app/presentation/auth.py` | `AUTH_MODE`에 따라 JWT 검증(로컬) 또는 클레임 헤더 읽기(운영) |
| 시계 · 작업 단위 · 설정 | application 포트 `ClockPort` · `UnitOfWorkPort` · `ConfigPort`, infrastructure 구현 | `NOW()` 대신 주입 시계, 설정 표 + 프로세스 안 캐시 |
| ORM 공통 필드 | `{service-name}/app/infrastructure/orm_models.py` | UUID `CHAR(36) ascii`, 시각 UTC `DATETIME(3)` · created_at · updated_at, 연결 직후 `SET time_zone='+00:00'` |

> 공통 모듈(common/) 없음. `class/common-base.puml` 규약을 각 서비스가 자기 `application/models`에 직접 정의(서비스 간 import 금지).

### 10-2. 백킹서비스 요구사항

| 백킹서비스 | 필요 여부 | 판단 근거 | 설정 정보 |
|-----------|----------|----------|----------|
| MariaDB 11.4 | O | 4개 서비스 모두 자기 DB. SQLite 대체 금지(트리거 · 파티션 · `SKIP LOCKED`) | member_db · course_db · outing_db · ai_recommend_db, 포트 3306, 시간대 `+00:00`, 계정 3종 |
| PostgreSQL | X | 데이터 설계가 MariaDB | - |
| Redis | X | MVP 캐시 서버 없음(cache-db-design.md, ADR-011) | 2단계 DB 번호 예약만(0 공통 · 1 회원 · 2 코스 · 3 나들이 · 4 AI) |
| MQ(SNS + SQS, 로컬 moto) | O | 사건 9종 · 위치 · AI 재계산 비동기(2 · 3장) | moto 5000, 주제 `trekking-events`, 대기열 6 + DLQ 6 |
| 객체 저장소(S3, 로컬 moto) | O | 사진 · 묶음 원본 | moto 5000, 버킷 `trekking-photo` · `trekking-bundle` |
| Prism Mock | O(선택 사용) | 서비스 간 병렬 개발 · 프론트 선행 개발 때 미구현 서비스 응답 대체 | 마운트 `docs/design/api/*.yaml`, 포트 4011 ~ 4014 |

### 10-3. 보안 구성

| 항목 | 설정 | 근거 |
|------|------|------|
| 인증 방식 | 부모님 · 자녀 · 운영자 · 서비스 모두 JWT(ES256, PyJWT + cryptography). 부모님 = 접근 토큰 + 기기 묶인 갱신 토큰(교체 방식, G-7), 자녀 = 링크 열쇠(72시간), 운영자 = 설계 Cognito(OIDC) → 로컬은 `loginOperatorLocal`(G-4, `OPERATOR_LOCAL_LOGIN_ENABLED`, 운영 꺼짐), 서비스 = 짧은 기한 서비스 JWT | HLA 11.2.1, EXT-10 미설정 |
| 보안 구성 요소 | `TokenIssuerPort`(회원), 인증 의존성(presentation, `AUTH_MODE=local_jwt` · `gateway_claims`), 서비스 JWT 발급 · 검증, CORS 미들웨어(`CORS_ALLOWED_ORIGINS`), 칸 암호(연락처 · 위치 좌표, 키 버전 칸), 검색용 해시 키, 로그 마스킹 필터, 요청 제한(핀 · 로컬 로그인 잠김) | 클래스 설계서 · HLA 11.2 |
| 보호 대상 API | 부모님 경로 대부분(yaml 기본 security), 자녀 링크 `/child-link/**`, 운영자 `/admin/**`(역할 COURSE_MANAGER · RIGHTS_HANDLER), 내부 `/internal/**`(서비스 JWT, 사람 토큰 거부). 공개: 첫 연결 · 핀 로그인 · 토큰 갱신 · 대리가입 일부 · `/health` · `/ready` · `/bundles/**`(yaml `security: []`) | yaml securitySchemes |
| 동의 범위 | 동의 전 E-1 미발행 · 추천 계산 0건, 위치 · 체력은 동의 범위 안에서만, 철회(E-2) 삭제 전파, 위치 열람 기록 자동 적재 | NFR-C07 · C03 · S07 |
| 비밀 관리 | 실제 값은 `.env`(git 제외)만, `.env.example`에 이름만. `VITE_` 변수에 비밀 금지 | HLA 11.2.2 |

#### 로컬 인증 규약 (2026-12-11 통합 확정, 4개 서비스 공통)

사람 토큰(회원 발급)과 서비스 토큰(서비스 간 호출)을 분리해 아래 한 벌로 맞춤. 비밀 아닌 값은 `{service}/.run/*.run.xml`, 키는 루트 `.env`(서비스 설정 로더가 `../.env` → `.env` 순으로 읽음).  

| 구분 | 항목 | 값 | 설정 위치 |
|------|------|------|-----------|
| 사람 토큰 | 서명 · 알고리즘 | member만 서명(개인 키 `member/.env`), ES256 | member `MEMBER_TOKEN_PRIVATE_KEY` |
| 사람 토큰 | 발급자 `iss` · 키 ID `kid` | `member-service` · `member-local-1` | member `MEMBER_TOKEN_ISSUER` · `MEMBER_TOKEN_KEY_ID`, outing `TOKEN_ISSUER` |
| 사람 토큰 | 검증 공개 키 | member `MEMBER_TOKEN_PUBLIC_KEY`, course · outing `TOKEN_PUBLIC_KEY`(같은 값, 루트 `.env`) | course `JWT_ALGORITHM=ES256` |
| 서비스 토큰 | 알고리즘 · 키 쌍 | RS256, 개인 키 `INTERNAL_SERVICE_TOKEN`(course · outing, 루트 `.env`, 원본 `.temp/local-keys/`) | course `SERVICE_JWT_ALGORITHM`, outing `SERVICE_TOKEN_ALGORITHM` |
| 서비스 토큰 | 검증 공개 키 | `SERVICE_TOKEN_PUBLIC_KEY`(member · course · ai-recommend, 루트 `.env`) | 루트 `.env` |
| 서비스 토큰 | 호출자 `sub`(규약 `{서비스}-service`) | `course-service`(→ member S-1), `outing-service`(→ course S-2 · member S-3) | course 코드 상수, outing `SERVICE_TOKEN_SUBJECT` |
| 서비스 토큰 | 받는 쪽 `aud` | member `member`, course `course`, ai-recommend `ai-recommend` | member `SERVICE_TOKEN_AUDIENCE`, ai-recommend `SERVICE_TOKEN_AUDIENCE` |
| 서비스 토큰 | 허용 호출자 | member `course-service,outing-service,ai-recommend-service`, course S-2는 `outing-service`만 | member `INTERNAL_ALLOWED_CALLERS` |
| 서비스 토큰 | ai-recommend 내부 창구 | RS256, `iss=trekking-services`, `aud=ai-recommend`, `scope`(예 `ai.recompute`), 운영 도구 · 정기 작업이 서명 | ai-recommend `SERVICE_TOKEN_ISSUER` · `SERVICE_TOKEN_AUDIENCE` |
| 서비스 토큰 | 기한 | 60초 | course · outing `SERVICE_TOKEN_TTL_SECONDS` |
| RAG 색인 | S3 버킷 | `trekking-rag-index`(moto 초기화와 같은 이름) | ai-recommend `RAG_INDEX_BUCKET` |

- 서비스 토큰 개인 키가 RSA라 서비스 토큰만 RS256, 사람 토큰은 설계대로 ES256(위 인증 방식 행의 "ES256"은 사람 토큰 기준)  
- 확인: 부모님 핀 로그인 토큰으로 course 메인 추천(S-1) 200, outing 걷기 시작(S-2 · S-3) `departure_check=CONFIRMED`, ai-recommend 서비스 JWT 202 · 사람 토큰 401  

### 10-4. AI 서비스 구조

| 항목 | 값 | 근거 |
|------|------|------|
| 주요 클래스 | 서비스 `ReasonSentenceService` · `RankingService` · `RagIndexService` · `EventIntakeService` · `EventRelayService` · `OpsStatusService` · `RetentionCleanupService`, 어댑터 `GroqGateway` · `RuleScoreRanker` · `RagRetriever` · `RagIndexer` · `RagEmbeddings` · `RagStore` · `CircuitBreaker` · `RateLimiter` | 패키지 구조도 6절 |
| 의존성 방향 | presentation(라우터 · 작업자) → application(서비스 → 포트) → domain, infrastructure(어댑터)가 포트 구현(DIP), `bootstrap.py`만 어댑터 선택 | 클래스 설계서 · AI 설계서 5.3 |
| LLM 제공자 | Groq(`openai/gpt-oss-20b`), 임베딩 OpenAI(`text-embedding-3-small`), SDK 직접 호출(LangChain 체인 미사용, 청킹만 `langchain-text-splitters`) | AI 설계서 2.3 |
| 포트 | 로컬 8084, 컨테이너 8000 | HLA 6.3.1, 1.1 포트표 |

### 10-5. 기술스택 정보

| 영역 | 항목 | 값 | 근거 |
|------|------|------|------|
| 백엔드 | Python 버전 | 3.14(HLA 기준 3.14.11 이상, uv로 설치). 클로니 실측 환경 3.14.5 | HLA 6.1.1 · ADR-001 |
| 백엔드 | 프레임워크 | FastAPI 0.167.0 + Starlette 1.10.0 + Pydantic 2.14.4 + pydantic-settings 2.16.4, 동기 `def` 경로, uvicorn 0.56.0, python-multipart 0.0.34 | HLA 6.1.1 |
| 백엔드 | DB 접근 | SQLAlchemy 2.1.10(동기 세션, 어댑터 안 매핑만) + PyMySQL 1.2.4 + Alembic 1.20.1(본문 원본 SQL) | HLA 6.1.1 |
| 백엔드 | 의존성 관리 | uv 0.13.14(`pyproject.toml` + `uv.lock`, 서비스마다) | HLA 6.1.1 |
| 백엔드 | AWS · HTTP | boto3 1.44.22(`endpoint_url` 주입) · httpx 0.29.0 | HLA 6.1.1 |
| 백엔드 | 토큰 · 암호 | PyJWT 2.15.1 + cryptography 51.0.1 | HLA 6.1.1 |
| 백엔드 | 재시도 · 로그 · 추적 | tenacity 9.2.1 · structlog 26.1.0 · opentelemetry-sdk 1.46.1(차단기는 직접 작성) | HLA 6.1.1 |
| 백엔드 | 시험 · 점검 | pytest 9.2.0 · pytest-cov 7.1.0 · mypy 2.4.1 · ruff 0.17.7 · import-linter 2.17 · moto 5.2.7 · testcontainers 4.15.0 | HLA 6.1.1 |
| 백엔드 | 기타 | gpxpy 1.6.2(코스 GPX) | HLA 6.1.1 |
| 백킹 | DB · 메시지 | MariaDB 11.4(docker) · moto 서버 5.2.x(docker, SNS · SQS · S3 · KMS) | ADR-007, D-3 |
| 프론트엔드 | Node.js | 22.x(로컬 실측 v22.23.4, Vite 요구 20.19+ 또는 22.12+), npm 10.9.9 | 데브-프론트 실측 |
| 프론트엔드 | 프레임워크 | React 19.3.1 + react-dom 19.3.1, Vite 8.4.2 + `@vitejs/plugin-react` 6.3.1, TypeScript strict(7.0.2, 도구 호환 안 되면 5.x 최신) | npm 조회(2026-12-11), HLA 6.1.2 |
| 프론트엔드 | 라우터 · 상태 | react-router-dom 7.18.7 · @tanstack/react-query 5.108.7 · zustand 5.1.0 | npm 조회 |
| 프론트엔드 | 오프라인 · API 타입 | dexie 4.4.7(IndexedDB) + 서비스 워커(vite-plugin-pwa 2.0.0 호환은 설치 시 확인) · openapi-typescript 7.13.0 | npm 조회 |
| 프론트엔드 | 시험 · 점검 | Vitest 5.1.2 · Playwright 1.65.2(Chrome) · `@axe-core/playwright` · ESLint 10.16.0 + jsx-a11y(판은 설치 시 확인) | npm 조회 |
| AI | Python | 3.14(백엔드와 같음) | HLA 6.1.1 |
| AI | 프레임워크 | FastAPI 0.167.0 + Pydantic 2.14.4 + uvicorn 0.56.0(동기), SQLAlchemy · Alembic · boto3는 백엔드와 같은 판 | HLA 6.1.1 |
| AI | AI 전용 | chromadb 1.5.9 · kiwipiepy 0.25.1 · bm25s 0.3.17(3.14.5에서 설치 · import 실측) · `groq` · `openai` · `langchain-text-splitters` · RAGAS(개발 의존성)(SDK 판은 `uv lock` 때 고정) | HLA 6.1.1, 클로니 실측 |

> 판은 HLA 2026-12-11 조회값. 개발 시작 때 `uv.lock` · `package-lock.json`으로 고정하고, 다르면 lock 값으로 이 표를 갱신.

### 10-6. 외부 연동·환경 변수

- 크리덴셜 상태는 `AGENTS.md > ### develop > 외부 연동` 값. 실제 값은 기록하지 않음(`.env` 열람 없음)  
- 파일 배치: 루트 `.env`(외부 API 키 · 공통 키) + 서비스별 `{service}/.env`(DB · 포트 · 대기열 주소),  
  pydantic-settings가 두 파일을 차례로 읽음(서비스 파일 우선). 각 `.env.example`에 이름만 둠  
- DB 접속 변수 이름 통일: `DB_HOST` · `DB_PORT` · `DB_NAME` · `DB_USER` · `DB_PASSWORD`(서비스마다 자기 값, 백엔드 ·  
  AI 초안 차이 해소)

| 환경변수 | 용도 | 사용 서비스 | 외부 연동 ID | 크리덴셜 상태 |
|----------|------|-------------|--------------|---------------|
| `APP_PORT` | API 대기 포트(로컬 8081 ~ 8084, 컨테이너 8000) | 4개 서비스 | - | 로컬 구성 |
| `APP_ENV` | 실행 환경(local · test · prod), 로컬 전용 기능 기본값 결정 | 4개 서비스 | - | 로컬 구성 |
| `DB_HOST` · `DB_PORT` · `DB_NAME` · `DB_USER` | MariaDB 접속(서비스마다 자기 DB · 런타임 계정) | 4개 서비스 | - | 로컬 구성 |
| `DB_PASSWORD` | 런타임 DB 계정 비밀번호 | 4개 서비스 | EXT-16 | 로컬 구성(개발용 값) |
| `DB_MIGRATION_USER` · `DB_MIGRATION_PASSWORD` | 마이그레이션 계정(DDL, Alembic만) | 4개 서비스 | EXT-16 | 로컬 구성 |
| `LOCATION_DB_USER` · `LOCATION_DB_PASSWORD` | 위치 저장 칸 전용 계정 | outing | EXT-16 | 로컬 구성 |
| `MARIADB_PORT` · `MARIADB_ROOT_PASSWORD` | 로컬 compose 호스트 포트 · 관리 계정 | 로컬 compose | - | 로컬 구성 |
| `CONFIG_CACHE_TTL_SECONDS` | 설정 표 프로세스 안 캐시 기한 | 4개 서비스 | - | 로컬 구성 |
| `CORS_ALLOWED_ORIGINS` | 허용 화면 주소(로컬 `http://localhost:3000`) | member · course · outing | - | 로컬 구성 |
| `AUTH_MODE` | 토큰 처리 방식(`local_jwt` 로컬 · `gateway_claims` 운영) | 4개 서비스 | EXT-14 | 로컬 대체 |
| `AWS_REGION` | 리전 | 4개 서비스 | EXT-11 | 로컬 대체(moto) |
| `AWS_ENDPOINT_URL` · `AWS_ACCESS_KEY_ID` · `AWS_SECRET_ACCESS_KEY` | 로컬 SNS · SQS · S3 · KMS 주소 · 가짜 키(로컬만) | 4개 서비스 | EXT-11 | 로컬 대체(moto) |
| `EVENT_TOPIC_ARN` | 사건 주제 | 4개 서비스 | EXT-11 | 로컬 대체(moto) |
| `SUBSCRIPTION_QUEUE_URL` | 서비스별 구독 대기열 | 4개 서비스 | EXT-11 | 로컬 대체(moto) |
| `LOCATION_QUEUE_URL` | 위치 대기열 | outing | EXT-11 | 로컬 대체(moto) |
| `RECOMPUTE_QUEUE_URL` | AI 재계산 대기열 | ai-recommend | EXT-11 | 로컬 대체(moto) |
| `PHOTO_BUCKET` | 사진 버킷(미리 서명 주소) | outing · course | EXT-12 | 로컬 대체(moto S3) |
| `BUNDLE_BUCKET` · `CDN_DISTRIBUTION_ID` · `CDN_BASE_URL` | 코스 · 설정 묶음 발행 · 공개 주소 | course | EXT-13 | 로컬 대체(정적 경로) |
| `BUNDLE_STATIC_ENABLED` · `BUNDLE_LOCAL_DIR` | 로컬 정적 묶음 내어 주기 켜기 · 폴더(운영 꺼짐, G-1) | course | EXT-13 | 로컬 대체 |
| `REVOCATION_TABLE_NAME` | 기기 폐기 목록(로컬은 가짜 포트) | member | EXT-14 | 로컬 대체 |
| `OTEL_EXPORTER_OTLP_ENDPOINT` · `OTEL_SERVICE_NAME` | 추적(로컬은 비움, 표준 출력 JSON 로그만) | 4개 서비스 | EXT-15 | 로컬 대체 |
| `JWT_SIGNING_KEY` | 부모님 · 자녀 · 운영자 토큰 서명 개인 키 | member | EXT-16 | 로컬 구성(개발용 키 쌍) |
| `TOKEN_PUBLIC_KEY` | 사람 토큰 검증 공개 키(`AUTH_MODE=local_jwt`) | 4개 서비스 | EXT-16 | 로컬 구성(개발용 키 쌍) |
| `INTERNAL_SERVICE_TOKEN` | 서비스 JWT 서명 키(부르는 쪽) | course · outing · 운영 도구 | EXT-16 | 로컬 구성(개발용 키 쌍) |
| `SERVICE_TOKEN_PUBLIC_KEY` | 서비스 JWT 검증 공개 키(받는 쪽) | member · course · ai-recommend | EXT-16 | 로컬 구성(개발용 키 쌍) |
| `FIELD_ENCRYPTION_KEY` · `SEARCH_HASH_KEY` | 칸 암호 · 검색 해시 | member | EXT-16 | 로컬 구성(개발용 값) |
| `LOCATION_ENCRYPTION_KEY_ID` | 위치 칸 암호 키(로컬은 대칭 키 가짜 구현) | outing | EXT-16 | 로컬 대체 |
| `MEMBER_SERVICE_URL` | S-1 · S-3 호출 주소(로컬 `http://localhost:8081`) | course · outing | - | 로컬 구성 |
| `COURSE_SERVICE_URL` | S-2 호출 주소(로컬 `http://localhost:8082`) | outing | - | 로컬 구성 |
| `OPERATOR_LOCAL_LOGIN_ENABLED` · `OPERATOR_SEED_FILE` | 운영자 로컬 로그인 켜기(기본 false) · 시드 계정 파일(해시만) | member | EXT-10 | 로컬 대체 |
| `COGNITO_ISSUER_URL` · `COGNITO_AUDIENCE` | 운영자 토큰 발급자 · 대상(운영) | member · course · outing | EXT-10 | 미설정(로컬 대체 인증, 통합 시험 생략 기록) |
| `GROQ_API_KEY` | 이유 문장 LLM 키 | ai-recommend | EXT-01 | 설정 |
| `GROQ_MODEL` | LLM 모델(기본 `openai/gpt-oss-20b`) | ai-recommend | EXT-01 | 설정(기본값) |
| `LLM_MODE` | LLM 어댑터 선택(`groq` · `fake`) | ai-recommend | EXT-01 | 설정 |
| `OPENAI_API_KEY` | RAG 임베딩 키 | ai-recommend | EXT-02 | 설정 |
| `EMBEDDING_MODEL` · `EMBEDDING_MODE` | 임베딩 모델(기본 `text-embedding-3-small`) · 어댑터 선택(`openai` · `fake`) | ai-recommend | EXT-02 | 설정 |
| `NCP_ACCESS_KEY` · `NCP_SECRET_KEY` · `NCP_SENS_SERVICE_ID` · `SMS_SENDER_NUMBER` · `SMS_API_URL` | 문자 발송(SENS) | member | EXT-03 | 미설정(SENS 어댑터 코드 + 가짜 문자 어댑터 폴백, 실호출 시험 생략) |
| `SMS_MODE` | 문자 어댑터 선택(`sens` · `fake`) | member | EXT-03 | 미설정(`fake`) |
| `GOOGLE_APPLICATION_CREDENTIALS` | 푸시 FCM 서비스 계정 JSON 경로 | outing | EXT-04 | 미설정(FCM 어댑터 코드 + 웹 알림 피드 폴백, 실호출 시험 생략) |
| `PUSH_MODE` | 푸시 전달 선택(`fcm` · `web_feed`, G-2) | outing | EXT-04 | 미설정(`web_feed`) |
| `EXPO_PUBLIC_NAVER_MAP_CLIENT_ID` | 네이버 지도(앱 빌드용) | frontend(사용 안 함) | EXT-05 | 미설정(웹 단순 그림 대체, 실호출 시험 생략) |
| `DATA_GO_KR_SERVICE_KEY` | 공공데이터포털 인증키(기상청 · 산림청 · 두루누비) | course · 수집 스크립트 | EXT-06 · 07 · 09 | 설정(03:45 실호출 SERVICE_KEY_IS_NOT_REGISTERED, 재시험 예정) |
| `KMA_BASE_URL` · `KMA_MODE` | 기상청 주소 · 어댑터 선택(`api` · `fixture`) | course | EXT-06 | 설정(재시험 예정, 실패 시 고정 견본 응답) |
| `PUBLIC_DATA_BASE_URL` · `PUBLIC_DATA_MODE` | 산림청 주소 · 어댑터 선택(`api` · `fixture`) | course | EXT-07 | 설정(재시험 예정, 실패 시 고정 견본 응답) |
| `NATIONAL_PARK_BASE_URL` · `NATIONAL_PARK_FETCH_ENABLED` | 국립공원 공지(기본 false, 수기) | course | EXT-08 | 해당 없음(기본 꺼짐 · 수기) |
| `DATA_GO_KR_MOBILE_APP` · `DURUNUBI_BASE_URL` | 두루누비 수집 변수 | 수집 스크립트(서비스 밖) | EXT-09 | 설정(재시험 예정, 막히면 합성 문서) |
| `FIXTURE_DIR` | 바깥 고정 견본 응답 폴더(가짜 어댑터용) | course · ai-recommend | EXT-06 · 07 | 로컬 구성 |
| `RAG_INDEX_DIR` · `RAG_SOURCE_DIR` | RAG 색인 · 원본 폴더 | ai-recommend | EXT-17 | 로컬 대체(폴더) |
| `FRONTEND_PORT` | Vite 개발 서버 포트(3000) | frontend | - | 로컬 구성 |
| `DEV_PROXY_MEMBER` · `DEV_PROXY_COURSE` · `DEV_PROXY_OUTING` | 개발 프록시 대상(실서비스 8081 ~ 8083 또는 Prism 4011 ~ 4013, 브라우저 비노출) | frontend | - | 로컬 구성 |
| `VITE_API_MEMBER` · `VITE_API_COURSE` · `VITE_API_OUTING` | 화면이 부를 API 기준 경로(로컬 `/api/member` 등) | frontend | EXT-14 | 로컬 구성 |
| `VITE_CDN_BASE` | 묶음 기준 주소(로컬 `/api/course`, G-1) | frontend | EXT-13 | 로컬 대체 |
| `VITE_OPS_AUTH_MODE` | 운영자 로그인 방식(`local` 기본, 나중에 `oidc`) | frontend | EXT-10 | 미설정(로컬 대체) |
| `VITE_COGNITO_USER_POOL_ID` · `VITE_COGNITO_CLIENT_ID` · `VITE_COGNITO_DOMAIN` | 운영자 웹 OIDC(나중에 설정) | frontend | EXT-10 | 미설정 |

> 시간 · 한도 · 가중치 같은 업무 상수는 환경변수가 아니라 설정 표(시드) · 설정 묶음으로 둠(하드코딩 금지).

---

### 10-6-1. Phase 1 추가 환경변수 (클로니 반영)

| 변수 | 사용처 | 용도 | 기본값(로컬) |
|------|--------|------|-------------|
| `APP_HOST` | 백엔드 3 · AI | 서버 바인드 주소 | `0.0.0.0` |
| `MARIADB_PORT` · `MARIADB_ROOT_PASSWORD` | compose | 로컬 DB 포트 · root 비밀번호 | `3306` · 로컬 전용 기본값 |
| `DB_PASSWORD` · `DB_MIGRATION_PASSWORD` · `LOCATION_DB_PASSWORD` | compose · 서비스 | 앱(DML) · 마이그레이션(DDL) · 위치 전용 계정 비밀번호 | 로컬 전용 기본값 |
| `MOTO_PORT` · `AWS_REGION` · `AWS_ACCESS_KEY_ID` · `AWS_SECRET_ACCESS_KEY` | compose · 서비스 | moto 포트 · 리전 · 가짜 자격 | `5000` · `ap-northeast-2` · 가짜 값 |
| `PRISM_MEMBER_PORT` · `PRISM_COURSE_PORT` · `PRISM_OUTING_PORT` · `PRISM_AI_PORT` | compose · 화면 | Prism 목 포트 | `4011` ~ `4014` |
| `AI_SERVICE_PORT` | compose(ai 프로파일) | AI 서비스 로컬 포트 | `8084` |
| `MOCK_MODE` | 화면(`generate-runtime-env.sh`) | Prism 목 사용 여부 | `false` |
| `API_GROUP` · `VITE_API_AI` | 화면 | API 경로 접두어 · AI 주소 | 빈 값 |

- 대기열 주소 형식(로컬): `http://localhost:5000/123456789012/{대기열 이름}`, 주제 ARN `arn:aws:sns:ap-northeast-2:123456789012:trekking-events`  
- 초기화 스크립트: `tools/backing/bootstrap_messaging.py`, 메시지 경로 시험: `tools/backing/verify_messaging.py`(Q-1 PASS)  

### 10-6-2. Phase 2 추가 환경변수 (클로니 반영)

| 변수 | 사용처 | 용도 | 기본값(로컬) |
|------|--------|------|-------------|
| `MARIADB_PORT` | compose · 실행 프로파일 | 다른 프로젝트가 3306 점유해 우회 | `3308`(이 PC) |
| `AWS_ENDPOINT_URL` | 백엔드 3 · AI | moto 주소. macOS AirPlay가 `localhost:5000`을 잡아 `127.0.0.1` 사용 | `http://127.0.0.1:5000` |
| `TOKEN_PRIVATE_KEY` · `TOKEN_PUBLIC_KEY` · `TOKEN_ISSUER` · `TOKEN_KEY_ID` | member(서명) · course · outing(검증) | 로컬 대체 인증 JWT(RS256) | `member/.env`에 생성 |
| `FIELD_ENCRYPTION_KEY` · `SEARCH_HASH_KEY` | member | 칸 암호화 · 검색용 해시 | `member/.env`에 생성 |
| `INTERNAL_SERVICE_TOKEN` · `SERVICE_TOKEN_ISSUER` · `SERVICE_TOKEN_AUDIENCE` · `SERVICE_TOKEN_TTL_SECONDS` | 서비스 간 호출 | S-1 ~ S-3 · AI 내부 창구 서비스 JWT | 로컬 생성 |
| `SENS_BASE_URL` · `SMS_LOCAL_OUTBOX_FILE` · `SMS_*` | member | EXT-03 문자(미설정 시 로컬 파일 발송) | 설정 파일 기본값 |
| `KMA_BASE_URL` · `DURUNUBI_BASE_URL` · `PUBLIC_DATA_*` · `NATIONAL_PARK_*` · `DATA_GO_KR_MOBILE_APP` | course | EXT-06 · 07 · 08 · 09 주소 · 앱 이름 | 설정 파일 기본값 |
| `BUNDLE_STATIC_ENABLED` · `BUNDLE_BUCKET` · `CDN_DISTRIBUTION_ID` · `PHOTO_KEY_PREFIX` · `PHOTO_URL_TTL_SECONDS` | course · outing | 묶음 정적 제공 · 사진 Valet Key | 설정 파일 기본값 |
| `FCM_BASE_URL` · `PUSH_HTTP_TIMEOUT_SECONDS` · `SYNC_CALL_TIMEOUT_SECONDS` | outing | EXT-04 · 동기 호출 제한 시간 | 설정 파일 기본값 |
| `GROQ_BASE_URL` · `LLM_*` · `EMBEDDING_*` · `RAG_*` · `OUTBOX_RELAY_*` · `QUEUE_*` | ai-recommend | LLM 게이트웨이 · RAG 색인 · 작업자 | 설정 파일 기본값 |
| `VITE_SUPPORT_PHONE` | 화면 35 | 고객센터 전화번호(비면 요청 접수만) | 빈 값(번호 미정) |

- 전체 키 목록은 `{service}/app/infrastructure/settings.py`, 로컬 실행값은 `{service}/.run/{service}.run.xml`  

## 11. 설계 대비 변경

개발 중 계약 보완(클로니 결정 6 · H-10). yaml 4개 수정 뒤 `swagger-cli validate` 4개 모두 valid(2026-12-11 실행).

| 번호 | 대상 | 변경 | 사유 | 영향 |
|------|------|------|------|------|
| C-1 | member · course · outing yaml | `GET /health` · `GET /ready` 추가(서비스당 2, 합계 6), 스키마 `HealthResponse` · `ReadinessResponse` | HLA H-10, AI yaml과 같은 규약 | 운영 창구 |
| C-2 | course yaml | 정적 묶음 3경로 `/bundles/manifest.json` · `/bundles/courses/{course_id}/{bundle_version}.json` · `/bundles/config/{config_version}.json` + 스키마 `BundleManifest` · `CourseBundle` · `ConfigBundle` 등 | G-1 묶음 규격 문서 없음 | 화면 08 · 12 · 15 · 23 · 24 · 30 · 43 · 46 |
| C-3 | outing yaml | `GET /outings/{outing_id}/notifications`(listOutingNotifications) | G-2 앱 푸시 웹 대체 | 화면 16 · 19 · 20 · 21 · 22 |
| C-4 | outing yaml | `GET /outings/{outing_id}`(getOuting) | G-3 나들이 상태 조회 없음 | 화면 16 · 19 · 20 |
| C-5 | member yaml | `POST /admin/auth/local-login`(loginOperatorLocal, `x-local-only`) | G-4 Cognito 로컬 대체, 운영 꺼짐 | 화면 60 |
| C-6 | course yaml | `GET /admin/control-status`(getControlStatusOverview) | G-5 통제 출처 상태 조회 없음 | 화면 63 |
| C-7 | course yaml | `ShelterItem`에 `photo_urls` · `access_description` 칸 추가(경로 추가 없음) | G-6 대조 결과 쉼터 상세(13) 사진 · 접근로 칸 부족 | 화면 13. '있는 것 · 여는 시간' 줄은 DB 칸이 없어 표시 안 함(Q-5) |
| C-8 | member yaml | `POST /auth/token/refresh`(refreshAccessToken) | G-7 토큰 갱신 없음 | 부모님 전 화면 |
| C-9 | yaml 4개 servers | 로컬 포트 8081 ~ 8084 반영(outing 로컬 직접 주소 추가, AI 8000 → 8084) | H-10 포트표 | 문서 |
| C-10 | member yaml | `internalServiceAuth`를 머리 키(`X-Internal-Service-Token`)에서 Bearer 서비스 JWT로 | 코스 · AI와 내부 인증 방식 불일치 해소 | S-1 · S-3 |
| C-11 | DB 설계(문서 미수정, 개발 반영 예정) | 서비스 DB마다 설정 표 1개 추가(68 → 72) | HLA 1-0 '설정 표', 데이터 설계에 표 없음 | 4개 서비스 마이그레이션(Q-3) |
| C-12 | 외부 연동 목록 변수(문서 미수정) | `SERVICE_TOKEN_PUBLIC_KEY` · `AUTH_MODE` · `*_MODE` · `BUNDLE_STATIC_ENABLED` 등 추가, `INTERNAL_SERVICE_TOKEN`은 서명 키 의미로 | 서비스 JWT · 로컬 대체 · 하드코딩 금지 | 10-6 |
| C-13 | 설계 결정 | 부모님 앱 RN → React 웹, LocalStack → moto, 로컬 DB 시간대 `+00:00` | 클로니 결정 1 · 2 · 3 | 0 · 3 · 7장 |

- 엔드포인트 합계: 설계 74 → 88(회원 30 → 34, 코스 12 → 18, 나들이 28 → 32, AI 4 → 4). operationId 중복 0(파싱 확인)  
- 추가 경로에는 `x-design-change: {G-n · H-10}` 표시를 달아 추적

---

## 12. 확인 필요

| 번호 | 내용 | 진행 가정 | 확인 시점 |
|------|------|----------|----------|
| Q-1 | moto 서버에서 SNS 원본 전달 + `event_type` 필터가 SQS까지 동작하는지 미실행 | Phase 1 첫 계약 시험, 실패 시 발행 어댑터 한 곳 로컬 우회 | develop Phase 1 |
| Q-2 | 공공데이터포털 3종 활용신청 · 키 동기화(03:45 SERVICE_KEY_IS_NOT_REGISTERED) | 실제 어댑터 + 고정 견본 폴백, RAG는 합성 문서 대비 | 재시험(사용자 · 클로니) |
| Q-3 | 설정 표 추가(C-11)로 표 68 → 72, 데이터 설계 문서 갱신 여부 | 개발 마이그레이션에 넣고 문서는 클로니 판단 | 클로니 |
| Q-4 | Python 실측 3.14.5 < HLA 최소 3.14.11 | uv로 3.14 최신 패치 설치 후 AI 라이브러리 재확인 | Phase 1 |
| Q-5 | 쉼터 상세(13) '있는 것 · 여는 시간'은 DB 칸 없음 | 종류 · 이름 · 확인 날짜 · 사진만 표시 | 도그냥 |
| Q-6 | 운영자 역할 이름(COURSE_MANAGER · RIGHTS_HANDLER) 확정, 위치 운영은 RIGHTS_HANDLER에 포함 | 2개로 진행(AFR-COMM-010) | 인사이트 |
| Q-7 | TypeScript 7 · vite-plugin-pwa 2 · 접근성 도구의 Vite 8 호환 | 설치 시 확인, 안 되면 직전 판 | Phase 1 |
| Q-8 | OpenAI 임베딩 학습 미사용 · 국외 이전 확인서(Q-7 설계), R-8 · R-9 | 공개 문서만 실호출, 근거 화면 표시 안 함 | 기획 확인 대기 |
| Q-9 | 묶음 설정값 중 설계에 값이 없는 칸(머무름 · 도착 반경 · 무응답 중단) | 시드에 가정값 + '가정' 표시, 시범 전 현장 검증 | 가디언 · 인사이트 |

### 12.1 클로니 결정 (2026-12-11, 자동 진행)

- Q-3: 서비스별 설정 표 1개씩 추가(표 68 → 72) 승인. '설계 대비 변경'으로 관리하고 데이터 설계서 갱신은 개발 완료 뒤 일괄  
- Q-4: 로컬은 uv가 제공하는 최신 3.14.x(실측 3.14.5) 사용. 배포 이미지는 빌드 시점 최신 3.14 패치로 맞춤  
- Q-5 · Q-6 · Q-9: 표의 기본값대로 진행  
- Q-1: moto SNS 원본 전달 · 필터는 Phase 1 / Step 3 백킹서비스 구성에서 실행 확인, 안 되면 발행 어댑터 한 곳에서 우회  
- 폴더 이름: 실제 폴더는 `member/` · `course/` · `outing/` · `ai-recommend/`(서비스 이름은 `*-service` 유지, 클로니 결정)  

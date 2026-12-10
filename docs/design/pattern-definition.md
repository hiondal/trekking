# 아키텍처 패턴 정의서

> 작성: 아키(소프트웨어 아키텍트, design_lead) / 작성일: 2026-12-11  
> 단계: NPD 설계 Phase 1 · Step 1(아키텍처 패턴 선정). 자동 진행 모드, 패턴 리뷰 단계 건너뜀  
> 사전 설정: BACKEND_STACK = Python/FastAPI(모든 서비스 Layered Architecture(DIP) 고정), CLOUD = AWS,  
> ORG = unicorn, ROOT = trekking  
> **사용자 결정(2026-12-11, 클로니 전달)**: 추천 코스는 별도 AI 추천 서비스(ai-recommend-service, 가칭)로 만듦 →  
> 서비스 4개(회원 · 코스 · 나들이 · AI 추천). 바뀐 요구사항은 '사용자 결정으로 변경된 요구사항' 절에 모음  
> 방법 근거: NPD `architecture-patterns.md`(MVP/스타트업 가중치), `common-principles.md`(Python/FastAPI 열)  
> 입력: `docs/plan/design/userstory.md` v1.0(스토리 84개), `docs/plan/design/PRD.md` v1.2(FR 108 · NFR 82),  
> `docs/plan/think/es/*.puml` · `이벤트스토밍결과.md`, `docs/plan/think/핵심솔루션.md`, `docs/plan/think/비즈니스모델.md`  
> AI 관점 반영: 마법사(AI 엔지니어) 평가서 v2 `.temp/design/pattern-ai-evaluation.md`(2026-12-11) 반영 완료

## 용어 풀이

- 패턴: 비슷한 문제를 풀 때 반복해 쓰는 검증된 설계 방법  
- 엣지(Edge): 서버가 아닌 사용자 쪽 기기. 이 문서에서는 부모님 휴대폰을 뜻함  
- 대기열(Queue): 들어온 일을 줄 세워 두었다가 차례로 처리하는 칸. AWS SQS(Simple Queue Service)가 대표 서비스  
- 주제(Topic): 사건 하나를 여러 받는 곳에 나눠 보내는 칸. AWS SNS(Simple Notification Service)가 대표 서비스  
- 아웃박스(Outbox): 업무 데이터를 저장하는 같은 트랜잭션 안에서 '보낼 사건'도 표에 함께 적고, 작업자가 뒤에 보내는 방식  
- 사본(추천 사본): AI 추천 서비스가 계산한 결과를 코스 서비스가 받아 자기 DB에 저장해 둔 읽기 전용 표  
- 폴백(Fallback): 원래 방법이 안 될 때 대신 쓰는 방법(예: AI 결과가 없으면 규칙 순서)  
- 멱등(Idempotent): 같은 요청이 여러 번 와도 결과가 한 번 처리한 것과 같음  
- 포트 · 어댑터: 업무 코드는 '포트(인터페이스)'만 알고, 바깥 서비스 연결은 '어댑터(구현체)'가 맡는 구조(DIP)  
- p95: 100번 가운데 95번이 그 시간 안에 끝남

---

## 요구사항 분석 결과

### 기능적/비기능적 요구사항 상세 분석

#### 서비스 구성(이벤트 스토밍 7-5의 3개 + 사용자 결정 1개)

| 서비스 | DB | 맡는 일 | 유저플로우 | 스토리 수(SP) |
|--------|-----|--------|-----------|--------------|
| 회원(member) | member_db | 자녀 대리가입, 시작번호 · 간편 핀, 동의, 자녀 연결 · 공개 설정, 내 정보 | ES-01 · 02 · 11 | 14(82) |
| 코스(course) | course_db | 코스 · 쉼터 · 통제 정보, **안전 규칙 필터**, 메인 · 상세 응답(추천 사본), 규칙 순서 폴백, 길 정보 내려받기, 운영자 코스 관리 | ES-03 · 04 | 17(105) |
| 나들이(outing) | outing_db | 함께 걷기 · 알림 · 화장실 · '우리 쉼', 기록 · 추억, 응원 · 포인트 | ES-05 ~ 10 | 38(264) |
| AI 추천(ai-recommend) | ai_recommend_db(신규) | 안전 필터를 통과한 후보 안에서 부부별 순위, 추천 이유 문장(FR-016) 만들기 · 검사 · 저장, LLM 연결 | ES-03 | 코스 스토리 일부 이관 |
| 공통 | - | 큰 글씨, 암호 보호, 가용성, 확장, 측정, 개발 · 배포 바탕, 운영자 로그인 | 전체 | 15(115) |

- 회원 · 코스 · 나들이 DB 3개는 로컬 MariaDB 11.4에 구성됨(`infra/local/mariadb/`). ai_recommend_db는 아직 없음(가정 A-10)  
- 나들이 서비스 안은 걷기 / 기록 / 응원포인트 묶음으로 나누고 서로의 데이터를 직접 읽지 않음(NFR-X04, NFR-COMM-070a)  
- AI 추천 서비스의 경계(사용자 결정 3 · 마법사 v2 2.1)  
  - 하는 일: 후보 순위(MVP는 규칙 점수 방식), 이유 문장 만들기 · 출력 검사 3종, LLM(Groq) 연결  
  - 안 하는 일: 안전 판단, 화면 응답, 개인 식별 정보 보관(부부 가명 번호만)  
  - 안전 규칙(약한 쪽 걷기 한도, 쉼터 · 화장실 간격, 해 지기 전 하산, 통제 길 제외)은 코스 서비스 규칙 필터에 남김  
  - AI 실패 · 결과 없음 · 오래됨이면 코스 서비스가 규칙 순서(FR-014 현행) + 문장 틀(FR-017)로 대신 보여 줌

#### 기능적 요구사항(패턴 선정에 영향을 주는 것만)

| 구분 | 요구사항 | 근거 | 아키텍처 특성 |
|------|---------|------|-------------|
| 오프라인 계산 | 다음 쉴곳 이동시간 · '10분 전' 판정 · 가까운 화장실 · 일몰 · 쉼 머무름 감지를 휴대폰 안에서 계산 | FR-030 · 040 · 041, U4 · U5, PRD 길찾기 결정 | 서버는 '기록 · 중계', 판단은 휴대폰 |
| 길 정보 내려받기 | 코스 하나 5MB 이하(경로 · 쉼터 · 접근로 · 표준시간 · 일몰) | NFR-P08, UFR-CRSE-100 | 정적 묶음 배포, 판 번호 관리 |
| 위치 수집 | 30 ~ 60초 주기, 끊기면 모았다가 한꺼번에, 중복 1건만 저장 | UFR-WALK-030a · 030b | 몰림 흡수, 멱등 저장 |
| 두 휴대폰 중계 | '우리 쉼' · 함께 시작 · 쉬어가자 알림을 상대 휴대폰에 푸시 | UFR-WALK-010 · 050b · 160 | 외부 푸시 연동, 대체 동작 |
| 예약 작업 | 5분 미확인 재알림, 무응답 중단, 7일 미동의 삭제, 90일 경로 삭제, 저녁 다시 알림 | UFR-WALK-060 · 120b · 320 · 230, UFR-MEMB-020 · 040 | 재기동에도 사라지지 않는 예약 |
| 업무 간 사건 | 쉼 시작됨 → 응원 열림 · 포인트, 종료됨 → 기록, 후기 · 사진 등록됨 → 포인트, 좋아요 → 코스 | ES 7-4 | '저장한 뒤 보냄', 같은 요청 한 번만 반영 |
| AI 추천(사용자 결정) | 부부별 순위 · 이유 문장을 미리 계산, 메인 열 때 AI · LLM 호출 0회, 재계산 신호는 회원 · 나들이 · 코스 사건 | FR-014 · 016 · 017, 마법사 v2 2.2 | 서비스 간 사건 · 결과 사본 · 폴백 |
| 바깥 서비스 7종 | 문자, 푸시, 기상청, LLM(Groq), 공공데이터 포털 · 국립공원, 네이버맵, 사진 저장소 | PRD 13절, NFR-COMM-030a · b | 연결 부품 한 곳, 제한 시간 · 대체 동작 |
| 자녀 화면 | 앱 설치 없이 문자 링크로 여는 화면, 링크 72시간, 링크만으로 부모님 정보 안 보임 | U16, NFR-S04 | 범위 · 기한이 제한된 접근 열쇠 |
| 사진 | 1MB 이하, EXIF 제거, 휴대폰 대기열 7일 | NFR-P10 · S09 · O03 | 저장소 직접 올리기 |

#### 비기능적 요구사항(PRD 8.1 숫자 그대로)

| 품질 속성 | 핵심 목표치 | NFR | 패턴 선정 영향 |
|----------|-----------|-----|-------------|
| 성능 | 메인 추천 p95 2초, 마감 3초 넘으면 기본 추천 | P01 | 미리 계산 · 사본 · 폴백 |
| 성능 | 바깥 호출 3초 · 재시도 2회, 화면 호출은 재시도 안 기다림 | P02 | 재시도는 뒤에서만, 차단기 |
| 성능 | 5분 미확인 재알림 예약 시각 뒤 30초 안 | P04 | 짧은 주기 예약 작업자 |
| 끊김 대비 | 비행기 모드 5분에서 길 · 알림 · 일몰 · 119 동작, 위치 6시간 보관 | O01 · O02 · O03 | 휴대폰 중심 계산 · 대기열 |
| 가용성 | 한 달 99.5%, 위치 받기는 잠깐 멈춰도 잃지 않음, 재기동 시 예약 유실 0건 | V01 · V03 | 대기열 · 저장된 예약 |
| 가용성 | 주말 05:00 ~ 18:00 장애 알아채기 5분 + 되돌리기 15분 | V05 | 상태 확인 창구 · 경보 |
| 가용성 | 바깥 서비스가 멈춰도 멈춘 화면 0건, 한도 80% 경보 | V04 · V06 | 차단기 · 대체 동작 · 사용량 감시 |
| 정확도 | 같은 알림 두 번 0건, 같은 위치 2번 도착 → 1건 | A04, UFR-WALK-030b | 멱등 키 |
| 보안 | 시작번호 · 핀 5회 잠김, 문자 3회, 링크 72시간, 연결 끊기 1분 | S01 ~ S04 · S08 | 횟수 제한 · 토큰 |
| 보안 | 위치 기록 따로 저장 · 암호 저장 · 열람 제한 · 열람 기록 2년 | S05 ~ S07 · S10 | 저장 칸 분리, 운영자 인증 |
| 개인정보 | LLM에 개인 식별 정보 0건, 동의 전 추천 사용 0건, 화장실 이용 자녀 노출 0건 | C08 · C07 · C05 | 바깥 경계에서 허용 목록 강제, 동의 사건 뒤에만 계산 |
| 확장성 | 위치 초당 약 4건(시범) → 350건(3년차), 설계 700건 | X02 | 대기열 + 소비자 수평 확장 |
| 확장성 | 분리 신호: 동시 걷는 부부 2,000쌍 · 위치 처리 p95 5초 · 기록 화면 p95 2초 | X04 | 걷기 분리 대비 경계 |
| 확장성 | 설정값은 재설치 없이 운영 중 변경, 전파 없으면 마지막 값 | X05 | 외부 설정 저장소 + 휴대폰 보관 |
| 비용 | 매출 0 단계, LLM 월 비용 상한 80% 경보 · 100% 문장 틀 | X07, 비즈니스모델 Cost Structure | 관리형 서비스 · 작은 자원 통합 |

### 이벤트 흐름 분석(이벤트 스토밍 7-4 + AI 추천 서비스)

| 주는 쪽 → 받는 쪽 | 주고받는 것 | 방식 | 판단 |
|-----------------|-----------|------|-----|
| 회원 → 전 서비스 | 부부 ID, 두 사람 체력수준, 추천 지역 | 동기 조회 | 토큰에 부부 ID, 체력은 필요 시 조회 |
| 회원 → AI 추천 | 부부 정보 · 동의 변경(동의 뒤에만, 가명 번호), 동의 철회 | 사건 | 서비스 간 비동기 |
| 코스 → 나들이 | 코스 경로 · 쉼터 · 표준시간 | 출발 전 내려받기 | 서버 간 호출이 아니라 휴대폰이 정적 묶음을 받음 |
| 코스 → AI 추천 | 추천 가능 후보 목록(안전 필터 통과분) · 코스 수치 변경 · 날씨 구간 변경 | 사건 | 서비스 간 비동기 |
| AI 추천 → 코스 | 부부별 추천 순위 · 이유 문장(계산 시각 · 판 번호 포함) | 사건 | 코스가 사본으로 저장(Materialized View) |
| 걷기 → 응원포인트 | 쉼 시작됨(화장실 여부 없음) | 사건, 저장 뒤 보냄 | 나들이 서비스 안, 아웃박스 |
| 걷기 → 기록 | 종료됨 · 중단됨, 걸은 시간 · 거리 | 사건 | 나들이 서비스 안, 아웃박스 |
| 기록 → 응원포인트 | 후기 · 사진 등록됨 | 사건, 한 번만 반영 | (나들이, 사유) 고유 키 |
| 나들이 → 코스 · AI 추천 | 나들이 끝까지 마쳤는지 · '이 길 좋았어요'(시범 중) | 사건 | 서비스 간 비동기, 두 곳이 구독 |
| 응원포인트 → 기록 | 나들이별 열린 응원 | 동기 조회 | 같은 서비스 안 창구 호출 |

- **분산 트랜잭션 없음**: 여러 서비스 DB를 한 번에 바꾸는 흐름이 없음. 대리가입(01)은 회원 서비스 안 로컬 처리,  
  포인트 적립은 같은 나들이 서비스 안 + 멱등 키, AI 결과는 '최신 계산이 이김'(계산 시각 비교)으로 충분  
  → Saga · 보상 트랜잭션 불필요  
- **읽기 · 쓰기**: 계산(쓰기)은 AI 추천 서비스, 읽기는 코스 서비스의 사본으로 이미 나뉨. 같은 저장소 안 읽기/쓰기  
  다툼은 없음 → 별도 CQRS 저장 구조 없이 Materialized View(서비스 간 사본)로 충분  
- **동기/비동기**: 화면 응답은 동기, 업무 간 후속 처리 · AI 재계산 · 바깥 푸시 · 문자는 비동기(아웃박스 → 작업자 → 주제 · 대기열)

### 기술적 도전과제 식별

| 번호 | 도전과제 | 근거 | 난이도 |
|-----|---------|------|-------|
| C1 | 산속 전파 · 배터리: 서버 없이도 길 · 알림 · 일몰 · 화장실이 돌아야 함 | 핵심솔루션 S-01 확인할 점, NFR-O01 · P09 | 높음 |
| C2 | 주말 아침 위치 몰림 · 전파 복귀 때 몰아 보내기를 잃지 않고 한 번씩만 저장 | NFR-V01 · X02, UFR-WALK-030b | 중간 |
| C3 | 두 휴대폰 사이 알림 중계 + 5분 미확인 예약이 재기동에도 사라지지 않음 | NFR-P04 · V03 · A04, UFR-WALK-060 | 중간 |
| C4 | 바깥 서비스 7종의 제한 시간 · 재시도 · 대체 동작 · 사용량 경보 | NFR-P02 · V04 · V06, PRD 13절 | 중간 |
| C5 | 공공 코스 정보와 운영자가 직접 확인한 정보를 하나의 '코스 묶음'으로 안정적으로 합치기 | FR-030 · 031 · 033, NFR-D01 ~ D07 | 중간 |
| C6 | 메인 p95 2초 + AI · LLM 호출 0회 + 통제 길 안내 0건(AI 결과도 안전 필터 통과) | NFR-P01 · C08 · E05 | 중간 |
| C7 | 업무 간 사건을 저장 뒤 보내고, 포인트 · 알림을 한 번만 반영 | ES 7-4, NFR-A04 | 낮음 |
| C8 | 인증 3종: 부모님(시작번호 + 간편 핀), 자녀(문자 링크), 운영자(역할) | NFR-S02 ~ S04, AFR-COMM-010 | 중간 |
| C9 | 위치 · 개인정보 보호: 따로 저장 · 암호 · 열람 제한 · 보유 기간 자동 삭제, 체력 정보의 AI 서비스 이동 | NFR-S05 ~ S10, C01 · C07 · C09 | 중간 |
| C10 | 정책 숫자 · AI 점수 가중치를 재설치 없이 바꾸고, 휴대폰은 전파 없을 때 마지막 값 사용 | NFR-X05, NFR-COMM-070a | 낮음 |
| C11 | 매출 0 단계의 비용 효율(서비스 4개) + 1년차 5,000쌍 · 3년차 4.85만 쌍까지 구조 유지 | 비즈니스모델 Cost Structure, NFR-X01 | 중간 |
| C12 | 4개 서비스 사이 재계산 신호 · 결과 전달, 새벽 날씨 구간 변경 때 전체 부부 재계산 몰림(3년차 하루 5만 ~ 10만 건, 마법사 가정) | 사용자 결정, 마법사 v2 2.2 · 5.2 | 중간 |

---

## 패턴 후보 스크리닝

### 카테고리-도전과제 매핑

| 도전과제 | 관련 카테고리 | 후보 패턴 |
|----------|-------------|----------|
| C1 오프라인 · 배터리 | 운영, 읽기 최적화 | Edge Workload Configuration, Static Content Hosting |
| C2 위치 몰림 · 멱등 | 효율적 분산 처리, 안정성 | Queue-Based Load Leveling, Competing Consumers, Bulkhead |
| C3 알림 중계 · 5분 예약 | 효율적 분산 처리, 안정성 | Scheduler Agent Supervisor, Retry |
| C4 바깥 서비스 7종 | 안정성, 핵심 업무 집중 | Circuit Breaker, Retry, Anti-Corruption Layer, Rate Limiting · Throttling |
| C5 공공 + 직접 확인 정보 합치기 | 핵심 업무 집중, 효율적 분산 처리 | Anti-Corruption Layer, Scheduler Agent Supervisor, Static Content Hosting |
| C6 메인 2초 · AI 0회 | 읽기 최적화 | Materialized View, Cache-Aside, CQRS, Gateway Aggregation |
| C7 업무 간 사건 | 효율적 분산 처리 | Publisher-Subscriber |
| C8 인증 3종 | 보안, 핵심 업무 집중 | Federated Identity, Valet Key, Gateway Routing · Offloading, Rate Limiting |
| C9 위치 · 개인정보 | 보안, 안정성 | Valet Key, Gateway Offloading, Bulkhead |
| C10 설정값 운영 변경 | 운영 | External Configuration Store, Edge Workload Configuration |
| C11 비용 · 확장 | 운영 | Compute Resource Consolidation, Health Endpoint Monitoring, Competing Consumers |
| C12 서비스 간 재계산 · 몰림 | 효율적 분산 처리, 읽기 최적화 | Publisher-Subscriber, Queue-Based Load Leveling, Materialized View, Competing Consumers |

### 스크리닝 결과

- 후보 패턴 수: 42개 → **23개(평가표 21행)**  
  - Gateway Routing · Offloading은 같은 부품(API Gateway)이 맡아 1행, Rate Limiting · Throttling은 마법사 의견대로 1행  
  - 가이드 권장(10 ~ 15개)보다 많음. 까닭: 바깥 서비스 7종 · 오프라인 · 인증 3종 · 서비스 간 재계산이 모두 M(필수)  
    스토리에 걸려 더 줄이면 필수 도전과제가 빠짐. 대신 MVP 채택을 '가벼운 형태'로 제한함(선정 근거 참조)  
- 제외된 카테고리: **DB 성능 개선**(Sharding — 3년차 위치 초당 350건 · 데이터 수십 GB 수준으로 단일 DB로 충분)  
- 부분 제외: **안정적 현대화**에서 Strangler Fig 제외(바꿀 옛 시스템 없음). Anti-Corruption Layer는 바깥 연동 목적으로 남김

| 제외 · 흡수 패턴(19개) | 판단 | 까닭 |
|---------------------|-----|------|
| Sharding | 제외 | 데이터 규모 작음(C11) |
| Index Table | 제외 | NoSQL 쿼리 최적화 패턴. MariaDB 보조 인덱스로 충분 |
| Strangler Fig | 제외 | 옛 시스템 없음 |
| Backends for Frontends | 제외 | 화면 3종(부모님 앱 · 자녀 링크 · 운영자)이나 개발팀 1개, 경로 접두어로 구분 충분 |
| Sidecar · Ambassador | 제외 | 서비스 메시 없이 Python 안 어댑터로 해결. 컨테이너 하나 더 띄우는 운영 비용이 큼 |
| Gatekeeper | 흡수 | API Gateway(Offloading)가 인증 검증 · 차단을 맡음 |
| Pipes and Filters | 흡수 | 입력 모으기 → 점수 → 정렬 → 문장 붙이기 → 검사는 모듈 안 단계 함수로 충분(마법사 3점, 코드 구조로만) |
| Leader Election | 대체 | 예약 작업 중복 실행은 `SELECT … FOR UPDATE SKIP LOCKED`(MariaDB 10.6+)와 고유 키로 막음 |
| Saga · Compensating Transaction | 제외 | 분산 트랜잭션 없음(이벤트 흐름 분석) |
| Priority Queue | 보류(3단계) | 지금은 알림 종류가 안전 · 쉼 알림뿐. 브랜드 · 제휴 알림이 생기면 다시 봄 |
| Sequential Convoy | 제외 | 위치는 (사람, 시각 번호)로 순서를 복원. AI 결과는 계산 시각 비교로 충분 |
| Claim Check | 흡수 | 사진은 Valet Key로 저장소에 직접 올리고 사건에는 열쇠(파일 키)만 담음 |
| Asynchronous Request-Reply | 제외 | 화면이 오래 걸리는 처리를 기다리는 곳 없음(AI 결과는 미리 계산, 마법사 2점) |
| Choreography | 흡수 | 사건 흐름이 모두 한두 단계. 중앙 조정자 없는 Publisher-Subscriber로 충분 |
| Event Sourcing | 제외 | 상태 복원 · 재생 요구 없음. 위치 확인자료(NFR-S10)는 추가만 하는 기록 표로 충분, 스키마 변경 부담 큼 |
| Geodes · Deployment Stamps | 제외 | 국내 단일 지역 · 단일 고객군, 멀티 테넌트 아님 |

---

## 패턴 선정 매트릭스 (평가표)

### 적용 가중치: MVP/스타트업 프로파일

| 기능 적합성 | 성능 효과 | 운영 용이성 | 확장성 | 보안 적합성 | 비용 효율성 |
|:---:|:---:|:---:|:---:|:---:|:---:|
| 35% | 10% | 25% | 5% | 10% | 15% |

- 선택 까닭: 시범 50쌍 · 매출 0 · 적은 인원 운영. 가이드 2.2 'MVP/스타트업' 지정값 그대로 씀  
- AI 관련 행은 마법사 v2 가중치로 다시 매겨 판정이 바뀌는지 따로 확인함(AI 관점 평가 반영 절)  
- 채점은 가이드 2.3 rubric(1 ~ 10점)을 따름. 운영 용이성은 '높을수록 운영 쉬움', 비용 효율성은 '높을수록 이득'

### 정량 평가 결과

- 판정 기준: **7.0 이상 + M 스토리 직결 = MVP 채택**, 5.0 ~ 7.0 = 확장 단계 후보(신호 숫자로 도입), 5.0 미만 = 제외  
- 점수 칸은 `원점수×가중치=가중점수`

| 패턴 | 기능 적합성<br/>(35%) | 성능 효과<br/>(10%) | 운영 용이성<br/>(25%) | 확장성<br/>(5%) | 보안 적합성<br/>(10%) | 비용 효율성<br/>(15%) | **총점** | 판정 |
|------|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Materialized View | 9×0.35=3.15 | 9×0.10=0.90 | 7×0.25=1.75 | 7×0.05=0.35 | 7×0.10=0.70 | 9×0.15=1.35 | **8.20** | MVP |
| Valet Key | 8×0.35=2.80 | 8×0.10=0.80 | 8×0.25=2.00 | 8×0.05=0.40 | 8×0.10=0.80 | 9×0.15=1.35 | **8.15** | MVP |
| Static Content Hosting | 7×0.35=2.45 | 8×0.10=0.80 | 9×0.25=2.25 | 9×0.05=0.45 | 7×0.10=0.70 | 9×0.15=1.35 | **8.00** | MVP |
| External Configuration Store | 9×0.35=3.15 | 5×0.10=0.50 | 8×0.25=2.00 | 7×0.05=0.35 | 7×0.10=0.70 | 8×0.15=1.20 | **7.90** | MVP |
| API Gateway(Routing · Offloading) | 8×0.35=2.80 | 6×0.10=0.60 | 8×0.25=2.00 | 9×0.05=0.45 | 9×0.10=0.90 | 7×0.15=1.05 | **7.80** | MVP |
| Anti-Corruption Layer | 9×0.35=3.15 | 5×0.10=0.50 | 7×0.25=1.75 | 8×0.05=0.40 | 7×0.10=0.70 | 8×0.15=1.20 | **7.70** | MVP |
| Queue-Based Load Leveling | 9×0.35=3.15 | 7×0.10=0.70 | 7×0.25=1.75 | 9×0.05=0.45 | 6×0.10=0.60 | 7×0.15=1.05 | **7.70** | MVP |
| Rate Limiting · Throttling | 8×0.35=2.80 | 5×0.10=0.50 | 8×0.25=2.00 | 6×0.05=0.30 | 9×0.10=0.90 | 8×0.15=1.20 | **7.70** | MVP |
| Edge Workload Configuration | 9×0.35=3.15 | 9×0.10=0.90 | 5×0.25=1.25 | 7×0.05=0.35 | 7×0.10=0.70 | 8×0.15=1.20 | **7.55** | MVP |
| Circuit Breaker | 8×0.35=2.80 | 7×0.10=0.70 | 7×0.25=1.75 | 7×0.05=0.35 | 6×0.10=0.60 | 8×0.15=1.20 | **7.40** | MVP |
| Publisher-Subscriber(아웃박스 + 주제 · 대기열) | 9×0.35=3.15 | 6×0.10=0.60 | 6×0.25=1.50 | 9×0.05=0.45 | 6×0.10=0.60 | 7×0.15=1.05 | **7.35** | MVP |
| Retry | 7×0.35=2.45 | 5×0.10=0.50 | 9×0.25=2.25 | 6×0.05=0.30 | 5×0.10=0.50 | 9×0.15=1.35 | **7.35** | MVP |
| Federated Identity | 7×0.35=2.45 | 5×0.10=0.50 | 8×0.25=2.00 | 6×0.05=0.30 | 9×0.10=0.90 | 8×0.15=1.20 | **7.35** | MVP |
| Scheduler Agent Supervisor | 9×0.35=3.15 | 6×0.10=0.60 | 6×0.25=1.50 | 7×0.05=0.35 | 6×0.10=0.60 | 7×0.15=1.05 | **7.25** | MVP |
| Health Endpoint Monitoring | 7×0.35=2.45 | 4×0.10=0.40 | 9×0.25=2.25 | 6×0.05=0.30 | 5×0.10=0.50 | 9×0.15=1.35 | **7.25** | MVP |
| Cache-Aside | 7×0.35=2.45 | 8×0.10=0.80 | 7×0.25=1.75 | 7×0.05=0.35 | 6×0.10=0.60 | 8×0.15=1.20 | **7.15** | MVP |
| Compute Resource Consolidation | 7×0.35=2.45 | 5×0.10=0.50 | 8×0.25=2.00 | 5×0.05=0.25 | 6×0.10=0.60 | 9×0.15=1.35 | **7.15** | MVP |
| Bulkhead | 6×0.35=2.10 | 6×0.10=0.60 | 7×0.25=1.75 | 8×0.05=0.40 | 6×0.10=0.60 | 7×0.15=1.05 | **6.50** | 확장 |
| Competing Consumers | 5×0.35=1.75 | 7×0.10=0.70 | 7×0.25=1.75 | 9×0.05=0.45 | 5×0.10=0.50 | 6×0.15=0.90 | **6.05** | 확장 |
| Gateway Aggregation | 5×0.35=1.75 | 6×0.10=0.60 | 6×0.25=1.50 | 6×0.05=0.30 | 6×0.10=0.60 | 6×0.15=0.90 | **5.65** | 확장(재평가) |
| CQRS | 5×0.35=1.75 | 6×0.10=0.60 | 3×0.25=0.75 | 8×0.05=0.40 | 5×0.10=0.50 | 3×0.15=0.45 | **4.45** | 제외(3단계 조건부) |

### 주요 채점 근거(rubric 대응)

| 패턴 | 높게 준 기준 · 까닭 | 낮게 준 기준 · 까닭 |
|------|-----------------|-----------------|
| Materialized View | 기능 9: 메인 · 예정 카드 · 코스 상세가 추천 사본만 읽어 AI · LLM 0회(FR-016) 해결. 성능 9: 실시간 AI · LLM 호출 대비 50%+ 단축 | 운영 7: 사본 갱신 · 오래됨 판정 필요 |
| Valet Key | 비용 9: 사진이 서버를 거치지 않아 대역폭 · 계산 절감. 운영 8: S3 미리 서명된 주소는 표준 기능 | - |
| Static Content Hosting | 운영 9 · 비용 9: 자녀 링크 화면 · 운영자 화면 · 코스 묶음을 S3 + CDN에 둠, 서버 0대 | 기능 7: 동적 기능은 따로 필요 |
| External Configuration Store | 기능 9: 8.2 '설정값' 20여 개 + AI 점수 가중치를 재설치 없이 바꾸는 요구(NFR-X05) 직접 해결 | 성능 5: 성능과 무관 |
| API Gateway | 보안 9: 토큰 검증 · 전송 암호 · 요청 제한을 한곳에서. 확장 9: 걷기 분리 때 경로만 바꿈 | 비용 7: 요청당 사용료 소폭 |
| Anti-Corruption Layer | 기능 9: 바깥 7종 연결 부품 한 곳(ES 8절), 공공 데이터 형식 → 우리 코스 모델 변환, LLM 허용 목록 강제, 다른 서비스 사건을 순위 입력으로 번역 | 성능 5: 변환 비용 · 이득 모두 미미 |
| Queue-Based Load Leveling | 기능 9: '위치 받기는 대기열로 받아 잠깐 멈춰도 잃지 않음'(NFR-V01) 명시 요구 + 새벽 재계산 몰림(C12). 확장 9 | 보안 6: 대기열 암호 설정 필요 |
| Rate Limiting · Throttling | 보안 9: 시작번호 · 핀 · 문자 재발송 무차별 시도 차단. 마법사: Groq 분당 한도 · 월 비용 상한 | 확장 6: 수평 확장 시 공유 계수기 필요 |
| Edge Workload Configuration | 기능 9 · 성능 9: 전파 없이 판정 · 알림(NFR-O01), 서버 왕복 0 | 운영 5: 휴대폰 3종 · 설정 판 관리, 현장 시험 필요 |
| Circuit Breaker · Retry | 운영 · 비용 높음: 코드 수준 적용, 추가 자원 없음 | Retry 보안 5: 보안 효과 없음 |
| Publisher-Subscriber | 기능 9: '저장한 뒤 보냄'(ES 7-4) + 4개 서비스 사이 재계산 신호 · 결과 전달(C12). 확장 9 | 운영 6: 주제 · 대기열 · 실패 대기열(DLQ) 감시 필요. 비용 7: 메시지 사용료 소폭 |
| Federated Identity | 보안 9: 운영자 로그인 · 다단계 인증을 외부 서비스(Amazon Cognito)에 맡김 | 기능 7: 부모님 · 자녀 인증에는 쓰지 않음(맞지 않음) |
| Scheduler Agent Supervisor | 기능 9: 5분 미확인 · 재기동 유실 0건(NFR-V03) 직접 해결 | 운영 6: 예약 표 · 감독 로직 직접 구현 |
| Health Endpoint Monitoring | 운영 9: FastAPI 창구 2개면 끝. 주말 장애 5분 감지(NFR-V05)의 바탕 | 성능 4: 성능 효과 없음 |
| Cache-Aside | 성능 8: 기상청 격자 · 공공 데이터 결과 재사용 | 보안 6: 캐시 데이터 수명 관리 필요 |
| Compute Resource Consolidation | 비용 9: 4개 서비스 · 작업자를 같은 배포 바탕 · 작은 자원에 모음 | 확장 5: 몰릴 때 함께 늘어나야 함 |
| Bulkhead | 확장 8: 걷기 분리 · 위치 전용 자원 | 기능 6: 시범 부하(초당 4건)에서는 효과 작음 |
| Competing Consumers | 확장 9 | 기능 5: 시범은 소비자 1개로 충분 |
| Gateway Aggregation | - | 기능 5: 메인 호출 3회(코스 추천 · 나들이 이력 · 회원 연결 요청)를 휴대폰이 병렬로 불러도 2초 안 예상 |
| CQRS | 확장 8. 기능 5: 계산(AI)과 읽기(코스 사본)가 이미 나뉨(마법사 3점) | 운영 3 · 비용 3: 별도 읽기 저장소 · 동기화 추가는 이득 없음. 사본은 Materialized View로 처리 |

### AI 관점 평가 반영(마법사 평가서 v2)

- 마법사 v2 가중치(기능 30 · 성능 10 · 운영 20 · 확장 10 · 보안 15 · 비용 15)로 AI 추천 서비스와 연결된 행을 다시 매김  
- 결과: **AI 관련 행의 채택 · 제외 판정 변화 없음**. Compute Resource Consolidation만 7.0 아래(6.95)로 내려가  
  아키가 최종 결정함 → **MVP 유지**(서비스 4개로 늘어 고정비 축의 중요도가 오히려 커졌기 때문)

| 패턴 | MVP 가중치 총점 | AI v2 가중치 총점 | 마법사 적합도(1 ~ 5) | 반영 내용 |
|------|:---:|:---:|:---:|------|
| Materialized View | 8.20 | 8.10 | 5 | AI 결과를 코스 서비스 '추천 사본 표'로 받음, 이유 문장 표는 조합 키 → 문장 · 종류 · 탈락 사유 |
| External Configuration Store | 7.90 | 7.75 | 4 | 점수 가중치 · 비교 묶음 비율 · 금칙어 · 지시문 판 · 월 비용 상한을 설정값으로 |
| Anti-Corruption Layer | 7.70 | 7.65 | 4 | 문장 만들기 포트 + Groq 어댑터, 허용 목록 자동 대조, 회원 · 나들이 사건 → 순위 입력 번역 |
| Queue-Based Load Leveling | 7.70 | 7.65 | 4 | 재계산 요청을 SQS 대기열로 받아 작업자가 고르게 처리 |
| Rate Limiting · Throttling | 7.70 | 7.65 | 4 | 보내는 쪽 분당 상한 · 작업자 동시 수, 월 비용 100% 때 문장 만들기 중지(순위 계산은 계속) |
| Circuit Breaker | 7.40 | 7.30 | 4 | LLM 멈춤 → 문장 틀, AI 서비스 멈춤 → 코스 규칙 순서(사본 오래됨 판정) |
| Publisher-Subscriber | 7.35 | 7.35 | 5 | 아웃박스 + SNS 주제 · SQS 구독. 재계산 신호 3종(회원 · 나들이 · 코스) + 결과 1종 |
| Retry | 7.35 | 7.10 | 5 | 지수 대기 + 흔들림(지터), 429 응답의 기다릴 시간 따름, 메시지 처리 실패는 대기열 재전달 · 실패 대기열 |
| Scheduler Agent Supervisor | 7.25 | 7.15 | 3 | 실패 조합 밤 재시도, 날씨 구간 정기 재계산, 멈춘 작업 감시 |
| Health Endpoint Monitoring | 7.25 | 7.00 | 3 | AI 서비스 상태 확인 추가. LLM 상태는 준비 확인에서 뺌(오판 방지) |
| Compute Resource Consolidation | 7.15 | 6.95 | - | AI 서비스도 같은 배포 바탕 · 같은 이미지 규칙, API 프로세스와 작업자 프로세스만 나눔 |
| Bulkhead | 6.50 | 6.55 | 3 | MVP는 AI API · 작업자 프로세스 분리 수준만, 자원 격리는 2단계 |
| Competing Consumers | 6.05 | 6.15 | 2 | 2단계(3년차 재계산 · 위치 증가 때) |
| CQRS | 4.45 | 4.70 | 3 | 이름만 맞음(계산 · 읽기 분리). 별도 저장소는 두지 않고 제외 유지 |

- 그 밖에 반영한 마법사 의견  
  - AI 관점 상위 5개(Materialized View · Publisher-Subscriber · Retry · Circuit Breaker ·  
    Queue-Based Load Leveling)는 모두 MVP 채택  
  - 순위 방식: MVP는 **규칙 점수**(가중합, 가중치는 설정값). LLM 재순위는 채택하지 않음(체력 · 기록을 LLM에 못 보냄,  
    같은 입력에 다른 순서). 학습 순위 모델은 기록이 쌓인 뒤(로드맵 2 ~ 3단계)  
  - Cache-Aside(마법사 2점): **AI · LLM 경로에는 쓰지 않음**. 사본이 없을 때 AI를 부르면 메인 0회 위반 → 규칙 순서로 폴백,  
    Cache-Aside는 기상청 · 공공 데이터 결과에만 씀  
  - 세 가지 질문 답(FR-103)은 순위에 쓰지 않음(NFR-C16), '선호' 입력은 요구사항이 없어 보류(가정 A-11)  
  - Groq Batch API(일괄 처리 할인)는 2단계 후보. 단가 · 한도 숫자는 미확인(마법사 5.4)  
  - 마법사가 남긴 충돌 C-1 ~ C-7은 '사용자 결정으로 변경된 요구사항' 절에 아키 권고와 함께 정리

### 선정 근거 및 이유

- **MVP 채택 17개 행(18개 패턴)**: 모두 M 스토리 또는 '시범 전 필수' NFR에 직결됨. 대신 각 패턴을 가장 가벼운 형태로 씀  
  - 코드 수준(추가 자원 0): Anti-Corruption Layer, Circuit Breaker, Retry, Rate Limiting(앱 계수기), Health Endpoint  
  - DB 표 수준(추가 자원 0): Materialized View(추천 사본 · 이유 문장 표), 아웃박스, Scheduler Agent Supervisor(예약 표),  
    External Configuration Store(설정 표), Cache-Aside(캐시 표 · 프로세스 안 캐시)  
  - 관리형 서비스 사용료 수준: API Gateway, SQS(위치 · 재계산 · 사건 구독), SNS(서비스 간 주제),  
    S3 + CloudFront(Static · Valet Key), Cognito(운영자)  
  - 휴대폰: Edge Workload Configuration(코스 묶음 · 설정 묶음 · 판정 로직)  
- **새로 들이는 관리형 자원은 5종**(API Gateway · SQS · SNS · S3/CloudFront · Cognito). 캐시 전용 서버(ElastiCache)는 2단계  
  - 사용자 결정 반영: 서비스 간 사건이 4종으로 늘어 메시지 주제(SNS)를 2단계에서 MVP로 앞당김  
- **핵심 축 네 가지**  
  1. 휴대폰이 판단하고 서버는 기록 · 중계함(Edge + Static + External Config) → C1 · C10  
  2. 서버의 '잃으면 안 되는 일'은 모두 저장 뒤 처리함(Queue-Based Load Leveling + 아웃박스 + 예약 표) → C2 · C3 · C7  
  3. 바깥 세계는 경계 한 곳에서 막음(Anti-Corruption Layer + Circuit Breaker + Retry + Rate Limiting) → C4 · C5  
  4. AI는 화면 밖에서 계산하고 화면은 사본만 읽음, 안전은 코스 규칙 필터가 끝까지 책임짐  
     (Publisher-Subscriber + Materialized View + 규칙 폴백) → C6 · C12  
- **제외한 것의 근거**: CQRS(별도 읽기 저장소 이득 없음), Event Sourcing · Saga(분산 트랜잭션 · 재생 요구 없음)

---

## 패턴 조합 검증

### 시너지 분석

| 조합 | 시너지 효과 | 적용 위치 |
|------|----------|---------|
| Edge Workload Configuration + Static Content Hosting + External Configuration Store | 코스 묶음 · 설정 묶음을 판 번호로 만들어 CDN에 두고, 휴대폰이 받아 전파 없이 계산 | 코스 → 휴대폰 |
| Anti-Corruption Layer + Circuit Breaker + Retry + Rate Limiting | 바깥 호출 '연결 부품 한 곳'(ES 8절)에 네 가지를 함께 넣어 서비스마다 같은 규칙 | 네 서비스의 바깥 어댑터 |
| Publisher-Subscriber + Queue-Based Load Leveling + Materialized View | 재계산 신호는 대기열로 고르게, 결과는 사건으로 코스 사본에 → 메인 길에 AI 0회 | AI 추천 ↔ 코스 |
| Queue-Based Load Leveling + 아웃박스 + Scheduler Agent Supervisor | 위치 · 사건 · 예약을 모두 '저장 뒤 처리'로 통일, 재기동 유실 0(NFR-V03) | 나들이 서비스 |
| Materialized View + Cache-Aside + Scheduler Agent Supervisor | 밤 작업이 캐시한 날씨 · 통제 정보로 후보 목록 · 날씨 구간 사건을 내고 이유 문장 표를 다시 만듦 | 코스 · AI 추천 |
| API Gateway + Rate Limiting + Federated Identity | 진입점에서 토큰 검증 · 요청 제한, 운영자 경로는 Cognito 토큰만 통과 | 진입점 |
| Valet Key + Static Content Hosting | 사진 · 자녀 링크 화면이 서버를 거치지 않음, 열쇠는 짧은 기한 · 좁은 범위 | 사진, 자녀 화면 |
| Compute Resource Consolidation + Health Endpoint Monitoring | 서비스 · 작업자를 같은 배포 바탕으로 묶고 같은 상태 확인 규칙으로 감시 | 배포 전체 |

### 충돌 분석

| 조합 | 충돌 원인 | 대응 방안 |
|------|----------|----------|
| Retry + 화면 응답 3초(NFR-P02) | 재시도 2회를 기다리면 메인 · 화장실 · 다음 쉴곳 화면이 3초를 넘김 | 화면 경로는 재시도 없이 Circuit Breaker · 대체 동작으로 바로 감, 재시도는 작업자(뒤)에서만 |
| Retry(휴대폰 재전송) + Queue-Based Load Leveling | 전파 복귀 때 같은 위치 · 신호가 여러 번 옴 | (사람, 시각 번호) · 알림 번호 고유 키로 멱등 저장(NFR-A04, UFR-WALK-030b). 휴대폰은 묶어 보내고 무작위 지연(NFR-X02) |
| Publisher-Subscriber(최소 한 번 전달) + 포인트 1회 규칙 | 같은 사건이 두 번 처리되면 포인트 중복 | 소비 쪽 (나들이, 사유) 고유 키 · 처리한 사건 번호 표로 멱등 소비 |
| Publisher-Subscriber(순서 보장 없음) + AI 결과 사본 | 늦게 온 옛 계산 결과가 새 결과를 덮을 위험 | 결과에 계산 시각 · 입력 판 번호를 넣고, 코스는 더 새 것만 저장 |
| Materialized View(AI 사본) + 통제 정보 안전(NFR-E05) | 계산 뒤 통제된 길이 사본에 남을 위험 | 코스가 사본을 읽을 때 통제 · 확인 기한 필터를 한 번 더 적용, 함께 걷기 시작 때 한 번 더 검사 |
| Materialized View(AI 사본) + AI 서비스 멈춤 | 사본이 없거나 오래되면 추천이 비거나 낡음 | 사본 '오래됨' 기준(설정값) 넘으면 코스 규칙 순서(FR-014 현행) + 문장 틀(FR-017)로 폴백, 카드별 폴백 |
| Publisher-Subscriber + 동의 철회(NFR-C03 · C07) | AI 서비스에 남은 체력 · 기록 입력과 결과 | 동의 철회 · 탈퇴 사건 → AI 서비스가 그 부부 입력 · 결과 삭제, 코스 사본도 삭제. 동의 사건 전에는 계산하지 않음 |
| Edge(휴대폰 '10분 전' 판정) + Scheduler(서버 5분 미확인) | 휴대폰이 전파 없으면 서버가 '울림' 사실을 몰라 5분 예약을 못 만듦 | 서버는 받은 '울림 사건' 기준으로 예약, 휴대폰은 자기 기기 몫 5분 로컬 재알림을 따로 둠. 늦은 사건은 "N분 전 알림"(NFR-O04) |
| Cache-Aside + AI · LLM 호출 0회 | 캐시에 없을 때 AI · LLM을 부르면 0회 위반 | AI 경로는 Materialized View만, 없으면 규칙 순서 · 문장 틀(마법사 의견) |
| Static Content Hosting(CDN 캐시) + 코스 묶음 갱신 | CDN에 옛 묶음이 남아 쉼터 정보가 낡음 | 묶음은 판 번호가 붙은 바뀌지 않는 파일, 목록(manifest)만 짧은 캐시 시간. 휴대폰은 판 번호 비교 |
| External Configuration Store + Edge(오프라인) | 걷는 중 설정이 바뀌면 두 휴대폰 값이 달라질 수 있음 | 함께 시작 때 설정 판 번호를 나들이 기록에 고정, 나들이 중에는 바꾸지 않음 |
| Scheduler 작업자 여러 개 + 중복 실행 | 같은 예약을 두 작업자가 보낼 위험 | Leader Election 대신 `FOR UPDATE SKIP LOCKED` + 알림 번호 고유 키 |
| API Gateway 요청 제한 + 위치 몰림 | 전파 복귀 몰림이 요청 제한에 걸려 위치를 잃을 위험 | 위치 경로는 한도를 따로 크게, 429를 받으면 휴대폰 대기열에 남기고 지수 대기 후 재전송(잃지 않음) |
| Health Endpoint + 바깥 서비스 상태 | 바깥(LLM · 기상청) 멈춤을 서비스 멈춤으로 보고 되돌리기 오작동 | 준비 확인(ready)은 자기 DB · 대기열만 봄. 바깥 상태는 차단기 상태 지표로 따로 노출 |

- 검증 결론: 충돌 14건 모두 대응 방안으로 해소 가능. 패턴 교체가 필요한 충돌 없음

---

## 트레이드오프 분석

| 패턴 · 결정 | 얻는 것 | 잃는 것 | 수용 근거 |
|------|---------|---------|----------|
| AI 추천 서비스 분리(사용자 결정) | 학습 순위 모델로 바꿀 자리, 따로 배포 · 실험, LLM 연결을 한 서비스에 가둠 | 운영 서비스 4개, 상시 자원 · 사건 흐름 늘어남, 단기 정확도 이득은 작음(마법사 2.3 정직 표기) | 사용자 결정. 메인 길에서 빼고(사본) 규칙 폴백을 먼저 만들어 위험을 막음 |
| Edge Workload Configuration | 전파 없이 판정 · 알림 · 일몰 · 화장실, 서버 부하 · 배터리 절감 | 휴대폰 로직 복잡, 기종별 동작 차이, 서버가 현재 상태를 늦게 앎 | 산속 전파가 핵심 위험(S-01). 기술 시험(NFR-COMM-090)으로 기종 차이 확인 |
| Static Content Hosting | 서버 0대로 화면 · 묶음 배포, 빠른 내려받기 | CDN 캐시 무효화 관리 | 판 번호 파일로 무효화 불필요 |
| Materialized View | 메인 AI · LLM 0회 · p95 2초, LLM 비용이 사용자 수와 무관 | 갱신 지연(수 분 ~ 하룻밤), 저장 공간 | 추천 · 문장은 실시간일 필요 없음. 통제 변경은 읽을 때 다시 거름 |
| Valet Key | 사진 대역폭 · 서버 부담 0, 자녀 화면 접근 범위 제한 | 열쇠 유출 시 기한 내 접근 가능 | 짧은 기한(사진 수 분, 링크 72시간) · 좁은 범위 · 다른 기기 재확인(NFR-S04) |
| External Configuration Store | 재설치 · 재배포 없이 정책 숫자 · 점수 가중치 변경 | 잘못된 값이 즉시 퍼질 위험 | 값 범위 검사 · 변경 기록 · 운영자 역할 제한 |
| API Gateway(Routing · Offloading) | 토큰 검증 · 요청 제한 · 경로를 한곳에서, 걷기 분리 때 경로만 변경 | 요청당 사용료, 한 단계 지연 | 지연 수 ms 수준, 사용료는 시범 규모에서 작음(물리 설계에서 산출) |
| Anti-Corruption Layer | 바깥 형식 변화가 업무 코드에 번지지 않음, 공공 + 직접 확인 정보의 단일 코스 모델 | 변환 코드 유지 | 바깥 7종 · 공공 데이터 형식 변경 빈번. DIP 포트 구조와 같은 모양이라 추가 비용 작음 |
| Queue-Based Load Leveling | 위치 유실 0, 주말 몰림 · 새벽 재계산 몰림 흡수 | 저장까지 수 초 지연, 최소 한 번 전달 → 중복 처리 필요 | 위치 · 재계산 모두 실시간 조회 대상 아님. 멱등 키로 중복 해결 |
| Rate Limiting · Throttling | 무차별 시도 차단, LLM 한도 · 비용 상한 준수 | 정상 사용자가 막힐 가능성 | 잠김 안내 · 남은 시간 표시(UFR-MEMB-070), 위치 경로는 넉넉한 한도 |
| Circuit Breaker | 바깥 · AI 멈춤 때 헛호출 · 대기 제거, 즉시 대체 동작 | 열림 동안 일시적 기능 저하 | 대체 동작이 모든 바깥 서비스 · AI에 정의됨(PRD 13절, 규칙 폴백) |
| Retry | 일시 실패 자동 흡수 | 중복 요청 · 지연 | 화면 경로 제외, 멱등 키 |
| Federated Identity | 운영자 비밀번호 · 다단계 인증 · 잠김을 직접 안 만듦 | Cognito 의존, 지역 설정 | 운영자 2 ~ 5명, 위치 · 개인정보 열람 보호(NFR-S06 · S07) |
| Publisher-Subscriber(아웃박스 + 주제 · 대기열) | 저장과 보내기의 원자성, 서비스 · 업무 묶음 간 직접 읽기 0 | 주제 · 대기열 · 실패 대기열 감시, 수 초 지연, 사건 형식 관리 | 포인트 · 기록 · 추천은 수 초 ~ 수 분 늦어도 됨. 사건 형식은 판 번호로 관리 |
| Scheduler Agent Supervisor | 재기동 유실 0, 예약 상태 추적 | 예약 표 · 감독 로직 직접 구현, 폴링 비용 | 5초 주기 폴링(가정)으로 NFR-P04(30초) 충족, DB 부하 작음 |
| Health Endpoint Monitoring | 장애 자동 감지 · 자동 교체 | 창구 노출 관리 | 내부망 전용 경로 |
| Cache-Aside | 바깥 호출 수 · 지연 감소 | 낡은 값 위험 | 날씨는 격자 · 시간 단위, 통제 정보는 '마지막 성공 시각' 기준(NFR-D04) |
| Compute Resource Consolidation | 4개 서비스 · 작업자의 계산 자원 비용 최소 | 한 자원 장애 영향 범위 커짐 | 최소 2개 실행 단위 · 상태 확인 · 자동 교체로 보완 |

---

## 서비스별 패턴 적용 매핑

| 서비스 | 적용 패턴 | 적용 이유 | 관련 유저스토리 |
|--------|----------|----------|---------------|
| 진입점 · 공통 | API Gateway(Routing · Offloading), Rate Limiting, Federated Identity(운영자), Health Endpoint, Compute Resource Consolidation, External Configuration Store | 화면 3종 진입 통합, 토큰 검증, 운영자 역할, 주말 장애 감지, 비용 | NFR-COMM-040 · 050 · 070a · 110, AFR-COMM-010 |
| 회원(member) | Rate Limiting, Anti-Corruption Layer(문자) + Circuit Breaker + Retry, Valet Key(자녀 링크 열쇠), Scheduler Agent Supervisor(7일 삭제 · 6일째 문자), Publisher-Subscriber(문자 발송 · 동의 사건 → AI 추천) | 시작번호 · 핀 · 문자 무차별 시도 차단, 문자 실패 대체, 링크 범위 제한, 동의 전 정보 자동 삭제, 동의 뒤에만 추천 계산 | UFR-MEMB-010 ~ 130, AFR-MEMB-010 |
| 코스(course) | Materialized View(추천 사본 표 · 문장 사본), 규칙 필터 · 규칙 순서 폴백, Cache-Aside(날씨 · 공공 데이터), Anti-Corruption Layer(기상청 · 공공데이터 포털 · 국립공원) + Circuit Breaker + Retry, Scheduler Agent Supervisor(통제 갱신 · 확인 기한), Static Content Hosting + Edge(코스 묶음 발행), Publisher-Subscriber(후보 목록 · 날씨 구간 사건 발행, AI 결과 구독) | 메인 2초 · AI 0회, 통제 길 0건, 공공 + 직접 확인 정보 합치기, 오프라인 길 정보 | UFR-CRSE-010 ~ 130, AFR-CRSE-010 ~ 030 |
| AI 추천(ai-recommend) | Publisher-Subscriber(재계산 신호 구독 · 결과 발행), Queue-Based Load Leveling(재계산 대기열), Materialized View(이유 문장 표 · 부부별 결과 표), Anti-Corruption Layer(Groq · 다른 서비스 사건 번역) + Circuit Breaker + Retry + Rate Limiting · Throttling, Scheduler Agent Supervisor(밤 문장 만들기 · 날씨 구간 재계산), External Configuration Store(점수 가중치 · 비용 상한 · 금칙어) | 후보 안 순위 · 이유 문장 미리 계산, LLM 허용 목록, 비용 상한, 실패 흡수 | UFR-CRSE-020(순위) · 030a · 030b · 040(폴백 연동), NFR-COMM-080a |
| 나들이(outing) | Edge Workload Configuration(휴대폰 판정 · 대기열), Queue-Based Load Leveling(위치), Scheduler Agent Supervisor(5분 미확인 · 무응답 · 90일 삭제 · 저녁 알림), Publisher-Subscriber(걷기 → 기록 · 응원포인트, 마침 · 좋아요 → 코스 · AI 추천), Anti-Corruption Layer(푸시 · 사진 저장소) + Circuit Breaker + Retry, Valet Key(사진), External Configuration Store(위치 주기 · 가중치 · 한도) | 산속 동작, 위치 유실 0, 알림 중복 0 · 유실 0, 업무 묶음 경계, 사진 직접 올리기 | UFR-WALK-010 ~ 340 |

### 유저스토리별 해결 패턴(84개 전체)

- 줄임: GW = API Gateway(Routing · Offloading), RL = Rate Limiting · Throttling, ACL = Anti-Corruption Layer,  
  CB = Circuit Breaker, RT = Retry, MV = Materialized View, CA = Cache-Aside, QLL = Queue-Based Load Leveling,  
  PS = Publisher-Subscriber, SAS = Scheduler Agent Supervisor, VK = Valet Key, FI = Federated Identity,  
  ECS = External Configuration Store, EWC = Edge Workload Configuration, SCH = Static Content Hosting,  
  HEM = Health Endpoint Monitoring, CRC = Compute Resource Consolidation  
- '화면 규칙'은 클라우드 패턴이 필요 없는 화면 · 도메인 규칙 스토리(Layered 구조 안 업무 규칙으로 해결)  
- 서비스 칸의 [AI]는 AI 추천 서비스가 맡는 부분(사용자 결정으로 코스 스토리에서 이관)

| 스토리 | 해결 패턴 |
|-------|---------|
| UFR-MEMB-010 번호 등록 · 문자 수신 확인 | RL(3회 · 10분, 하루 3회), ACL + CB + RT(문자) |
| UFR-MEMB-020 정보 준비 · 7일 자동 삭제 | SAS(밤 삭제 작업) |
| UFR-MEMB-030 시작 문자 발송 · 다시 보내기 | PS(아웃박스 → 문자 작업자), ACL + CB + RT |
| UFR-MEMB-040 미동의 6일째 자녀 문자 | SAS, ACL(문자) |
| UFR-MEMB-050 "부모님이 시작하셨어요" | PS, ACL(문자) |
| UFR-MEMB-060 앱 소개 | 화면 규칙(앱 내장) |
| UFR-MEMB-070 시작번호 첫 연결 · 간편 핀 | RL(5회 잠김), GW(토큰 발급 뒤 검증) |
| UFR-MEMB-080 각자 동의 · 본인 정보 확인 | GW(본인 토큰만), PS(동의 사건 → AI 추천 계산 시작) |
| UFR-MEMB-090 잃어버린 휴대폰 연결 끊기 | GW(짧은 접근 토큰 + 기기 폐기 목록 확인, 1분 반영) |
| UFR-MEMB-100 자녀 연결 요청 · 안내 문자 | VK(링크 열쇠), ACL(문자) |
| UFR-MEMB-110 부모님별 수락 · 결과 알림 | PS, ACL(문자) |
| UFR-MEMB-120 자녀에게 보이는 범위 | 화면 규칙(공개 설정) |
| UFR-MEMB-130 '내 정보' 화면 | GW, PS(탈퇴 사건 → AI 입력 · 결과 삭제) |
| AFR-MEMB-010 권리 요청 처리 | FI(운영자 역할), SCH(운영자 화면) |
| UFR-CRSE-010 메인 · 추천 지역 | MV(추천 사본), GW |
| UFR-CRSE-020 편한 길 우선 · 통제 길 제외 | 코스: 규칙 필터 + MV(읽을 때 다시 거름) / [AI]: PS · QLL(후보 안 순위) |
| UFR-CRSE-030a 문장 틀 · 출력 검사기 | [AI]: ACL(LLM 경계 검사), 코스: 문장 틀 폴백 |
| UFR-CRSE-030b 이유 문장 미리 만들기 · 비용 한도 | [AI]: MV, SAS, ACL + CB + RT, RL · Throttling, ECS |
| UFR-CRSE-040 기본 추천 · 특보 날 안내 | CB(3초 마감 · AI 사본 없음 폴백), CA(날씨 격자), ACL(기상청) |
| UFR-CRSE-050 예정 코스 · 첫 나들이 안내 | MV |
| UFR-CRSE-060 코스 판단 요약 | MV(문장 사본 + 확인된 수치 표) |
| UFR-CRSE-070 쉼터 지도 · 목록 · 확인 날짜 | EWC + SCH(코스 묶음), ACL(지도 그림, 휴대폰 SDK) |
| UFR-CRSE-080 통제 확인 안내 · 출처 표시 | SAS(갱신), ACL(공공데이터), CA |
| UFR-CRSE-090 다음에 갈 길로 담기 | 화면 규칙, GW |
| UFR-CRSE-100 길 정보 미리 내려받기 | SCH(CDN) + EWC(판 번호 묶음) |
| UFR-CRSE-110 이용권 기능 안내 · 관심 기록 | 화면 규칙 |
| UFR-CRSE-120 쉼터 · 화장실 현장 제보 | VK(사진 첨부), GW |
| UFR-CRSE-130 '이 길 좋았어요'(C) | PS(나들이 → 코스 · AI 추천) |
| AFR-CRSE-010 시범 코스 등록 | FI, ACL(공공 + 현장 확인 합치기), SCH + EWC(묶음 발행), PS(후보 목록 사건) |
| AFR-CRSE-020 확인 기한 관리 · 재확인 · 제보 | SAS(6개월 기한 감시) |
| AFR-CRSE-030 등산로 · 통제 정보 정기 갱신 | SAS, ACL + CB + RT, CA('마지막 성공 시각'), PS(통제 바뀜 → 후보 목록) |
| UFR-WALK-010 함께 시작 · 위치 동의 | GW, ACL(푸시: 배우자 참여 요청), ECS(설정 판 고정) |
| UFR-WALK-020 걷는 중 큰 버튼 넷 | EWC |
| UFR-WALK-030a 휴대폰 위치 보관 · 보내기 | EWC(6시간 보관), RT(묶음 · 지터 재전송) |
| UFR-WALK-030b 위치 받는 입구 · 대기열 · 중복 제거 | QLL(SQS), 멱등 저장 |
| UFR-WALK-040 다음 쉴곳 이동시간 | EWC, ECS(가중치) |
| UFR-WALK-050a 쉬어가자 알림 · 휴대폰 판정 | EWC(로컬 알림) |
| UFR-WALK-050b 떨어졌을 때 보정 · 푸시 | ACL + CB + RT(푸시), EWC |
| UFR-WALK-060 5분 미확인 예약 · 알림 대체 | SAS(예약 표), ACL + RT(푸시), 멱등(알림 번호) |
| UFR-WALK-070 쉴곳 지나침 · 통제 특보(C) | EWC, SAS |
| UFR-WALK-080 쉼터 머무름 자동 감지 | EWC, ECS(판단 거리 · 시간) |
| UFR-WALK-090 쉴 때 응원 열림 · 포인트 | PS(쉼 시작됨 → 응원포인트), 멱등 소비 |
| UFR-WALK-100 일몰 · 길 벗어남 안내 | EWC(휴대폰 계산) |
| UFR-WALK-110 119 전화 · 내 위치 | EWC(휴대폰 기능) |
| UFR-WALK-120a 도착점 마치기 · 위치 멈춤 | EWC, PS(종료됨 → 기록) |
| UFR-WALK-120b 중간 마침 · 무응답 확인 | SAS(무응답 시간), EWC |
| UFR-WALK-130 나들이 기록 자동 저장 | PS(종료 · 중단 사건 소비, 마침 사건 → AI 추천) |
| UFR-WALK-140 가까운 이용 가능한 화장실 | EWC(내려받은 묶음으로 계산) |
| UFR-WALK-150 화장실 안내는 나에게만 | EWC(서버로 보내지 않음) |
| UFR-WALK-160 '우리 쉼' 신호 · 누가 왜 가림 | ACL + CB(푸시), EWC(누른 사람 진동) |
| UFR-WALK-170 연타 묶기 · 실패 재전송 | EWC(휴대폰 대기열), RT, 멱등(신호 번호) |
| UFR-WALK-180 결과 먼저 · 나중에 남기기 | 화면 규칙 |
| UFR-WALK-190 한줄 후기 · 별점 | PS(후기 등록됨 → 포인트) |
| UFR-WALK-200 고르는 후기 문구(C) | 화면 규칙 |
| UFR-WALK-210 사진 남기기 | VK(S3 직접 올리기), EWC(크기 줄이기 · EXIF 제거 · 7일 대기열), RT |
| UFR-WALK-220 후기 · 사진 포인트 적립 | PS, 멱등((나들이, 사유) 고유 키) |
| UFR-WALK-230 나들이 뒤 세 가지 질문 | SAS(그날 저녁 다시 알림), ACL(푸시) |
| UFR-WALK-240 '추억 지도로 남기기' 동의(C) | 화면 규칙(만료일 칸 1년) |
| UFR-WALK-250 완료 화면 → 메인 | 화면 규칙 |
| UFR-WALK-260 메인 이력 · 누적 포인트 · 이력 | MV(포인트 합계 요약 표) |
| UFR-WALK-270 추억 상세 보기 | VK(사진 보기 짧은 열쇠) |
| UFR-WALK-280 추억 지도 · 한 줄 요약(C) | ACL(지도 그림), 화면 규칙(틀 문장) |
| UFR-WALK-290 남기기 다시 알림 · 다시 가기(C) | SAS |
| UFR-WALK-300 모든 화면 '메인으로' | 화면 규칙 |
| UFR-WALK-310a 위치 따로 된 저장 칸 · 암호 | QLL(위치 전용 경로 · 표), 2단계 Bulkhead 대비 |
| UFR-WALK-310b 보유 기간 고지 | 화면 규칙 |
| UFR-WALK-320 위치 자동 삭제 · 삭제 요청 | SAS(매일 밤 만료 삭제) |
| UFR-WALK-330 응원 화면 · 미리 보내기 | VK(자녀 링크 열쇠), SCH(자녀 링크 화면) |
| UFR-WALK-340 자녀에게 마침 · 쉼 횟수(C) | PS, ACL(문자) |
| NFR-COMM-010 큰 글씨 · 대비 | 화면 규칙 |
| NFR-COMM-020 문구 검수 · 금지어 | ECS(금지어 목록 설정값) |
| NFR-COMM-030a 바깥 연결 바탕 · 푸시 · 문자 | ACL + CB + RT + RL(사용량 80% 경보) |
| NFR-COMM-030b 날씨 · LLM · 공공 · 지도 · 사진 | ACL + CB + RT, CA |
| NFR-COMM-040 가용성 · 배포 금지 · 빠른 복구 | HEM, QLL, CRC(최소 2개 실행 단위) |
| NFR-COMM-050 암호 보호 · 열람 제한 · 열람 기록 | GW(전송 암호 · 토큰), FI(운영자 역할) |
| NFR-COMM-060 위치 확인자료 자동 기록 | PS(아웃박스 → 추가 전용 기록 표) |
| NFR-COMM-070a 업무 경계 · 설정값 운영 변경 | ECS, PS(묶음 · 서비스 간 사건 창구) |
| NFR-COMM-070b 위치 부하 시험 | QLL(초당 700건 시험 대상) |
| NFR-COMM-080a 이유 문장 종류 · 탈락 사유 기록 | [AI]: MV(이유 문장 표 칸) |
| NFR-COMM-080b 시범 판정 측정 · 주간 보고 | PS(측정 사건 → 측정 표), SAS(주간 집계) |
| NFR-COMM-090 기술 시험(휴대폰 3종) | EWC 검증 |
| NFR-COMM-100 법 · 약관 준비 | 화면 규칙(문서) |
| NFR-COMM-110 개발 · 배포 바탕 | CRC(같은 배포 바탕 · 실행 명령 분리), HEM |
| AFR-COMM-010 운영자 로그인 · 역할 · 조작 기록 | FI(Cognito), GW |

- 집계: 84개 중 패턴 매핑 72개, 화면 규칙 12개(패턴 없이 Layered 업무 규칙으로 해결)  
- AI 추천 서비스로 일이 옮겨 간 스토리: UFR-CRSE-020(순위 부분) · 030a · 030b, NFR-COMM-080a. 스토리 번호 · 점수  
  재배정은 유저스토리 개정에서 함(사용자 결정으로 변경 절 R-3)

---

## 서비스별 패턴 적용 설계 (Mermaid)

### 전체 아키텍처(1단계 MVP)

- AWS 서비스 이름은 패턴을 구현할 후보임. 확정은 물리 아키텍처 단계에서 함

```mermaid
graph TB
    subgraph CLIENT["클라이언트"]
        APP["부모님 앱<br/>[Edge Workload Configuration]<br/>휴대폰 판정 · 로컬 알림 · 대기열"]
        CHILD["자녀 문자 링크 화면"]
        OPS["운영자 화면"]
    end

    subgraph STATIC["정적 배포 [Static Content Hosting]"]
        CDN["CDN + 객체 저장소<br/>코스 묶음 vN · 설정 묶음 · 웹 화면"]
        PHOTO[("사진 저장소<br/>[Valet Key]")]
    end

    subgraph ENTRY["진입점"]
        GW["API Gateway<br/>[Gateway Routing · Offloading]<br/>[Rate Limiting]"]
        IDP["운영자 로그인<br/>[Federated Identity]"]
    end

    subgraph SVC["서비스 Python/FastAPI Layered DIP<br/>[Compute Resource Consolidation] [Health Endpoint Monitoring]"]
        MEMB["회원 서비스<br/>시작번호 · 핀 · 동의 · 자녀 연결"]
        CRSE["코스 서비스<br/>안전 규칙 필터 · 규칙 폴백<br/>[Materialized View] 추천 사본<br/>[Cache-Aside]"]
        OUT["나들이 서비스<br/>걷기 | 기록 | 응원포인트"]
        AIR["AI 추천 서비스<br/>후보 안 순위 · 이유 문장<br/>[Materialized View] 이유 문장 표"]
        WK["작업자 프로세스<br/>[Scheduler Agent Supervisor]<br/>아웃박스 중계"]
    end

    subgraph MSG["메시지 [Publisher-Subscriber] [Queue-Based Load Leveling]"]
        QLOC["위치 대기열"]
        TOPIC["사건 주제<br/>동의 · 후보 · 마침 · 결과"]
        QRE["재계산 대기열"]
    end

    subgraph DATA["데이터"]
        MDB[("member_db")]
        CDB[("course_db<br/>추천 사본")]
        ODB[("outing_db<br/>위치 칸 분리 · 예약 표 · 아웃박스")]
        ADB[("ai_recommend_db<br/>순위 결과 · 이유 문장")]
        CFG[("설정값<br/>[External Configuration Store]")]
    end

    subgraph EXT["바깥 서비스 [Anti-Corruption Layer + Circuit Breaker + Retry]"]
        SMS["문자 발송"]
        PUSH["앱 푸시"]
        LLM["LLM Groq"]
        KMA["기상청"]
        PUB["공공데이터 포털 · 국립공원"]
    end

    APP -->|"코스 · 설정 묶음 내려받기"| CDN
    CHILD --> CDN
    OPS --> CDN
    APP -->|"사진 직접 올리기"| PHOTO
    APP --> GW
    CHILD --> GW
    OPS --> GW
    OPS -.-> IDP
    GW --> MEMB
    GW --> CRSE
    GW --> OUT
    GW -->|"위치 보고"| QLOC
    QLOC --> WK
    MEMB --> MDB
    CRSE --> CDB
    OUT --> ODB
    AIR --> ADB
    WK --> ODB
    MEMB -.->|"동의 사건"| TOPIC
    CRSE -.->|"후보 · 날씨 구간 사건"| TOPIC
    OUT -.->|"마침 · 좋아요 사건"| TOPIC
    TOPIC -.-> QRE
    QRE -.-> AIR
    AIR -.->|"결과 사건"| TOPIC
    TOPIC -.->|"결과 구독"| CRSE
    MEMB --> CFG
    CRSE --> CFG
    OUT --> CFG
    AIR --> CFG
    CRSE -->|"묶음 발행"| CDN
    WK --> SMS
    WK --> PUSH
    AIR --> LLM
    CRSE --> KMA
    CRSE --> PUB
```

### 함께 걷기 알림 흐름(Edge + Scheduler Agent Supervisor + 아웃박스)

```mermaid
sequenceDiagram
    autonumber
    participant W as 약한 쪽 휴대폰
    participant S as 센 쪽 휴대폰
    participant G as API Gateway
    participant O as 나들이 서비스
    participant K as 작업자
    participant P as 앱 푸시
    W->>W: 내려받은 묶음으로 남은 시간 계산(전파 없이)
    W->>G: 쉬어가자 판정 사건(알림 번호)
    G->>O: 사건 전달
    O->>O: 알림 저장 + 5분 예약 저장 + 아웃박스 기록(한 트랜잭션)
    O-->>G: 접수
    K->>O: 보낼 일 가져오기(SKIP LOCKED)
    K->>P: 센 쪽 푸시(높은 중요도)
    alt 푸시 실패 또는 차단기 열림
        K->>O: 실패 기록, 켜진 휴대폰으로 대체
    end
    S->>G: 확인함(알림 번호)
    G->>O: 확인 기록, 5분 예약 취소
    opt 5분 미확인
        K->>O: 만기 예약 가져오기
        K->>P: 두 휴대폰 모두 재알림(같은 알림 번호는 1회)
    end
```

### 추천 미리 계산 · 사본 · 폴백 흐름(사용자 결정 반영)

```mermaid
sequenceDiagram
    autonumber
    participant M as 회원 서비스
    participant C as 코스 서비스
    participant N as 나들이 서비스
    participant T as 사건 주제
    participant A as AI 추천 서비스
    participant L as LLM Groq
    participant APP as 부모님 앱
    M->>T: 동의 · 부부 정보 변경(가명 번호)
    C->>T: 추천 가능 후보 목록(안전 필터 통과) · 날씨 구간 변경
    N->>T: 나들이 마침 · 이 길 좋았어요
    T->>A: 재계산 대기열로 전달
    A->>A: 규칙 점수로 후보 안 순위(점수 가중치 설정값)
    opt 새 조합의 이유 문장 없음
        A->>L: 허용 목록 항목만 전송(제한 3초)
        alt 성공 + 출력 검사 3종 통과
            A->>A: 이유 문장 표 저장
        else 실패 · 탈락 · 차단기 열림 · 비용 상한
            A->>A: 문장 틀 표시 저장, 다음 밤 재시도
        end
    end
    A->>T: 결과 사건(계산 시각 · 입력 판 번호)
    T->>C: 결과 전달
    C->>C: 더 새 결과만 추천 사본에 저장
    APP->>C: 메인 열기
    C->>C: 사본 읽기 + 통제 · 확인 기한 다시 거름
    alt 사본 없음 · 오래됨
        C-->>APP: 규칙 순서 + 문장 틀(폴백)
    else 사본 있음
        C-->>APP: 사본 순위 + 저장 문장(AI · LLM 호출 0회)
    end
```

### 코스 정보 합치기(Anti-Corruption Layer + Materialized View)

```mermaid
flowchart LR
    subgraph SRC["정보 출처"]
        A1["공공데이터 포털<br/>등산로 · 통제"]
        A2["국립공원 통제"]
        A3["운영자 현장 확인<br/>쉼터 · 표준시간 · 접근로"]
        A4["기상청 날씨"]
    end
    subgraph ACLB["코스 서비스 경계 [Anti-Corruption Layer]"]
        B1["공공 어댑터<br/>형식 변환 · 출처 · 이용 조건"]
        B2["날씨 어댑터<br/>[Cache-Aside] 격자 캐시"]
    end
    C1["코스 모델<br/>출처 · 확인 날짜 · 미확인 구분"]
    F1["안전 규칙 필터<br/>걷기 한도 · 쉼터 간격 · 일몰 · 통제"]
    E1["코스 묶음 vN<br/>[Static Content Hosting]"]
    AI["AI 추천 서비스<br/>후보 안 순위 · 이유 문장"]
    D1[("추천 사본<br/>[Materialized View]")]
    M["메인 화면<br/>AI · LLM 호출 0회"]
    A1 --> B1
    A2 --> B1
    A3 --> C1
    B1 --> C1
    A4 --> B2
    C1 --> F1
    B2 --> F1
    F1 -->|"후보 목록 사건"| AI
    AI -->|"결과 사건"| D1
    C1 --> E1
    D1 --> F1
    F1 --> M
```

- 설계 포인트  
  - 공공 정보와 직접 확인 정보는 **코스 모델 한곳에서만** 합쳐짐. 출처 · 확인 날짜 · 미확인 구분이 칸으로 남아  
    NFR-D01(출처 표시) · D05(미확인 구분) · D07(현장 확인 값만)을 구조로 지킴  
  - 안전 규칙 필터는 두 번 통과함: AI로 보내는 후보 목록을 만들 때, 화면에 사본을 내보낼 때

### 구현 예시(Python, 포트 이름 기준)

- 바깥 호출 경계: 업무 코드는 포트만 알고, 어댑터가 제한 시간 · 차단기 · 대체 동작을 맡음(라이브러리 선정은 개발 단계)

```python
# ai-recommend: application/ports.py — 업무 계층은 이 포트만 앎
class ReasonSentencePort(Protocol):
    async def generate(self, facts: AllowedCourseFacts) -> ReasonSentence: ...

# ai-recommend: infrastructure/adapters/groq_reason_adapter.py — 바깥 경계 [ACL + CB]
class GroqReasonAdapter(ReasonSentencePort):
    async def generate(self, facts: AllowedCourseFacts) -> ReasonSentence:
        if self._breaker.is_open():                      # 차단기 열림 → 바로 문장 틀
            return ReasonSentence.template(facts, reason="breaker_open")
        try:
            raw = await asyncio.wait_for(self._call(facts.to_prompt()), timeout=self._cfg.timeout_sec)
            self._breaker.record_success()
        except (asyncio.TimeoutError, ExternalError):
            self._breaker.record_failure()
            return ReasonSentence.template(facts, reason="call_failed")   # 재시도는 작업자가 다음 회차에
        return self._checker.verify(raw, facts)          # 숫자 일치 · 금칙어 · 시설명 허용 목록

# course: application/services/main_recommendation.py — 사본 읽기 + 안전 필터 + 폴백
def main_cards(couple: CoupleRef, region: Region) -> list[CourseCard]:
    snapshot = self._snapshot_repo.find(couple, region)       # AI 결과 사본(읽기 전용)
    if snapshot is None or snapshot.is_stale(self._cfg.snapshot_max_age):
        return self._rule_ranker.rank(couple, region)         # FR-014 규칙 순서 + 문장 틀
    return self._safety_filter.apply(snapshot.cards)          # 통제 · 확인 기한 다시 거름
```

- 예약 작업 · 아웃박스 가져오기(여러 작업자가 떠도 중복 없음, MariaDB 10.6+ `SKIP LOCKED`)

```sql
SELECT id, notification_no, payload
  FROM outbox
 WHERE status = 'PENDING' AND due_at <= NOW(3)
 ORDER BY due_at
 LIMIT 50
   FOR UPDATE SKIP LOCKED;
-- 소비 쪽 멱등: UNIQUE KEY uk_point (outing_id, reason_code), UNIQUE KEY uk_noti (notification_no)
```

---

## 사용자 결정으로 변경된 요구사항

- 결정: 2026-12-11 사용자 결정(클로니 전달) — 추천 코스는 별도 AI 추천 서비스로 만듦  
- 맞춘 방법: 미리 계산 · 사본 저장 · 규칙 폴백으로 기존 제약을 최대한 지킴. 그래도 바뀌는 것만 아래에 적음  
- 상태: 아래 R-1 ~ R-7은 아키 권고안. 기획 문서(PRD · 유저스토리 · 이벤트 스토밍) 개정은 사용자 · 피오 확인 뒤 진행

| 번호 | 원래 요구사항 | 사용자 결정으로 변경 | 아키 권고 | 확인 필요 |
|-----|------------|-----------------|---------|---------|
| R-1 | PRD 9절 원칙 'AI는 문장에만, 추천 순서에 AI 0건' | AI가 추천 순서에도 관여 | "AI는 안전 필터를 통과한 후보 안의 순서와 이유 문장에만. 안전 판단 · 알림 · 종료 판단에는 AI 0건"으로 고침 | 피오 |
| R-2 | FR-014 고정 정렬(약한 쪽 편한 길 → 날씨 · 계절 · 연령대 · 좋아요 → 코스명) | 순서를 AI 추천 서비스 점수로 매김 | 1순위 '약한 쪽에게 편한 길'은 점수의 가장 큰 항목으로 유지, 나머지는 가중치(설정값). 현행 정렬은 폴백 규칙으로 남김 | 피오 |
| R-3 | ES 7-5 · 유저스토리 1절 '서비스 3개, AI 따로 안 둠' | 서비스 4개 | ES 7-5 · 유저스토리 서비스 표 개정, UFR-CRSE-020(순위) · 030a · 030b, NFR-COMM-080a를 AI 추천으로 이관 | 도그냥 |
| R-4 | FR-096(W) 부부별 학습형 재추천 | 학습 모델로 바꿀 '자리'가 생김 | MVP는 규칙 점수만. 학습 모델은 W 유지(범위 고정) | 피오 |
| R-5 | 순위 입력 '선호(풍경 · 찻집 등)'(클로니 기본값 2) | 요구사항 ID 없음 | MVP 입력에서 뺌(약한 쪽 체력 · 연령대 · 날씨 · 계절 · 지난 기록 · 좋아요만). 넣으려면 새 FR + 회원 입력 화면 필요 | 사용자 · 피오 |
| R-6 | 체력 · 연령대 정보의 이용 목적(NFR-C01 · C07) | 체력 정보가 AI 추천 서비스로 이동(내부) | 동의 문구의 이용 목적에 '추천 순서 정하기'가 들어 있는지 확인. 동의 사건 전에는 계산 0건 | 인사이트 |
| R-7 | PRD 10.3 시범 비교는 '이유 문장 종류'만 | 순위 비교 실험 여지 | MVP는 문장 비교만 유지, 순위 비교(규칙 vs AI 점수)는 v1.0 이후 | 피오 |

- 바뀌지 않은 것(방법으로 지킴): 메인 열 때 AI · LLM 호출 0회(FR-016), 메인 p95 2초(NFR-P01), 통제 길 안내 0건(NFR-E05),  
  LLM 허용 목록(NFR-C08), 동의 전 추천 사용 0건(NFR-C07), 세 가지 질문 답 순위 미사용(NFR-C16)

---

## Phase별 구현 로드맵

### Phase 1: MVP

- 기간 · 규모: 2027년 1월 기술 시험 ~ 5월 v0.9 시범(50쌍) ~ 6월 v1.0. 위치 초당 약 4건, 운영자 2 ~ 5명  
- 목표: '둘이 끝까지 걷는 하루'의 시범 판정(PRD 10.3)을 막는 기술 위험 0, 새 관리형 자원은 5종만

| 순서 | 스프린트(유저스토리 8절) | 적용 패턴 | 완료 기준 |
|-----|--------------------|---------|---------|
| 1 | Sprint 0a ~ 0b | CRC, HEM, GW, FI, ECS(설정 표 · 운영 화면) | 변경 1건 → 자동 빌드 → 시험 환경 배포(NFR-COMM-110), 운영자 역할 2개 |
| 2 | Sprint 1 ~ 2 | ACL + CB + RT + RL(바깥 7종 연결 부품), 코스 규칙 필터 · 규칙 순서 · 문장 틀(폴백 먼저), CA | 바깥 서비스 하나씩 멈춤 시험 → 멈춘 화면 0건(NFR-V04), AI 없이 메인 완성 |
| 3 | Sprint 2 ~ 3 | AI 추천 서비스: PS(주제 · 재계산 대기열), MV(이유 문장 표 · 코스 추천 사본), SAS(밤 문장 만들기) | 메인 AI · LLM 호출 0회, AI 서비스 정지 시 규칙 폴백 표시 |
| 4 | Sprint 2 ~ 3 | EWC + SCH(코스 묶음 판 발행 · 설정 묶음), VK(사진 · 자녀 링크) | 비행기 모드 5분 시험 통과(NFR-O01), 묶음 5MB 이하 |
| 5 | Sprint 3 ~ 4 | QLL(위치 SQS · 멱등), SAS(예약 표 · 작업자), PS(나들이 안 아웃박스) | 재기동 시 예약 유실 0, 중복 알림 0(NFR-V03 · A04) |
| 6 | Sprint 5 ~ 6 | 부하 · 장애 연습 | 위치 초당 700건 유실 0(NFR-COMM-070b), 되돌리기 연습 1회 |

- 모든 패턴은 '가벼운 형태'(선정 근거 참조): 캐시 서버 · 서비스 메시 없음, AI 순위는 규칙 점수 방식  
- 원칙(마법사 5.3): 규칙 순서 + 문장 틀을 AI 추천 서비스보다 **먼저** 만듦 → AI 없이도 메인이 완성됨

### Phase 2: 확장

- 시점 · 규모: v1.0 출시 뒤 ~ 1년차(5,000쌍, 동시 걷는 부부 500쌍 · 위치 초당 35 ~ 70건), 이용권(2027년 9월)  
- 도입 신호(숫자로 판단, NFR-X04): 동시 걷는 부부 2,000쌍 · 위치 처리 p95 5초 · 기록 화면 p95 2초 가운데 하나 도달,  
  또는 메인 p95 2초 위반이 2주 연속

| 도입 패턴 · 일 | 도입 조건 | 하는 일 |
|---------|---------|-------|
| Bulkhead | 분리 신호 도달 | 함께 걷기를 별도 서비스로 분리(ES 7-5 계획), 위치 수집 · 저장 자원을 따로 둠 |
| Competing Consumers | 위치 · 재계산 대기열 적체, 위치 처리 p95 5초 근접 | 위치 · 재계산 소비자 수평 확장(대기열 깊이 기준 자동 확장) |
| Cache-Aside 강화 | 메인 p95 위반 · 인스턴스 3개 이상 | 프로세스 안 캐시 → 공유 캐시 서버(ElastiCache) |
| Gateway Aggregation | 메인 호출 3회의 휴대폰 쪽 지연이 p95 2초의 절반 이상 | 메인 전용 묶음 창구(재평가 후 결정) |
| 이유 문장 일괄 처리 | 코스 80개(2028년) · LLM 비용 상한 경보 반복 | Groq Batch API 검토(마법사 제안, 단가 미확인) |
| 학습 순위 모델 준비 | 시범 · v1.0 기록(NFR-M01) 누적, 1위 코스 '함께 끝까지' 비율이 기준 미달 | 순위 포트 뒤에 학습 모델 어댑터 시험(FR-096은 W 유지, PRD 개정 필요) |
| 응원 · 포인트 분리 | 브랜드 후원 · 포인트 사용처가 생겨 돈 관련 법 확인 필요 | 포인트 통장을 따로 된 서비스로(ES 7-5) |

### Phase 3: 고도화

- 시점 · 규모: 3년차(4.85만 쌍, 동시 5,000쌍 · 위치 초당 약 350건, 설계 700건), 코스 150개 · 수도권 밖, 제휴 · 숙박

| 도입 후보 | 도입 조건 | 하는 일 |
|---------|---------|-------|
| CQRS(조건부) | 추억 · 통계 조회가 쓰기 DB를 압박(기록 화면 p95 2초 위반 지속) | 추억 · 측정용 읽기 모델 분리 |
| Priority Queue | 안전 · 쉼 알림 외 브랜드 · 제휴 알림이 생김 | 안전 알림 우선 대기열(쉬어가자 · 일몰 · 5분 재알림 우선) |
| Saga(조건부) | 이용권 결제 · 제휴 포인트 교환처럼 여러 서비스 돈 흐름이 생김 | 결제 · 포인트 · 제휴 간 보상 흐름 |
| Edge 확장 | 손목시계 버튼(FR-101) | 손목시계를 휴대폰 묶음의 하위 엣지로 |
| 학습 순위 모델 운영 | 2단계 시험에서 규칙 점수보다 '함께 끝까지' 비율이 높음 | 학습 모델 정식 전환, 규칙 점수는 폴백으로 유지 |

```mermaid
flowchart LR
    P1["Phase 1 MVP<br/>2027.01 ~ 06 · 50쌍<br/>서비스 4개 · 17행 가벼운 형태<br/>새 관리형 자원 5종"]
    S1{"분리 신호<br/>동시 2,000쌍<br/>위치 p95 5초<br/>기록 p95 2초"}
    P1 --> S1
    S1 -->|"도달"| P2["Phase 2 확장<br/>Bulkhead · Competing Consumers<br/>공유 캐시 · 학습 순위 시험"]
    S1 -->|"미도달"| P1
    P2 --> S2{"돈 흐름 · 제휴 알림<br/>읽기 압박"}
    S2 -->|"도달"| P3["Phase 3 고도화<br/>CQRS · Priority Queue · Saga<br/>조건부"]
```

---

## 기대 효과 및 검증 계획

- '현재(예상)'은 해당 패턴을 쓰지 않았을 때의 예상값(가정)임. 신규 서비스라 실측 기준값은 없음

| 지표 | 현재 (예상) | 목표 | 검증 방법 |
|------|-----------|------|----------|
| 응답시간: 메인 추천 p95 | 메인에서 AI 서비스 · LLM 동기 호출 시 3초 이상(가정) | 2초 이하, AI · LLM 호출 0회(NFR-P01 · C08) | 시험 환경 부하 도구로 p95 측정, 요청 기록과 AI · LLM 호출 기록 대조 |
| 신뢰성: AI 멈춤 | AI 서비스 멈춤이 메인 멈춤으로 번짐 | AI 서비스 · LLM 정지 중에도 메인 정상(규칙 폴백) | AI 서비스 정지 · LLM 차단 시험, 폴백 카드 비율 기록 |
| 응답시간: 다음 쉴곳 · 화장실 | 서버 계산 시 전파 없으면 불가 | 휴대폰 안 2초 이하, 비행기 모드 동작(NFR-P06 · P07 · O01) | 휴대폰 3종 기술 시험(NFR-COMM-090) |
| 처리량: 위치 보고 | 직접 DB 쓰기 시 몰림 때 유실 가능 | 초당 700건 유실 0건(NFR-X02) | 부하 시험(NFR-COMM-070b), 보낸 건수 = 저장 건수 대조 |
| 정확도: 중복 | 재전송 시 중복 저장 · 중복 알림 | 같은 위치 1건, 같은 알림 0건 중복(NFR-A04) | 같은 요청 2회 · 동시 3건 시험 |
| 신뢰성: 예약 유실 | 메모리 예약 시 재기동 때 유실 | 재기동 유실 0건, 재알림 30초 안(NFR-V03 · P04) | 예약 중 작업자 강제 종료 시험, 4분 59초 · 5분 · 5분 1초 경계 시험 |
| 가용성 | 바깥 장애가 화면 멈춤으로 번짐 | 한 달 99.5%(NFR-V01), 바깥 멈춤 때 멈춘 화면 0건(NFR-V04) | 바깥 7종 하나씩 차단 시험, 합성 감시 · 상태 확인 기록 |
| 장애 감지 · 복구 | 수동 확인 | 주말 감지 5분 + 되돌리기 15분(NFR-V05) | 상태 확인 경보 → 되돌리기 연습(시범 전 1회) |
| 안전 | AI 사본에 계산 뒤 통제된 길이 남음 | 통제 길 안내 0건(NFR-E05) | 사본 생성 뒤 통제 상태 변경 → 메인 · 시작 화면에서 제외 확인 |
| 운영 변경 | 정책 숫자 변경에 재배포 · 재설치 | 재설치 없이 반영, 오프라인은 마지막 값(NFR-X05) | 설정값 변경 → 두 휴대폰 재실행 · 비행기 모드 시험 |
| 보안 | 무차별 시도 무제한 | 시작번호 · 핀 5회 잠김, 문자 3회, 연결 끊기 1분(NFR-S01 ~ S03 · S08) | 경계값 시험(4 · 5 · 6회), 끊긴 기기 토큰으로 1분 뒤 요청 → 거부 |
| 개인정보 | LLM에 식별 정보 유출 위험, 동의 전 계산 | 허용 목록 밖 항목 0건(NFR-C08), 동의 전 계산 0건(NFR-C07), EXIF 0장(NFR-S09) | LLM 요청 본문 자동 대조, 미동의 부부 계산 기록 0 확인, 올린 사진 EXIF 검사 |
| 비용 | 사용자 수에 비례하는 LLM 비용 | LLM 비용이 코스 수에만 비례, 재사용 적중률 4주 뒤 80%(NFR-X07) | 월 호출 수 · 적중률 집계, 80% 경보 시험 |
| 비용: 인프라 | 서비스마다 상시 큰 서버 | 4개 서비스 · 작업자를 같은 배포 바탕 · 작은 자원, 새 관리형 자원 5종 | 물리 아키텍처에서 월 비용 산출 · 상한 설정, 매달 대조 |

---

## 남은 가정 · 다음 단계로 넘김

| 번호 | 가정 · 미확인 | 영향 | 확정 시점 |
|-----|------------|-----|---------|
| A-1 | AWS 서비스 대응(API Gateway HTTP API 또는 ALB, ECS Fargate 등 계산 자원, RDS for MariaDB 1대에 DB 4개, SNS + SQS 또는 EventBridge) | 비용 · 운영 | 물리 아키텍처 |
| A-2 | 부모님 앱 형태(네이티브 또는 하이브리드)가 화면 꺼짐 중 위치 · 로컬 알림 · 지오펜스를 지원 | Edge 패턴 성립 | 기술 시험(2027년 1월, NFR-COMM-090) |
| A-3 | 네이버 지도 SDK의 지도 그림 내려받기 범위 미확인(ES 9절) | 오프라인 지도 표시 | 프론트엔드 설계 · 기술 시험 |
| A-4 | 앱 푸시는 FCM(안드로이드) · APNs(아이폰, FCM 경유 가능) 사용 가정, 문자 발송 업체 미정 | ACL 어댑터 구현 | 물리 아키텍처 · 개발 |
| A-5 | Groq 단가 · 계정별 한도 숫자 미확인(마법사 5.4), 날씨 구간 5 · 토큰 400 · 재계산 건수는 마법사 가정 | Rate Limiting · 비용 상한 값 | Sprint 2 계약 전 · 조합 수 계산표 |
| A-6 | 위치 · 재계산 대기열은 SQS 표준(최소 한 번 전달) + 멱등 저장 가정 | 중복 처리 방식 | 물리 아키텍처 |
| A-7 | 예약 작업 폴링 주기 5초(가정)로 NFR-P04(30초) 충족 | DB 부하 | 개발 · 부하 시험 |
| A-8 | 부모님 토큰: 짧은 접근 토큰 + 기기에 묶인 갱신 토큰으로 연결 끊기 1분(NFR-S08) 충족 | 인증 설계 | API · 시퀀스 설계 |
| A-9 | 자녀 링크 화면 · 운영자 화면은 정적 웹(S3 + CDN) + API 호출 구조 | 프론트엔드 구성 | 프론트엔드 설계 |
| A-10 | ai_recommend_db는 로컬 MariaDB 초기화 스크립트(`infra/local/mariadb/init/01-databases.sql`)에 아직 없음 | 로컬 개발 | 데이터 설계 · 개발 환경 구성 때 추가 |
| A-11 | 순위 입력 '선호'는 요구사항이 없어 MVP에서 뺌(R-5) | AI 순위 입력 범위 | 사용자 · 피오 확인 |
| A-12 | AI 사본 '오래됨' 기준 시간은 설정값(숫자 미정) | 폴백 빈도 | API · 시퀀스 설계 |
| A-13 | R-1 ~ R-7 기획 문서 개정은 아키 권고안 상태 | PRD · 유저스토리 · ES 일관성 | 사용자 · 피오 · 도그냥 · 인사이트 확인 |

---

## Mermaid 문법 검사 결과

- 방법: 블록마다 `.temp/check.mmd`로 복사 →  
  `bash {NPD_PLUGIN_DIR}/resources/tools/customs/diagram/check-mermaid.sh .temp/check.mmd` → 임시 파일 삭제(2026-12-11)  
- 결과: 5개 블록 모두 종료 코드 0, 출력 "Success: Mermaid syntax is valid!"  
  (전체 아키텍처 · 알림 흐름 · 추천 흐름 · 코스 합치기 · 로드맵. 로드맵 블록은 줄 길이 정리 뒤 다시 검사)

| 블록 | 종류 | 종료 코드 |
|-----|-----|---------|
| 전체 아키텍처(1단계 MVP) | graph TB | 0 |
| 함께 걷기 알림 흐름 | sequenceDiagram | 0 |
| 추천 미리 계산 · 사본 · 폴백 흐름 | sequenceDiagram | 0 |
| 코스 정보 합치기 | flowchart LR | 0 |
| Phase 로드맵 | flowchart LR | 0 |

---

## 완료 체크리스트 점검

| 항목 | 결과 | 근거 위치 |
|-----|-----|---------|
| 42개 패턴에서 카테고리-도전과제 매핑으로 후보를 스크리닝했는가 | 충족(42 → 23, 제외 19개 사유 표) | 패턴 후보 스크리닝 |
| 채점 rubric에 따라 일관된 기준으로 점수를 부여했는가 | 충족 | 정량 평가 결과 · 주요 채점 근거 |
| 정량적 평가 매트릭스를 포함했는가 | 충족(21행, MVP 가중치 + 마법사 v2 가중치 재평가) | 패턴 선정 매트릭스 |
| 선정 패턴 간 조합 검증(시너지/충돌)을 수행했는가 | 충족(시너지 8 · 충돌 14) | 패턴 조합 검증 |
| 각 패턴의 트레이드오프를 명시했는가 | 충족(MVP 채택 17행 + AI 서비스 분리 결정) | 트레이드오프 분석 |
| 서비스별 패턴 적용 매핑 테이블을 포함했는가 | 충족(서비스 4개 + 공통) | 서비스별 패턴 적용 매핑 |
| 각 유저스토리가 어떤 패턴으로 해결되는지 명시했는가 | 충족(84개 전체, 화면 규칙 12개 구분) | 유저스토리별 해결 패턴 |
| Mermaid 다이어그램으로 시각화했는가 | 충족(5개, 문법 검사 결과는 아래) | 서비스별 패턴 적용 설계 · 로드맵 |
| 패턴 간 상호작용과 통합 아키텍처를 표현했는가 | 충족 | 전체 아키텍처 · 알림 흐름 · 추천 흐름 · 코스 합치기 |
| 구현 우선순위와 단계별 목표가 명확한가 | 충족(스프린트 연결 · 도입 신호 숫자) | Phase별 구현 로드맵 |
| 기대 효과에 검증 방법을 포함했는가 | 충족 | 기대 효과 및 검증 계획 |

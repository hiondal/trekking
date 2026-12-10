# 캐시 데이터베이스 설계서

## 데이터설계 요약

| 항목 | 내용 |
|------|------|
| MVP 캐시 시스템 | 공유 캐시 서버 없음. 서비스별 프로세스 안 캐시 · 서비스 DB 저장값 · CDN으로 대신함 |
| 2단계 캐시 시스템 | Redis 7.x(AWS 관리형 캐시, 상품 · 크기는 물리 설계에서 확정) |
| 도입 조건 | 한 서비스 인스턴스 3개 이상 또는 메인 p95 2초 위반(NFR-P01) |
| 분리 방식 | Redis database 번호(0 ~ 15), 서비스당 1개 |
| 예약 database | 6개: DB 0 공통 · DB 1 회원 · DB 2 코스 · DB 3 나들이 · DB 4 AI 추천 · DB 15 예비 |
| Key Naming | `{domain}:{entity}:{id}`, AI 응답은 `ai:response:{기능}:{해시}` |
| 원본 | 모든 캐시 값의 원본은 각 서비스 DB. Redis가 비거나 멈춰도 DB · 규칙 순서로 동작 |
| AI · LLM 경로 | LLM을 캐시 원본으로 쓰는 Cache-Aside 금지(캐시 · DB 없을 때 AI 호출 금지, 메인 AI 호출 0회 · FR-016). DB 4는 이유 문장 표의 읽기 사본만 |

---

## 1. 개요

### 1.1 설계 목적

- 2단계에서 공유 캐시를 들일 때 서비스별 캐시 영역을 미리 나눠, 도입 때 키 충돌 · 영역 침범 없이 켜도록 함  
- MVP 지금은 Redis를 쓰지 않음. 이 문서의 할당표는 **2단계 도입 시 예약**임

### 1.2 MVP에 Redis를 두지 않는 까닭(트레이드오프)

| 관점 | Redis 지금 도입 | Redis 2단계 도입(선택) |
|------|------|------|
| 메인 응답 | 사본 표 읽기 수 ms 단축 | 사본 표 PK 읽기 + S-1(제한 1초)로 p95 2초 목표 안 |
| 운영 부담 | 관리형 자원 1종 추가 · 비용 · 무효화 버그 위험 | 자원 5종(API Gateway · SQS · SNS · S3/CloudFront · Cognito) 유지 |
| 정합성 | 캐시 · DB 두 곳 갱신 | 서비스 DB 한 곳 |
| 근거 | - | 논리 아키텍처 '캐싱 전략', 패턴 정의서 Phase 2 'Cache-Aside 강화' |

### 1.3 설계 원칙

- **논리적 분리**: Redis database 번호로 서비스별 영역 분리, 각 서비스는 자기 번호만 접근  
- **공통 영역 최소화**: 여러 서비스가 함께 읽는 값만 DB 0. DB 0 값 변경은 영향도 분석 필수  
- **서비스 간 공유 금지**: 다른 서비스 영역 직접 읽기 금지. 필요한 값은 사건 · 동기 호출로 받음  
- **민감 정보**: 체력 단계 · 연령대 등은 그 주인 서비스 영역에만, 짧은 유효 기간 · 동의 철회 때 즉시 삭제  
- **위치 · 사진**: 위치 기록 · 사진 키는 캐시에 넣지 않음

---

## 2. Redis Database 할당표(2단계 도입 시 예약)

| Database | 서비스 | 용도 | 상태 |
|:--------:|------|------|------|
| **DB 0** | 공통 | 설정 판 번호 알림, 기기 폐기 목록 사본 | 예약(MVP 미사용) |
| **DB 1** | 회원(member) | 부부 걷기 조건(S-1 응답), 로그인 잠김 계수 | 예약(MVP 미사용) |
| **DB 2** | 코스(course) | 지역 날씨 저장값, 부부 추천 사본, 출발 가능 여부(S-2 응답) | 예약(MVP 미사용) |
| **DB 3** | 나들이(outing) | 열린 응원 목록, 포인트 합계 | 예약(MVP 미사용) |
| **DB 4** | AI 추천(ai-recommend) | AI 응답 캐시(이유 문장 읽기 사본), 프롬프트 캐시(쓸 지시문 판 이름), LLM 차단기 · 요청 제한 공유 상태 | 예약(MVP 미사용) |
| **DB 5 ~ 14** | 예비 | 서비스 분리(나들이 걷기 묶음 등) 때 할당 | 미사용 |
| **DB 15** | 예비 | 긴급 백업 · 이관 작업 | 미사용 |

---

## 3. MVP 현재 대체 저장소와 2단계 전환

| 서비스 | 캐시 대상 | MVP 대체 저장소 | 2단계 전환 조건 |
|------|------|------|------|
| 공통 | 설정값(정책 숫자 · 가중치 · 금칙어) | 설정 저장소 + 프로세스 안 캐시(ConfigStoreReader) | 설정 전파 지연이 문제될 때 |
| 공통 | 기기 폐기 목록 | API Gateway 토큰 검증(Gateway Offloading) | 폐기 1분 안 반영(NFR-S08) 미달 |
| 회원 | 부부 걷기 조건(S-1 응답) | member_db PK 조회 | 메인 p95 위반 원인이 S-1 |
| 회원 | 로그인 잠김 계수 | member_db 잠김 계수 표 | 회원 인스턴스 3개 이상 |
| 코스 | 지역 날씨 | 날씨 격자 표 + 프로세스 안 캐시(MariaDbWeatherGridRepository) | 코스 인스턴스 3개 이상 |
| 코스 | 부부 추천 사본 | 추천 사본 표 · 문장 사본 표(Materialized View) | 메인 p95 2초 위반 |
| 코스 | 코스 묶음 · 설정 묶음 | CDN + 휴대폰(판 번호 파일) | 해당 없음(CDN 유지) |
| 코스 | 출발 가능 여부(S-2 응답) | course_db 조회 | 주말 아침 S-2 p95 1초 위반 |
| 나들이 | 열린 응원 | outing_db 응원 표 | 나들이 인스턴스 3개 이상 |
| 나들이 | 포인트 합계 | 포인트 요약 표(Materialized View) | 기록 화면 p95 2초 위반(NFR-X04) |
| AI 추천 | 이유 문장 | `reason_sentence` 표(조합 키 · 입력 지문) | 작업자 3개 이상 · 문장 조회가 DB 부하 상위 |
| AI 추천 | 지시문 판 | 코드 판(`prompts` 모듈) + 설정 저장소 판 이름 | 지시문을 설정 저장소로 옮길 때 |
| AI 추천 | LLM 차단기 · 요청 제한 | 작업자 프로세스 메모리 | 작업자 합계가 Groq 한도(RPM · TPM) 초과 |

- 2단계 Redis 키 패턴 · TTL은 4절 서비스별 표  
- AI 추천 결과(부부별 순위)는 캐시 대상 아님: 원본은 `ai_recommend_db`, 화면용 사본은 코스 서비스 표  
- 2단계에서도 캐시 패턴은 Cache-Aside(읽기: 캐시 → 없으면 DB → 캐시 적기, 쓰기: DB 갱신 → 캐시 삭제)  
- AI 추천(DB 4)도 같은 방식이되 원본은 DB만. 캐시 · DB 모두 없으면 LLM을 부르지 않고 문장 만들기 작업으로 보냄  
- 캐시 서버 장애 때: 캐시 읽기 제한 시간 짧게(설정값), 실패하면 DB로 바로 읽음. 화면이 멈추지 않음(NFR-V04)

---

## 4. 서비스별 캐시 설계(2단계)

### 4.1 공통(DB 0)

| 캐시 키 패턴 | 설명 | TTL | 데이터 타입 |
|------|------|------|------|
| `common:config:version:{service}` | 서비스별 설정 판 번호(바뀌면 프로세스 안 캐시 비움) | 무제한(갱신 때 덮어씀) | String |
| `common:device:revoked:{device_id}` | 폐기된 기기 표시 | 접근 토큰 최대 수명(가정 A-8) | String |

- 무효화: 설정 창구가 설정 저장 성공 뒤 판 번호 갱신, 회원 서비스가 기기 폐기 때 키 적기

### 4.2 회원 서비스(DB 1)

| 캐시 키 패턴 | 설명 | TTL | 데이터 타입 |
|------|------|------|------|
| `member:walking-condition:{couple_id}` | S-1 응답(가명 번호 · 동의 상태 · 약한 쪽 체력 단계 · 연령대 · 추천 지역) | 60초(가정) | Hash |
| `member:lock:{account_key}` | 로그인 실패 · 잠김 계수 | 잠김 기간(설정값) | String |

- 무효화: 프로필 · 동의 · 추천 지역 변경, 동의 철회 · 탈퇴 때 `member:walking-condition:{couple_id}` 즉시 삭제  
- 민감 정보(체력 단계 · 연령대)가 있어 TTL을 짧게 두고, 키에 이름 · 전화번호를 넣지 않음

### 4.3 코스 서비스(DB 2)

| 캐시 키 패턴 | 설명 | TTL | 데이터 타입 |
|------|------|------|------|
| `course:weather:{region_code}` | 지역 대표 격자 날씨 저장값 | 날씨 유효 시간(설정값) | Hash |
| `course:recommendation:{pseudonym_id}:{region_code}` | 부부 추천 사본(순위 · 문장 키 · 입력 판) | 오래됨 기준(A-12) | String |
| `course:departure:{course_id}` | 출발 가능 여부(통제 · 쉼터 확인 기한 · 특보) | 60초(가정) | Hash |

- 무효화: E-7 · E-8 · E-9 수신 때 추천 키 삭제, 통제 · 확인 날짜 변경 때 출발 키 삭제  
- 읽을 때 안전 필터를 다시 적용하는 규칙은 캐시 사용 여부와 상관없이 유지

### 4.4 나들이 서비스(DB 3)

| 캐시 키 패턴 | 설명 | TTL | 데이터 타입 |
|------|------|------|------|
| `outing:open-cheer:{outing_id}` | 나들이별 열린 응원 목록 | 나들이 종료까지(최대 24시간) | List |
| `outing:point-summary:{couple_id}` | 부부 포인트 합계 | 1시간 | String |

- 무효화: 응원 열림 · 나들이 종료 때 응원 키 삭제, 포인트 적립 때 합계 키 삭제  
- 위치 기록 · 사진 키는 캐시에 넣지 않음

### 4.5 AI 추천 서비스(DB 4)

| 캐시 키 패턴 | 설명 | TTL | 데이터 타입 |
|------|------|------|------|
| `ai:response:reason:{해시}` | 이유 문장 읽기 사본(`reason_sentence` 한 행). 해시 = SHA-256(조합 키 4칸) | 24시간(가정 AC-1) | Hash |
| `ai:prompt:active` | 지금 쓸 지시문 판 이름(설정 저장소 값 사본). 본문은 넣지 않음 | 설정 캐시 시간(`config_cache_ttl_seconds`) | String |
| `ai:breaker:groq` | LLM 차단기 상태(닫힘 · 열림 · 반열림, 열린 시각) | 차단 시간(`breaker_open_seconds`) | Hash |
| `ai:ratelimit:groq:{분}` | 분당 요청 · 토큰 합계 | 120초 | Hash |

- 이유 문장 키 규칙(마법사 AI 검토 2026-12-11)  
  - 해시 재료 = `reason_sentence` PK(SentenceKey)와 같은 4칸을 `{course_id}|{weather_band}|{stage}|{season}`  
    (UTF-8, 칸 값은 DB 저장값 그대로)으로 이은 문자열. 결과는 16진 64자  
  - 입력 지문 · 지시문 판 · 색인 세대는 키에 넣지 않음: DB PK 규칙(D-4)과 같게 둠. 문장 작업은 지문 계산 전에  
    `get_status(SentenceKey)`로 먼저 읽으므로, 지문을 키에 넣으면 캐시를 찾을 수 없음  
  - 값(Hash 칸): `sentence_type` · `sentence` · `input_fingerprint` · `prompt_version` · `rag_generation`  
    · `updated_at`. 근거 인용문 · 출처는 넣지 않음(재사용 판단에 쓰지 않음)  
  - 재사용 판단은 DB와 같은 규칙(SentenceLookup.reusable): 값의 `input_fingerprint`가 지금 지문과 같고  
    `sentence_type = AI`일 때만 재사용. 입력 지문 = SHA-256(코스 재료 지문 · 지시문 판 · 근거 지문 · 임베딩 설정)  
- 무효화  
  - 문장 저장(`SentenceRepositoryPort.save`) 트랜잭션 확정 뒤 그 키 삭제(쓰기: DB 갱신 → 캐시 삭제)  
  - 정리 작업이 후보에서 빠진 코스 행을 지울 때 같은 키 삭제. 삭제를 놓쳐도 24시간 안에 사라짐  
  - 지시문 판 · 근거 · 임베딩 설정이 바뀌면 지문이 달라져 재사용되지 않음(키 삭제 없이도 낡은 문장을 쓰지 않음)  
  - 동의 철회(E-2): 지울 것 없음. DB 4 키 · 값에 부부 정보(가명 번호)가 없음  
  - 가정 AC-1(24시간): 삭제를 놓친 낡은 문장이 남아도 지문 비교로 잘못 재사용되지는 않음. 남는 손해는  
    LLM 재호출 비용뿐이라 하루 안에 끊음. 키 수는 조합 수(3년차 약 9,000개)만큼이라 메모리 부담 작음  
- 원본은 계속 `ai_recommend_db.reason_sentence`. 캐시에 없으면 DB를 읽고, DB에도 없으면 문장 만들기 작업으로  
  보냄. 캐시 · DB 모두 없을 때 LLM을 바로 부르지 않음(LLM을 캐시 원본으로 쓰는 Cache-Aside 금지)  
- 읽는 쪽은 AI 추천 작업자뿐. 메인 화면은 코스 서비스 사본만 읽으므로 DB 4 유무와 상관없이 메인 AI 호출 0회  
- 틀 표시(TEMPLATE) 행은 캐시에 넣지 않음: 밤 재시도로 곧 바뀜. AI 행만 넣음  
- 지시문 본문은 코드 판(이미지 안 `prompts` 모듈)이라 캐시 대상 아님. `ai:prompt:active`는 작업자들이 같은 때에  
  같은 판으로 바꾸게 하는 용도(설정 판 번호 `common:config:version:ai-recommend`가 바뀌면 삭제)  
- 상세: [ai-recommend.md](./ai-recommend.md) 7.3

---

## 5. 2단계 전환 조건 · 절차

| 단계 | 조건 · 할 일 |
|------|------|
| 판단 | 서비스별 인스턴스 3개 이상, 또는 메인 p95 2초 · 기록 화면 p95 2초 위반이 2주 연속(가정) |
| 대상 고르기 | 3절 표에서 위반 원인 대상만 켬(한꺼번에 켜지 않음) |
| 켜기 | 서비스 설정에 Redis 연결 환경변수 넣기 → 설정값 스위치로 캐시 읽기 켬(코드 배포와 분리) |
| 확인 | 캐시 적중률 · 응답 시간 · DB 부하 비교, 낡은 값 신고 0건 |
| 되돌리기 | 스위치 끄면 바로 DB 읽기로 돌아감(캐시는 원본이 아니므로 잃는 데이터 없음) |

---

## 6. Key Naming Convention

### 6.1 명명 규칙

```
{domain}:{entity}:{id}
ai:response:{기능}:{해시}
```

### 6.2 서비스 약어

| 서비스 | 약어 | Database |
|------|------|:------:|
| 공통 | `common` | 0 |
| 회원 | `member` | 1 |
| 코스 | `course` | 2 |
| 나들이 | `outing` | 3 |
| AI 추천 | `ai` | 4 |

### 6.3 예시

```
common:config:version:course
member:walking-condition:5b1e7f3c-2a10-4c2d-9a8b-1e2f3a4b5c6d
course:recommendation:ps_7f3a9c2e5b10:SEOUL-NORTH
outing:point-summary:5b1e7f3c-2a10-4c2d-9a8b-1e2f3a4b5c6d
ai:response:reason:9f2c4e...(SHA-256 16진 64자)
```

- 키에 이름 · 전화번호 · 위치를 넣지 않음. 부부 식별은 부부 번호(UUID) 또는 가명 번호만

---

## 7. 설정

### 7.1 환경변수(이름만, 값 · 비밀값은 설계서에 적지 않음)

| 환경변수 | 설명 | 서비스별 값 |
|------|------|------|
| `REDIS_HOST` | 캐시 서버 주소 | 배포 환경에서 주입 |
| `REDIS_PORT` | 캐시 서버 포트 | 배포 환경에서 주입 |
| `REDIS_DATABASE` | 할당 database 번호 | 회원 1 · 코스 2 · 나들이 3 · AI 추천 4 |

- 비밀번호 · 인증 토큰이 필요하면 비밀 저장소에서 환경변수로 주입. 이름은 물리 설계에서 확정  
- 공통 영역(DB 0)을 읽는 서비스는 별도 연결을 만들고 DB 0만 읽음(쓰기는 주인 창구만)

### 7.2 Python 설정 로딩(4개 서비스 같은 방식)

- 환경변수 로딩은 각 서비스 `app/infrastructure/settings.py`(Settings · settings_loader)에서만 수행  
- `app/bootstrap.py`가 캐시 어댑터에 주입. application · domain 계층은 Redis를 모름(포트 뒤에 숨김)  
- 2단계 도입 때 Settings에 칸 3개를 더함(지금 클래스 설계에는 없음, 도입 때 클래스 설계 갱신)

```python
# app/infrastructure/settings.py (2단계 도입 때 더할 부분, 예시)
redis_host = os.environ["REDIS_HOST"]
redis_port = int(os.environ.get("REDIS_PORT", "6379"))
redis_database = int(os.environ["REDIS_DATABASE"])  # 서비스별 할당 번호
```

---

## 8. 주의사항

- Redis Cluster 모드를 쓰면 database 0만 쓸 수 있으므로 키 앞붙임 방식(`{member}:walking-condition:...`)으로 전환  
- 공통 영역(DB 0) 값 변경 때 영향도 분석 필수  
- 각 서비스는 자기 database만 접근. 서비스 간 데이터 공유는 사건 · 동기 호출로만  
- 캐시를 원본처럼 쓰지 않음(잠김 계수 · 요청 제한처럼 잃어도 되는 값만 캐시에만 둘 수 있음)

---

## 9. 관련 문서

- AI 추천 데이터 설계서: [ai-recommend.md](./ai-recommend.md)  
- 회원 · 코스 · 나들이 데이터 설계서: `member.md` · `course.md` · `outing.md`(같은 폴더, 각 담당 작성)  
- 논리 아키텍처 '캐싱 전략': [../logical-architecture.md](../logical-architecture.md)  
- 패턴 정의서 Phase 2: [../pattern-definition.md](../pattern-definition.md)  
- 클래스 설계 패키지 구조: [../class/package-structure.md](../class/package-structure.md)

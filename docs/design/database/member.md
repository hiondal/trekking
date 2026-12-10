# 회원 서비스(member) 데이터 설계서

- 작성: 아키(소프트웨어 아키텍트), 2026-12-11, NPD 설계 Phase 2/Step 4  
- 근거: `docs/design/class/member.puml`(엔티티 · 포트 계약), `docs/design/class/common-base.puml`(아웃박스 · 처리한 사건),  
  `docs/design/logical-architecture.md`(데이터 소유 · 캐싱 전략), `docs/design/api/member-service-api.yaml`(칸 길이 · 형식),  
  `docs/plan/design/userstory.md` · `docs/plan/design/PRD.md` 8.2(보유 기간 · 개인정보 NFR)  
- 산출물: 이 문서, ERD `member-erd.puml`, 스키마 스크립트 `member-schema.md`

## 데이터설계 요약

| 항목 | 내용 |
|------|------|
| DBMS · DB | MariaDB 11.4(InnoDB, utf8mb4_unicode_ci), DB 이름 `member_db`(회원 서비스 전용, 다른 서비스 접근 0) |
| 테이블 수 | 15개 = 엔티티 표 13개 + 공통 표 2개(`outbox`, `processed_event`) |
| 엔티티 매핑 | 저장 대상 엔티티 13개 모두 표로 매핑(누락 0), 저장하지 않는 dataclass 15개는 사유 명시(3절) |
| 번호(ID) | 엔티티 번호 UUID → `CHAR(36)` ascii, 가명 번호 `VARCHAR(64)`, 권리 요청 번호 `VARCHAR(20)`(RR-YYYYMMDD-NNNN) |
| 개인정보 보호 | 전화번호 · 자녀 이름 · 연령대 · 걸음 빠르기 · 동의 주체 = 암호문 칸(`*_enc VARBINARY`), 찾기용은 검색값 칸(`*_hash CHAR(64)`) |
| 비밀값 | 핀 · 갱신 토큰 · 확인번호 · 링크 열쇠는 해시만 저장(원문 0) |
| FK | 서비스 안 11개만. 서비스 간 FK 0, 크로스 서비스 조인 0. 증빙 · 기록 표 4개는 FK 없이 논리 참조 |
| 보유 기간 | 미동의 정보 7일(8일째 안 삭제), 감사 기록 · 권리 요청 처리 기록 2년 이상, 그 밖은 5절 표. 정리는 표준 RetentionPort(C-1 해소) |
| 캐시 | 공유 캐시 서버(Redis) 없음(MVP). 프로세스 안 캐시 2종만(6절). 2단계 Redis 예약 번호 DB 1 |
| 검증 | ERD PlantUML 문법 검사 통과, 스키마 SQL 일회용 MariaDB 11.4 실행 오류 0건(8절) |

### 핵심 결정과 근거

| 번호 | 결정 | 근거 · 트레이드오프 |
|-----|------|------------------|
| DM-1 | UUID는 `CHAR(36) CHARACTER SET ascii` | 4개 서비스 같은 선택(클로니 권고), 로그 · 사건 실림과 같은 문자열이라 사람이 읽기 쉬움. `BINARY(16)` · MariaDB `UUID` 형보다 칸이 큼(36바이트) → MVP 규모(수만 쌍)에서는 무시 가능. ascii 지정으로 utf8mb4 대비 색인 크기 1/4 |
| DM-2 | 상태 · 종류 값은 `VARCHAR` + `CHECK` | `ENUM`은 값 추가 때 표 변경이 무겁고 순서 의미가 섞임. CHECK는 MariaDB 10.2 이상에서 실제 검사(실행 확인) |
| DM-3 | 개인정보는 칸 단위 암호(`FieldCipher`) + 검색값(HMAC) | 저장소 전체 암호(물리 설계)만으로는 DB 계정 유출 · 백업 유출을 못 막음. 휴대폰 번호는 경우의 수가 1억 개라 단순 해시는 역산 가능 → 비밀 열쇠를 쓰는 HMAC 검색값으로 찾기 |
| DM-4 | 검색 · 조건에 쓰는 칸은 평문 유지 | `person_id` · `status` · `consent_type` 등을 암호로 바꾸면 `get_agreed_types` · 정리 작업을 SQL로 못 함. 식별 · 민감 값만 암호 |
| DM-5 | 목록 값(`scopes`, `verified_device_markers`, `enabled_items`)은 `JSON` 칸 | 클래스 설계 엔티티 밖 표 추가 금지 원칙. 목록 안 값으로 찾는 쿼리 없음. MariaDB `JSON`은 `JSON_VALID` 검사 자동 적용(실행 확인) |
| DM-6 | 동의 기록 · 권리 요청 · 문자 기록 · 감사 기록은 사람 표 FK 없음 | 사람 삭제(탈퇴 · 7일 미동의) 뒤에도 '누가 언제 동의 · 요청 · 처리했는지' 증빙이 남아야 함. FK를 걸면 삭제가 막히거나 증빙이 함께 지워짐 |
| DM-7 | 사람에 딸린 표(기기 · 번호 · 연결 · 공개 설정)는 `ON DELETE CASCADE` | `delete_person` 1번으로 그 사람의 번호 · 기기 · 연결이 한 트랜잭션에서 지워져 삭제 누락 0(NFR-C07) |
| DM-8 | 시각은 `DATETIME(6)` UTC 저장 | 서버 · 컨테이너 시간대와 무관. 화면 표시 · 기한 계산(10일 · 7일)은 응용 계층이 한국 시각으로 바꿈 |
| DM-9 | 같은 자녀 → 같은 부모님 '대기 중' 연결 요청 1건을 DB가 보장 | `pending_marker` 계산 칸(PENDING일 때만 1) + 고유 색인. 동시에 두 번 눌러도 2건 안 생김(실행 확인) |

## 1. 설계 원칙 적용

- 데이터 독립성: `member_db`는 회원 서비스만 읽고 씀. 코스 · 나들이 · AI 추천은 S-1 · S-3 동기 조회와 E-1 · E-2 사건으로만 받음  
- 엔티티 일치: 표 · 칸은 `member.puml`의 `<<dataclass>>` 엔티티 필드와 1:1. 엔티티에 없는 칸은 '기술 칸'으로 표시하고 사유를 적음  
- 표 추가 금지: 엔티티 표 13개 + 공통 규약 표 2개 외 표 없음(참조 · 이력 · 코드 표 만들지 않음)  
- 공통 표 모양: `outbox` · `processed_event`는 `common-base.puml`과 같은 칸. 실패 사유 칸 이름은 다른 서비스 다수와 맞춰 `last_error`  
- 비밀값: DB 접속 · 암호 열쇠 · 검색 열쇠는 환경변수로만 주입(`Settings.db_dsn` · `db_password` · `field_encryption_key` ·  
  `search_hash_key`), 이 문서에 값 적지 않음

## 2. 테이블 목록

| 번호 | 테이블 | 한글 이름 | 엔티티 | 행 수 감(시범 50쌍 → 3년차 약 5만 쌍) | 쓰는 어댑터 |
|-----|-------|---------|-------|----------------------------|-----------|
| 1 | `child` | 자녀 | Child | 부부당 1 ~ 3명 | MariaDbChildRepository |
| 2 | `couple` | 부부 | Couple | 부부당 1 | MariaDbCoupleRepository |
| 3 | `person` | 사람(부모님) | Person | 부부당 2 | MariaDbCoupleRepository |
| 4 | `device` | 기기 | Device | 사람당 1 ~ 2 | MariaDbDeviceRepository |
| 5 | `verification_code` | 확인번호 · 시작번호 | VerificationCode | 가입 · 재연결 때 몇 건 | MariaDbVerificationRepository |
| 6 | `child_link_key` | 자녀 링크 열쇠 | ChildLinkKey | 자녀당 몇 건(72시간) | MariaDbChildRepository |
| 7 | `child_connection` | 자녀 연결 요청 | ChildConnection | 자녀 × 부모님 | MariaDbChildRepository |
| 8 | `visibility_setting` | 자녀 공개 설정 | VisibilitySetting | 수락 연결당 1 | MariaDbChildRepository |
| 9 | `consent_terms` | 동의 판(약관) | ConsentTerms | 종류 4 × 판 수 | MariaDbConsentRepository |
| 10 | `consent_record` | 동의 기록 | ConsentRecord | 사람당 수 건(추가 전용) | MariaDbConsentRepository |
| 11 | `rights_request` | 권리 요청 | RightsRequest | 월 수 건 | MariaDbRightsRequestRepository |
| 12 | `audit_log` | 감사 기록 | AuditEntry | 계속 늘어남(추가 전용) | MariaDbAuditLogRepository |
| 13 | `sms_log` | 문자 발송 기록 | SmsLogEntry | 가입 · 마침 문자마다 | MariaDbSmsLogRepository |
| 14 | `outbox` | 아웃박스 | OutboxRecord(공통) | 사건 · 문자 작업마다 | MariaDbOutboxRepository |
| 15 | `processed_event` | 처리한 사건 | (ProcessedEventPort, 공통) | E-5 받을 때마다 | MariaDbProcessedEventRepository |

## 3. 엔티티 – 테이블 매핑표

### 3.1 저장 대상(13개 + 공통 2개)

| 엔티티(member.puml) | 테이블 | 필드 → 칸 변환 | 엔티티 밖 기술 칸 |
|-------------------|-------|--------------|---------------|
| Couple | `couple` | 9개 필드 1:1 | 없음 |
| Person | `person` | `phone_number` → `phone_enc` + `phone_hash`, `age_band` → `age_band_enc`, `walking_pace` → `walking_pace_enc`, 나머지 1:1 | 없음 |
| Device | `device` | 14개 필드 1:1 | 없음 |
| VerificationCode | `verification_code` | `phone_number` → `phone_enc` + `phone_hash`, 나머지 1:1 | 없음 |
| Child | `child` | `phone_number` → `phone_enc` + `phone_hash`, `name` → `name_enc`, 나머지 1:1 | 없음 |
| ChildLinkKey | `child_link_key` | `scopes` · `verified_device_markers`(list) → `JSON`, 나머지 1:1 | 없음 |
| ChildConnection | `child_connection` | `child_name` → `child_name_enc`, 나머지 1:1 | `pending_marker`(계산 칸, DM-9) |
| VisibilitySetting | `visibility_setting` | `enabled_items`(set) → `JSON` 배열 | 없음 |
| ConsentTerms | `consent_terms` | 5개 필드 1:1 | `effective_at`(종류별 '현재 판' 판단, 판 문자열 `2026.12-v1`은 정렬로 최신을 못 가림) |
| ConsentRecord | `consent_record` | `recorded_by` → `recorded_by_enc`, 나머지 1:1 | 없음 |
| RightsRequest | `rights_request` | 13개 필드 1:1(가린 번호만 저장, 원문 번호 없음) | 없음 |
| AuditEntry | `audit_log` | 6개 필드 1:1 | `audit_id`(엔티티에 번호 없음, 추가 전용 순번) |
| SmsLogEntry | `sms_log` | `phone_number` → `phone_enc` + `phone_hash`, 나머지 1:1 | 없음 |
| OutboxRecord(공통) | `outbox` | 8개 필드 1:1(`payload` → `JSON`) | `sent_at` · `last_error`(포트 계약 mark_sent · mark_failed의 '시각 · 사유 기록') |
| ProcessedEventPort(공통) | `processed_event` | `mark_processed(event_id, event_type)` | `processed_at`(보유 기간 정리용) |

### 3.2 저장하지 않는 dataclass(15개)

| dataclass | 저장하지 않는 사유 |
|-----------|-----------------|
| StartMessageState | `sms_log` + `person` 조회 결과 모양(list_start_message_states) |
| Day6NoticeTarget | `person` + `child` 조회 결과 모양(find_day6_notice_targets) |
| SmsMessage | 보낼 문자 한 통(메모리 값) |
| WalkingCondition | 두 분 정보로 계산한 값(S-1 응답 · E-1 실림) |
| LockPolicy | 설정 저장소 값으로 만든 정책 값 |
| ParentClaims · ChildLinkClaims · AdminClaims | 토큰 클레임(API Gateway가 검증, DB 저장 없음) |
| IssuedToken · TokenPair | 발급 응답 값. 갱신 토큰은 해시만 `device.refresh_token_hash`에 저장 |
| SmsSendResult · CleanupResult | 처리 결과 값 |
| ConfigSnapshot | 설정 저장소(External Configuration Store)에서 읽음 |
| MemberServices · Settings | 조립 · 환경변수 묶음 |

- 기기 폐기 목록(RevocationListPort)은 API Gateway 쪽 저장소라 `member_db` 표 없음

## 4. 테이블 상세

- 표기: PK = 기본 키, FK = 외래 키(서비스 안), UK = 고유 색인, IX = 일반 색인, 칸 형식은 스키마 스크립트가 기준  
- 공통: 모든 표 `ENGINE=InnoDB`, `utf8mb4_unicode_ci`, 번호 칸 `CHAR(36) ascii`, 시각 칸 `DATETIME(6)` UTC

### 4.1 child (자녀)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| child_id | CHAR(36) | N | PK, 자녀 번호 |
| phone_enc | VARBINARY(255) | N | 자녀 휴대폰 번호 암호문 |
| phone_hash | CHAR(64) | N | 번호 검색값(find_child_by_phone) |
| phone_consented_at | DATETIME(6) | N | 자녀 번호 수집 동의 시각 |
| parents_notified_at | DATETIME(6) | N | 부모님께 등록을 알린 시각 |
| name_enc | VARBINARY(255) | Y | 자녀 이름 암호문 |
| appellation | VARCHAR(10) | Y | 자녀 호칭 |

- 키: PK(child_id), UK(phone_hash)

### 4.2 couple (부부)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| couple_id | CHAR(36) | N | PK, 부부 번호(토큰 클레임 · S-1 · S-3 · E-2) |
| pseudonym_id | VARCHAR(64) | N | 가명 번호(AI 추천 · 코스 추천 사본 키) |
| nickname | VARCHAR(10) | N | 부부 닉네임(한글 기준 10자 이하, API 형식 검사) |
| region_code | VARCHAR(32) | Y | 추천 지역 코드(FL-1) |
| status | VARCHAR(20) | N | PROXY_REGISTERED · ACTIVE |
| profile_version | INT UNSIGNED | N | 프로필 판 번호(E-1 순서 판단), 기본 0 |
| consent_version | INT UNSIGNED | N | 동의 판 번호(E-1 · E-2), 기본 0 |
| registered_by_child_id | CHAR(36) | N | FK → child, 대리등록 자녀 |
| created_at | DATETIME(6) | N | 만든 시각 |

- 키: PK(couple_id), UK(pseudonym_id), IX(registered_by_child_id), FK(registered_by_child_id → child)

### 4.3 person (사람 · 부모님)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| person_id | CHAR(36) | N | PK, 사람 번호 |
| couple_id | CHAR(36) | Y | FK → couple. 두 분 정보 준비(prepare) 전에는 NULL |
| registered_by_child_id | CHAR(36) | N | FK → child |
| phone_enc | VARBINARY(255) | N | 휴대폰 번호 암호문 |
| phone_hash | CHAR(64) | N | 번호 검색값(가입 여부 · 시작번호 로그인) |
| appellation | VARCHAR(10) | N | 호칭(아버지 · 어머니 등) |
| age_band_enc | VARBINARY(255) | Y | 연령대 암호문 |
| walking_pace_enc | VARBINARY(255) | Y | 걸음 빠르기 암호문. 따로 된 칸 + 좁은 열람 권한(NFR-S06) |
| status | VARCHAR(30) | N | AWAITING_SMS_CONFIRM · SMS_CONFIRMED · PROXY_REGISTERED · CONSENTED |
| registered_at | DATETIME(6) | N | 대리등록 시각 |
| delete_scheduled_at | DATETIME(6) | Y | 미동의 삭제 예정 시각(등록 + 7일) |
| consented_at | DATETIME(6) | Y | 본인 동의 시각 |
| first_started_at | DATETIME(6) | Y | 첫 시작(핀 설정 완료) 시각 |
| day6_notice_sent_at | DATETIME(6) | Y | 6일째 자녀 안내 적재 시각(1번만) |

- 키: PK(person_id), UK(phone_hash), IX(couple_id), IX(registered_by_child_id),  
  IX(delete_scheduled_at, first_started_at)(6일째 안내 · 7일 정리), FK(couple_id → couple), FK(registered_by_child_id → child)  
- 한 번호 한 사람: `phone_hash` 고유 → 같은 번호 중복 대리등록을 DB가 막음(registration_status 판단과 이중 안전)  
- 정리 조회(find_day6_notice_targets · find_expired_pending_persons)는 `FOR UPDATE SKIP LOCKED`로 작업자 여러 개 허용

### 4.4 device (기기)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| device_id | CHAR(36) | N | PK, 기기 번호(토큰 클레임 · 폐기 목록) |
| person_id | CHAR(36) | N | FK → person(CASCADE) |
| platform | VARCHAR(10) | N | ANDROID · IOS |
| model | VARCHAR(64) | Y | 기기 모델 |
| app_version | VARCHAR(20) | Y | 앱 판 |
| push_token | VARCHAR(512) | N | 푸시 알림 주소(S-3 응답) |
| status | VARCHAR(20) | N | AWAITING_CONSENT · AWAITING_PIN · CONNECTED · DISCONNECTED |
| pin_hash | VARCHAR(255) | Y | 간편 핀 해시 |
| refresh_token_hash | VARCHAR(255) | Y | 갱신 토큰 해시 |
| consecutive_failures | INT UNSIGNED | N | 핀 연속 틀린 횟수 |
| total_failures | INT UNSIGNED | N | 핀 누적 틀린 횟수(10 · 15회 단계 잠김) |
| locked_until | DATETIME(6) | Y | 잠김 풀리는 시각 |
| connected_at | DATETIME(6) | N | 첫 연결 시각 |
| last_seen_at | DATETIME(6) | Y | 마지막 사용 시각 |

- 키: PK(device_id), IX(person_id, status)(list_connected_devices), FK(person_id → person, CASCADE)  
- push_token은 S-3에서 그대로 내줘야 하고 단독으로 사람을 가리키지 않아 평문(저장소 전체 암호로 보호)

### 4.5 verification_code (확인번호 · 시작번호)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| code_id | CHAR(36) | N | PK |
| purpose | VARCHAR(20) | N | SMS_CONFIRM · START_CODE · CHILD_DEVICE |
| phone_enc | VARBINARY(255) | N | 받는 번호 암호문 |
| phone_hash | CHAR(64) | N | 받는 번호 검색값 |
| person_id | CHAR(36) | Y | FK → person(CASCADE), 부모님 대상일 때 |
| child_id | CHAR(36) | Y | FK → child(CASCADE), 자녀 기기 재확인일 때 |
| code_hash | VARCHAR(255) | N | 번호 해시(원문 저장 금지) |
| issued_at · expires_at | DATETIME(6) | N | 발급 · 만료 시각(확인번호 10분, 시작번호 24시간 ~ 7일, 설정값) |
| failed_count | INT UNSIGNED | N | 틀린 횟수(확인번호 3회 · 시작번호 5회) |
| locked_until · used_at · revoked_at | DATETIME(6) | Y | 잠김 해제 · 사용 · 폐기 시각 |

- 키: PK(code_id), IX(phone_hash, purpose, issued_at)(find_latest_code · count_issued_on · revoke_active_codes),  
  IX(person_id), IX(child_id), IX(expires_at)(정리)

### 4.6 child_link_key (자녀 링크 열쇠)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| key_id | CHAR(36) | N | PK, 열쇠 번호(토큰 클레임 link_key_id) |
| child_id | CHAR(36) | N | FK → child(CASCADE) |
| key_hash | VARCHAR(255) | N | 열쇠 해시(원문 저장 금지) |
| scopes | JSON | N | 허용 범위 목록 |
| first_device_marker | VARCHAR(128) | Y | 처음 연 기기 표시값(X-Device-Marker 128자) |
| verified_device_markers | JSON | N | 재확인 마친 기기 표시값 목록 |
| expires_at | DATETIME(6) | N | 만료 시각(발급 + 72시간) |
| revoked_at | DATETIME(6) | Y | 폐기 시각 |

- 키: PK(key_id), IX(child_id, revoked_at)(revoke_link_keys), IX(expires_at)

### 4.7 child_connection (자녀 연결 요청)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| request_id | CHAR(36) | N | PK |
| child_id | CHAR(36) | N | FK → child(CASCADE) |
| parent_id | CHAR(36) | N | FK → person(CASCADE) |
| parent_appellation | VARCHAR(10) | N | 자녀가 부르는 부모님 호칭 |
| child_name_enc | VARBINARY(255) | N | 자녀 이름 암호문(API 20자) |
| child_appellation | VARCHAR(10) | N | 자녀 호칭 |
| status | VARCHAR(10) | N | PENDING · ACCEPTED · REJECTED |
| requested_at | DATETIME(6) | N | 요청 시각 |
| responded_at | DATETIME(6) | Y | 수락 · 거절 시각 |
| pending_marker | TINYINT 계산 칸 | Y | 기술 칸. PENDING이면 1, 아니면 NULL(PERSISTENT) |

- 키: PK(request_id), UK(child_id, parent_id, pending_marker)(DM-9), IX(parent_id, status)(list_pending_for_parent ·  
  list_accepted_connections), IX(child_id, status)(list_connections_by_child)

### 4.8 visibility_setting (자녀 공개 설정)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| parent_id | CHAR(36) | N | PK · FK → person(CASCADE) |
| child_id | CHAR(36) | N | PK · FK → child(CASCADE) |
| enabled_items | JSON | N | 켠 항목 배열(CHEER_RECEIVE · OUTING_FINISHED · REST_COUNT), 수락 직후 `[]`(FL-14) |
| updated_at | DATETIME(6) | N | 바꾼 시각 |

- 키: PK(parent_id, child_id), IX(child_id). save_visibility는 `INSERT ... ON DUPLICATE KEY UPDATE`

### 4.9 consent_terms (동의 판)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| consent_type | VARCHAR(20) | N | PK, PERSONAL_INFO · FITNESS_INFO · OPTIONAL · LOCATION |
| version | VARCHAR(20) | N | PK, 판(예: 2026.12-v1) |
| title | VARCHAR(100) | N | 제목 |
| summary | VARCHAR(1000) | N | 쉬운 말 요약 |
| document_url | VARCHAR(500) | Y | 전문 주소 |
| effective_at | DATETIME(6) | N | 기술 칸. 시행 시각 |

- 키: PK(consent_type, version), IX(consent_type, effective_at)  
- 현재 판 = 종류별 `effective_at <= 지금` 가운데 가장 늦은 행. 판 등록은 운영 배포 스크립트로(관리 API 없음, 가정 M-5)

### 4.10 consent_record (동의 기록, 추가 전용)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| record_id | CHAR(36) | N | PK |
| person_id | CHAR(36) | N | 사람 번호(FK 없음, DM-6) |
| kind | VARCHAR(30) | N | TERMS · CONNECTION_ACCEPTANCE · VISIBILITY |
| consent_type | VARCHAR(20) | Y | kind = TERMS일 때 |
| version | VARCHAR(20) | Y | kind = TERMS일 때 동의 판 |
| child_id | CHAR(36) | Y | 연결 수락 · 공개 동의일 때(FK 없음) |
| item | VARCHAR(20) | Y | kind = VISIBILITY일 때 항목 |
| status | VARCHAR(10) | N | AGREED · WITHDRAWN |
| recorded_at | DATETIME(6) | N | 기록 시각 |
| recorded_by_enc | VARBINARY(255) | N | 동의 · 철회 주체 암호문(본인 · 운영자 처리 구분, NFR-S05 동의 기록 암호) |

- 키: PK(record_id), IX(person_id, recorded_at)(list_person_records),  
  IX(person_id, consent_type, recorded_at)(get_agreed_types)  
- 수정 · 삭제 없음(추가 전용). 응용 DB 계정에 이 표 UPDATE · DELETE 권한을 주지 않는 것을 물리 설계에 권고

### 4.11 rights_request (권리 요청)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| request_id | VARCHAR(20) | N | PK, RR-YYYYMMDD-NNNN |
| person_id | CHAR(36) | N | 요청한 사람 번호(FK 없음, DM-6) |
| couple_id | CHAR(36) | Y | 부부 번호(FK 없음) |
| requester_appellation | VARCHAR(10) | N | 요청자 호칭 |
| requester_phone_masked | VARCHAR(13) | N | 가린 번호(010-****-1234), 원문 저장 없음 |
| request_type | VARCHAR(30) | N | RightsRequestType 9종 |
| memo | VARCHAR(200) | Y | 접수 메모 |
| status | VARCHAR(10) | N | RECEIVED · COMPLETED |
| received_at | DATETIME(6) | N | 접수 시각 |
| due_date | DATE | N | 처리 기한(접수 + 10일, NFR-C12) |
| resolved_at | DATETIME(6) | Y | 처리 시각 |
| resolver_id | VARCHAR(64) | Y | 처리 운영자 번호 |
| resolution_note | VARCHAR(500) | Y | 처리 내용 |

- 키: PK(request_id), IX(status, received_at)(list_by_status), IX(person_id)  
- next_request_id: 같은 날 접두어(`RR-YYYYMMDD-`) 범위를 PK로 잠그고 가장 큰 순번 + 1

### 4.12 audit_log (감사 기록, 추가 전용)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| audit_id | BIGINT UNSIGNED AUTO_INCREMENT | N | PK, 기술 칸(순번) |
| actor_id | VARCHAR(64) | N | 한 사람 번호(사람 · 운영자 · 작업 이름) |
| actor_role | VARCHAR(30) | N | 역할 |
| action | VARCHAR(50) | N | 한 일 |
| target_id | VARCHAR(64) | N | 대상 내부 번호(전화번호 원문 금지) |
| reason | VARCHAR(200) | Y | 사유(예: 7일 미동의) |
| occurred_at | DATETIME(6) | N | 일어난 시각 |

- 키: PK(audit_id), IX(target_id, occurred_at), IX(occurred_at)(보관 기간 정리)

### 4.13 sms_log (문자 발송 기록)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| log_id | CHAR(36) | N | PK |
| job_event_id | CHAR(36) | N | 문자 작업 사건 번호(`outbox.event_id`, FK 없음: 아웃박스 정리와 무관) |
| kind | VARCHAR(30) | N | SmsKind 9종 |
| person_id | CHAR(36) | Y | 받는 부모님 번호(FK 없음, 자녀 · 탈퇴 결과 문자는 사람 행이 없을 수 있음) |
| phone_enc | VARBINARY(255) | N | 받는 번호 암호문 |
| phone_hash | CHAR(64) | N | 받는 번호 검색값 |
| status | VARCHAR(15) | N | SENT · NOT_RECEIVED(PENDING은 '기록 없음'으로 표현) |
| attempted_at | DATETIME(6) | N | 시도 시각 |
| failure_reason | VARCHAR(200) | Y | 실패 사유 |

- 키: PK(log_id), IX(phone_hash, kind, attempted_at)(count_requested_on), IX(person_id, kind, attempted_at)  
  (list_start_message_states), IX(job_event_id), IX(attempted_at)(정리)

### 4.14 outbox (아웃박스, 공통)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| event_id | CHAR(36) | N | PK(append 중복이면 추가 안 함) |
| event_type | VARCHAR(100) | N | 사건 · 작업 종류 |
| schema_version | INT UNSIGNED | N | 실림 판, 기본 1 |
| occurred_at | DATETIME(6) | N | 적은 시각 |
| channel | VARCHAR(20) | N | member는 SERVICE_EVENT · DELIVERY_JOB만 씀 |
| payload | JSON | Y | 실림. 확인번호 · 시작번호 · 받는 번호는 값 단위 암호. 시작번호 문자는 보낸 뒤 NULL |
| status | VARCHAR(10) | N | PENDING · SENT · FAILED |
| attempt_count | INT UNSIGNED | N | 시도 횟수 |
| sent_at | DATETIME(6) | Y | 보낸 시각 |
| last_error | VARCHAR(500) | Y | 마지막 실패 사유 |

- 키: PK(event_id), IX(channel, status, occurred_at)(fetch_pending, `FOR UPDATE SKIP LOCKED`), IX(status, sent_at)(정리)

### 4.15 processed_event (처리한 사건, 공통)

| 칸 | 형식 | NULL | 설명 |
|----|-----|------|-----|
| event_id | CHAR(36) | N | PK, 받은 사건 번호(E-5 OutingFinished) |
| event_type | VARCHAR(100) | N | 사건 종류 |
| processed_at | DATETIME(6) | N | 기술 칸. 처리 시각, 기본 현재 시각 |

- 키: PK(event_id), IX(processed_at). mark_processed는 `INSERT IGNORE`(중복 키 오류를 밖으로 내지 않음)

## 5. 개인정보 칸 · 보유 기간 · 삭제 규칙

### 5.1 개인정보 칸 처리

| 칸 | 표 | 처리 | 근거 |
|----|---|-----|-----|
| 전화번호 | person · child · verification_code · sms_log | `phone_enc`(FieldCipher.encrypt) + `phone_hash`(search_hash, HMAC-SHA256) | NFR-S05 |
| 자녀 이름 | child · child_connection | `name_enc` · `child_name_enc` | NFR-S05 |
| 연령대 · 걸음 빠르기 | person | `age_band_enc` · `walking_pace_enc`(걸음 빠르기는 따로 된 칸, 운영 조회 계정 열 권한 제외 권고) | NFR-S05 · S06, NFR-C04(병명 · 통증 칸 없음) |
| 동의 주체 | consent_record | `recorded_by_enc` | NFR-S05(동의 기록 암호) |
| 권리 요청 번호 | rights_request | 가린 번호만(`requester_phone_masked`) | 원문 불필요 |
| 핀 · 갱신 토큰 · 확인번호 · 링크 열쇠 | device · verification_code · child_link_key | 해시만(`*_hash`) | NFR-S03 |
| 아웃박스 실림 | outbox | 번호 · 받는 번호 값 단위 암호, 시작번호는 보낸 뒤 실림 삭제 | 포트 계약(OutboxPort note) |
| 호칭 · 닉네임 · 지역 · push_token | person · couple · device | 평문(단독으로 사람을 못 가림, 문자 문구 · S-3에 바로 씀) | 저장소 전체 암호는 물리 설계 |

- 암호 열쇠 교체: `*_enc` 칸에 열쇠 판 머리말을 붙이는 방식은 FieldCipher 구현 몫(칸 형식 VARBINARY(255) 여유로 충분)  
- 검색값 열쇠(`search_hash_key`)를 바꾸면 `*_hash` 전체 재계산 필요 → 열쇠 교체 절차는 운영 설계에서 정함

### 5.2 보유 기간 · 삭제 규칙

| 표 | 보유 기간 | 삭제 방법 · 시점 | 근거 | 정리 포트 |
|----|---------|--------------|-----|---------|
| person | 미동의: 등록 + 7일(8일째 안), 동의 뒤: 탈퇴 · 삭제 처리 때까지 | PendingCleanupService · RightsRequestService → `delete_person`(행 삭제, 딸린 표 CASCADE) | NFR-C07, NFR-C12 | 있음 |
| couple | 두 분 모두 삭제될 때까지 | 마지막 사람 삭제와 같은 트랜잭션에서 삭제(가정 M-1) | NFR-C07(닉네임 포함) | 있음(delete_person 안) |
| device | 사람 삭제 때까지. '동의하지 않음'은 즉시 | `delete_device`, 사람 삭제 CASCADE | ConsentService DECLINE | 있음 |
| verification_code | 만료 · 사용 · 폐기 뒤 30일(가정 M-2) | 사람 · 자녀 삭제 CASCADE, 기간 정리 | NFR-C07 | RetentionPort(C-1 해소) |
| child | 대리등록 부모님 0명 + 수락 연결 0건이 된 뒤 삭제(가정 M-3) | 정리 작업이 조건 맞는 행 삭제 | NFR-C07 취지 | RetentionPort(C-1 해소) |
| child_link_key | 만료 · 폐기 뒤 30일(가정 M-2) | 자녀 삭제 CASCADE, 기간 정리 | Valet Key 72시간 | RetentionPort(C-1 해소) |
| child_connection · visibility_setting | 부모님 · 자녀 삭제 때까지 | CASCADE | FL-14 | 있음(CASCADE) |
| consent_terms | 계속 보관(판 이력) | 삭제 안 함 | 동의 증빙 대조 | 해당 없음 |
| consent_record | 사람 삭제 뒤에도 보관, 기간은 법률 확인(가정 M-4: 마지막 기록 뒤 3년) | 기간 지난 행 삭제 | NFR-C01 증빙 | RetentionPort(C-1 해소) |
| rights_request | 처리 완료 뒤 최소 2년(법률 확인) | 기간 지난 행 삭제 | NFR-S07 · C12 | RetentionPort(C-1 해소) |
| audit_log | 최소 2년(법률 확인) | 기간 지난 행 삭제(추가 전용, 수정 없음) | NFR-S07 | RetentionPort(C-1 해소) |
| sms_log | 90일(가정 M-2). 사람 삭제 때 그 person_id 행 함께 삭제 | delete_person 안에서 함께 삭제(가정 M-1), 기간 정리 | NFR-C07(번호 남김 0) | RetentionPort(C-1 해소) |
| outbox | SENT 7일, FAILED 경보 처리 뒤 30일(가정 M-2). 시작번호 실림은 보낸 즉시 NULL | mark_sent(clear_payload) · 기간 정리 | 포트 계약 | RetentionPort(C-1 해소) |
| processed_event | 30일(가정 M-2, 사건 재전달 기간보다 길게) | 기간 정리 | 멱등 소비 | RetentionPort(C-1 해소) |

- 정리 작업 연결(클로니 결정 E, C-1 해소): `PendingCleanupJob.run_retention_cleanup`(하루 1회) →  
  `RetentionCleanupService.purge(now)` → ConfigPort 보관 일수(`RetentionPolicy`: 확인번호 · 링크 열쇠 · 동의 기록 · 권리 요청 ·  
  감사 기록 · 문자 기록 · 아웃박스 SENT · FAILED · 처리한 사건) → `RetentionPort.purge_expired(now, policy)`  
  (어댑터 `MariaDbRetentionRepository`). common-base 표준 포트와 같은 모양, 표 추가 없음  
- 추가 전용 표(consent_record · audit_log)는 정리 작업만 기간 지난 행 DELETE(UPDATE 없음). 계정 권한 나눔은 C-3(물리 설계)  

## 6. 캐시 설계

- 공유 캐시 서버(Redis)는 MVP에 두지 않음(논리 아키텍처 '캐싱 전략', 인스턴스 3개 이상 · 메인 p95 위반 때 2단계 도입)  
- 회원 서비스는 프로세스 안 캐시만 씀. 인스턴스마다 따로 갖고, 바뀐 값은 유효 시간 안에 반영됨을 전제로 함

| 캐시 대상 | 키 | 유효 시간 | 무효화 · 낡음 대응 | 근거 |
|---------|----|---------|---------------|-----|
| 운영 설정값 스냅샷(문자 하루 한도 · 잠김 횟수 · 시간 · 임시 보관 7일 등) | `member:config:{설정 키 묶음}` | `config_cache_ttl_seconds`(설정값, 가정 60초) | 만료 뒤 다시 읽음. 저장소 실패면 마지막 값 | ConfigPort note, ConfigStoreReader |
| 동의 판 현재 목록(`consent_terms` 종류별 현재 판) | `member:consent-terms:current` | 10분(가정 M-6) | 판 등록은 배포와 함께 → 배포 때 프로세스 재시작으로 비움 | list_current_terms(조회 많고 변경 드묾) |

- 캐시하지 않는 것: 부부 걷기 조건(S-1) · 기기 알림 주소(S-3) · 잠김 계수 · 공개 설정. 동의 철회 · 기기 끊기가 바로 반영돼야  
  하므로(NFR-S08 1분, NFR-C07) DB에서 바로 읽음. S-1은 PK · 색인 조회 2 ~ 3번이라 제한 시간 1초 안  
- 2단계 Redis 도입 때: `docs/design/database/cache-db-design.md`의 Redis database 할당표를 따름.  
  회원 서비스 예약 번호 = **DB 1**(키 모양 `member:{entity}:{id}` 유지)

## 7. 포트 메서드 – 쿼리 – 색인 대응(주요)

| 포트 메서드 | 쿼리 모양 | 쓰는 색인 |
|-----------|---------|---------|
| CoupleRepositoryPort.find_registered_phones | `person WHERE phone_hash IN (...)` | uk_person_phone_hash |
| CoupleRepositoryPort.find_person_by_phone | `person WHERE phone_hash = ?` | uk_person_phone_hash |
| CoupleRepositoryPort.list_couple_persons | `person WHERE couple_id = ?` | idx_person_couple |
| CoupleRepositoryPort.find_day6_notice_targets | `person JOIN child WHERE first_started_at IS NULL AND day6_notice_sent_at IS NULL AND delete_scheduled_at 범위 FOR UPDATE SKIP LOCKED` | idx_person_pending |
| CoupleRepositoryPort.find_expired_pending_persons | `person WHERE delete_scheduled_at <= ? AND consented_at IS NULL FOR UPDATE SKIP LOCKED` | idx_person_pending |
| VerificationRepositoryPort.find_latest_code · count_issued_on | `verification_code WHERE phone_hash = ? AND purpose = ? ORDER BY issued_at DESC` | idx_code_phone_purpose |
| DeviceRepositoryPort.list_connected_devices | `device WHERE person_id IN (...) AND status = 'CONNECTED'` | idx_device_person_status |
| ChildRepositoryPort.find_open_connection | `child_connection WHERE child_id = ? AND parent_id = ? AND status = 'PENDING'` | uk_connection_open |
| ChildRepositoryPort.list_accepted_visibility | `visibility_setting JOIN child_connection(ACCEPTED) WHERE parent_id IN (...)` | PK, idx_connection_parent_status |
| ConsentRepositoryPort.get_agreed_types | 사람 · 종류별 최신 `consent_record`(TERMS)의 status가 AGREED | idx_consent_person_type |
| SmsLogRepositoryPort.count_requested_on | `sms_log WHERE phone_hash = ? AND kind = ? AND attempted_at 하루 범위` | idx_sms_phone_kind |
| SmsLogRepositoryPort.list_start_message_states | `person(registered_by_child_id = ?) LEFT JOIN 최신 sms_log(START_MESSAGE)` | idx_person_child, idx_sms_person_kind |
| OutboxPort.fetch_pending | `outbox WHERE channel = ? AND status = 'PENDING' ORDER BY occurred_at LIMIT ? FOR UPDATE SKIP LOCKED` | idx_outbox_pending |
| RightsRequestRepositoryPort.list_by_status | `rights_request WHERE status = ? ORDER BY received_at` | idx_rights_status |

- 모든 조인은 `member_db` 안 표끼리만. 다른 서비스 DB 조인 0

## 8. 검증 결과

| 검사 | 방법 | 결과 |
|-----|-----|-----|
| ERD 문법 | `.temp/check-member-erd.puml`로 복사 → `check-plantuml.sh` | 통과(Success), 임시 파일 삭제 |
| 스키마 실행 | 일회용 컨테이너 `npd-sqlcheck-member`(mariadb:11.4)에 `member-schema.md`의 sql 블록만 뽑아 실행 | 오류 0건, 표 15개 · FK 11개 · 칸 137개 · 색인 47개(PK 포함) 생성, 같은 스크립트 다시 실행해도 오류 0 |
| 제약 동작 | 같은 컨테이너에서 시험 입력 | 대기 중 연결 요청 중복 → 1062 거부, JSON 아닌 공개 설정 → 4025 거부, 없는 부부 상태 → CHECK 4025 거부, 사람 삭제 → 기기 · 연결 요청 CASCADE 삭제 확인 |
| 로컬 DB | `trekking-mariadb` 컨테이너 · 볼륨 | 손대지 않음 |
| 통합 재검사(2026-12-11, 클로니 결정 A ~ G 반영) | 일회용 `npd-sqlcheck-int`(mariadb:11.4) 한 대에 4개 서비스 sql 블록 차례 실행 · 두 번째 실행 | 1회차 · 2회차 모두 오류 0. 표 member 15 · course 21 · outing 20 · ai 12, UUID 칸 CHAR(36) 84개 모두 ascii, outbox 실패 사유 칸 4개 서비스 `last_error` |

## 9. 가정 · 확인 필요

### 9.1 가정(기본값 적용)

| 번호 | 가정 | 바뀌면 영향 |
|-----|-----|-----------|
| M-1 | `delete_person` 어댑터가 같은 트랜잭션에서 그 사람의 `sms_log` 행을 지우고, 부부의 마지막 사람이면 `couple` 행도 지움 | 포트 계약 문구('번호 · 연령대 · 걸음 빠르기 행 삭제') 해석. 다르면 NFR-C07 삭제 누락 위험 |
| M-2 | 확인번호 · 링크 열쇠 30일, 문자 기록 90일, 아웃박스 SENT 7일, 처리한 사건 30일 보관 | 정리 작업 설정값으로 조정, 표 구조 변화 없음 |
| M-3 | 자녀 행은 대리등록 부모님 0명 + 수락 연결 0건이 되면 삭제 대상 | 클래스 설계에 자녀 삭제 규칙 없음 |
| M-4 | 동의 기록은 사람 삭제 뒤 3년 보관(증빙) | 법률 확인 뒤 기간만 바꿈 |
| M-5 | 동의 판은 운영 배포 스크립트로 등록(관리 API 없음) | 관리 API가 생기면 캐시 무효화 방법 추가 |
| M-6 | 동의 판 캐시 10분 | 설정값으로 조정 |

### 9.2 확인 필요(다음 단계)

- C-1(해소, 클로니 결정 E 2026-12-11): 보유 기간 정리 9개 표(확인번호 · 링크 열쇠 · 자녀 · 동의 기록 · 권리 요청 · 감사 기록 ·  
  문자 기록 · 아웃박스 · 처리한 사건)를 표준 RetentionPort · RetentionCleanupService · `PendingCleanupJob.run_retention_cleanup`로  
  클래스 설계에 반영(5.2절)  
- C-2: 감사 기록 · 권리 요청 · 동의 기록 보관 기간(2년 이상 · 3년)은 법률 확인 뒤 확정(PRD NFR-S07 '가정, 법률 확인')  
- C-3: 운영 조회 계정의 `walking_pace_enc` 열 권한 제외, `consent_record` · `audit_log` UPDATE · DELETE 권한 제외는 물리 설계에서 확정

## 10. 로컬 초기화 SQL과 차이

- 대상: `infra/local/mariadb/init/02-member.sql`(초기 '간단 버전', 이번 작업에서 고치지 않음)

| 항목 | 로컬 초기화 SQL | 이 설계 |
|-----|--------------|-------|
| 표 | `member` 1개(사람 · 배우자를 한 표에) | 15개(부부 · 사람 · 자녀 · 기기 · 동의 등 분리) |
| 번호 | `BIGINT AUTO_INCREMENT` | UUID `CHAR(36)` |
| 부부 표현 | `partner_id` 자기 참조 FK | `couple` 표 + `person.couple_id` |
| 전화번호 | `phone VARCHAR(20)` 평문 · 고유 | `phone_enc` 암호문 + `phone_hash` 검색값 고유 |
| 체력 · 나이 | `walk_level` 평문, `birth_year` · `gender` | 걸음 빠르기 · 연령대 암호문, 태어난 해 · 성별 칸 없음(엔티티에 없음) |
| 이름 | `name` 평문(부모님 이름) | 부모님 이름 칸 없음(호칭만), 자녀 이름만 암호문 |
| 상태 | `ACTIVE/WITHDRAWN` | 가입 단계 상태 4종, 탈퇴는 행 삭제(증빙만 남김) |
| 샘플 데이터 | 7명 지어낸 값 | 넣지 않음 |

- 개발 단계에서 로컬 초기화 SQL을 `member-schema.md`의 sql 블록으로 바꾸는 작업 필요(담당: 개발 · DevOps)

# 코스 서비스(course) 데이터 설계서

## 데이터설계 요약

| 항목 | 내용 |
|------|------|
| 서비스 | 코스 서비스(course) — 공공 코스 정보 + 운영자 확인 값을 하나의 코스 모델로 묶음 |
| DBMS · DB | MariaDB 11.4, InnoDB, utf8mb4 / utf8mb4_unicode_ci, DB 이름 `course_db`(서비스 전용) |
| 테이블 수 | 21개(업무 19 + 공통 2: `outbox` · `processed_event`) |
| 엔티티 매핑 | 클래스 설계 저장 후보 35개(domain dataclass 33 + OutboxRecord · ConfigSnapshot) 대조, 누락 0 |
| | 표 21개로 저장 25개(값 객체 · 1:1 부품은 칼럼으로 포함), 저장 안 함 10개(사유 기록) |
| 번호(ID) | 엔티티 UUID → `CHAR(36) CHARACTER SET ascii`(4개 서비스 같은 형식, 클로니 결정 D), 가명 번호 `pseudonym_id` → `VARCHAR(64)`, 번호 없는 덧붙이기 기록은 `BIGINT` 대리 키 |
| 위치 | 공간 타입(POINT · LINESTRING) 쓰지 않음. 좌표 `DECIMAL(8,6)` · `DECIMAL(9,6)`, 경로 선은 인코딩 문자열 |
| 열거 값 | `VARCHAR` + `CHECK`(Python Enum 이름 그대로) |
| 서비스 내부 FK | 11개(코스 모델 · 통제 · 제보 · 사본 순위). 서비스 간 FK 0, 크로스 서비스 조인 0 |
| 캐시 | 공유 캐시 서버(Redis) MVP 미사용. 날씨 · 통제 마지막 성공값은 DB 표(Cache-Aside 저장소) + 프로세스 안 캐시 |
| | 2단계 Redis 도입 시 코스 서비스 예약 번호 DB 2(`cache-db-design.md`) |
| 추천 사본 규칙 | `recommendation_view`: `computed_at`이 늦은 쪽이 이김, `candidate_version`은 오래됨 판정 전용 |
| 보관 기간 정리 | 표준 RetentionPort · RetentionCleanupService · `ScheduledJobs.run_retention_cleanup`(3.6절) |
| 검증 | ERD PlantUML 검사 통과, DDL을 `mariadb:11.4` 일회용 컨테이너에서 2회 실행 오류 0(본문 '검증 결과') |
| 산출물 | `course.md`(이 문서), `course-erd.puml`, `course-schema.md`(실행 가능한 DDL) |

---

## 1. 설계 원칙 · 근거

- 근거 문서: `docs/design/class/course.puml`(엔티티 · 포트 계약), `docs/design/class/common-base.puml`(아웃박스 · 멱등),  
  `docs/design/logical-architecture.md`(데이터 소유 · 캐싱 전략), `docs/design/api/course-service-api.yaml`(칸 길이 · 형식),  
  `docs/plan/design/userstory.md`(UFR-CRSE-010 ~ 130, AFR-CRSE-010 ~ 030, AFR-COMM-010)  
- 데이터 독립성: `course_db`는 코스 서비스만 읽고 씀. 회원 값(`couple_id` · `pseudonym_id` · 걷기 조건)은 FK 없이 값만 보관하거나  
  S-1로 그때그때 조회(걷기 조건은 복제 안 함)  
- 클래스 설계 엔티티 밖 표 추가 없음(공통 `outbox` · `processed_event` 제외). 엔티티에 없는 칼럼은 아래 세 종류만 둠  
  - 감사 칼럼: `created_at` · `updated_at` · `saved_at` · `replaced_at`  
  - 목록 순서 칼럼: `checkpoint_order` · `license_order`(엔티티의 list 순서 보존)  
  - 저장 동작 칼럼: `outbox.sent_at` · `last_error`(common-base 계약 '보낸 시각 · 사유 기록', 4개 서비스 같은 이름),  
    `shelter_report_group.open_marker`(처리 전 묶음 1개 보장)  
- 시각은 모두 UTC `DATETIME(6)` 저장. 사건 봉투의 시간대 포함 ISO 8601 값은 어댑터가 UTC로 바꿔 저장  
- 업무 저장 + 아웃박스 적재 + 처리한 사건 표시는 한 트랜잭션(UnitOfWorkPort, 클로니 결정 ①)

### 1.1 위치(좌표 · 경로 선) 저장 방식 결정

| 대안 | 장점 | 단점 |
|------|------|------|
| A. 공간 타입(POINT · LINESTRING + SPATIAL INDEX) | 반경 · 교차 질의를 DB가 처리 | 서버 공간 질의가 없음. SRID 4326 위도 · 경도 축 순서 실수 위험, SPATIAL INDEX 칼럼 NOT NULL 제약, ORM 기본 타입 없어 별도 라이브러리 필요 |
| **B. 숫자 칼럼 + 인코딩 문자열(채택)** | 엔티티 모양(`GeoLocation` float, `route_polyline: str`) 그대로, 변환 0회, 묶음 발행 때 그대로 실음 | 반경 검색 필요 시 칼럼 추가 이전 작업 필요 |

- 채택 근거  
  - 코스 찾기는 지역 코드 기준(`find_region_courses`), 가까운 화장실은 휴대폰 안 계산(FL-8), 일몰 계산은 좌표 값만 필요  
    → 서버 쪽 공간 질의 0건  
  - 경로 선은 GPX 해석 결과를 인코딩 문자열로 받아 CDN 묶음에 싣는 용도. LINESTRING이면 읽고 쓸 때마다 변환  
  - 좌표 정밀도: `DECIMAL(8,6)` · `DECIMAL(9,6)` = 소수 6자리(약 0.1m), 범위 `CHECK`로 잘못된 값 차단  
- 바꿀 때: '내 주변 코스' 같은 반경 검색이 생기면 `POINT SRID 4326` 칼럼 추가 → 기존 값 채움 → SPATIAL INDEX 생성(엔티티 변경 없음)

---

## 2. 엔티티 – 테이블 매핑표

| # | 엔티티(클래스 설계) | 저장 위치 | 방식 · 사유 |
|---|-----------------|---------|-----------|
| 1 | Course | `course` | 1행 = 코스 1개 |
| 2 | GeoLocation | `course.start_lat/lng`, `shelter.lat/lng`, `course_checkpoint.lat/lng` | 값 객체 → 칼럼 2개 |
| 3 | MeasuredValue | `course.distance_km` + `distance_verification` | 값 객체 → 값 · 확인 상태 칼럼 |
| 4 | CourseSegment | `course_segment` | 코스 1 : N, PK(코스, 순서) |
| 5 | Checkpoint | `course_checkpoint` | 구간 1 : 0 ~ 2, 목록 순서 칼럼 추가 |
| 6 | Shelter | `shelter` | 코스 1 : N |
| 7 | AccessPath | `shelter.access_*` 5칼럼 | 쉼터 1 : 0..1 부품 → 칼럼, 전부 NULL 또는 필수값 모두 채움(`CHECK`) |
| 8 | CourseControl | `course.control_status` · `control_status_checked_at` · `control_status_changed_at` | 코스 1:1 → 칼럼, 출처 목록은 #9 |
| 9 | ControlSource | `control_source` | 코스 1 : N, PK(코스, 출처 종류) |
| 10 | ManualControlCheck | `manual_control_check` | 덧붙이기 기록, FK(코스, 출처 종류) → 출처 목록 밖 기록 차단 |
| 11 | SourceFetchResult | `source_fetch_result` | 출처당 1행 = 통제 마지막 성공값(Cache-Aside 저장소, 결정 ④) |
| 12 | LicenseInfo | `course_license`, `source_fetch_result.kogl_type` 등, `public_trail_info.kogl_type` 등 | 코스 목록은 표, 나머지는 1:1 칼럼 |
| 13 | PublicTrailInfo | `public_trail_info` | 등록 때 합칠 공공 코스 정보 |
| 14 | WeatherGrid | `weather_grid` | 지역당 1행(대표 격자) |
| 15 | WeatherSnapshot | `weather_snapshot` | 지역당 1행 덮어쓰기(날씨 격자 저장값, 결정 ④) |
| 16 | RecommendationView | `recommendation_view` | 가명 번호 · 지역당 1행(Materialized View) |
| 17 | RankedEntry | `recommendation_view_entry` | 사본 1 : N 순위 |
| 18 | SentenceComboKey | `reason_sentence` PK, `recommendation_view_entry.sentence_*` | 값 객체 → 복합 키 칼럼 |
| 19 | ReasonSentence | `reason_sentence` | 조합 키당 1행(Materialized View) |
| 20 | SavedCourse | `saved_course` | PK(부부, 코스) — 두 번 담기 = 1건 |
| 21 | PassInterest | `pass_interest` | PK(부부, 기능 코드) — 두 번 누름 = 1건 |
| 22 | ShelterReportGroup | `shelter_report_group` | 처리 전 묶음 1개 보장(생성 칼럼 고유 키) |
| 23 | DailyShelterCheck | `daily_shelter_check` | 작업 실행당 1행 |
| 24 | OperationLog | `operation_log` | 덧붙이기만 |
| 25 | OutboxRecord | `outbox` | common-base 표준 |
| 26 | RouteInfo | 저장 안 함 | GPX 해석 중간값. `merge_course_model`로 `course` 칼럼에 합쳐 저장 |
| 27 | Deficiency | 저장 안 함 | 등록 검사 응답값. 탈락 시도는 `operation_log.detail`에 기록 |
| 28 | SafetyPolicy | 저장 안 함 | 설정 저장소 값으로 만듦(ConfigPort) |
| 29 | WalkingCondition | 저장 안 함 | 회원 서비스 S-1 조회값, 코스 DB 복제 금지(개인정보 최소화) |
| 30 | WeatherObservation | 저장 안 함 | 기상청 응답 변환값 → WeatherSnapshot으로 판정 후 저장 |
| 31 | SentenceChoice | 저장 안 함 | 화면 카드 문장 선택 결과(측정 사건 실림으로만 나감) |
| 32 | DepartureDecision | 저장 안 함 | 출발 가능 판정 응답값(S-2) |
| 33 | CourseBundle | 저장 안 함(CDN) | 판 번호 파일은 객체 저장소 · CDN. DB에는 `course.bundle_version`만 |
| 34 | ConfigBundle | 저장 안 함(CDN) | 설정 판은 설정 저장소 판 번호, 파일은 CDN |
| 35 | ConfigSnapshot | 저장 안 함 | 설정 저장소 읽기값, 프로세스 안 캐시(4절) |

- 공통 표 `processed_event`는 ProcessedEventPort 계약의 저장소(엔티티 클래스 없음, 클로니 결정 ③)  
- 대조 결과: 저장 후보 35개 중 저장 25 · 저장 안 함 10, 누락 0

---

## 3. 테이블 정의

- 표기: PK = 기본 키, FK = 외래 키(course_db 안), UK = 고유 키, IDX = 일반 색인  
- 칼럼 형식 · 제약 전체는 `course-schema.md` DDL이 기준. 아래는 칼럼 · 키 · 색인 · 보유 기간 요약

### 3.1 코스 모델

#### weather_grid (지역 대표 날씨 격자)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| region_code | VARCHAR(32) PK | 추천 지역 코드(`^[A-Z0-9-]{2,32}$`) |
| grid_x · grid_y | SMALLINT | 기상청 격자 좌표 |
| candidate_version | INT UNSIGNED, 기본 0 | 지역 후보 판 번호. E-3 발행 때 행 잠금 + 1 |
| created_at · updated_at | DATETIME(6) | 감사 |
- 색인: PK  
- 보유: 지역 목록이 바뀔 때까지(운영 기준 정보)  
- 결정: 지역 후보 판 번호(`get/increment_region_candidate_version`)를 담을 엔티티가 없어, 지역당 1행인 이 표에 둠  
  (새 표 추가 금지 규칙). 행 잠금(`SELECT ... FOR UPDATE`) 뒤 + 1 → 같은 트랜잭션에서 E-3 아웃박스 적재  

#### course (코스)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| course_id | CHAR(36) PK | 코스 번호 |
| course_name · distinguishing_name | VARCHAR(50) · VARCHAR(30) NULL | 코스 이름 · 구별 이름 |
| region_code | VARCHAR(32) FK → weather_grid | 추천 지역 |
| status | VARCHAR(20) | `REGISTERED`(검사 통과분만 저장) |
| route_polyline | MEDIUMTEXT | 경로 선 인코딩 문자열(묶음 5MB 상한 안) |
| start_lat · start_lng | DECIMAL(8,6) · DECIMAL(9,6) | 출발점 |
| distance_km · distance_verification | DECIMAL(6,2) NULL · VARCHAR(20) | 거리와 확인 상태(확인이면 값 필수) |
| ascent_level · stair_level | VARCHAR(20) | 오르막 · 계단 정도(미확인 포함) |
| photo_keys | JSON | 코스 사진 키 목록 |
| control_status · control_status_checked_at · control_status_changed_at | VARCHAR(20) · DATETIME(6) | 통제 상태(CourseControl) |
| like_count | INT UNSIGNED | 이 길 좋았어요 수(E-6) |
| bundle_version | INT UNSIGNED | 현재 코스 묶음 판 |
| checked_by · checked_date · measured_season | VARCHAR(50) · DATE · VARCHAR(10) | 현장 확인한 사람 · 날짜 · 잰 계절 |
- 색인: PK, UK `uk_course_name_distinct(course_name, distinguishing_name)`,  
  IDX `idx_course_region_status(region_code, status)`  
- 보유: 운영 중 계속(코스 삭제 기능 없음, 상태 값으로 관리)  

#### course_segment (쉴곳 사이 구간)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| course_id · segment_order | CHAR(36) · SMALLINT PK, FK → course | 코스 · 구간 순서 |
| from_point_ref · to_point_ref | VARCHAR(40) | START · END 또는 쉼터 `client_ref` |
| standard_minutes | SMALLINT NULL | 표준 이동시간(분). 40분 초과 차단은 등록 규칙(NFR-D03) |
| measured_by · measured_date | VARCHAR(50) · DATE NULL | 잰 사람 · 날짜 |
- 색인: PK. 보유: 코스와 같음(코스 삭제 시 함께 삭제)  

#### course_checkpoint (구간 안 중간 지점)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| course_id · segment_order · checkpoint_order | PK, FK → course_segment | 구간당 1 ~ 2개 |
| name · cumulative_standard_minutes | VARCHAR(40) · SMALLINT | 이름 · 누적 표준시간 |
| lat · lng | DECIMAL | 위치 |
- 색인: PK. 보유: 구간과 같음  

#### shelter (쉼터 · 화장실)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| shelter_id | CHAR(36) PK | 쉼터 번호 |
| course_id | CHAR(36) FK → course | 코스 |
| client_ref | VARCHAR(40) | 등록 요청 안 참조 이름 |
| shelter_type · name · shelter_order | VARCHAR · VARCHAR(40) · SMALLINT | 종류 · 고유 이름 · 순서 |
| lat · lng · is_off_course | DECIMAL · TINYINT(1) | 위치 · 코스 밖 여부 |
| access_walk_minutes · access_distance_m · access_description · access_measured_by · access_measured_date | NULL 허용 | 접근로(AccessPath) |
| availability · check_status · last_checked_date | VARCHAR · VARCHAR · DATE NULL | 이용 상태 · 확인 상태 · 마지막 확인 날짜 |
| photo_keys · checked_by | JSON · VARCHAR(50) NULL | 사진 · 확인한 사람 |
- 색인: PK, UK `uk_shelter_course_ref(course_id, client_ref)`, IDX `idx_shelter_course_order`,  
  `idx_shelter_last_checked(last_checked_date)`(기한 점검 · 3개월 비율), `idx_shelter_check_status`(다시 확인 중 목록)  
- 보유: 코스와 같음  

#### course_license (코스 이용 조건)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| course_id · license_order | PK, FK → course | 목록 순서 |
| kogl_type · agency_name · dataset_name · is_modified | TINYINT(1 ~ 4) · VARCHAR · VARCHAR NULL · TINYINT(1) | 공공누리 유형 · 기관 · 데이터 · 가공 여부 |
- 색인: PK. 보유: 코스와 같음(NFR-D01 출처 표시 100%)  

### 3.2 통제 · 공공 정보 · 날씨

#### control_source (코스별 통제 출처)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| course_id · source_type | PK, FK → course | 산불 입산통제 · 국립공원 탐방로 · 지자체 둘레길 |
| agency_name · source_ref · official_site_url | VARCHAR | 기관 · 출처 쪽 코드 · 공식 사이트 |
| check_method | VARCHAR(10) | AUTO · MANUAL |
| is_controlled · last_success_at | TINYINT(1) NULL · DATETIME(6) NULL | 출처별 마지막 성공값 |
- 색인: PK, IDX `idx_control_source_type(source_type, check_method)`(정기 갱신 때 출처 종류별 일괄 반영)  
- 보유: 코스와 같음  

#### manual_control_check (수기 통제 확인 기록)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| check_id | BIGINT PK(자동 증가) | 대리 키(엔티티 번호 없음) |
| course_id · source_type | FK → control_source | 출처 목록 안만 기록 가능 |
| is_controlled · checked_at · official_notice_url · operator_id | | 확인 결과 · 시각 · 공지 주소 · 운영자 |
- 색인: PK, IDX `idx_manual_check_source(course_id, source_type, checked_at)`, `idx_manual_check_created`(보유 기간 정리)  
- 보유: 2년(조작 기록과 같은 기준, NFR-S07 준용 가정)  

#### source_fetch_result (출처 마지막 성공값)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| source_type | VARCHAR(30) PK | 출처 종류 |
| agency_name · kogl_type · dataset_name · is_modified | | 이용 조건(NFR-D06 기록 100%) |
| controlled_refs | JSON | 통제 중 구역 · 탐방로 코드 목록 |
| fetched_at | DATETIME(6) | 마지막 성공 시각 |
- 색인: PK. 보유: 출처당 1행 덮어쓰기(성공 때만 갱신, 실패 때 직전 값 유지)  

#### public_trail_info (공공 코스 정보)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| trail_ref | VARCHAR(100) PK | 공공 데이터 쪽 길 코드 |
| trail_name · region_code | VARCHAR | 이름 · 지역 |
| kogl_type · agency_name · dataset_name · is_modified | | 이용 조건 |
- 색인: PK, IDX `idx_public_trail_region(region_code)`(`find_public_trail_infos`)  
- 보유: 정기 갱신 때 덮어쓰기  

#### weather_snapshot (지역 날씨 저장값)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| region_code | VARCHAR(32) PK, FK → weather_grid | 지역 |
| weather_band · season · has_severe_warning · warning_types | VARCHAR · VARCHAR · TINYINT(1) · JSON | 날씨 구간 · 계절 · 특보 |
| base_time · saved_at | DATETIME(6) | 발표 기준 시각 · 저장 시각 |
- 색인: PK. 보유: 지역당 1행 덮어쓰기. 유효 시간(3시간) 판단은 읽는 쪽 규칙(`weather_rules`)  

### 3.3 추천 사본(Materialized View)

#### recommendation_view (AI 추천 결과 사본)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| pseudonym_id · region_code | VARCHAR(64) · VARCHAR(32) PK | 가명 번호 · 지역(부부 번호 없음) |
| computed_at | DATETIME(6) | **새것 판정 키**: 더 늦은 값만 교체 |
| candidate_version | INT UNSIGNED | **오래됨 판정 전용**: `weather_grid.candidate_version`보다 낮으면 규칙 순서 폴백 |
| weight_version | VARCHAR(32) | 가중치 판 |
| replaced_at | DATETIME(6) | 감사 |
- 색인: PK(메인 조회 1건 읽기 · E-8 가명 번호 앞부분 삭제), IDX `idx_view_region_candidate(region_code, candidate_version)`  
  (지역별 오래된 사본 수 점검), `idx_view_computed_at`(오래됨 기준 밖 사본 점검 · 정리)  
- 보유: E-2(동의 철회 · 탈퇴) · E-8 수신 즉시 삭제. 그 밖에는 다음 계산 결과로 교체  

#### recommendation_view_entry (사본 순위)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| pseudonym_id · region_code · rank_no | PK, FK → recommendation_view(ON DELETE CASCADE) | 순위 |
| course_id | CHAR(36) | 코스 번호(사본이라 FK 없음, 읽을 때 안전 필터 재적용) |
| score | DOUBLE | 규칙 점수 |
| sentence_weather_band · sentence_stage · sentence_season | | 문장 조합 키(course_id와 합쳐 `reason_sentence` 키) |
| sentence_type | VARCHAR(30) | AI · TEMPLATE · COMPARISON_TEMPLATE |
- 색인: PK, UK `uk_view_entry_course(pseudonym_id, region_code, course_id)`. 보유: 사본 머리와 같음(함께 삭제)  

#### reason_sentence (이유 문장 사본)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| course_id · weather_band · stage · season | PK | SentenceComboKey |
| sentence · sentence_type · template_reason | VARCHAR(500) NULL · VARCHAR · VARCHAR NULL | 문장 · 종류 · 틀 대체 까닭(TemplateReason 9값 CHECK, RAG 2종 NO_EVIDENCE · CITATION_FAILED 포함) |
| generated_at | DATETIME(6) | 더 늦은 값만 덮어씀(E-9) |
- 색인: PK(`find_sentences`는 PK 다건 조회). 보유: 조합 키당 1행, 개인정보 없음  

#### 사본 규칙을 키로 드러내는 방법(클로니 결정 ⑤)

- 한 사본 = 한 행: PK(`pseudonym_id`, `region_code`) → 같은 부부 · 지역 사본이 둘 생길 수 없음  
- 늦은 계산이 이김: E-7 반영 트랜잭션 순서(사건 순서 보장 없음 · 중복 전달 전제)  
  1. `processed_event`에 `event_id` 있으면 끝  
  2. `SELECT computed_at FROM recommendation_view WHERE pseudonym_id=? AND region_code=? FOR UPDATE`  
  3. 행이 없거나 `들어온 computed_at > 저장된 computed_at`(같으면 기존 유지)일 때만 머리 교체 + 순위 전부 삭제 후 다시 적재  
  4. `processed_event` 추가(옛 사건이어도 추가) → 커밋  
- 행이 없을 때 동시 첫 적재는 PK 중복 오류 1건 → 그 사건만 재시도(다음 시도에서 3번 비교)  
- 순위 없이 머리만 고치는 단건 갱신이 필요하면 아래 한 문장으로도 같은 규칙 유지(`computed_at`을 마지막에 갱신)  
  `INSERT ... ON DUPLICATE KEY UPDATE`  
  `candidate_version = IF(VALUES(computed_at) > computed_at, VALUES(candidate_version), candidate_version), ...,`  
  `computed_at = GREATEST(computed_at, VALUES(computed_at))`  
- 오래됨 판정(메인 조회, `find_view_fallback`): `candidate_version < weather_grid.candidate_version`(후보 판 낮음) 또는  
  `computed_at`이 오래됨 기준(설정값 A-12) 밖 → 규칙 순서. `candidate_version`은 교체 여부 비교에 쓰지 않음  

### 3.4 부부 · 제보 · 운영

#### saved_course (담은 코스)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| couple_id · course_id | PK, course_id FK → course | 부부 번호(FK 없음) · 코스 |
| planned_date · saved_at | DATE NULL · DATETIME(6) | 갈 날짜 · 담은 시각 |
- 색인: PK(`find_by_couple`, `delete_by_couple`은 PK 앞부분), IDX `idx_saved_course_course`(통제 바뀐 코스의 알림 대상)  
- 보유: E-2 수신 때 부부 단위 삭제. 지난 날짜 건은 화면에서 '지난 날짜'로 보이고 다시 담거나 E-2까지 유지  

#### pass_interest (이용권 관심)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| couple_id · feature_code | PK | 부부 · 기능 코드(`^[A-Z][A-Z0-9_]{1,49}$`) |
| recorded_at | DATETIME(6) | 처음 누른 시각 |
- 색인: PK, IDX `idx_pass_interest_feature`(기능별 관심 수 집계)  
- 보유: 탈퇴 · 삭제(E-2 `WITHDRAWAL` · `DELETION`) 때 삭제, 그 밖의 동의 철회는 유지(클래스 설계 가정)  

#### shelter_report_group (쉼터 제보 묶음)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| report_group_id | CHAR(36) PK | 묶음 번호 |
| shelter_id | FK → shelter | 쉼터 |
| report_type · report_count | VARCHAR(10) · INT | LOCKED · GONE, 횟수 |
| first_reported_at · last_reported_at | DATETIME(6) | 첫 · 마지막 제보 |
| resolved_by · resolved_at | NULL 허용(둘 다 NULL 또는 둘 다 값) | 처리한 운영자 · 시각 |
| open_marker | 생성 칼럼(STORED) | 처리 전 1, 처리 후 NULL |
- 색인: PK, UK `uk_report_open(shelter_id, report_type, open_marker)` → 같은 쉼터 · 같은 종류 처리 전 묶음은 1개  
  (처리 후 NULL은 여러 개 허용), IDX `idx_report_pending(resolved_at, last_reported_at)`(`find_pending_groups`)  
- 제보 번호 멱등: 휴대폰 재전송의 `report_id`는 `processed_event`(`event_type='ShelterReportReceived'`)에 같은 트랜잭션으로  
  기록해 중복 반영 차단(엔티티에 제보 번호 칸이 없어 공통 멱등 표 사용, 가정)  
- 보유: 처리 후 1년 뒤 삭제(가정, 부부 번호를 남기지 않아 개인정보 없음)  

#### daily_shelter_check (일일 쉼터 점검)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| run_id | VARCHAR(64) PK | 작업 실행 번호(재실행 멱등) |
| checked_on · recent_check_ratio · overdue_shelter_ids | DATE · DECIMAL(5,4) · JSON | 점검 날짜 · 3개월 안 비율 · 기한 지난 쉼터 |
- 색인: PK, IDX `idx_daily_check_latest(checked_on, created_at)`(`find_latest_daily_check`)  
- 보유: 2년(NFR-D02 추세 확인용, 가정)  

#### operation_log (운영자 조작 기록)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| log_id | BIGINT PK(자동 증가) | 대리 키 |
| operator_id · action · target_id · detail · occurred_at | VARCHAR · VARCHAR · VARCHAR · JSON · DATETIME(6) | 누가 · 무엇을 · 대상 · 내용 · 언제 |
- 색인: PK, IDX `idx_oplog_target`, `idx_oplog_operator`, `idx_oplog_occurred`(기간 조회 · 정리)  
- 보유: 2년 이상(NFR-S07, AFR-COMM-010). 수정 · 삭제 없음 — 앱 DB 계정에 UPDATE · DELETE 권한 주지 않음(물리 설계)  

### 3.5 사건 신뢰성(common-base 공통)

#### outbox (아웃박스)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| event_id | CHAR(36) PK | 사건 번호(중복 적재 무시) |
| event_type · schema_version · occurred_at | | 봉투 필드 |
| channel | VARCHAR(20) | SERVICE_EVENT(E-3 · E-4 · 측정) · INNER_EVENT(CourseChanged · ConfigChanged). DELIVERY_JOB 안 씀 |
| payload | JSON NULL | 실림 내용 |
| status · attempt_count · sent_at · last_error | | 보냄 상태 · 시도 횟수 · 보낸 시각 · 마지막 실패 사유 |
- 색인: PK, IDX `idx_outbox_pending(channel, status, occurred_at)` — `FOR UPDATE SKIP LOCKED`로 작업자 여러 개,  
  `idx_outbox_cleanup(status, sent_at)`  
- 보유: SENT 7일 뒤 삭제, FAILED는 운영자 처리(재시도 · 폐기) 뒤 7일(가정)  

#### processed_event (처리한 사건 번호)
| 칼럼 | 형식 | 설명 |
|------|------|------|
| event_id | CHAR(36) PK | 받은 사건 번호(E-2 · E-6 · E-7 · E-8 · E-9) · 쉼터 제보 번호 |
| event_type · processed_at | VARCHAR(100) · DATETIME(6) | 종류 · 처리 시각 |
- 색인: PK, IDX `idx_processed_at`(정리). 추가는 `INSERT IGNORE`(중복 무시)  
- 보유: 30일(가정 — 브로커 재전달 · 휴대폰 재전송 기간보다 길게. 물리 설계에서 브로커 보존 기간과 맞춤)  

### 3.6 보관 기간 정리(RetentionPort, 클로니 결정 E)

| 표 | 보관 기간(RetentionPolicy 필드) | 기준 칸 |
|------|------|------|
| shelter_report_group(처리된 것) | 처리 후 1년(`shelter_report_days`) | resolved_at |
| daily_shelter_check | 2년(`daily_check_days`) | checked_on |
| manual_control_check | 2년(`manual_check_days`) | created_at(`idx_manual_check_created`) |
| operation_log | 2년 이상(`operation_log_days`, 법률 확인) | occurred_at(`idx_oplog_occurred`) |
| outbox | SENT 7일 · FAILED 처리 뒤 7일(`outbox_sent_days` · `outbox_failed_days`) | sent_at · created_at(`idx_outbox_cleanup`) |
| processed_event | 30일(`processed_event_days`) | processed_at(`idx_processed_at`) |

- 흐름: `ScheduledJobs.run_retention_cleanup`(매일 밤) → `RetentionCleanupService.purge(now)` → ConfigPort 보관 일수 →  
  `RetentionPort.purge_expired(now, policy)`(어댑터 `MariaDbRetentionRepository`) → 표별 삭제 건수  
- operation_log는 추가 전용: 정리 작업만 기간 지난 행 DELETE(UPDATE 없음). 앱 계정 권한 나눔은 물리 설계  
- 대상 아님: 코스 모델 표(상태 값 관리), 사본 표(E-2 · E-8 수신 때 삭제 · 교체), 기준 정보 표(덮어쓰기)  

---

## 4. 캐시 설계

### 4.1 MVP(공유 캐시 서버 없음)

| 대상 | 저장소 | 키 | 유효 시간 · 갱신 | 낡음 대응 |
|------|-------|----|--------------|---------|
| 지역 날씨(WeatherSnapshot) | DB `weather_snapshot`(Cache-Aside 저장소) | `region_code` | 정기 갱신 작업 덮어쓰기, 유효 3시간(설정값) | 없거나 지났으면 기상청 호출(남은 마감 · 재시도 0), 실패면 날씨 빼고 추천 |
| 지역 날씨 프로세스 안 캐시 | `MariaDbWeatherGridRepository.local_cache` | `region_code` | `local_ttl_seconds`(권고 300초, 가정) | `save_weather` 때 같은 프로세스 값 갱신 |
| 통제 마지막 성공값 | DB `source_fetch_result` · `control_source.last_success_at` | `source_type` · (코스, 출처) | 정기 갱신 성공 때만 덮어쓰기 | 3일 넘은 지역 통제 의심 길 추천 제외(NFR-D04) |
| 추천 순위 · 이유 문장 | DB `recommendation_view*` · `reason_sentence` | 3.3절 PK | 사건 수신 때 교체 | 오래됨이면 규칙 순서, 문장 없으면 문장 틀 |
| 설정값(ConfigSnapshot) | `ConfigStoreReader` 프로세스 안 | 요청 키 묶음 | `config_cache_ttl_seconds`(환경변수) | 못 읽으면 마지막 값 |

- 프로세스 안 캐시는 인스턴스마다 따로 있어, 인스턴스 사이 차이는 유효 시간(최대 수 분)만큼 허용  
- AI 응답 캐시 없음: 코스 서비스는 LLM · AI 서비스를 부르지 않음(메인 AI 호출 0회). AI 데이터 저장소(벡터 DB ·  
  프롬프트 저장소)는 AI 추천 서비스 소관  

### 4.2 2단계(Redis 도입 시)

- 도입 신호: 인스턴스 3개 이상 · 메인 p95 2초 위반(논리 아키텍처 캐싱 전략)  
- 코스 서비스 예약 번호: Redis DB 2(`docs/design/database/cache-db-design.md` 할당표 기준)  
- 키 패턴(`cache-db-design.md` 4.3절과 같음): `course:weather:{region_code}`(날씨 유효 시간),  
  `course:recommendation:{pseudonym_id}:{region_code}`(오래됨 기준), `course:departure:{course_id}`(60초, 가정).  
  DB 표는 원본 저장소로 유지(Cache-Aside 앞단만 Redis로 이동)  
- 설정: 환경변수 `REDIS_HOST` · `REDIS_PORT` · `REDIS_DATABASE`(=2), 비밀번호는 환경변수 이름만(`REDIS_PASSWORD`)  

---

## 5. 접속 · 보안

- 접속 정보: 환경변수 `DB_DSN` · `DB_PASSWORD`(Settings `db_dsn` · `db_password`, `app/infrastructure/settings.py`에서만 로딩)  
- 서비스 계정은 `course_db`에만 권한. 같은 DB 서버를 써도 다른 서비스 DB 권한 없음(물리 설계에서 계정 분리)  
- 개인정보 최소화: 부부 번호 · 가명 번호만 보관, 이름 · 연락처 · 체력 · 위치 기록 없음. 제보는 부부 번호도 남기지 않음  

---

## 6. 검증 결과

| 검사 | 명령 · 방법 | 결과 |
|------|-----------|------|
| ERD 문법 | `check-plantuml.sh .temp/check-course-erd.puml` | 1차 실패(note 안 `UNIQUE(` 매크로 충돌) → 문구 수정 후 통과 |
| DDL 실행 | `docker run -d --rm --name npd-sqlcheck-course -e MARIADB_ROOT_PASSWORD=check mariadb:11.4` 후 sql 블록을 `docker exec -i npd-sqlcheck-course mariadb -uroot -pcheck < .temp/course-schema.sql` | 1회차 · 2회차(다시 실행) 모두 종료 코드 0, 오류 0. 서버 11.4.14, 표 21 · FK 11 확인 |
| 동작 확인 | 같은 컨테이너에서 시험 SQL 실행 | 처리 전 제보 묶음 중복 → 1062 차단, 처리 후 새 묶음 허용 / 옛 `computed_at` 사건이 사본을 덮지 않음 / E-8 삭제 때 순위 함께 삭제 / 접근로 일부만 채움 → `CHECK` 차단 / `FOR UPDATE SKIP LOCKED` 문법 통과 |
| 통합 재검사(2026-12-11, 클로니 결정 A ~ G 반영) | 일회용 `npd-sqlcheck-int`(mariadb:11.4) 한 대에 4개 서비스 sql 블록 차례 실행 · 두 번째 실행 | 1회차 · 2회차 모두 오류 0. 표 member 15 · course 21 · outing 20 · ai 12, UUID 칸 CHAR(36) 84개 모두 ascii, outbox 실패 사유 칸 4개 서비스 `last_error` |
| 통합 제약 시험 | 사본 이유 문장 NO_EVIDENCE 삽입 · 모르는 틀 사유 삽입 | 정상 1건 저장, 모르는 사유 `ck_sentence_reason` 거부. ERD 재검사 통과 |

- 검증 뒤 `docker stop npd-sqlcheck-course`로 정리. 로컬 `trekking-mariadb` 컨테이너 · 볼륨은 건드리지 않음  

---

## 7. 결정 · 가정 모음

| 번호 | 내용 | 구분 |
|-----|------|------|
| CD-1 | 좌표 · 경로 선은 공간 타입 대신 DECIMAL · 인코딩 문자열(1.1절) | 결정 |
| CD-2 | 지역 후보 판 번호를 `weather_grid.candidate_version`에 둠(담을 엔티티 없음). 지역 표를 따로 두려면 클래스 설계에 엔티티 추가 필요 | 클로니 결정(받아들임, 2026-12-11). 개발 단계에서 재검토 |
| CD-8 | 코스 ↔ RAG 소개글 연결: 코스 엔티티에 공공 원천 ID(두루누비 코스 번호 등)가 없어 E-3에 `source_ref`를 싣지 않음. `public_trail_info.trail_ref`는 코스와 연결 칸이 없음. AI 추천 RAG 원본 목록 `sources.yaml` 매핑으로 둠 | 클로니 결정 C(기록만) |
| CD-9 | 이유 문장 사본 `template_reason`은 TemplateReason 9값만 허용(CHECK `ck_sentence_reason`, E-9와 같은 값) | 클로니 결정 B |
| CD-3 | `course.region_code` → `weather_grid` FK: 코스 등록 전 지역 격자 행이 있어야 함(지역 목록은 운영 기준 정보로 미리 적재) | 결정 |
| CD-4 | 사본 표(`recommendation_view_entry` · `reason_sentence`)의 `course_id`는 FK 없음: 사건 순서 · 재처리와 무관하게 적재되게 함 | 결정 |
| CD-5 | 쉼터 제보 번호 멱등은 `processed_event` 재사용 | 가정 |
| CD-6 | 보유 기간: 제보 처리 후 1년, 일일 점검 2년, 수기 통제 확인 2년, 아웃박스 SENT 7일, 처리한 사건 30일 | 가정 |
| CD-7 | 이유 문장 길이 500자, 운영자 · 가명 번호 64자, 사람 이름 칸 50자 | 가정(API yaml에 상한 없음) |

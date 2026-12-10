# AI 추천 서비스(ai-recommend) 데이터 설계서

## 데이터설계 요약

| 항목 | 내용 |
|------|------|
| DBMS | MariaDB 11.4(InnoDB, utf8mb4 / utf8mb4_unicode_ci), 로컬 `infra/local/mariadb`와 같은 판 |
| DB | `ai_recommend_db`(서비스 전용, 다른 서비스 DB와 FK · 조인 0건) |
| 테이블 수 | 12개 = 업무 10개 + 공통 2개(`outbox` · `processed_event`) |
| 서비스 안 FK | 4개(부부 입력 → 걷기 이력 · 결과 · 비교 묶음, 결과 → 순위 줄), 모두 `ON DELETE CASCADE` |
| 재계산 멱등 키 | `recommendation_result`의 UK `uk_recommendation_result_input`(가명 번호 · 지역 · 입력 판 4종) |
| 이유 문장 키 | `reason_sentence` PK = 조합 키(코스 · 날씨 구간 · 단계 · 계절), 부부 정보 없음. 색인 세대 · 지시문 판은 키에 넣지 않음 |
| RAG 근거 추적 | `reason_sentence` 근거 칸 6개(청크 ID · 인용문 · 출처 · 근거 지문 · 색인 세대 · 지시문 판), 틀 사유 NO_EVIDENCE · CITATION_FAILED |
| 개인정보 | 부부 가명 번호(`pseudonym_id`)만 보관. 이름 · 전화번호 · 위치 없음 |
| 캐시 | MVP는 Redis 없음. 이유 문장 표 · 결과 표가 AI 응답 재사용 저장소 역할(Redis DB 4는 2단계 예약) |
| AI 데이터 저장소 | 벡터 DB: Chroma 영구 저장(rag-index 볼륨, MariaDB 밖, 7.1) · 프롬프트: 코드 판 + 설정 저장소 · 응답 캐시: `reason_sentence` |
| UUID 형식 | 코스 · 나들이 · 사건 번호 `CHAR(36) CHARACTER SET ascii`(4개 서비스 같은 형식, 클로니 결정 D) |
| 검증 | ERD PlantUML 검사 통과, MariaDB 11.4 일회용 컨테이너에서 DDL 실행 오류 0 · 제약 시험 통과(10절, RAG 반영 재검사 포함) |

- 산출물: 이 문서, ERD [ai-recommend-erd.puml](./ai-recommend-erd.puml),  
  스키마 [ai-recommend-schema.md](./ai-recommend-schema.md), 캐시 [cache-db-design.md](./cache-db-design.md)

---

## 1. 설계 근거와 원칙

- 근거: `docs/design/class/ai-recommend.puml`(엔티티 · 포트 계약), `docs/design/class/common-base.puml`(아웃박스 ·  
  처리한 사건), `docs/design/sequence/inner/ai-recommend-*.puml`(표 이름 · 읽기 쓰기 순서),  
  `docs/design/logical-architecture.md`(AI 서비스 아키텍처 · 캐싱 전략), `docs/design/api/ai-recommend-service-api.yaml`  
- 클로니 공통 결정 적용  
  - ① MariaDB 11.4 문법(InnoDB, utf8mb4_unicode_ci, COMMENT)  
  - ② 다른 서비스가 발급한 UUID(코스 번호 · 나들이 번호 · 사건 번호)는 `CHAR(36) CHARACTER SET ascii`(클로니 결정 D로  
    4개 서비스 통일), 가명 번호는 `VARCHAR(64)`  
  - ③ 공통 표 `outbox` · `processed_event`는 common-base 필드 기준  
  - ④ AI · LLM 경로에 Cache-Aside 쓰지 않음. 이유 문장 표 · 결과 표를 DB에 둠  
  - ⑤ 재계산 멱등 키를 유일 키로 드러냄  
- 데이터 독립: 다른 서비스 값은 사건(E-1 ~ E-6)으로 받은 사본만 둠. 다른 서비스 DB 직접 읽기 0건  
- 추가 설계 금지: 클래스 설계의 엔티티 · 포트 계약 · 시퀀스에 나온 표만 만듦(새 표 0개, RAG 반영 때도 새 표 0개)  
- 시각 칸: 모두 `DATETIME(6)` UTC 저장. `TIMESTAMP`는 2038년 한계가 있어 쓰지 않음.  
  `weather_band_at`이 멱등 키에 들어가므로 마이크로초까지 그대로 보관

---

## 2. 엔티티 → 테이블 매핑표

### 2.1 저장하는 클래스(누락 0)

| 클래스(ai-recommend.puml) | 테이블 | 매핑 방식 | 근거 포트 · 시퀀스 |
|------|------|------|------|
| CoupleInput | `couple_input` | 1:1, 필드 그대로 | save_couple_input · 부부 입력 표 |
| ProfileOrder | `couple_input` + `consent_withdrawal` | 조회 결과 모양(두 표 조합) | find_profile_order · 철회 기록 표 |
| (철회 기록) CoupleConsentWithdrawnEvent 반영분 | `consent_withdrawal` | 가명 번호 · 철회한 동의 판 | delete_couple_data · 철회 기록 표 |
| CourseCandidate | `course_candidate` | 1:1 + `region_code` | replace_candidates · 후보 표 |
| (지역 단위) WeatherBandChangedEvent · 후보 판 번호 | `region_weather_band` | 지역당 1행(날씨 구간 + `candidate_version`) | save_weather_band · get_candidate_version(DA-7) |
| WalkRecord | `walk_record` | 1:1, `outing_id` PK | record_walk · 걷기 이력 표 |
| Recommendation | `recommendation_result` | 1:1(rankings 제외) | save_result · 결과 표 |
| InputVersion | `recommendation_result` 칸 4개 | 값 객체 펼침 | exists_result |
| RankedCourse | `ranked_course` | 1:N 자식 표, `rank` → `rank_no` | save_result |
| SentenceKey | `reason_sentence` PK · `ranked_course` 칸 | 값 객체 펼침(course_id 공유) | make_sentence_key |
| ReasonSentence | `reason_sentence` | 1:1(근거 칸 6개 포함) | SentenceRepositoryPort.save · find_keys_for_rag_refresh |
| (비교 묶음) get_or_assign_comparison_group | `comparison_group_assignment` | 가명 번호당 1행 | 비교 묶음 배정 표 |
| LlmUsageSnapshot | `llm_usage_monthly` | 1:1, `month` PK | LlmUsagePort · 월 사용량 표 |
| OutboxRecord | `outbox` | 1:1 + `sent_at` · `last_error` | OutboxPort(mark_sent 시각 · mark_failed 사유) |
| ProcessedEventPort 기록 | `processed_event` | 사건 번호 · 종류 | is_processed · mark_processed |
| RetentionPolicy · RetentionPort | 표 없음(정리 대상 표 5절) | 설정값 · 삭제 계약 | RetentionCleanupService.purge(NightlyJob.run_retention_cleanup) |

- `rank` → `rank_no`: SQL 순위 함수 이름과 겹침을 피함. 어댑터가 `RankedCourse.rank`로 옮김  
- `outbox.sent_at` · `last_error`: common-base OutboxPort 계약의 '보낸 시각 기록' · '사유 기록'을 담는 칸

### 2.2 저장하지 않는 클래스(표를 만들지 않는 까닭)

| 클래스 | 저장 위치 | 까닭 |
|------|------|------|
| RankingInput · ScoredCourse | 없음(계산 중 메모리) | 저장 표 4개에서 조립하는 계산 입력 · 중간 값 |
| SentenceMaterial · SentenceCheckResult · GenerationResult | 없음 | 중간 값. 사용량은 `llm_usage_monthly`, 메타는 E-9 |
| SentenceLookup · RecomputeTarget | 없음 | 조회 결과 모양 |
| RagQuery · RetrievedChunk · IndexSummary | 없음(DB) | 검색 조회문 · 결과, 색인 요약. 근거는 문장 행 근거 칸에만 남김 |
| RAG 색인(청크 · 벡터 · BM25 · 범위 표) | rag-index 볼륨(7.1) | MariaDB 표 만들지 않음(마법사 D-6) |
| RecomputeJob | 재계산 대기열 메시지 | DB가 아닌 대기열(물리 설계에서 상품 확정) |
| RankingWeights · SentenceSettings · ConfigSnapshot | 설정 저장소 | External Configuration Store, 서비스 DB에 두지 않음 |
| CircuitBreaker · RateLimiter 상태 | 프로세스 메모리 | 인스턴스별 상태, 재시작 때 닫힘으로 시작 |
| DTO · 사건 클래스(pydantic) | 없음 | API · 사건 형식. 보낼 사건은 `outbox.payload`에 JSON |

---

## 3. 테이블 상세

### 3.1 couple_input(부부 순위 입력)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| pseudonym_id | VARCHAR(64) | N | PK, 부부 가명 번호(E-1) |
| weaker_fitness_level | TINYINT UNSIGNED | N | 약한 쪽 체력 단계 1 ~ 3(CHECK) |
| age_band | VARCHAR(20) | N | 연령대 구간 |
| region_code | VARCHAR(40) | Y | 추천 지역 코드 |
| consent_version | INT UNSIGNED | N | 동의 판 |
| profile_version | INT UNSIGNED | N | 프로필 판(E-1 순서 판단) |
| history_version | INT UNSIGNED | N | 걷기 이력 판, 기본 0 |
| created_at · updated_at | DATETIME(6) | N | 기록 시각 |

- 인덱스: `idx_couple_input_region(region_code)` — 지역 단위 재계산 대상 조회(list_recompute_targets)  
- 쓰기: `INSERT ... ON DUPLICATE KEY UPDATE`만. `REPLACE INTO` 금지(CASCADE로 자식 행이 지워짐)

### 3.2 consent_withdrawal(철회 기록)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| pseudonym_id | VARCHAR(64) | N | PK |
| withdrawn_consent_version | INT UNSIGNED | N | 철회한 동의 판. 이 판 이하 E-1은 버림(EV-1) |
| withdrawn_at | DATETIME(6) | N | 반영 시각, 보관 기간 기준 |

- `couple_input`과 FK 없음: 부부 입력이 지워진 뒤에도 남아야 늦게 온 E-1을 막음  
- 인덱스: `idx_consent_withdrawal_at(withdrawn_at)` — 보관 기간 지난 행 정리

### 3.3 course_candidate(지역별 후보 코스)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| region_code · course_id | VARCHAR(40) · CHAR(36) ascii | N | 복합 PK |
| distance_km | DECIMAL(6,2) | Y | 거리 |
| standard_walk_minutes | SMALLINT UNSIGNED | Y | 표준 걷기 시간(분) |
| ascent_level · stair_level | VARCHAR(20) | Y | 오르막 · 계단 정도 |
| shelter_count | SMALLINT UNSIGNED | N | 쉼터 수, 기본 0 |
| average_shelter_interval_minutes | DECIMAL(6,1) | Y | 쉼터 평균 간격(분) |
| max_shelter_interval_minutes | SMALLINT UNSIGNED | Y | 쉼터 최대 간격(분) |
| last_checked_date | DATE | Y | 마지막 현장 확인 날짜 |
| facility_names | JSON | N | 시설 이름 목록(문장 시설명 검사 허용 목록) |
| received_at | DATETIME(6) | N | 반영 시각 |

- 인덱스: PK 앞부분(region_code)으로 지역 후보 조회, `idx_course_candidate_course(course_id)`로  
  코스 재료 조회(load_course_material)  
- 교체: 새 판이 `region_weather_band.candidate_version`보다 클 때만 그 지역 행 삭제 → 새 행 삽입 → 판 번호 기록(한 트랜잭션)  
- 판 번호를 이 표에서 뺀 까닭(DA-7 결정): 후보가 0개로 바뀌면 담을 행이 없어 판이 사라짐  
- 공공 원천 번호(source_ref) 칸 없음(클로니 결정 C): 코스 엔티티에 두루누비 코스 번호 같은 공공 원천 ID가 없음  
  (코스 쪽 `public_trail_info.trail_ref`는 등록 때 합치는 지역 정보이고 코스와 연결 칸이 없음).  
  코스 ↔ 소개글 연결은 RAG 원본 목록 `sources.yaml`의 course_id(운영자 기록)로 둠  
- `facility_names`를 JSON 한 칸으로 둔 까닭: 시설 이름은 문장 검사 때 통째로만 읽고 따로 찾지 않음

### 3.4 region_weather_band(지역 단위 표: 날씨 구간 · 후보 판 번호)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| region_code | VARCHAR(40) | N | PK |
| weather_band | ENUM(MILD · HOT · COLD · RAINY · WINDY) | Y | 코스 WeatherBand와 같은 값(E-4 전이면 NULL) |
| season | ENUM(SPRING · SUMMER · AUTUMN · WINTER) | Y | 계절(E-4 전이면 NULL) |
| base_time | DATETIME(6) | Y | 구간 기준 시각 = InputVersion.weather_band_at |
| candidate_version | INT UNSIGNED | N | 지역 후보 판(E-3), 기본 0 = 받은 적 없음 |
| updated_at | DATETIME(6) | N | 갱신 시각 |

- 갱신: `base_time`이 더 새 것일 때만 날씨 3칸을 덮어씀(save_weather_band가 True 반환)  
- 후보 판(DA-7 결정): E-3 반영 때 `candidate_version`만 조건 갱신. 후보가 0개여도 행이 남아 다음 E-3 판 비교가 됨  
- CHECK `ck_region_weather_band_set`: 날씨 3칸은 셋 다 NULL(E-3만 받은 지역) 또는 셋 다 값

### 3.5 walk_record(걷기 이력)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| outing_id | CHAR(36) | N | PK, 나들이 번호(1회 저장 고유 키) |
| pseudonym_id | VARCHAR(64) | N | FK → couple_input(CASCADE) |
| course_id | CHAR(36) | N | 걸은 코스 |
| completed_to_end | BOOLEAN | Y | 끝까지 마쳤는지(E-5 전이면 NULL) |
| rest_count | SMALLINT UNSIGNED | Y | 쉰 횟수(E-5 전이면 NULL) |
| liked | BOOLEAN | N | '이 길 좋았어요'(E-6), 기본 FALSE |
| recorded_at · updated_at | DATETIME(6) | N | 기록 시각 |

- E-5 · E-6은 순서 보장이 없어 같은 `outing_id` 행에 합쳐 씀(먼저 온 쪽이 행을 만들고 나중 쪽이 칸을 채움)  
- FK가 '부부 입력 없으면 저장 안 함'(NFR-C07)을 DB에서도 막음  
- 인덱스: `idx_walk_record_couple_course(pseudonym_id, course_id)` — 순위 입력 조립

### 3.6 recommendation_result(부부 · 지역별 순위 결과)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| pseudonym_id · region_code | VARCHAR(64) · VARCHAR(40) | N | 복합 PK, pseudonym_id는 FK → couple_input(CASCADE) |
| profile_version | INT UNSIGNED | N | 입력 판 ① |
| candidate_version | INT UNSIGNED | N | 입력 판 ② |
| weather_band_at | DATETIME(6) | N | 입력 판 ③ |
| history_version | INT UNSIGNED | N | 입력 판 ④ |
| weight_version | VARCHAR(40) | N | 점수 가중치 판 |
| computed_at | DATETIME(6) | N | 계산 시각(코스 오래됨 판정) |

- UK `uk_recommendation_result_input(pseudonym_id, region_code, profile_version, candidate_version, weather_band_at,`  
  `history_version)`: 재계산 멱등 키. exists_result가 이 인덱스 한 번으로 '같은 입력 결과 있음'을 판정  
- (가명 번호, 지역)당 최신 1행만 두므로 UK는 PK보다 넓은 묶음이지만, 멱등 키를 스키마에 드러내고  
  exists_result 조회를 인덱스만으로 끝내려고 둠(쓰기 비용은 결과 1행당 인덱스 1개 추가로 작음)  
- 과거 결과 이력은 두지 않음: 코스 사본이 화면용 사본이고, 되돌림은 규칙 순서 전환으로 처리(논리 아키텍처)  
- 인덱스: `idx_recommendation_result_region(region_code)` — 지역 재계산 · 운영 조회

### 3.7 ranked_course(결과 안 순위)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| pseudonym_id · region_code · rank_no | | N | 복합 PK, (pseudonym_id, region_code) FK → 결과(CASCADE) |
| course_id | CHAR(36) | N | 코스 번호 = SentenceKey.course_id |
| score | DECIMAL(5,4) | N | 점수 0 ~ 1(CHECK) |
| weather_band · stage · season | ENUM · TINYINT · ENUM | N | 문장 조합 키 나머지(stage 1 ~ 3 CHECK) |
| sentence_type | ENUM(AI · TEMPLATE · COMPARISON_TEMPLATE) | N | 이 카드의 문장 종류 |

- UK `uk_ranked_course_course(pseudonym_id, region_code, course_id)`: 한 결과 안 같은 코스 중복 방지  
- 결과 교체 때 같은 트랜잭션에서 지우고 다시 넣음  
- JSON 한 칸 대신 자식 표로 둔 까닭: RankedCourse 1:1 매핑, 점수 · 단계 범위를 DB 제약으로 검사.  
  비용은 재계산 1건당 순위 행 10 ~ 20개 쓰기(3년차 하루 5만 ~ 10만 건 가정 시 하루 최대 약 200만 행, MariaDB 감당 범위)

### 3.8 comparison_group_assignment(비교 묶음 배정)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| pseudonym_id | VARCHAR(64) | N | PK, FK → couple_input(CASCADE) |
| in_comparison_group | BOOLEAN | N | TRUE면 비교 묶음(문장 틀 고정) |
| assigned_at | DATETIME(6) | N | 배정 시각 |

- 한 번 정하면 바꾸지 않음(`INSERT IGNORE` 뒤 다시 읽기). 배정은 가명 번호 해시라 다시 동의해도 같은 값

### 3.9 reason_sentence(이유 문장 = AI 응답 재사용 저장소 + RAG 근거 추적)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| course_id · weather_band · stage · season | CHAR(36) ascii · ENUM · TINYINT · ENUM | N | 복합 PK = SentenceKey |
| sentence | VARCHAR(80) | Y | 검사 통과 문장, 40자 이내(CHECK). 틀이면 NULL |
| sentence_type | ENUM(AI · TEMPLATE) | N | 저장 종류 |
| template_reason | ENUM(검사 탈락 4종 · GENERATION_FAILED · CIRCUIT_OPEN · COST_LIMIT · NO_EVIDENCE · CITATION_FAILED) | Y | 틀 사유 |
| input_fingerprint | CHAR(64) ascii | N | SHA-256 16진 64자(DA-10 확정) |
| evidence_chunk_id | VARCHAR(120) | Y | 근거 청크 ID(예: `durunubi-course-123:002:1a2b3c4d`) |
| evidence_quote | VARCHAR(100) | Y | 인용문 20 ~ 80자, 근거 글자 그대로(CHECK) |
| evidence_source | VARCHAR(200) | Y | 출처 표시(attribution + 수집일, NFR-D01) |
| evidence_fingerprint | CHAR(64) ascii | Y | 근거 지문(근거 청크 text_hash 정렬 후 SHA-256) |
| rag_generation | VARCHAR(40) | Y | 문장을 만들 때 쓴 색인 세대(추적용) |
| prompt_version | VARCHAR(40) | Y | 지시문 판(추적용, 지문에도 들어감) |
| generated_at · updated_at | DATETIME(6) | N | 만든 시각 · 갱신 시각 |

- CHECK `ck_reason_sentence_shape`: AI면 문장 · 근거 칸 5개(청크 ID · 인용문 · 출처 · 근거 지문 · 색인 세대) 있음 · 사유 없음,  
  TEMPLATE이면 문장 없음 · 사유 있음(근거 칸은 있으면 기록, 없어도 됨)  
- 입력 지문(DA-9 · DA-10 결정, 마법사 D-3): SHA-256(코스 재료 지문 · 지시문 판 · 근거 지문 · 임베딩 설정) 16진 64자  
  - 지시문 판은 지문에 넣어 판을 바꾸면 다시 만듦(DA-9 해소), 추적용으로 `prompt_version` 칸에도 둠  
  - 색인 세대는 지문 · 키에 넣지 않고 `rag_generation` 칸에만 둠: 세대는 문서 하나만 바뀌어도 새로 생겨  
    모든 문장을 다시 만들게 됨. 실제로 쓴 근거가 바뀐 경우는 근거 지문이 잡음  
- 키(마법사 D-4): 색인 세대 · 지시문 판을 PK에 넣지 않음. 넣으면 판마다 행이 늘고 E-9 키 · 코스 문장 사본 키가 바뀜  
- `COMPARISON_TEMPLATE`은 부부별 결정이라 이 표에 저장하지 않음(`ranked_course`에만 있음)  
- 버린 문장 본문은 저장하지 않음(포트 계약). 사유만 남김(NFR-COMM-080a)  
- 근거 · 인용문 · 출처는 이 표에만 저장. E-9 · 코스 사본에 싣지 않아 화면 표시 없음(마법사 Q-4 기본값)  
- 인덱스: `idx_reason_sentence_type_reason(sentence_type, template_reason)` — 밤 재시도 대상 조회 · 종류별 집계  
- 빠진 조합 찾기(find_missing_keys): 후보 표(지역) × 단계 1 ~ 3을 이 표 PK로 왼쪽 조인  
- 색인 게시 뒤 다시 볼 키(find_keys_for_rag_refresh): 코스 번호 목록 → PK 앞 칸 `course_id`로 조회(추가 인덱스 없음, D-5)

### 3.10 llm_usage_monthly(월 LLM 사용량)

| 칼럼 | 형식 | 널 | 설명 |
|------|------|:--:|------|
| month | CHAR(7) | N | PK, `YYYY-MM`(CHECK) |
| call_count | INT UNSIGNED | N | 실제 호출 수(성공 · 실패) |
| prompt_tokens · completion_tokens | BIGINT UNSIGNED | N | 토큰 누적 |
| cost_usd | DECIMAL(12,6) | N | 비용 누적. 80% 경보 · 100% 중지 판단(NFR-X07) |
| latency_avg_ms · latency_p95_ms | INT UNSIGNED | N | 지연 요약 |
| request_count · reuse_count | INT UNSIGNED | N | 문장 요청 · 재사용 적중(CHECK reuse ≤ request) |
| updated_at | DATETIME(6) | N | 갱신 시각 |

- 누적은 `INSERT ... ON DUPLICATE KEY UPDATE` 한 문장(행 잠금으로 작업자 여러 개 동시 누적 안전)  
- 평균 지연은 (이전 평균 × 이전 호출 수 + 새 지연) ÷ 새 호출 수로 같은 문장에서 갱신

### 3.11 outbox · 3.12 processed_event(공통)

- 칼럼 상세는 [ai-recommend-schema.md](./ai-recommend-schema.md) 11 · 12번(common-base OutboxRecord 기준)

| 표 | 칼럼 | 키 · 인덱스 |
|------|------|------|
| outbox | event_id · event_type · schema_version · occurred_at · channel · payload(JSON) · status 외 4칸 | PK, 인덱스 2개 |
| processed_event | event_id · event_type · processed_at | PK, `idx_processed_event_at` |

- ai-recommend는 `channel = SERVICE_EVENT`만 씀(E-7 · E-8 · E-9 · 측정 사건). 다른 값은 공통 모양 유지용  
- 꺼내기: `FOR UPDATE SKIP LOCKED`로 중계 작업자 여러 개 가능  
- `append`는 event_id PK로 중복 무시(멱등), `mark_processed`는 `INSERT IGNORE`

---

## 4. 접근 경로 → 인덱스 대응

| 포트 메서드 | 조건 | 쓰는 키 |
|------|------|------|
| find_profile_order | pseudonym_id | couple_input PK + consent_withdrawal PK |
| list_candidate_regions | region_code | course_candidate PK 앞부분 |
| load_course_material | course_id | idx_course_candidate_course |
| list_recompute_targets | region_code 또는 pseudonym_id | idx_couple_input_region, recommendation_result PK |
| load_ranking_input | pseudonym_id, region_code | 4개 표 PK · idx_walk_record_couple_course |
| exists_result | 멱등 키 6칸 | uk_recommendation_result_input |
| save_result · delete_couple_data | pseudonym_id(, region_code) | PK + FK CASCADE |
| get_status · save | SentenceKey | reason_sentence PK |
| find_keys_for_rag_refresh | course_id 목록(또는 전체) | reason_sentence PK 앞부분 · course_candidate |
| get_candidate_version · replace_candidates(판 기록) | region_code | region_weather_band PK |
| purge_expired(RetentionPort) | 표별 기준 시각 칸 | idx_consent_withdrawal_at · idx_outbox_status_sent · idx_processed_event_at · llm_usage_monthly PK |
| list_retry_keys · collect_stats | sentence_type, template_reason | idx_reason_sentence_type_reason |
| get_usage · add_call · record_request | month | llm_usage_monthly PK |
| fetch_pending | channel, status, occurred_at | idx_outbox_pending |
| is_processed · mark_processed | event_id | processed_event PK |

---

## 5. 보유 기간 · 삭제 정책

| 테이블 | 보유 기간 | 삭제 방식 |
|------|------|------|
| 부부 입력 · 걷기 이력 · 결과 · 순위 · 비교 묶음(5개 표) | 동의 유지 동안 | E-2(아래 삭제 대상 종류) 처리 트랜잭션에서 즉시 삭제 → E-8 발행(NFR-C03) |
| consent_withdrawal | 90일(가정 DA-1) | 정리 작업이 `withdrawn_at` 기준 삭제 |
| course_candidate | 지역 최신 판만 | 새 판 반영 때 이전 행 교체 |
| region_weather_band | 지역 최신 1행 | 덮어쓰기(후보 판 번호 포함) |
| reason_sentence | 개인정보 없음, 코스가 후보에 있는 동안 | 어느 지역 후보에도 없는 코스 행은 RetentionPort가 삭제(가정 DA-2) |
| llm_usage_monthly | 13개월(가정 DA-3, 전년 같은 달 비교) | RetentionPort(`llm_usage_months`) |
| outbox | SENT 7일 · FAILED 30일(가정 DA-4) | RetentionPort가 `status, sent_at` · `created_at` 기준 삭제(`outbox_sent_days` · `outbox_failed_days`) |
| processed_event | 14일(가정 DA-5, 재전달 가능 기간보다 길게) | RetentionPort가 `processed_at` 기준 삭제(`processed_event_days`) |
| RAG 색인 세대(볼륨) | 게시 세대 + 이전 3세대 | 인덱서(RagIndexService)가 게시 때 보관 개수 넘는 옛 세대 폴더 삭제(DB 밖) |

- 정리 작업 연결(DA-6 결정, 클래스 반영 완료): 위 표의 '정리 작업'은 모두 아래 한 흐름  
  - `NightlyJob.run_retention_cleanup`(매일 밤) → `RetentionCleanupService.purge` → ConfigPort에서 보관 기간(`RetentionPolicy`)  
    읽기 → `RetentionPort.purge_expired(now, policy)`(어댑터 `MariaDbRetentionRepository`) → 표별 삭제 건수 반환  
  - 표별 짧은 트랜잭션으로 나눠 삭제(긴 잠금 방지). `consent_withdrawal`은 `consent_withdrawal_days`(DA-1)  
  - 같은 모양(RetentionPort · RetentionCleanupService · 정기 작업 진입점)을 4개 서비스 표준 포트로 둠(common-base.puml)  
- E-2 종류(`withdrawal_type`, 회원 WithdrawalType 6값)별 AI 데이터 삭제 범위(마법사 AI 검토 2026-12-11, DA-13)  

| E-2 종류 | 부부 5개 표 | consent_withdrawal | E-8 | 까닭 |
|------|------|------|------|------|
| WITHDRAWAL(탈퇴) · DELETION(삭제 요청) · PROCESSING_SUSPENSION(처리정지) | 삭제 | 저장 | 발행 | 순위 입력 · 결과 전체가 처리 근거를 잃음 |
| FITNESS_CONSENT_WITHDRAWAL(체력 동의 철회) | 삭제 | 저장 | 발행 | 약한 쪽 체력 단계 · 연령대가 순위 입력 |
| LOCATION_CONSENT_WITHDRAWAL(위치 동의 철회) | walk_record만 삭제(나머지 4개 유지) + history_version + 1 + 재계산 | 저장 안 함 | 없음 | 걷기 이력(코스 · 날짜 · 완주)은 개인위치정보로 볼 여지가 큼(인사이트 법률 검토, 위치정보법 제24조제4항). 좌표는 없음 |
| OPTIONAL_CONSENT_WITHDRAWAL(선택 동의 = 추억 지도 1년 보관 끄기) | 유지 | 저장 안 함 | 없음 | 위치 기록 보관 기간 동의라 AI 입력과 무관. 처리한 사건만 기록 |

- 판정 규칙: `recommend_rules.decide_withdrawal_scope`(ALL · WALK_HISTORY · NONE), 저장소 `delete_walk_history`(클래스 설계)  
- 위치 · 선택 철회에 철회 기록을 남기면 안 되는 까닭: 그 동의 판 이하 E-1을 버리게 되어(EV-1), 체력 동의가  
  살아 있는 부부의 추천이 다음 동의 판 변경 때까지 멈춤. 위치 철회는 걷기 이력만 지우고 부부 입력은 유지  
- 동의 철회 때 `reason_sentence`는 지우지 않음: 조합 키에 부부 정보가 없음(시퀀스 '부부추천결과삭제' 주석과 같음).  
  근거 칸(인용문 · 출처)도 공개 문서 · 운영 메모 조각이고, 운영 메모의 확인자 이름은 색인 때 `[확인자]`로 바뀜  
- RAG 색인 · Redis DB 4(2단계)에도 부부 정보가 없어 E-2 때 지울 것 없음  
- 아웃박스에 남은 E-7 실림 원문에는 가명 번호가 있음. SENT 7일 · FAILED 30일 정리로 함께 사라짐(이름 · 전화번호는  
  없음). 철회 뒤 늦게 나간 E-7은 코스 쪽에서 S-1 '동의 없음'으로 쓰이지 않음(코스 시퀀스 '부부정보삭제')

---

## 6. 트랜잭션 · 동시성

- 묶음: 업무 저장 + `outbox` 적기 + `processed_event` 저장을 한 트랜잭션(MariaDbUnitOfWork)  
- 격리 수준: MariaDB 기본 REPEATABLE READ. 판 비교 갱신은 `UPDATE ... WHERE 새 판 > 저장 판` 조건 갱신으로  
  잠금 경쟁 없이 '더 새 것만 반영'  
- 재계산 작업자 여러 개가 같은 (가명 번호, 지역)을 동시에 계산하면 PK 충돌 또는 UK 일치로 한쪽만 저장,  
  다른 쪽은 건너뜀(멱등)  
- 문장 만들기 작업은 조합 키 단위 멱등: 같은 키 두 번 저장해도 마지막 값 하나

---

## 7. AI 데이터 저장소

### 7.1 벡터 DB(RAG 색인 저장소)

- 근거: 마법사 RAG 설계 초안(`.temp/design/rag-design-draft.md` 3 · 5.2 · 6 · 11절), 사용자 결정(2026-12-11, 이유 문장에 RAG 적용),  
  클래스 Settings `rag_*` · `embedding_*` 기본값(값 대조: 마법사 AI 검토 2026-12-11)

| 항목 | 내용 |
|------|------|
| 사용 여부 | 사용(이유 문장 근거 검색만. 순위는 규칙 점수 그대로) |
| 저장소 | Chroma 영구 저장(세대 폴더 안 `chroma/`) + BM25 색인(`bm25/`, Kiwi 형태소 분석 · bm25s). MariaDB 밖 |
| 볼륨 | `rag-index` 볼륨: 인덱서(rag_index_cli) 쓰기 · 재계산 작업자 읽기. 물리 설계에 볼륨 추가 필요(D-6) |
| 세대 폴더 | `chroma/` · `bm25/` · `chunks.jsonl` · `manifest.json`(임베딩 설정 · 문서 지문) · `scope_map.json`(코스 번호 → 범위 키 목록) |
| 세대 게시 | 새 세대를 다 만들고 검증 통과 뒤 포인터 파일을 원자 교체(Blue-Green 방식). 실패 · 일부 임베딩 세대는 게시 안 함 |
| 보관 | 게시 세대 + 이전 3세대. 넘는 옛 세대는 인덱서가 게시 때 삭제 |
| 작업자 읽기 | 작업마다 포인터를 보고 세대가 바뀌면 다시 엶. 쓰는 세대 이름은 `reason_sentence.rag_generation`에 남김 |
| 컬렉션 | 1개 `chunks`, 코사인 HNSW(ef_construction 200 · ef_search 100 · max_neighbors 16), 청크 1천 개 미만 예상 |
| 임베딩 | OpenAI text-embedding-3-small · 1536차원(평가 미달 · 업체 확인 불가 시 BGE-M3 로컬로 교체, 마법사 4절) |
| 청크 | 512 · 128 토큰(출발값, cl100k_base 근사), 같은 text_hash 벡터 재사용, 임베딩 64개 묶음 |
| 검색 방식 | hybrid: Vector(코사인) + BM25를 검색별 최소-최대 정규화 뒤 0.6 : 0.4 가중합(`rag_search_mode` · `rag_vector_weight` · `rag_bm25_weight`) |
| 검색 개수 | 검색별 후보 Top-K × 4 = 20개(`rag_candidate_multiplier`) → 최종 Top-K 5(`rag_top_k`), 리랭크 없음 |
| 검색 전 필터 | 같은 규칙 한 벌(`rag_rules.is_chunk_allowed`): Vector는 Chroma where(`$and` · `$in`), BM25는 0/1 가중치 마스크 |
| BM25 | Kiwi 내용어(명사 · 동사 · 형용사 어간 · 숫자) + bm25s lucene(k1 1.5 · b 0.75), 코스 · 길 · 산 · 시설 이름 사용자 사전 |
| 모델 교체 | BGE-M3(1024차원) 등으로 바꾸면 `--full` 재색인으로 새 세대를 만듦(manifest 임베딩 설정이 달라 벡터 재사용 꺼짐). 임베딩 설정이 입력 지문에 들어가 모든 조합 키를 다시 봄 |

| 메타데이터 키(모두 스칼라 문자열 · 정수) | 값 · 쓰임 |
|------|------|
| doc_type | 4종: course_intro · route_intro · safety_guide · operator_note(클래스 DocType 4값) |
| access_level | public · internal(권한 필터, 작업자 역할은 둘 다 열람) |
| scope_key | 코스 번호(course_intro · operator_note) · `route:{route_key}` · `common`(safety_guide). 범위 필터 |
| source · source_url · attribution | 원본 파일 · 원천 주소 · 출처 표시 문구(NFR-D01, 문장 행 `evidence_source`로 옮김) |
| collected_at · version · license · acquisition | 수집일 · 원천 판 · 이용 조건(공공누리 0 · 1유형 · AI유형 · 제한 없음 · 자체만 색인) · public · synthetic · provided |
| chunk_id · text_hash · section · page · page_end | 청크 ID(문장 행 `evidence_chunk_id`) · 본문 해시(근거 지문 재료) · 위치 |

- 코스 ↔ 소개글 연결(클로니 결정 C · 마법사 Q-3): 코스 엔티티에 공공 원천 ID가 없어 E-3에 `source_ref`를 싣지 않음.  
  RAG 원본 목록 `rag-source/sources.yaml`의 `course_id`(운영자 기록)로 범위 키를 정함. 코스 엔티티에 원천 ID가 생기면  
  E-3 `source_ref` 추가로 바꿀 수 있음(그때 `course_candidate`에 칸 추가)  
- DB 표를 만들지 않는 까닭: 색인은 원본 문서에서 언제든 다시 만들 수 있는 파생 데이터이고 개인정보가 없음.  
  세대 폴더째 바꿔 끼워야 하므로 파일 저장이 맞음(마법사 D-6)  
- 지문 연결(이전 확인 사항 해소): 색인 세대 번호는 `input_fingerprint`에 넣지 않음. 근거 지문이 실제로 쓴 근거 변화를 잡음(3.9)

### 7.2 프롬프트 저장소

| 항목 | 내용 |
|------|------|
| 클래스 설계 | `prompts` 모듈(`PROMPT_VERSION = "reason-rag-v1"`, `build_reason_messages`) + `SentenceSettings.prompt_version` |
| 판 관리 방식 | 지시문 본문은 코드 판 관리(Git, 이미지 판과 함께 배포), 쓸 판 이름은 설정 저장소 값으로 고름 |
| DB 표 | 만들지 않음(클래스 설계에 프롬프트 엔티티 · 저장 포트 없음) |
| 추적 | 사용한 판은 E-9 `metadata.prompt_version`과 `reason_sentence.prompt_version`에 남음. 판은 입력 지문에도 들어감(DA-9) |

- 판 되돌리기: 설정 저장소 값을 이전 판 이름으로 바꾸면 다음 작업부터 적용(코드에 이전 판이 남아 있어야 함)

### 7.3 AI 응답 캐시

| 항목 | 내용 |
|------|------|
| 역할 | `reason_sentence` 표가 LLM 응답 재사용 저장소(MVP에 Redis 없음) |
| 키 | 조합 키 SentenceKey(course_id · weather_band · stage · season). 부부 정보 없음 → 비용은 코스 수에 비례 |
| 재사용 조건 | 같은 키 + `input_fingerprint` 같음 + `sentence_type = AI`(SentenceLookup.reusable). 지문에 근거 지문 · 지시문 판 포함 |
| 유효 기간 | 시간 만료 없음. 입력 지문이 바뀌면(코스 수치 · 쉼터 · 시설 이름 · 근거 · 지시문 판 · 임베딩 설정 변경) 다시 만듦 |
| 틀 표시 행 | `GENERATION_FAILED` · `CIRCUIT_OPEN` · `COST_LIMIT`은 밤 재시도, 검사 탈락 4종 · `NO_EVIDENCE` · `CITATION_FAILED`는 재시도 제외(색인 갱신 · 지문 변화 때 다시 만듦) |
| 적중률 측정 | `llm_usage_monthly.reuse_count ÷ request_count`(4주 뒤 80% 목표, NFR-X07) |
| 2단계 | Redis DB 4에 `ai:response:reason:{해시}` 읽기 사본 예약. 해시 = SHA-256(조합 키 4칸, 이 표 PK와 같음), 지문은 값에 두고 위 재사용 조건 그대로 비교. 유효 24시간(가정), 저장 뒤 키 삭제. 원본은 계속 이 표([cache-db-design.md](./cache-db-design.md) 4.5) |

---

## 8. 서비스 캐시 설계(이 서비스)

- 공유 캐시 서버(Redis) 사용 없음(MVP). 화면 경로에 이 서비스가 없어 캐시 이득이 작음  
- 프로세스 안 캐시: 설정 저장소 값(`ConfigStoreReader`, `config_cache_ttl_seconds`), 차단기 상태  
- 결과 사본은 코스 서비스 `course_db`가 가짐(Materialized View). 이 서비스는 원본만 보관  
- 2단계 Redis 할당 · 키 패턴 · 유효 기간: [cache-db-design.md](./cache-db-design.md) DB 4

---

## 9. 가정 · 확인 필요

| 번호 | 내용 | 확인 대상 |
|------|------|------|
| DA-1 | 철회 기록 90일 보관. 대기열 메시지 최대 보관 기간보다 길어야 함 | 물리 설계(대기열 보관 기간) |
| DA-2 | 후보에서 빠진 코스의 이유 문장 정리 | RetentionPort 계약에 포함(클래스 반영), 기간 값만 가정 |
| DA-3 | 월 사용량 13개월 보관 | 마법사 |
| DA-4 | 아웃박스 SENT 7일 · FAILED 30일 | 파이프(운영) |
| DA-5 | 처리한 사건 14일 보관 | 물리 설계 |
| DA-6 | 해소(클로니 결정): RetentionPort · RetentionCleanupService · NightlyJob.run_retention_cleanup. 4개 서비스 표준 포트 | - |
| DA-7 | 해소(클로니 결정): 판 번호를 지역 단위 표 `region_weather_band.candidate_version`으로 옮김(3.4) | - |
| DA-8 | `latency_p95_ms`는 한 행 누적으로 정확히 계산 불가. 근사 방식(최근 구간 표본 등) 결정 필요 | 마법사 |
| DA-9 | 해소(클로니 결정): 지시문 판은 지문 + `prompt_version` 칸, 색인 세대는 `rag_generation` 칸에만(지문 · 키 제외) | - |
| DA-10 | 확정(마법사): SHA-256 16진 64자 | - |
| DA-11 | RAG 색인 볼륨 · 세대 보관 3개 · 동시 읽기(마법사 Q-6)는 물리 설계 · 개발에서 확인 | 물리 설계 · 마법사 |
| DA-12 | 코스 ↔ 소개글 연결은 sources.yaml 운영자 기록(코스 엔티티에 공공 원천 ID 없음, 클로니 결정 C) | 운영(시범 코스 목록 기록) |
| DA-13 | 닫힘(클로니 결정 반영 — 인사이트 법률 검토 근거). E-2 3분류: ALL(삭제 + 철회 기록 + E-8) · WALK_HISTORY(위치 동의 철회, walk_record만 삭제 + 재계산) · NONE(선택 동의 철회, 기록만). 법률 자문에서 '위치정보 아님'이면 위치 철회를 NONE으로 되돌림 | 클로니 |
| AC-1 | 2단계 Redis `ai:response:reason` 유효 24시간, 키 = 조합 키 해시(지문은 값) | 2단계 도입 때 적중률로 조정 |

---

## 10. 검증 결과

| 검사 | 방법 | 결과 |
|------|------|------|
| ERD 문법 | `.temp/check-ai-erd.puml` 복사 → `check-plantuml.sh` | 통과(Success: PlantUML syntax is valid), 임시 파일 삭제 |
| DDL 실행 | 일회용 `mariadb:11.4`(11.4.14) 컨테이너, sql 블록 전체 실행 | 오류 0, 표 12 · FK 4 · CHECK 13(JSON 자동 2 포함) |
| 다시 실행 | 같은 스크립트 두 번째 실행 | 오류 0(`IF NOT EXISTS`) |
| 제약 시험 | 표마다 정상 행 1건 삽입 → 부부 입력 삭제 | 걷기 이력 · 결과 · 순위 · 비교 묶음 CASCADE 삭제, 이유 문장 유지 |
| 거부 시험 | AI 문장 NULL · 단계 4 · 없는 부부 걷기 이력 · 월 형식 `202612` | 4건 모두 거부(CHECK · FK 오류) |
| 통합 재검사(2026-12-11, 클로니 결정 A ~ G 반영) | 일회용 `npd-sqlcheck-int`(mariadb:11.4) 한 대에 4개 서비스 sql 블록 차례 실행 · 두 번째 실행 | 1회차 · 2회차 모두 오류 0. 표 member 15 · course 21 · outing 20 · ai 12, UUID 칸 CHAR(36) 84개 모두 ascii, outbox 실패 사유 칸 4개 서비스 `last_error` |
| RAG 제약 시험(통합 재검사) | AI 문장 + 근거 칸 · NO_EVIDENCE 틀 · CITATION_FAILED 틀 · E-3만 받은 지역 행 삽입 / 근거 없는 AI 문장 · 인용문 20자 미만 · 날씨 칸 일부만 채움 | 정상 4건 저장, 거부 3건(`ck_reason_sentence_shape` · `ck_reason_sentence_quote` · `ck_region_weather_band_set`) |
| ERD 재검사 | `.temp/check-dataint.puml` 복사 → `check-plantuml.sh` | 통과 |

- 로컬 `trekking-mariadb` 컨테이너 · 볼륨은 쓰지 않음. 검증 컨테이너는 `docker stop`으로 정리(`--rm`)

---

## 11. 품질 기준 점검

| 기준 | 결과 |
|------|------|
| 클래스 설계서 엔티티와 일치 | 충족(2절 매핑 누락 0, 새 표 0) |
| 서비스별 독립 DB | 충족(`ai_recommend_db` 전용) |
| PlantUML 문법 검사 통과 | 충족(10절) |
| 서비스 간 FK 없음 | 충족(FK 4개 모두 서비스 안) |
| 유저스토리에 없는 테이블 미추가 | 충족 |
| AI 데이터 저장소(벡터 DB · 프롬프트 · 응답 캐시) 포함 | 충족(7절, RAG 색인 저장소 · 메타데이터 · 세대 게시 · 보관 반영) |

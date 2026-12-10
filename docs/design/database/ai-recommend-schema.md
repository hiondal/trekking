# AI 추천 서비스(ai-recommend) DB 스키마 스크립트

- 대상 DBMS: MariaDB 11.4(InnoDB, utf8mb4 / utf8mb4_unicode_ci)  
- DB 이름: `ai_recommend_db` (서비스 전용, 다른 서비스 DB와 FK · 조인 없음)  
- 시각 칸은 모두 `DATETIME(6)` UTC 저장. 시간대 변환은 어댑터(MariaDb*)가 담당  
- UUID 칸(코스 · 나들이 · 사건 번호)은 4개 서비스 같은 형식 `CHAR(36) CHARACTER SET ascii`(클로니 결정 D, 2026-12-11)  
- RAG 반영(사용자 결정으로 변경(2026-12-11)): `reason_sentence` 근거 칸 6개 · 틀 사유 2종, 지역 후보 판 번호는  
  `region_weather_band.candidate_version`(DA-7). RAG 색인 자체는 DB 밖(rag-index 볼륨, ai-recommend.md 7.1)  
- 테이블 12개: 업무 10개 + 공통 2개(`outbox` · `processed_event`)  
- 설계 근거 · 매핑표: [ai-recommend.md](./ai-recommend.md), ERD: [ai-recommend-erd.puml](./ai-recommend-erd.puml)  
- 검증: 일회용 컨테이너 `mariadb:11.4`에서 아래 sql 블록 전체 실행(결과는 ai-recommend.md '검증 결과' 절)  
- 비밀값(DB 계정 비밀번호)은 이 스크립트에 넣지 않음. 서비스 계정 생성 · 권한은 물리 설계 · 배포 단계에서 다룸

```sql
-- ============================================================
-- AI 추천 서비스 DB: ai_recommend_db (MariaDB 11.4)
-- ============================================================
CREATE DATABASE IF NOT EXISTS ai_recommend_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ai_recommend_db;

-- ------------------------------------------------------------
-- 1. couple_input : 부부 순위 입력(CoupleInput), 가명 번호만 보관
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS couple_input (
  pseudonym_id          VARCHAR(64)      NOT NULL COMMENT '부부 가명 번호(회원 서비스 발급, E-1)',
  weaker_fitness_level  TINYINT UNSIGNED NOT NULL COMMENT '약한 쪽 체력 단계 1 ~ 3(배우자 미동의면 가장 보수적 단계)',
  age_band              VARCHAR(20)      NOT NULL COMMENT '연령대 구간 값',
  region_code           VARCHAR(40)      NULL     COMMENT '추천 지역 코드(없으면 NULL)',
  consent_version       INT UNSIGNED     NOT NULL COMMENT '동의 판 번호(E-1)',
  profile_version       INT UNSIGNED     NOT NULL COMMENT '프로필 판 번호(E-1 순서 판단, InputVersion)',
  history_version       INT UNSIGNED     NOT NULL DEFAULT 0 COMMENT '걷기 이력 판 번호(E-5 · E-6 반영마다 + 1)',
  created_at            DATETIME(6)      NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at            DATETIME(6)      NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (pseudonym_id),
  KEY idx_couple_input_region (region_code),
  CONSTRAINT ck_couple_input_fitness CHECK (weaker_fitness_level BETWEEN 1 AND 3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='부부 순위 입력(CoupleInput). 이름 · 전화번호 · 위치 없음';

-- ------------------------------------------------------------
-- 2. consent_withdrawal : 철회 기록(ProfileOrder.withdrawn_consent_version)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS consent_withdrawal (
  pseudonym_id              VARCHAR(64)  NOT NULL COMMENT '부부 가명 번호',
  withdrawn_consent_version INT UNSIGNED NOT NULL COMMENT '철회한 동의 판 번호(이하 판의 늦은 E-1은 버림, EV-1)',
  withdrawn_at              DATETIME(6)  NOT NULL COMMENT '철회 반영 시각(보관 기간 기준)',
  PRIMARY KEY (pseudonym_id),
  KEY idx_consent_withdrawal_at (withdrawn_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='동의 철회 · 탈퇴(E-2) 기록. 부부 입력이 지워져도 남김(늦게 온 E-1 차단)';

-- ------------------------------------------------------------
-- 3. course_candidate : 지역별 후보 코스(CourseCandidate, E-3)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS course_candidate (
  region_code                       VARCHAR(40)       NOT NULL COMMENT '지역 코드',
  course_id                         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호(코스 서비스 UUID, FK 없음)',
  distance_km                       DECIMAL(6,2)      NULL     COMMENT '거리(km)',
  standard_walk_minutes             SMALLINT UNSIGNED NULL     COMMENT '표준 걷기 시간(분)',
  ascent_level                      VARCHAR(20)       NULL     COMMENT '오르막 정도',
  stair_level                       VARCHAR(20)       NULL     COMMENT '계단 정도',
  shelter_count                     SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '쉼터 수',
  average_shelter_interval_minutes  DECIMAL(6,1)      NULL     COMMENT '쉼터 평균 간격(분)',
  max_shelter_interval_minutes      SMALLINT UNSIGNED NULL     COMMENT '쉼터 최대 간격(분)',
  last_checked_date                 DATE              NULL     COMMENT '마지막 현장 확인 날짜',
  facility_names                    JSON              NOT NULL COMMENT '시설 이름 목록(이유 문장 시설명 검사 허용 목록)',
  received_at                       DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '후보 반영 시각',
  PRIMARY KEY (region_code, course_id),
  KEY idx_course_candidate_course (course_id),
  CONSTRAINT ck_course_candidate_facility CHECK (JSON_VALID(facility_names))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='코스 서비스 안전 필터 통과 후보(E-3) 사본. 지역 단위 통째 교체';

-- ------------------------------------------------------------
-- 4. region_weather_band : 지역 단위 표(날씨 구간 E-4 + 후보 판 번호 E-3, DA-7)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS region_weather_band (
  region_code        VARCHAR(40)  NOT NULL COMMENT '지역 코드',
  weather_band       ENUM('MILD','HOT','COLD','RAINY','WINDY') NULL COMMENT '날씨 구간(코스 WeatherBand 기준, E-4 전이면 NULL)',
  season             ENUM('SPRING','SUMMER','AUTUMN','WINTER') NULL COMMENT '계절(E-4 전이면 NULL)',
  base_time          DATETIME(6)  NULL     COMMENT '구간 기준 시각(= InputVersion.weather_band_at, 더 새 것만 갱신)',
  candidate_version  INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '지역 후보 판 번호(E-3, 0 = 받은 적 없음, 후보 0개여도 유지, DA-7)',
  updated_at         DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (region_code),
  CONSTRAINT ck_region_weather_band_set CHECK (
    (weather_band IS NULL AND season IS NULL AND base_time IS NULL)
    OR (weather_band IS NOT NULL AND season IS NOT NULL AND base_time IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='지역 단위 표: 현재 날씨 구간(E-4) + 지역 후보 판 번호(E-3). 기상청 원본 값 없음';

-- ------------------------------------------------------------
-- 5. walk_record : 걷기 이력(WalkRecord, E-5 · E-6)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS walk_record (
  outing_id         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호(나들이 서비스 UUID, 1회 저장 고유 키)',
  pseudonym_id      VARCHAR(64)       NOT NULL COMMENT '부부 가명 번호',
  course_id         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '걸은 코스 번호',
  completed_to_end  BOOLEAN           NULL     COMMENT '끝까지 마쳤는지(E-5 도착 전이면 NULL)',
  rest_count        SMALLINT UNSIGNED NULL     COMMENT '쉰 횟수(E-5 도착 전이면 NULL)',
  liked             BOOLEAN           NOT NULL DEFAULT FALSE COMMENT '이 길 좋았어요(E-6)',
  recorded_at       DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at        DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (outing_id),
  KEY idx_walk_record_couple_course (pseudonym_id, course_id),
  CONSTRAINT fk_walk_record_couple FOREIGN KEY (pseudonym_id)
    REFERENCES couple_input (pseudonym_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='걷기 이력. 부부 입력이 있을 때만 저장(NFR-C07)';

-- ------------------------------------------------------------
-- 6. recommendation_result : 부부 · 지역별 순위 결과(Recommendation + InputVersion)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_result (
  pseudonym_id       VARCHAR(64)  NOT NULL COMMENT '부부 가명 번호',
  region_code        VARCHAR(40)  NOT NULL COMMENT '지역 코드',
  profile_version    INT UNSIGNED NOT NULL COMMENT 'InputVersion.profile_version',
  candidate_version  INT UNSIGNED NOT NULL COMMENT 'InputVersion.candidate_version',
  weather_band_at    DATETIME(6)  NOT NULL COMMENT 'InputVersion.weather_band_at',
  history_version    INT UNSIGNED NOT NULL COMMENT 'InputVersion.history_version',
  weight_version     VARCHAR(40)  NOT NULL COMMENT '점수 가중치 판(설정 저장소)',
  computed_at        DATETIME(6)  NOT NULL COMMENT '계산 시각(코스 오래됨 판정 기준)',
  PRIMARY KEY (pseudonym_id, region_code),
  UNIQUE KEY uk_recommendation_result_input (pseudonym_id, region_code, profile_version,
                                             candidate_version, weather_band_at, history_version),
  KEY idx_recommendation_result_region (region_code),
  CONSTRAINT fk_recommendation_result_couple FOREIGN KEY (pseudonym_id)
    REFERENCES couple_input (pseudonym_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='최신 순위 결과(Materialized View 원본). 재계산 멱등 키 = uk_recommendation_result_input';

-- ------------------------------------------------------------
-- 7. ranked_course : 결과 안 순위 한 줄(RankedCourse + SentenceKey)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ranked_course (
  pseudonym_id   VARCHAR(64)      NOT NULL COMMENT '부부 가명 번호',
  region_code    VARCHAR(40)      NOT NULL COMMENT '지역 코드',
  rank_no        SMALLINT UNSIGNED NOT NULL COMMENT '순위(RankedCourse.rank, 1부터)',
  course_id      CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호(= SentenceKey.course_id)',
  score          DECIMAL(5,4)     NOT NULL COMMENT '점수 0 ~ 1',
  weather_band   ENUM('MILD','HOT','COLD','RAINY','WINDY') NOT NULL COMMENT 'SentenceKey.weather_band',
  stage          TINYINT UNSIGNED NOT NULL COMMENT 'SentenceKey.stage(1 ~ 3)',
  season         ENUM('SPRING','SUMMER','AUTUMN','WINTER') NOT NULL COMMENT 'SentenceKey.season',
  sentence_type  ENUM('AI','TEMPLATE','COMPARISON_TEMPLATE') NOT NULL COMMENT '이 카드의 문장 종류',
  PRIMARY KEY (pseudonym_id, region_code, rank_no),
  UNIQUE KEY uk_ranked_course_course (pseudonym_id, region_code, course_id),
  CONSTRAINT fk_ranked_course_result FOREIGN KEY (pseudonym_id, region_code)
    REFERENCES recommendation_result (pseudonym_id, region_code) ON DELETE CASCADE,
  CONSTRAINT ck_ranked_course_rank  CHECK (rank_no >= 1),
  CONSTRAINT ck_ranked_course_score CHECK (score BETWEEN 0 AND 1),
  CONSTRAINT ck_ranked_course_stage CHECK (stage BETWEEN 1 AND 3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='결과별 순위 목록. 결과 교체 때 함께 교체';

-- ------------------------------------------------------------
-- 8. comparison_group_assignment : 비교 묶음 배정(한 번 정하면 그대로)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS comparison_group_assignment (
  pseudonym_id         VARCHAR(64) NOT NULL COMMENT '부부 가명 번호',
  in_comparison_group  BOOLEAN     NOT NULL COMMENT 'TRUE면 비교 묶음(문장 틀 고정)',
  assigned_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (pseudonym_id),
  CONSTRAINT fk_comparison_group_couple FOREIGN KEY (pseudonym_id)
    REFERENCES couple_input (pseudonym_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='AI 문장 효과 비교 묶음 배정(UFR-CRSE-030b, NFR-COMM-080b)';

-- ------------------------------------------------------------
-- 9. reason_sentence : 이유 문장(ReasonSentence) = AI 응답 재사용 저장소 + RAG 근거 추적
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reason_sentence (
  course_id             CHAR(36) CHARACTER SET ascii NOT NULL COMMENT 'SentenceKey.course_id',
  weather_band          ENUM('MILD','HOT','COLD','RAINY','WINDY') NOT NULL COMMENT 'SentenceKey.weather_band',
  stage                 TINYINT UNSIGNED NOT NULL COMMENT 'SentenceKey.stage(1 ~ 3)',
  season                ENUM('SPRING','SUMMER','AUTUMN','WINTER') NOT NULL COMMENT 'SentenceKey.season',
  sentence              VARCHAR(80)      NULL     COMMENT '검사 통과 문장(40자 이내). 문장 틀이면 NULL',
  sentence_type         ENUM('AI','TEMPLATE') NOT NULL COMMENT '저장 종류(COMPARISON_TEMPLATE은 부부별이라 저장 안 함)',
  template_reason       ENUM('VALIDATION_LENGTH','VALIDATION_NUMBER','VALIDATION_FORBIDDEN_WORD',
                             'VALIDATION_FACILITY_NAME','GENERATION_FAILED','CIRCUIT_OPEN','COST_LIMIT',
                             'NO_EVIDENCE','CITATION_FAILED')
                                         NULL     COMMENT '틀 사유(NFR-COMM-080a, RAG 2종 포함)',
  input_fingerprint     CHAR(64) CHARACTER SET ascii NOT NULL
                                         COMMENT 'SHA-256 16진 64자(코스 재료 · 지시문 판 · 근거 지문 · 임베딩 설정). 색인 세대 제외',
  evidence_chunk_id     VARCHAR(120)     NULL     COMMENT '근거 청크 ID(RAG, AI 문장이면 필수)',
  evidence_quote        VARCHAR(100)     NULL     COMMENT '인용문 20 ~ 80자(근거 글자 그대로, AI 문장이면 필수)',
  evidence_source       VARCHAR(200)     NULL     COMMENT '출처 표시(attribution + 수집일, AI 문장이면 필수)',
  evidence_fingerprint  CHAR(64) CHARACTER SET ascii NULL
                                         COMMENT '근거 지문(근거 청크 text_hash 정렬 후 SHA-256, AI 문장이면 필수)',
  rag_generation        VARCHAR(40)      NULL     COMMENT '색인 세대(추적용, 지문 · 키에 넣지 않음, AI 문장이면 필수)',
  prompt_version        VARCHAR(40)      NULL     COMMENT '지시문 판(추적용, 지문에도 들어감)',
  generated_at          DATETIME(6)      NOT NULL COMMENT '문장 · 틀 표시 만든 시각',
  updated_at            DATETIME(6)      NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (course_id, weather_band, stage, season),
  KEY idx_reason_sentence_type_reason (sentence_type, template_reason),
  CONSTRAINT ck_reason_sentence_stage CHECK (stage BETWEEN 1 AND 3),
  CONSTRAINT ck_reason_sentence_length CHECK (sentence IS NULL OR CHAR_LENGTH(sentence) <= 40),
  CONSTRAINT ck_reason_sentence_quote CHECK (evidence_quote IS NULL OR CHAR_LENGTH(evidence_quote) BETWEEN 20 AND 80),
  CONSTRAINT ck_reason_sentence_shape CHECK (
    (sentence_type = 'AI' AND sentence IS NOT NULL AND template_reason IS NULL
       AND evidence_chunk_id IS NOT NULL AND evidence_quote IS NOT NULL AND evidence_source IS NOT NULL
       AND evidence_fingerprint IS NOT NULL AND rag_generation IS NOT NULL)
    OR (sentence_type = 'TEMPLATE' AND sentence IS NULL AND template_reason IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='조합 키별 이유 문장 + RAG 근거 추적 칸. 부부 정보 없음. 버린 문장 본문 저장 안 함';

-- ------------------------------------------------------------
-- 10. llm_usage_monthly : 월 LLM 사용량 · 비용(LlmUsageSnapshot)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS llm_usage_monthly (
  month              CHAR(7)         NOT NULL COMMENT '연월 YYYY-MM',
  call_count         INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '실제 LLM 호출 수(성공 · 실패)',
  prompt_tokens      BIGINT UNSIGNED NOT NULL DEFAULT 0,
  completion_tokens  BIGINT UNSIGNED NOT NULL DEFAULT 0,
  cost_usd           DECIMAL(12,6)   NOT NULL DEFAULT 0 COMMENT '누적 비용(USD)',
  latency_avg_ms     INT UNSIGNED    NOT NULL DEFAULT 0,
  latency_p95_ms     INT UNSIGNED    NOT NULL DEFAULT 0,
  request_count      INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '문장 만들기 요청 수',
  reuse_count        INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '재사용 적중 수',
  updated_at         DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (month),
  CONSTRAINT ck_llm_usage_month CHECK (month REGEXP '^[0-9]{4}-[0-9]{2}$'),
  CONSTRAINT ck_llm_usage_reuse CHECK (reuse_count <= request_count)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='월 LLM 사용량(NFR-X07 비용 80% 경보 · 100% 중지 판단)';

-- ------------------------------------------------------------
-- 11. outbox : 아웃박스(OutboxRecord, common-base 공통 모양)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS outbox (
  event_id        CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사건 번호(UUID)',
  event_type      VARCHAR(60)       NOT NULL COMMENT '사건 종류(E-7 · E-8 · E-9 · 측정 사건)',
  schema_version  SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  occurred_at     DATETIME(6)       NOT NULL,
  channel         ENUM('SERVICE_EVENT','INNER_EVENT','DELIVERY_JOB') NOT NULL
                                    COMMENT 'ai-recommend는 SERVICE_EVENT만 사용',
  payload         JSON              NULL     COMMENT '사건 본문(snake_case). clear_payload면 NULL',
  status          ENUM('PENDING','SENT','FAILED') NOT NULL DEFAULT 'PENDING',
  attempt_count   SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  sent_at         DATETIME(6)       NULL     COMMENT '발행 완료 시각',
  last_error      VARCHAR(500)      NULL     COMMENT '마지막 실패 사유',
  created_at      DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (event_id),
  KEY idx_outbox_pending (channel, status, occurred_at),
  KEY idx_outbox_status_sent (status, sent_at),
  CONSTRAINT ck_outbox_payload CHECK (payload IS NULL OR JSON_VALID(payload))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='업무 저장과 같은 트랜잭션으로 적고 중계 작업자가 발행';

-- ------------------------------------------------------------
-- 12. processed_event : 처리한 사건 번호(멱등 소비)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS processed_event (
  event_id      CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '받은 사건 번호',
  event_type    VARCHAR(60) NOT NULL COMMENT '받은 사건 종류(E-1 ~ E-6)',
  processed_at  DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (event_id),
  KEY idx_processed_event_at (processed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='최소 한 번 전달 대비 중복 제거. 사건 반영과 같은 트랜잭션에서 저장';
```

## 주요 쓰기 문장 예시(어댑터 구현 참고)

- `couple_input` 갱신은 `INSERT ... ON DUPLICATE KEY UPDATE`만 사용. `REPLACE INTO`는 행을 지웠다 다시 넣어  
  FK `ON DELETE CASCADE`로 걷기 이력 · 결과 · 비교 묶음이 함께 지워지므로 금지  
- `recommendation_result` 교체: 같은 트랜잭션에서 `ranked_course` 행 삭제 → 결과 행 `ON DUPLICATE KEY UPDATE` →  
  순위 행 일괄 삽입  
- `llm_usage_monthly` 누적: `INSERT ... ON DUPLICATE KEY UPDATE call_count = call_count + VALUES(call_count) ...`  
  한 문장으로 처리(행 잠금으로 작업자 여러 개 동시 누적 안전)  
- `outbox` 꺼내기: `SELECT ... WHERE channel = ? AND status = 'PENDING' ORDER BY occurred_at LIMIT ?  
  FOR UPDATE SKIP LOCKED`(MariaDB 10.6 이상 지원)

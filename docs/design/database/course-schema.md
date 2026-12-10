# 코스 서비스(course) DB 스키마 스크립트

- DBMS: MariaDB 11.4(InnoDB, utf8mb4, utf8mb4_unicode_ci)  
- DB 이름: `course_db`(코스 서비스 전용, 다른 서비스 DB 참조 · 조인 없음)  
- 근거: `docs/design/database/course.md`(테이블 정의), `docs/design/class/course.puml`(엔티티)  
- 시각 칼럼은 모두 UTC 저장(`DATETIME(6)`), 시간대 변환은 애플리케이션이 맡음  
- 열거 값은 `VARCHAR` + `CHECK`(Python Enum 이름 그대로), JSON은 MariaDB `JSON` 별칭(`LONGTEXT` + `JSON_VALID`)  
- UUID 칸은 `CHAR(36) CHARACTER SET ascii`(4개 서비스 같은 형식, 클로니 결정 D 2026-12-11)  
- 다시 실행해도 오류 없음(`IF NOT EXISTS`). 비밀값 없음 — 접속 정보는 환경변수 `DB_DSN` · `DB_PASSWORD`  
- 실행 검증: `mariadb:11.4` 일회용 컨테이너에서 이 파일의 sql 블록 실행, 결과는 `course.md` '검증 결과' 절에 기록

```sql
-- =====================================================================
-- course_db : 코스 서비스 스키마 (MariaDB 11.4)
-- =====================================================================
CREATE DATABASE IF NOT EXISTS course_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE course_db;

-- ---------------------------------------------------------------------
-- 1. weather_grid : 지역 대표 날씨 격자 (WeatherGrid) + 지역 후보 판 번호
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS weather_grid (
  region_code        VARCHAR(32)   NOT NULL COMMENT '추천 지역 코드(^[A-Z0-9-]{2,32}$)',
  grid_x             SMALLINT      NOT NULL COMMENT '기상청 격자 X',
  grid_y             SMALLINT      NOT NULL COMMENT '기상청 격자 Y',
  candidate_version  INT UNSIGNED  NOT NULL DEFAULT 0 COMMENT '지역 후보 판 번호(E-3 발행 때 +1, 행 잠금)',
  created_at         DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at         DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (region_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='지역 대표 날씨 격자 · 지역 후보 판 번호';

-- ---------------------------------------------------------------------
-- 2. course : 코스 (Course + GeoLocation + MeasuredValue + CourseControl 1:1 포함)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS course (
  course_id                   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호(UUID)',
  course_name                 VARCHAR(50)   NOT NULL COMMENT '코스 이름',
  distinguishing_name         VARCHAR(30)   NULL     COMMENT '구별 이름(같은 이름 코스가 있으면 필수)',
  region_code                 VARCHAR(32)   NOT NULL COMMENT '추천 지역 코드',
  status                      VARCHAR(20)   NOT NULL DEFAULT 'REGISTERED' COMMENT 'CourseStatus',
  route_polyline              MEDIUMTEXT    NOT NULL COMMENT '경로 선(인코딩 문자열, GPX 해석 결과)',
  start_lat                   DECIMAL(8,6)  NOT NULL COMMENT '출발점 위도',
  start_lng                   DECIMAL(9,6)  NOT NULL COMMENT '출발점 경도',
  distance_km                 DECIMAL(6,2)  NULL     COMMENT '거리(km), 미확인이면 NULL 가능',
  distance_verification       VARCHAR(20)   NOT NULL COMMENT 'VerificationStatus(거리)',
  ascent_level                VARCHAR(20)   NOT NULL COMMENT 'SlopeLevel(오르막)',
  stair_level                 VARCHAR(20)   NOT NULL COMMENT 'SlopeLevel(계단)',
  photo_keys                  JSON          NOT NULL COMMENT '코스 사진 키 목록(문자열 배열)',
  control_status              VARCHAR(20)   NOT NULL DEFAULT 'UNVERIFIABLE' COMMENT 'ControlStatus',
  control_status_checked_at   DATETIME(6)   NULL     COMMENT '통제 상태 마지막 판정 시각',
  control_status_changed_at   DATETIME(6)   NULL     COMMENT '통제 상태가 바뀐 시각',
  like_count                  INT UNSIGNED  NOT NULL DEFAULT 0 COMMENT '이 길 좋았어요 수(E-6 반영)',
  bundle_version              INT UNSIGNED  NOT NULL DEFAULT 0 COMMENT '현재 코스 묶음 판 번호(CDN)',
  checked_by                  VARCHAR(50)   NOT NULL COMMENT '현장 확인한 사람',
  checked_date                DATE          NOT NULL COMMENT '현장 확인 날짜',
  measured_season             VARCHAR(10)   NOT NULL COMMENT 'Season(표준시간 잰 계절)',
  created_at                  DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at                  DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (course_id),
  UNIQUE KEY uk_course_name_distinct (course_name, distinguishing_name),
  KEY idx_course_region_status (region_code, status),
  CONSTRAINT fk_course_region FOREIGN KEY (region_code) REFERENCES weather_grid (region_code),
  CONSTRAINT ck_course_status CHECK (status IN ('REGISTERED')),
  CONSTRAINT ck_course_lat CHECK (start_lat BETWEEN -90 AND 90),
  CONSTRAINT ck_course_lng CHECK (start_lng BETWEEN -180 AND 180),
  CONSTRAINT ck_course_distance_verif CHECK (distance_verification IN ('CONFIRMED','UNCONFIRMED')),
  CONSTRAINT ck_course_distance_conf CHECK (distance_verification = 'UNCONFIRMED' OR distance_km IS NOT NULL),
  CONSTRAINT ck_course_ascent CHECK (ascent_level IN ('LOW','MEDIUM','HIGH','UNCONFIRMED')),
  CONSTRAINT ck_course_stair CHECK (stair_level IN ('LOW','MEDIUM','HIGH','UNCONFIRMED')),
  CONSTRAINT ck_course_control CHECK (control_status IN ('CONTROLLED','NOT_CONTROLLED','UNVERIFIABLE')),
  CONSTRAINT ck_course_season CHECK (measured_season IN ('SPRING','SUMMER','AUTUMN','WINTER'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='코스(공공 정보 + 운영자 확인 값을 합친 코스 모델)';

-- ---------------------------------------------------------------------
-- 3. course_segment : 쉴곳 사이 구간 (CourseSegment)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS course_segment (
  course_id         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  segment_order     SMALLINT UNSIGNED NOT NULL COMMENT '구간 순서(1부터)',
  from_point_ref    VARCHAR(40)       NOT NULL COMMENT '구간 시작 지점(START 또는 쉼터 client_ref)',
  to_point_ref      VARCHAR(40)       NOT NULL COMMENT '구간 끝 지점(쉼터 client_ref 또는 END)',
  standard_minutes  SMALLINT UNSIGNED NULL     COMMENT '쉴곳 사이 표준 이동시간(분), 등록 시 40 이하',
  measured_by       VARCHAR(50)       NULL     COMMENT '잰 사람',
  measured_date     DATE              NULL     COMMENT '잰 날짜',
  PRIMARY KEY (course_id, segment_order),
  CONSTRAINT fk_segment_course FOREIGN KEY (course_id) REFERENCES course (course_id) ON DELETE CASCADE,
  CONSTRAINT ck_segment_order CHECK (segment_order >= 1),
  CONSTRAINT ck_segment_minutes CHECK (standard_minutes IS NULL OR standard_minutes >= 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='쉴곳 사이 구간 · 표준 이동시간';

-- ---------------------------------------------------------------------
-- 4. course_checkpoint : 구간 안 중간 지점 (Checkpoint)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS course_checkpoint (
  course_id                    CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  segment_order                SMALLINT UNSIGNED NOT NULL COMMENT '구간 순서',
  checkpoint_order             TINYINT UNSIGNED  NOT NULL COMMENT '구간 안 순서(목록 위치, 1 ~ 2)',
  name                         VARCHAR(40)       NOT NULL COMMENT '중간 지점 이름',
  cumulative_standard_minutes  SMALLINT UNSIGNED NOT NULL COMMENT '구간 시작부터 누적 표준시간(분)',
  lat                          DECIMAL(8,6)      NOT NULL COMMENT '위도',
  lng                          DECIMAL(9,6)      NOT NULL COMMENT '경도',
  PRIMARY KEY (course_id, segment_order, checkpoint_order),
  CONSTRAINT fk_checkpoint_segment FOREIGN KEY (course_id, segment_order)
    REFERENCES course_segment (course_id, segment_order) ON DELETE CASCADE,
  CONSTRAINT ck_checkpoint_order CHECK (checkpoint_order BETWEEN 1 AND 2),
  CONSTRAINT ck_checkpoint_minutes CHECK (cumulative_standard_minutes >= 1),
  CONSTRAINT ck_checkpoint_lat CHECK (lat BETWEEN -90 AND 90),
  CONSTRAINT ck_checkpoint_lng CHECK (lng BETWEEN -180 AND 180)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='구간 안 중간 지점(고개 · 꺾이는 곳) 누적 표준시간';

-- ---------------------------------------------------------------------
-- 5. shelter : 쉼터 · 화장실 (Shelter + AccessPath 0..1 포함)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS shelter (
  shelter_id             CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '쉼터 번호(UUID)',
  course_id              CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  client_ref             VARCHAR(40)       NOT NULL COMMENT '등록 요청 안 참조 이름(구간이 가리킴)',
  shelter_type           VARCHAR(20)       NOT NULL COMMENT 'ShelterType',
  name                   VARCHAR(40)       NOT NULL COMMENT '쉼터 고유 이름(AI 시설명 허용 목록)',
  shelter_order          SMALLINT UNSIGNED NOT NULL COMMENT '코스 안 순서',
  lat                    DECIMAL(8,6)      NOT NULL COMMENT '위도',
  lng                    DECIMAL(9,6)      NOT NULL COMMENT '경도',
  is_off_course          TINYINT(1)        NOT NULL DEFAULT 0 COMMENT '코스 밖 시설 여부',
  access_walk_minutes    SMALLINT UNSIGNED NULL     COMMENT '접근로 걷는 시간(분), 접근로 없으면 NULL',
  access_distance_m      INT UNSIGNED      NULL     COMMENT '접근로 거리(m)',
  access_description     VARCHAR(200)      NULL     COMMENT '접근로 설명',
  access_measured_by     VARCHAR(50)       NULL     COMMENT '접근로 잰 사람',
  access_measured_date   DATE              NULL     COMMENT '접근로 잰 날짜',
  availability           VARCHAR(20)       NOT NULL COMMENT 'ShelterAvailability',
  check_status           VARCHAR(20)       NOT NULL DEFAULT 'CONFIRMED' COMMENT 'ShelterCheckStatus',
  last_checked_date      DATE              NULL     COMMENT '마지막 현장 확인 날짜',
  photo_keys             JSON              NOT NULL COMMENT '쉼터 사진 키 목록(문자열 배열)',
  checked_by             VARCHAR(50)       NULL     COMMENT '마지막 확인한 사람',
  created_at             DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at             DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (shelter_id),
  UNIQUE KEY uk_shelter_course_ref (course_id, client_ref),
  KEY idx_shelter_course_order (course_id, shelter_order),
  KEY idx_shelter_last_checked (last_checked_date),
  KEY idx_shelter_check_status (check_status),
  CONSTRAINT fk_shelter_course FOREIGN KEY (course_id) REFERENCES course (course_id) ON DELETE CASCADE,
  CONSTRAINT ck_shelter_type CHECK (shelter_type IN ('TOILET','BENCH','SHADE','TEAHOUSE')),
  CONSTRAINT ck_shelter_avail CHECK (availability IN ('AVAILABLE','UNAVAILABLE','UNCONFIRMED')),
  CONSTRAINT ck_shelter_check CHECK (check_status IN ('CONFIRMED','RECHECKING','RECHECKED')),
  CONSTRAINT ck_shelter_lat CHECK (lat BETWEEN -90 AND 90),
  CONSTRAINT ck_shelter_lng CHECK (lng BETWEEN -180 AND 180),
  CONSTRAINT ck_shelter_access CHECK (
    (access_walk_minutes IS NULL AND access_distance_m IS NULL AND access_description IS NULL
      AND access_measured_by IS NULL AND access_measured_date IS NULL)
    OR (access_walk_minutes >= 1 AND access_measured_by IS NOT NULL AND access_measured_date IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='쉼터 · 화장실 · 벤치 · 그늘 · 찻집과 접근로';

-- ---------------------------------------------------------------------
-- 6. course_license : 코스 공공 정보 이용 조건 (Course.licenses → LicenseInfo)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS course_license (
  course_id      CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  license_order  TINYINT UNSIGNED  NOT NULL COMMENT '목록 순서(1부터)',
  kogl_type      TINYINT UNSIGNED  NOT NULL COMMENT '공공누리 유형 번호(1 ~ 4)',
  agency_name    VARCHAR(100)      NOT NULL COMMENT '출처 기관명',
  dataset_name   VARCHAR(200)      NULL     COMMENT '데이터 이름',
  is_modified    TINYINT(1)        NOT NULL DEFAULT 0 COMMENT '가공 여부(가공함 표시)',
  PRIMARY KEY (course_id, license_order),
  CONSTRAINT fk_license_course FOREIGN KEY (course_id) REFERENCES course (course_id) ON DELETE CASCADE,
  CONSTRAINT ck_license_kogl CHECK (kogl_type BETWEEN 1 AND 4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='코스 상세 출처 · 공공누리 이용 조건 표시용';

-- ---------------------------------------------------------------------
-- 7. control_source : 코스별 통제 정보 출처 (ControlSource)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS control_source (
  course_id          CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  source_type        VARCHAR(30)   NOT NULL COMMENT 'ControlSourceType',
  agency_name        VARCHAR(100)  NOT NULL COMMENT '출처 기관명',
  source_ref         VARCHAR(100)  NULL     COMMENT '출처 쪽 구역 · 탐방로 코드',
  official_site_url  VARCHAR(500)  NULL     COMMENT '공식 사이트 주소',
  check_method       VARCHAR(10)   NOT NULL COMMENT 'CheckMethod(AUTO · MANUAL)',
  is_controlled      TINYINT(1)    NULL     COMMENT '통제 여부(한 번도 확인 못 했으면 NULL)',
  last_success_at    DATETIME(6)   NULL     COMMENT '우리 쪽 마지막 성공 시각(출처별)',
  updated_at         DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (course_id, source_type),
  KEY idx_control_source_type (source_type, check_method),
  CONSTRAINT fk_control_source_course FOREIGN KEY (course_id) REFERENCES course (course_id) ON DELETE CASCADE,
  CONSTRAINT ck_control_source_type CHECK (source_type IN
    ('FOREST_FIRE_RESTRICTION','NATIONAL_PARK_TRAIL','LOCAL_TRAIL_CLOSURE')),
  CONSTRAINT ck_control_source_method CHECK (check_method IN ('AUTO','MANUAL'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='코스별 통제 정보 출처 목록과 출처별 마지막 성공값';

-- ---------------------------------------------------------------------
-- 8. manual_control_check : 운영자 수기 통제 확인 기록 (ManualControlCheck)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS manual_control_check (
  check_id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '기록 번호(대리 키)',
  course_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  source_type          VARCHAR(30)     NOT NULL COMMENT 'ControlSourceType(코스 출처 목록 안)',
  is_controlled        TINYINT(1)      NOT NULL COMMENT '통제 여부',
  checked_at           DATETIME(6)     NOT NULL COMMENT '확인 시각',
  official_notice_url  VARCHAR(500)    NOT NULL COMMENT '확인한 공식 공지 주소',
  operator_id          VARCHAR(64)     NOT NULL COMMENT '확인한 운영자',
  created_at           DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (check_id),
  KEY idx_manual_check_source (course_id, source_type, checked_at),
  KEY idx_manual_check_created (created_at),
  CONSTRAINT fk_manual_check_source FOREIGN KEY (course_id, source_type)
    REFERENCES control_source (course_id, source_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='수기 통제 확인 기록(덧붙이기만)';

-- ---------------------------------------------------------------------
-- 9. source_fetch_result : 출처별 마지막 성공 조회값 (SourceFetchResult + LicenseInfo)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS source_fetch_result (
  source_type      VARCHAR(30)       NOT NULL COMMENT 'ControlSourceType(AUTO 출처만)',
  agency_name      VARCHAR(100)      NOT NULL COMMENT '출처 기관명',
  kogl_type        TINYINT UNSIGNED  NOT NULL COMMENT '공공누리 유형 번호',
  dataset_name     VARCHAR(200)      NULL     COMMENT '데이터 이름',
  is_modified      TINYINT(1)        NOT NULL DEFAULT 0 COMMENT '가공 여부',
  controlled_refs  JSON              NOT NULL COMMENT '통제 중인 구역 · 탐방로 코드 목록',
  fetched_at       DATETIME(6)       NOT NULL COMMENT '마지막 성공 시각',
  updated_at       DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (source_type),
  CONSTRAINT ck_fetch_source_type CHECK (source_type IN
    ('FOREST_FIRE_RESTRICTION','NATIONAL_PARK_TRAIL','LOCAL_TRAIL_CLOSURE')),
  CONSTRAINT ck_fetch_kogl CHECK (kogl_type BETWEEN 1 AND 4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='통제 출처 마지막 성공값(Cache-Aside 저장소, 출처당 1행)';

-- ---------------------------------------------------------------------
-- 10. public_trail_info : 정기 갱신으로 받은 공공 코스 정보 (PublicTrailInfo + LicenseInfo)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public_trail_info (
  trail_ref     VARCHAR(100)      NOT NULL COMMENT '공공 데이터 쪽 길 코드',
  trail_name    VARCHAR(100)      NOT NULL COMMENT '공공 데이터 길 이름',
  region_code   VARCHAR(32)       NOT NULL COMMENT '추천 지역 코드',
  kogl_type     TINYINT UNSIGNED  NOT NULL COMMENT '공공누리 유형 번호',
  agency_name   VARCHAR(100)      NOT NULL COMMENT '출처 기관명',
  dataset_name  VARCHAR(200)      NULL     COMMENT '데이터 이름',
  is_modified   TINYINT(1)        NOT NULL DEFAULT 0 COMMENT '가공 여부',
  updated_at    DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (trail_ref),
  KEY idx_public_trail_region (region_code),
  CONSTRAINT ck_public_trail_kogl CHECK (kogl_type BETWEEN 1 AND 4)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='공공 코스 정보(등록 때 코스 모델에 합침)';

-- ---------------------------------------------------------------------
-- 11. weather_snapshot : 지역 날씨 저장값 (WeatherSnapshot)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS weather_snapshot (
  region_code         VARCHAR(32)   NOT NULL COMMENT '추천 지역 코드',
  weather_band        VARCHAR(10)   NOT NULL COMMENT 'WeatherBand',
  season              VARCHAR(10)   NOT NULL COMMENT 'Season',
  has_severe_warning  TINYINT(1)    NOT NULL DEFAULT 0 COMMENT '특보 여부',
  warning_types       JSON          NOT NULL COMMENT 'WarningType 목록',
  base_time           DATETIME(6)   NOT NULL COMMENT '기상청 발표 기준 시각',
  saved_at            DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (region_code),
  CONSTRAINT fk_weather_snapshot_grid FOREIGN KEY (region_code) REFERENCES weather_grid (region_code),
  CONSTRAINT ck_weather_band CHECK (weather_band IN ('MILD','HOT','COLD','RAINY','WINDY')),
  CONSTRAINT ck_weather_season CHECK (season IN ('SPRING','SUMMER','AUTUMN','WINTER'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='지역 날씨 저장값(Cache-Aside 저장소, 지역당 1행 덮어쓰기)';

-- ---------------------------------------------------------------------
-- 12. recommendation_view : AI 추천 결과 사본 머리 (RecommendationView)
--     규칙: computed_at이 늦은 쪽이 이김, candidate_version은 오래됨 판정용
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_view (
  pseudonym_id       VARCHAR(64)   NOT NULL COMMENT '가명 번호(부부 번호 아님)',
  region_code        VARCHAR(32)   NOT NULL COMMENT '추천 지역 코드',
  computed_at        DATETIME(6)   NOT NULL COMMENT 'AI 계산 시각 — 더 늦은 값만 교체(새것 판정 키)',
  candidate_version  INT UNSIGNED  NOT NULL COMMENT '계산에 쓴 지역 후보 판 — 현재 판보다 낮으면 오래됨',
  weight_version     VARCHAR(32)   NOT NULL COMMENT '가중치 판',
  replaced_at        DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (pseudonym_id, region_code),
  KEY idx_view_region_candidate (region_code, candidate_version),
  KEY idx_view_computed_at (computed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='AI 추천 결과 사본(Materialized View, 가명 번호 · 지역당 1행)';

-- ---------------------------------------------------------------------
-- 13. recommendation_view_entry : 사본 순위 한 줄 (RankedEntry + SentenceComboKey 참조)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_view_entry (
  pseudonym_id           VARCHAR(64)       NOT NULL COMMENT '가명 번호',
  region_code            VARCHAR(32)       NOT NULL COMMENT '추천 지역 코드',
  rank_no                SMALLINT UNSIGNED NOT NULL COMMENT '순위(1부터)',
  course_id              CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호(사본, FK 없음)',
  score                  DOUBLE            NOT NULL COMMENT '규칙 점수',
  sentence_weather_band  VARCHAR(10)       NOT NULL COMMENT '문장 조합 키: 날씨 구간',
  sentence_stage         TINYINT UNSIGNED  NOT NULL COMMENT '문장 조합 키: 체력 단계',
  sentence_season        VARCHAR(10)       NOT NULL COMMENT '문장 조합 키: 계절',
  sentence_type          VARCHAR(30)       NOT NULL COMMENT 'SentenceType(AI · TEMPLATE · COMPARISON_TEMPLATE)',
  PRIMARY KEY (pseudonym_id, region_code, rank_no),
  UNIQUE KEY uk_view_entry_course (pseudonym_id, region_code, course_id),
  CONSTRAINT fk_view_entry_view FOREIGN KEY (pseudonym_id, region_code)
    REFERENCES recommendation_view (pseudonym_id, region_code) ON DELETE CASCADE,
  CONSTRAINT ck_view_entry_rank CHECK (rank_no >= 1),
  CONSTRAINT ck_view_entry_band CHECK (sentence_weather_band IN ('MILD','HOT','COLD','RAINY','WINDY')),
  CONSTRAINT ck_view_entry_stage CHECK (sentence_stage >= 1),
  CONSTRAINT ck_view_entry_season CHECK (sentence_season IN ('SPRING','SUMMER','AUTUMN','WINTER')),
  CONSTRAINT ck_view_entry_type CHECK (sentence_type IN ('AI','TEMPLATE','COMPARISON_TEMPLATE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='AI 추천 사본 순위 목록';

-- ---------------------------------------------------------------------
-- 14. reason_sentence : 이유 문장 사본 (ReasonSentence, PK = SentenceComboKey)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reason_sentence (
  course_id        CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '조합 키: 코스 번호(사본, FK 없음)',
  weather_band     VARCHAR(10)       NOT NULL COMMENT '조합 키: 날씨 구간',
  stage            TINYINT UNSIGNED  NOT NULL COMMENT '조합 키: 체력 단계',
  season           VARCHAR(10)       NOT NULL COMMENT '조합 키: 계절',
  sentence         VARCHAR(500)      NULL     COMMENT '이유 문장(틀로 대체되면 NULL)',
  sentence_type    VARCHAR(30)       NOT NULL COMMENT 'SentenceType',
  template_reason  VARCHAR(100)      NULL     COMMENT 'TemplateReason(문장 틀로 대체한 까닭, E-9 9값)',
  generated_at     DATETIME(6)       NOT NULL COMMENT '생성 시각 — 더 늦은 값만 덮어씀',
  replaced_at      DATETIME(6)       NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (course_id, weather_band, stage, season),
  CONSTRAINT ck_sentence_band CHECK (weather_band IN ('MILD','HOT','COLD','RAINY','WINDY')),
  CONSTRAINT ck_sentence_stage CHECK (stage >= 1),
  CONSTRAINT ck_sentence_season CHECK (season IN ('SPRING','SUMMER','AUTUMN','WINTER')),
  CONSTRAINT ck_sentence_type CHECK (sentence_type IN ('AI','TEMPLATE','COMPARISON_TEMPLATE')),
  CONSTRAINT ck_sentence_reason CHECK (template_reason IS NULL OR template_reason IN (
    'VALIDATION_LENGTH','VALIDATION_NUMBER','VALIDATION_FORBIDDEN_WORD','VALIDATION_FACILITY_NAME',
    'GENERATION_FAILED','CIRCUIT_OPEN','COST_LIMIT','NO_EVIDENCE','CITATION_FAILED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='이유 문장 사본(Materialized View, 조합 키당 1행)';

-- ---------------------------------------------------------------------
-- 15. saved_course : 다음에 갈 길로 담은 코스 (SavedCourse)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS saved_course (
  couple_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호(회원 서비스 값, FK 없음)',
  course_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  planned_date  DATE         NULL     COMMENT '갈 날짜(없을 수 있음)',
  saved_at      DATETIME(6)  NOT NULL COMMENT '담은 시각(다시 담으면 갱신)',
  PRIMARY KEY (couple_id, course_id),
  KEY idx_saved_course_course (course_id),
  CONSTRAINT fk_saved_course_course FOREIGN KEY (course_id) REFERENCES course (course_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='부부가 담은 코스(같은 코스 두 번 담기 → 1건, 날짜만 바꿈)';

-- ---------------------------------------------------------------------
-- 16. pass_interest : 이용권 기능 관심 기록 (PassInterest)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pass_interest (
  couple_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호(FK 없음)',
  feature_code  VARCHAR(50)  NOT NULL COMMENT '기능 코드(^[A-Z][A-Z0-9_]{1,49}$)',
  recorded_at   DATETIME(6)  NOT NULL COMMENT '처음 누른 시각',
  PRIMARY KEY (couple_id, feature_code),
  KEY idx_pass_interest_feature (feature_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='이용권 기능 관심(같은 기능 두 번 → 1건)';

-- ---------------------------------------------------------------------
-- 17. shelter_report_group : 쉼터 현장 제보 묶음 (ShelterReportGroup)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS shelter_report_group (
  report_group_id    CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '제보 묶음 번호(UUID)',
  shelter_id         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '쉼터 번호',
  report_type        VARCHAR(10)       NOT NULL COMMENT 'ReportType(LOCKED · GONE)',
  report_count       INT UNSIGNED      NOT NULL DEFAULT 1 COMMENT '같은 쉼터 · 같은 종류 제보 횟수',
  first_reported_at  DATETIME(6)       NOT NULL COMMENT '첫 제보 시각',
  last_reported_at   DATETIME(6)       NOT NULL COMMENT '마지막 제보 시각',
  resolved_by        VARCHAR(64)       NULL     COMMENT '처리한 운영자',
  resolved_at        DATETIME(6)       NULL     COMMENT '처리 시각(NULL = 처리 전)',
  open_marker        TINYINT AS (IF(resolved_at IS NULL, 1, NULL)) STORED
                       COMMENT '처리 전이면 1, 처리 후 NULL(처리 전 묶음 1개 보장용)',
  PRIMARY KEY (report_group_id),
  UNIQUE KEY uk_report_open (shelter_id, report_type, open_marker),
  KEY idx_report_pending (resolved_at, last_reported_at),
  CONSTRAINT fk_report_shelter FOREIGN KEY (shelter_id) REFERENCES shelter (shelter_id) ON DELETE CASCADE,
  CONSTRAINT ck_report_type CHECK (report_type IN ('LOCKED','GONE')),
  CONSTRAINT ck_report_count CHECK (report_count >= 1),
  CONSTRAINT ck_report_resolved CHECK ((resolved_at IS NULL) = (resolved_by IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='쉼터 현장 제보 묶음(부부 번호 남기지 않음)';

-- ---------------------------------------------------------------------
-- 18. daily_shelter_check : 일일 쉼터 확인 기한 점검 결과 (DailyShelterCheck)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS daily_shelter_check (
  run_id               VARCHAR(64)   NOT NULL COMMENT '작업 실행 번호(재실행 멱등)',
  checked_on           DATE          NOT NULL COMMENT '점검 날짜',
  recent_check_ratio   DECIMAL(5,4)  NOT NULL COMMENT '마지막 확인 3개월 안 비율(0 ~ 1)',
  overdue_shelter_ids  JSON          NOT NULL COMMENT '기한 지난 쉼터 번호 목록',
  created_at           DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (run_id),
  KEY idx_daily_check_latest (checked_on, created_at),
  CONSTRAINT ck_daily_check_ratio CHECK (recent_check_ratio BETWEEN 0 AND 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='일일 쉼터 확인 점검 결과(NFR-D02 지표)';

-- ---------------------------------------------------------------------
-- 19. operation_log : 운영자 조작 기록 (OperationLog)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS operation_log (
  log_id       BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '기록 번호(대리 키)',
  operator_id  VARCHAR(64)     NOT NULL COMMENT '운영자',
  action       VARCHAR(50)     NOT NULL COMMENT '조작 종류',
  target_id    VARCHAR(64)     NOT NULL COMMENT '대상 번호(코스 · 쉼터 등)',
  detail       JSON            NOT NULL COMMENT '조작 내용(탈락 사유 포함)',
  occurred_at  DATETIME(6)     NOT NULL COMMENT '조작 시각',
  PRIMARY KEY (log_id),
  KEY idx_oplog_target (target_id, occurred_at),
  KEY idx_oplog_operator (operator_id, occurred_at),
  KEY idx_oplog_occurred (occurred_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='운영자 조작 기록(덧붙이기만, 2년 이상 보관)';

-- ---------------------------------------------------------------------
-- 20. outbox : 아웃박스 (OutboxRecord, common-base 표준)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS outbox (
  event_id        CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사건 번호(UUID, 멱등 키)',
  event_type      VARCHAR(100)      NOT NULL COMMENT '사건 종류',
  schema_version  SMALLINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '사건 스키마 판',
  occurred_at     DATETIME(6)       NOT NULL COMMENT '아웃박스에 적은 시각',
  channel         VARCHAR(20)       NOT NULL COMMENT 'OutboxChannel',
  payload         JSON              NULL     COMMENT '실림 내용(clear_payload면 NULL)',
  status          VARCHAR(10)       NOT NULL DEFAULT 'PENDING' COMMENT 'OutboxStatus',
  attempt_count   SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '보내기 시도 횟수',
  sent_at         DATETIME(6)       NULL     COMMENT '보낸 시각',
  last_error      VARCHAR(500)      NULL     COMMENT '마지막 실패 사유(mark_failed, 4개 서비스 같은 이름)',
  PRIMARY KEY (event_id),
  KEY idx_outbox_pending (channel, status, occurred_at),
  KEY idx_outbox_cleanup (status, sent_at),
  CONSTRAINT ck_outbox_channel CHECK (channel IN ('SERVICE_EVENT','INNER_EVENT','DELIVERY_JOB')),
  CONSTRAINT ck_outbox_status CHECK (status IN ('PENDING','SENT','FAILED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='아웃박스(업무 저장과 같은 트랜잭션으로 적음)';

-- ---------------------------------------------------------------------
-- 21. processed_event : 처리한 사건 번호 (멱등 소비, common-base 표준)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS processed_event (
  event_id      CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '처리한 사건 번호 · 쉼터 제보 번호',
  event_type    VARCHAR(100)  NOT NULL COMMENT '사건 종류',
  processed_at  DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '처리 시각',
  PRIMARY KEY (event_id),
  KEY idx_processed_at (processed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='처리한 사건 번호(중복 반영 막기)';
```

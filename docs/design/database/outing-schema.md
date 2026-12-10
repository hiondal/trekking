# 나들이 서비스(outing) DB 스키마 스크립트

- DBMS: MariaDB 11.4(InnoDB, utf8mb4_unicode_ci)  
- DB 이름: `outing_db`  
- 근거: `docs/design/database/outing.md`(테이블 정의 · 키 · 보유 기간), `docs/design/class/outing.puml`(엔티티)  
- 시각 칸(`DATETIME(3)`)은 UTC로 저장, 날짜 칸(`DATE`: outing_date · expires_on · base_date)은 한국 날짜(KST)  
- 열거 값은 `VARCHAR` + `CHECK`로 둠(값 추가 때 표 재구성 없이 CHECK만 교체)  
- UUID 칸은 `CHAR(36) CHARACTER SET ascii`(4개 서비스 같은 형식, 클로니 결정 D 2026-12-11)  
- 계정 · 권한(GRANT)과 비밀번호는 이 스크립트에 넣지 않음. 계정 나눔은 `outing.md` '7. 접근 권한' 절, 접속 정보는  
  환경변수(`DB_DSN`, `LOCATION_DB_DSN`)로만 받음  
- 실행 검증: 일회용 컨테이너 `mariadb:11.4`에서 아래 sql 블록 전체를 실행해 오류 0건 확인(결과는 `outing.md` 9절)  

## 1. 데이터베이스

```sql
CREATE DATABASE IF NOT EXISTS outing_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE outing_db;
```

## 2. 걷기 묶음(walk)

```sql
-- 나들이(Outing)
CREATE TABLE IF NOT EXISTS outing (
  outing_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호(UUID)',
  couple_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호(회원 서비스 발급, FK 없음)',
  pseudonym_id         VARCHAR(64)  NOT NULL COMMENT '가명 번호(S-3 응답 고정)',
  course_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호(코스 서비스, FK 없음)',
  course_name          VARCHAR(100) NULL     COMMENT '시작 때 코스 이름 사본',
  bundle_version       INT          NOT NULL COMMENT '코스 묶음 판 번호',
  start_request_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '함께 시작 요청 번호(멱등)',
  status               VARCHAR(20)  NOT NULL COMMENT 'OutingStatus',
  pacesetter_person_id VARCHAR(64)  NOT NULL COMMENT '판정 기준 참여자(걸음이 느린 분)',
  departure_check      VARCHAR(12)  NOT NULL COMMENT 'DepartureCheck',
  weather_warning      BOOLEAN      NOT NULL DEFAULT FALSE COMMENT '시작 때 기상 특보 여부',
  config_version       INT          NOT NULL COMMENT '고정한 설정 판 번호',
  policy               JSON         NOT NULL COMMENT '고정한 설정 값 묶음',
  requested_at         DATETIME(3)  NOT NULL COMMENT '시작 요청 시각(UTC)',
  started_at           DATETIME(3)  NULL     COMMENT '함께 시작 시각(UTC)',
  ended_at             DATETIME(3)  NULL     COMMENT '종료 · 중단 시각(UTC)',
  last_correction_at   DATETIME(3)  NULL     COMMENT '마지막 보정 위치 전달 시각(UTC)',
  open_flag            TINYINT AS (
    CASE WHEN status IN ('WAITING_PARTNER', 'WAITING_READY', 'IN_PROGRESS') THEN 1 END
  ) PERSISTENT COMMENT '진행 중이면 1, 끝났으면 NULL(부부당 진행 중 1건 고유 키용)',
  PRIMARY KEY (outing_id),
  UNIQUE KEY uk_outing_start_request (start_request_id),
  UNIQUE KEY uk_outing_open_couple (couple_id, open_flag),
  KEY ix_outing_couple_requested (couple_id, requested_at),
  CONSTRAINT ck_outing_status CHECK (status IN
    ('WAITING_PARTNER', 'WAITING_READY', 'IN_PROGRESS', 'ENDED', 'STOPPED')),
  CONSTRAINT ck_outing_departure CHECK (departure_check IN ('CONFIRMED', 'UNVERIFIED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='나들이(걷기 묶음)';

-- 참여자(Participant, MeasuredRecord는 measured_* 칸으로 펼침)
CREATE TABLE IF NOT EXISTS outing_participant (
  outing_id                CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  person_id                VARCHAR(64)  NOT NULL COMMENT '사람 번호(회원 발급)',
  status                   VARCHAR(10)  NOT NULL COMMENT 'ParticipantStatus',
  device_tokens            JSON         NOT NULL COMMENT '푸시 기기 주소 목록(S-3 고정)',
  child_visibility         JSON         NOT NULL COMMENT '자녀 번호별 켠 공개 항목(S-3 고정)',
  location_consent_version VARCHAR(32)  NULL     COMMENT '위치 동의 판',
  permissions_granted      BOOLEAN      NOT NULL DEFAULT FALSE COMMENT '휴대폰 위치 권한 허용',
  location_visible_to_partner BOOLEAN   NOT NULL DEFAULT FALSE COMMENT '배우자에게 내 위치 보임(기본 꺼짐)',
  ready_at                 DATETIME(3)  NULL     COMMENT '준비 시각',
  last_activity_at         DATETIME(3)  NULL     COMMENT '마지막 활동 시각(무응답 판정)',
  collection_stopped_at    DATETIME(3)  NULL     COMMENT '위치 수집 멈춤 시각',
  consent_withdrawn_at     DATETIME(3)  NULL     COMMENT '위치 동의 철회 시각',
  finish_request_id        CHAR(36) CHARACTER SET ascii NULL     COMMENT '마침 요청 번호(멱등)',
  finish_type              VARCHAR(12)  NULL     COMMENT 'FinishType',
  finished_at              DATETIME(3)  NULL     COMMENT '마친 시각',
  measured_walked_minutes  INT          NULL     COMMENT '휴대폰 측정 걸은 시간(분)',
  measured_distance_meters INT          NULL     COMMENT '휴대폰 측정 거리(m)',
  measured_rest_count      INT          NULL     COMMENT '휴대폰 측정 쉼 횟수',
  location_notice_seen     BOOLEAN      NOT NULL DEFAULT FALSE COMMENT '위치 보임 통보 표시 여부',
  memory_map_consented_at  DATETIME(3)  NULL     COMMENT '추억 지도 1년 남기기 동의 시각',
  PRIMARY KEY (outing_id, person_id),
  KEY ix_participant_person_status (person_id, status),
  KEY ix_participant_inactive (status, last_activity_at),
  CONSTRAINT fk_participant_outing FOREIGN KEY (outing_id) REFERENCES outing (outing_id),
  CONSTRAINT ck_participant_status CHECK (status IN
    ('INVITED', 'READY', 'WALKING', 'CHECKING', 'FINISHED', 'STOPPED')),
  CONSTRAINT ck_participant_finish_type CHECK (finish_type IS NULL OR finish_type IN
    ('ARRIVAL', 'MIDWAY', 'NO_RESPONSE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='나들이 참여자';

-- 멈춤 구간(PauseWindow)
CREATE TABLE IF NOT EXISTS participant_pause_window (
  outing_id   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  person_id   VARCHAR(64) NOT NULL COMMENT '사람 번호',
  paused_at   DATETIME(3) NOT NULL COMMENT '잠깐 멈춤 시각',
  resumed_at  DATETIME(3) NULL     COMMENT '다시 켠 시각(NULL = 멈춤 중)',
  PRIMARY KEY (outing_id, person_id, paused_at),
  CONSTRAINT fk_pause_participant FOREIGN KEY (outing_id, person_id)
    REFERENCES outing_participant (outing_id, person_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='위치 수집 멈춤 구간';

-- 쉼(Rest)
CREATE TABLE IF NOT EXISTS outing_rest (
  rest_id      VARCHAR(64) NOT NULL COMMENT '쉼 번호(휴대폰 생성, 중복 제거 키)',
  outing_id    CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  person_id    VARCHAR(64) NOT NULL COMMENT '쉰 사람',
  rest_stop_id VARCHAR(64) NOT NULL COMMENT '쉼터 번호(코스 묶음 값)',
  started_at   DATETIME(3) NOT NULL COMMENT '쉼 시작 시각',
  PRIMARY KEY (rest_id),
  KEY ix_rest_outing_person (outing_id, person_id),
  CONSTRAINT fk_rest_outing FOREIGN KEY (outing_id) REFERENCES outing (outing_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='쉼';

-- 쉬어가자 알림(RestAlert)
CREATE TABLE IF NOT EXISTS rest_alert (
  alert_id        VARCHAR(64) NOT NULL COMMENT '알림 번호(휴대폰 판정 생성)',
  outing_id       CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  rest_stop_id    VARCHAR(64) NOT NULL COMMENT '쉼터 번호',
  target          VARCHAR(16) NOT NULL COMMENT 'AlertTarget',
  status          VARCHAR(14) NOT NULL COMMENT 'AlertStatus',
  decided_at      DATETIME(3) NOT NULL COMMENT '휴대폰 판정 시각',
  acknowledged_at DATETIME(3) NULL     COMMENT '확인 시각',
  resent_at       DATETIME(3) NULL     COMMENT '재알림 시각',
  PRIMARY KEY (alert_id),
  KEY ix_alert_outing (outing_id, decided_at),
  CONSTRAINT fk_alert_outing FOREIGN KEY (outing_id) REFERENCES outing (outing_id),
  CONSTRAINT ck_alert_target CHECK (target IN ('STRONGER_FIRST', 'BOTH', 'SIMULTANEOUS')),
  CONSTRAINT ck_alert_status CHECK (status IN ('SENT', 'ACKNOWLEDGED', 'RESENT'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='쉬어가자 알림';

-- '우리 쉼' 신호(RestSignal) — 누른 사람 · 까닭 칸 없음(NFR-C05)
CREATE TABLE IF NOT EXISTS rest_signal (
  signal_id   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '신호 번호(휴대폰 생성 UUID)',
  outing_id   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  pressed_at  DATETIME(3) NOT NULL COMMENT '누른 시각',
  recorded_at DATETIME(3) NOT NULL COMMENT '서버 기록 시각',
  PRIMARY KEY (signal_id),
  KEY ix_signal_outing_pressed (outing_id, pressed_at),
  CONSTRAINT fk_signal_outing FOREIGN KEY (outing_id) REFERENCES outing (outing_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='우리 쉼 신호';

-- 예약 표(ScheduleJob) — 작업자가 SKIP LOCKED로 가져감
CREATE TABLE IF NOT EXISTS schedule_job (
  job_id     VARCHAR(64) NOT NULL COMMENT '예약 번호',
  kind       VARCHAR(20) NOT NULL COMMENT 'ScheduleKind',
  outing_id  CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호(FK 없음: 보유 기간 삭제 예약이 나들이보다 오래 남음)',
  person_id  VARCHAR(64) NULL     COMMENT '대상 사람',
  ref_id     VARCHAR(64) NULL     COMMENT '참조 번호(알림 번호 등)',
  due_at     DATETIME(3) NOT NULL COMMENT '실행 예정 시각',
  status     VARCHAR(10) NOT NULL DEFAULT 'PENDING' COMMENT 'ScheduleStatus',
  payload    JSON        NOT NULL COMMENT '작업 실림',
  PRIMARY KEY (job_id),
  KEY ix_schedule_due (status, kind, due_at),
  KEY ix_schedule_outing (outing_id, kind, status),
  CONSTRAINT ck_schedule_kind CHECK (kind IN
    ('UNCONFIRMED_ALERT', 'NO_RESPONSE_STOP', 'SURVEY_REMINDER', 'RETENTION_DELETE')),
  CONSTRAINT ck_schedule_status CHECK (status IN ('PENDING', 'DONE', 'CANCELLED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='DB 예약 표';
```

## 3. 위치 저장 칸(walk, 따로 된 계정 · 암호 저장 · 월 파티션)

```sql
-- 위치 점(StoredLocationPoint) — 좌표는 앱에서 암호화한 coord_cipher로만 저장(NFR-S05)
-- 파티션: recorded_at 월 단위 RANGE. 모든 고유 키에 파티션 칸이 들어가야 하므로 PK에 recorded_at 포함
-- (같은 점을 다시 보내면 person_id · seq · recorded_at이 같아 멱등 유지)
CREATE TABLE IF NOT EXISTS location_point (
  person_id               VARCHAR(64)   NOT NULL COMMENT '사람 번호',
  seq                     BIGINT        NOT NULL COMMENT '휴대폰 점 순번(사람별 증가)',
  recorded_at             DATETIME(3)   NOT NULL COMMENT '휴대폰 측정 시각(UTC, 파티션 키)',
  outing_id               CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호(FK 없음: 파티션 표)',
  coord_cipher            VARBINARY(96) NOT NULL COMMENT '암호화한 위도 · 경도(AES-256-GCM, 키 판 머리 포함)',
  accuracy_meters         DECIMAL(6,1)  NOT NULL COMMENT '정확도(m)',
  active                  BOOLEAN       NOT NULL DEFAULT TRUE COMMENT '수집 중 점 여부',
  excluded_from_judgement BOOLEAN       NOT NULL DEFAULT FALSE COMMENT '정확도 초과로 판정 제외',
  expires_on              DATE          NOT NULL COMMENT '삭제 예정일(KST). 저장 때 기록일 + 90일 임시값, 종료 · 추억 지도 동의 때 늘림',
  PRIMARY KEY (person_id, seq, recorded_at),
  KEY ix_location_route (outing_id, person_id, seq),
  KEY ix_location_expiry (expires_on, recorded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='위치 점(따로 된 저장 칸)'
PARTITION BY RANGE (TO_DAYS(recorded_at)) (
  PARTITION p_before_202701 VALUES LESS THAN (TO_DAYS('2027-01-01')),
  PARTITION p202701 VALUES LESS THAN (TO_DAYS('2027-02-01')),
  PARTITION p202702 VALUES LESS THAN (TO_DAYS('2027-03-01')),
  PARTITION p202703 VALUES LESS THAN (TO_DAYS('2027-04-01')),
  PARTITION p202704 VALUES LESS THAN (TO_DAYS('2027-05-01')),
  PARTITION p202705 VALUES LESS THAN (TO_DAYS('2027-06-01')),
  PARTITION p202706 VALUES LESS THAN (TO_DAYS('2027-07-01')),
  PARTITION p202707 VALUES LESS THAN (TO_DAYS('2027-08-01')),
  PARTITION p202708 VALUES LESS THAN (TO_DAYS('2027-09-01')),
  PARTITION p202709 VALUES LESS THAN (TO_DAYS('2027-10-01')),
  PARTITION p202710 VALUES LESS THAN (TO_DAYS('2027-11-01')),
  PARTITION p202711 VALUES LESS THAN (TO_DAYS('2027-12-01')),
  PARTITION p202712 VALUES LESS THAN (TO_DAYS('2028-01-01')),
  PARTITION p_future VALUES LESS THAN MAXVALUE
);
```

## 4. 확인자료 · 운영자 조작 기록(덧붙이기 전용, 연 파티션)

```sql
-- 위치정보 확인자료(LocationAuditEntry) — 삭제 대상 아님, 보존 기간 지난 해는 파티션째 정리
CREATE TABLE IF NOT EXISTS location_audit (
  audit_seq      BIGINT      NOT NULL AUTO_INCREMENT COMMENT '저장용 순번(엔티티 칸 아님)',
  occurred_at    DATETIME(3) NOT NULL COMMENT '일어난 시각(UTC, 파티션 키)',
  outing_id      CHAR(36) CHARACTER SET ascii NULL     COMMENT '나들이 번호(동의 · 철회는 NULL 가능)',
  person_id      VARCHAR(64) NOT NULL COMMENT '정보 주체 사람 번호',
  kind           VARCHAR(24) NOT NULL COMMENT 'AuditKind',
  detail         JSON        NOT NULL COMMENT '부가 정보(좌표 없음)',
  withdrawn_mark BOOLEAN     NOT NULL DEFAULT FALSE COMMENT '동의 철회분 표시',
  PRIMARY KEY (audit_seq, occurred_at),
  KEY ix_audit_person (person_id, occurred_at),
  KEY ix_audit_outing (outing_id, kind),
  CONSTRAINT ck_audit_kind CHECK (kind IN (
    'LOCATION_CONSENT', 'COLLECTION_START', 'VISIBLE_TO_PARTNER', 'PAUSE', 'RESUME',
    'COLLECTION_STOP', 'PROVIDED_TO_PARTNER', 'NOTICE_SEEN', 'DESTROYED', 'CONSENT_WITHDRAWN'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='위치정보 확인자료(덧붙이기 전용)'
PARTITION BY RANGE (TO_DAYS(occurred_at)) (
  PARTITION p2026 VALUES LESS THAN (TO_DAYS('2027-01-01')),
  PARTITION p2027 VALUES LESS THAN (TO_DAYS('2028-01-01')),
  PARTITION p2028 VALUES LESS THAN (TO_DAYS('2029-01-01')),
  PARTITION p2029 VALUES LESS THAN (TO_DAYS('2030-01-01')),
  PARTITION p_future VALUES LESS THAN MAXVALUE
);

CREATE TRIGGER IF NOT EXISTS trg_location_audit_no_update BEFORE UPDATE ON location_audit FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'location_audit is append-only';
CREATE TRIGGER IF NOT EXISTS trg_location_audit_no_delete BEFORE DELETE ON location_audit FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'location_audit is append-only';

-- 운영자 조작 기록(AdminActionEntry) — 2년 이상 보관(NFR-S07)
CREATE TABLE IF NOT EXISTS admin_action_log (
  action_seq        BIGINT      NOT NULL AUTO_INCREMENT COMMENT '저장용 순번(엔티티 칸 아님)',
  acted_at          DATETIME(3) NOT NULL COMMENT '조작 시각(UTC, 파티션 키)',
  operator_id       VARCHAR(64) NOT NULL COMMENT '처리 운영자',
  request_type      VARCHAR(32) NOT NULL COMMENT 'AdminRequestType',
  target_person_id  VARCHAR(64) NULL     COMMENT '대상 사람',
  target_outing_id  CHAR(36) CHARACTER SET ascii NULL     COMMENT '대상 나들이',
  base_date         DATE        NULL     COMMENT '일괄 삭제 기준일(KST)',
  rights_request_id VARCHAR(64) NOT NULL COMMENT '권리 요청 접수 번호',
  PRIMARY KEY (action_seq, acted_at),
  KEY ix_admin_operator (operator_id, acted_at),
  KEY ix_admin_target_person (target_person_id, acted_at),
  CONSTRAINT ck_admin_request_type CHECK (request_type IN (
    'DELETE_LOCATION_HISTORY', 'WITHDRAW_LOCATION_CONSENT', 'DISABLE_MEMORY_MAP', 'BULK_DELETE_EXPIRED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='운영자 조작 기록(덧붙이기 전용)'
PARTITION BY RANGE (TO_DAYS(acted_at)) (
  PARTITION p2026 VALUES LESS THAN (TO_DAYS('2027-01-01')),
  PARTITION p2027 VALUES LESS THAN (TO_DAYS('2028-01-01')),
  PARTITION p2028 VALUES LESS THAN (TO_DAYS('2029-01-01')),
  PARTITION p2029 VALUES LESS THAN (TO_DAYS('2030-01-01')),
  PARTITION p_future VALUES LESS THAN MAXVALUE
);

CREATE TRIGGER IF NOT EXISTS trg_admin_action_no_update BEFORE UPDATE ON admin_action_log FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'admin_action_log is append-only';
CREATE TRIGGER IF NOT EXISTS trg_admin_action_no_delete BEFORE DELETE ON admin_action_log FOR EACH ROW
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'admin_action_log is append-only';
```

## 5. 기록 묶음(record)

```sql
-- 나들이 기록(OutingRecord, values는 walked_minutes · distance_meters · rest_count로 펼침)
CREATE TABLE IF NOT EXISTS outing_record (
  outing_id                   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호(걷기 묶음 사건으로 받음, FK 없음)',
  couple_id                   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호',
  pseudonym_id                VARCHAR(64)  NOT NULL COMMENT '가명 번호',
  person_ids                  JSON         NOT NULL COMMENT '참여자 사람 번호 목록',
  course_id                   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호',
  course_name                 VARCHAR(100) NULL     COMMENT '코스 이름 사본',
  outing_date                 DATE         NOT NULL COMMENT '나들이 날짜(KST)',
  started_at                  DATETIME(3)  NOT NULL COMMENT '함께 시작 시각',
  ended_at                    DATETIME(3)  NOT NULL COMMENT '종료 시각',
  walked_minutes              INT          NULL     COMMENT '걸은 시간(분, 없으면 NULL)',
  distance_meters             INT          NULL     COMMENT '거리(m, 두 휴대폰 중 작은 값)',
  rest_count                  INT          NULL     COMMENT '쉼 횟수',
  finish_type                 VARCHAR(12)  NOT NULL COMMENT 'FinishType',
  completed_to_end            BOOLEAN      NOT NULL COMMENT '끝까지 걸었는지',
  location_visible_person_ids JSON         NOT NULL COMMENT '배우자에게 위치를 보인 사람 목록',
  PRIMARY KEY (outing_id),
  KEY ix_record_couple_date (couple_id, outing_date, ended_at),
  CONSTRAINT ck_record_finish_type CHECK (finish_type IN ('ARRIVAL', 'MIDWAY', 'NO_RESPONSE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='나들이 기록(좌표 없음)';

-- 후기(Review)
CREATE TABLE IF NOT EXISTS outing_review (
  review_id    VARCHAR(64)  NOT NULL COMMENT '후기 번호',
  outing_id    CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  writer_id    VARCHAR(64)  NOT NULL COMMENT '쓴 사람',
  recipient_id VARCHAR(64)  NOT NULL COMMENT '받는 사람(같은 나들이 배우자)',
  message      VARCHAR(500) NOT NULL COMMENT '한 줄 메시지',
  rating       TINYINT      NULL     COMMENT '별점 1 ~ 5(선택)',
  request_id   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '마지막 요청 번호(멱등)',
  created_at   DATETIME(3)  NOT NULL COMMENT '쓴 시각',
  updated_at   DATETIME(3)  NOT NULL COMMENT '고친 시각',
  PRIMARY KEY (review_id),
  UNIQUE KEY uk_review_outing_writer (outing_id, writer_id),
  CONSTRAINT fk_review_record FOREIGN KEY (outing_id) REFERENCES outing_record (outing_id),
  CONSTRAINT ck_review_rating CHECK (rating IS NULL OR rating BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='후기';

-- 사진 키(Photo) — 파일은 사진 저장소, 여기는 키만
CREATE TABLE IF NOT EXISTS outing_photo (
  outing_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  photo_id      VARCHAR(64)  NOT NULL COMMENT '사진 번호(휴대폰 생성)',
  uploader_id   VARCHAR(64)  NOT NULL COMMENT '올린 사람',
  photo_key     VARCHAR(160) NOT NULL COMMENT '사진 키 {outing_id}/{photo_id}',
  size_bytes    INT          NOT NULL COMMENT '파일 크기(byte)',
  registered_at DATETIME(3)  NOT NULL COMMENT '등록 시각',
  PRIMARY KEY (outing_id, photo_id),
  UNIQUE KEY uk_photo_key (photo_key),
  CONSTRAINT fk_photo_record FOREIGN KEY (outing_id) REFERENCES outing_record (outing_id),
  CONSTRAINT ck_photo_size CHECK (size_bytes > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='사진 키';

-- 질문 답(SurveyAnswer) — 조회 창구 없음, 배우자 · 자녀 화면 노출 0(NFR-C16)
CREATE TABLE IF NOT EXISTS survey_answer (
  outing_id              CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호',
  person_id              VARCHAR(64) NOT NULL COMMENT '답한 사람',
  skipped                BOOLEAN     NOT NULL COMMENT '건너뜀',
  walked_together_to_end BOOLEAN     NULL     COMMENT '끝까지 같이 걸었는지',
  held_back              BOOLEAN     NULL     COMMENT '참았는지',
  held_back_reason       VARCHAR(24) NULL     COMMENT 'HeldBackReason',
  satisfaction           TINYINT     NULL     COMMENT '만족도',
  answered_at            DATETIME(3) NOT NULL COMMENT '답한 시각',
  PRIMARY KEY (outing_id, person_id),
  CONSTRAINT fk_survey_record FOREIGN KEY (outing_id) REFERENCES outing_record (outing_id),
  CONSTRAINT ck_survey_reason CHECK (held_back_reason IS NULL OR held_back_reason IN
    ('COULD_NOT_SAY', 'DID_NOT_KNOW_WHERE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='나들이 뒤 질문 답';

-- 코스 좋아요(CourseLike) — (사람, 코스) 1건
CREATE TABLE IF NOT EXISTS course_like (
  person_id VARCHAR(64) NOT NULL COMMENT '사람 번호',
  course_id CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '코스 번호(코스 서비스, FK 없음)',
  outing_id CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '좋아요를 누른 나들이',
  liked_at  DATETIME(3) NOT NULL COMMENT '누른 시각',
  PRIMARY KEY (person_id, course_id),
  KEY ix_like_outing (outing_id),
  CONSTRAINT fk_like_record FOREIGN KEY (outing_id) REFERENCES outing_record (outing_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='코스 좋아요';
```

## 6. 응원포인트 묶음(cheerpoint)

```sql
-- 자녀 응원(Cheer) — 돈 · 선물 칸 없음
CREATE TABLE IF NOT EXISTS cheer (
  cheer_id            VARCHAR(64)  NOT NULL COMMENT '응원 번호',
  request_id          CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '보내기 요청 번호(멱등)',
  couple_id           CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호',
  child_id            VARCHAR(64)  NOT NULL COMMENT '자녀 번호',
  sender_title        VARCHAR(20)  NOT NULL COMMENT '보낸 사람 호칭',
  recipient_parent_id VARCHAR(64)  NOT NULL COMMENT '받을 부모님 사람 번호',
  preset_phrase_id    VARCHAR(64)  NULL     COMMENT '고른 응원 문구 번호',
  message             VARCHAR(200) NULL     COMMENT '직접 쓴 한 줄',
  status              VARCHAR(10)  NOT NULL DEFAULT 'PENDING' COMMENT 'CheerStatus',
  opened_outing_id    CHAR(36) CHARACTER SET ascii NULL     COMMENT '열린 나들이(FK 없음: 걷기 묶음 경계)',
  opened_rest_id      VARCHAR(64)  NULL     COMMENT '열린 쉼 번호',
  opened_at           DATETIME(3)  NULL     COMMENT '열린 시각',
  points              INT          NULL     COMMENT '열림 때 적립 점수',
  PRIMARY KEY (cheer_id),
  UNIQUE KEY uk_cheer_request (request_id),
  KEY ix_cheer_pending (couple_id, recipient_parent_id, status),
  KEY ix_cheer_recipient_status (recipient_parent_id, status),
  KEY ix_cheer_opened_outing (opened_outing_id, opened_at),
  KEY ix_cheer_opened_rest (opened_rest_id, recipient_parent_id),
  CONSTRAINT ck_cheer_status CHECK (status IN ('PENDING', 'OPENED')),
  CONSTRAINT ck_cheer_body CHECK (preset_phrase_id IS NOT NULL OR message IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='자녀 응원';

-- 포인트 통장 원장(PointEntry) — 포인트는 돈이 아님(NFR-C11)
CREATE TABLE IF NOT EXISTS point_entry (
  entry_id   VARCHAR(64)  NOT NULL COMMENT '원장 행 번호',
  couple_id  CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호',
  outing_id  CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '나들이 번호(FK 없음: 묶음 경계)',
  reason     VARCHAR(12)  NOT NULL COMMENT 'PointReason',
  unique_key VARCHAR(128) NOT NULL COMMENT '(나들이, 사유) 또는 (나들이, 쉼 번호) 중복 적립 막음',
  points     INT          NOT NULL COMMENT '적립 점수(한도 넘으면 0)',
  capped     BOOLEAN      NOT NULL DEFAULT FALSE COMMENT '한도에 걸림',
  earned_at  DATETIME(3)  NOT NULL COMMENT '적립 시각',
  PRIMARY KEY (entry_id),
  UNIQUE KEY uk_point_unique_key (unique_key),
  KEY ix_point_couple_earned (couple_id, earned_at),
  KEY ix_point_outing (outing_id),
  CONSTRAINT ck_point_reason CHECK (reason IN ('CHILD_CHEER', 'WALK_REVIEW', 'PHOTO')),
  CONSTRAINT ck_point_points CHECK (points >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='포인트 통장 원장';

-- 포인트 요약 표(PointLedgerPort 계약의 Materialized View) — 부부별 누적 합계
CREATE TABLE IF NOT EXISTS point_summary (
  couple_id    CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호',
  total_points INT         NOT NULL DEFAULT 0 COMMENT '누적 포인트',
  updated_at   DATETIME(3) NOT NULL COMMENT '마지막 갱신 시각',
  PRIMARY KEY (couple_id),
  CONSTRAINT ck_point_summary_total CHECK (total_points >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='포인트 요약 표';
```

## 7. 공통(아웃박스 · 처리한 사건)

```sql
-- 아웃박스(OutboxRecord, common-base 모양) + 나들이 전용 받은 시각 칸
CREATE TABLE IF NOT EXISTS outbox (
  event_id        CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사건 번호(UUID, 멱등)',
  event_type      VARCHAR(64)  NOT NULL COMMENT '사건 종류',
  schema_version  INT          NOT NULL DEFAULT 1 COMMENT '실림 판 번호',
  occurred_at     DATETIME(3)  NOT NULL COMMENT '적은 시각(UTC)',
  channel         VARCHAR(16)  NOT NULL COMMENT 'OutboxChannel',
  payload         JSON         NULL     COMMENT '실림(snake_case JSON)',
  status          VARCHAR(10)  NOT NULL DEFAULT 'PENDING' COMMENT 'OutboxStatus',
  attempt_count   INT          NOT NULL DEFAULT 0 COMMENT '보낸 횟수',
  sent_at         DATETIME(3)  NULL     COMMENT '보낸 시각',
  last_error      VARCHAR(500) NULL     COMMENT '마지막 실패 사유',
  notification_id VARCHAR(64) AS (JSON_VALUE(payload, '$.notification_id')) PERSISTENT
                  COMMENT '푸시 알림 번호(DELIVERY_JOB 실림에서 뽑음)',
  received_at     DATETIME(3)  NULL     COMMENT '휴대폰 받음 신호 시각(나들이 전용, 감시용)',
  PRIMARY KEY (event_id),
  KEY ix_outbox_pending (channel, status, occurred_at),
  KEY ix_outbox_notification (notification_id),
  KEY ix_outbox_cleanup (status, sent_at),
  CONSTRAINT ck_outbox_channel CHECK (channel IN ('SERVICE_EVENT', 'INNER_EVENT', 'DELIVERY_JOB')),
  CONSTRAINT ck_outbox_status CHECK (status IN ('PENDING', 'SENT', 'FAILED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='아웃박스';

-- 처리한 사건 번호(멱등 소비)
CREATE TABLE IF NOT EXISTS processed_event (
  event_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '받은 사건 번호',
  event_type   VARCHAR(64) NOT NULL COMMENT '사건 종류',
  processed_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '처리 시각',
  PRIMARY KEY (event_id),
  KEY ix_processed_at (processed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='처리한 사건 번호';
```

## 8. 운영 작업 SQL(참고, 실행 검증 대상 아님)

- 아래는 작업자가 쓰는 대표 문장 모양. 값 자리는 `?`(앱이 묶음 값으로 넣음)  

```text
-- 매일 밤 위치 만료 삭제(KST 03:00, batch_size 5,000건 반복, 0건이면 끝)
--   recorded_at 조건은 파티션 가지치기용(만료일 >= 기록일 + 90일이므로 안전한 상한)
DELETE FROM location_point
 WHERE expires_on < ? AND recorded_at < ? - INTERVAL 89 DAY
 LIMIT 5000;

-- 위치 동의 철회(E-2 · 운영자 요청) 즉시 삭제: 그 사람 점만, 묶음 반복
DELETE FROM location_point WHERE person_id = ? LIMIT 5000;

-- 월 파티션 미리 만들기(매월 1일, 3달 앞까지)
ALTER TABLE location_point REORGANIZE PARTITION p_future INTO (
  PARTITION p202801 VALUES LESS THAN (TO_DAYS('2028-02-01')),
  PARTITION p_future VALUES LESS THAN MAXVALUE);

-- 다 빈 오래된 월 파티션 정리(월말 + 366일 지나고 행 0건 확인 뒤)
ALTER TABLE location_point DROP PARTITION p202705;

-- 예약 표 가져가기(작업자 여러 개)
SELECT * FROM schedule_job
 WHERE status = 'PENDING' AND kind = ? AND due_at <= ?
 ORDER BY due_at LIMIT ? FOR UPDATE SKIP LOCKED;
```

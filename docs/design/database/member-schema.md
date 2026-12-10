# 회원 서비스(member) DB 스키마 스크립트

- 대상: MariaDB 11.4, DB 이름 `member_db`, 엔진 InnoDB, 문자셋 utf8mb4 · 정렬 utf8mb4_unicode_ci  
- 근거: `docs/design/database/member.md`(칼럼 · 키 · 보유 기간), `docs/design/class/member.puml`(엔티티)  
- 실행: `mariadb -u{계정} -p < {sql 블록만 뽑은 파일}`  
  (계정 · 비밀번호는 환경변수로 주입, 이 문서에 적지 않음)  
- 검증: 2026-12-11 일회용 컨테이너 `mariadb:11.4`에서 아래 sql 블록만 뽑아 실행, 오류 0건 · 표 15개 · FK 11개 확인  
- 다시 실행해도 안전함(`IF NOT EXISTS`). 이후 표 구조 변경은 개발 단계 마이그레이션 도구로 관리

```sql
-- 회원 서비스(member) 스키마 · MariaDB 11.4
-- 시각 칸은 모두 UTC로 저장(DATETIME(6)), 화면 표시 때 한국 시각으로 바꿈
-- 엔티티 번호는 CHAR(36) ascii(UUID 문자열, 정렬 규칙 ascii_general_ci 기본값)
-- *_enc는 FieldCipher 암호문, *_hash는 FieldCipher.search_hash(HMAC-SHA256 hex 64자)

CREATE DATABASE IF NOT EXISTS member_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE member_db;

-- 1. 자녀
CREATE TABLE IF NOT EXISTS child (
  child_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '자녀 번호(UUID)',
  phone_enc           VARBINARY(255) NOT NULL COMMENT '자녀 휴대폰 번호 암호문(FieldCipher.encrypt)',
  phone_hash          CHAR(64) CHARACTER SET ascii NOT NULL COMMENT '자녀 휴대폰 번호 검색값(FieldCipher.search_hash)',
  phone_consented_at  DATETIME(6) NOT NULL COMMENT '자녀 번호 수집 동의 시각',
  parents_notified_at DATETIME(6) NOT NULL COMMENT '부모님께 자녀 번호 등록을 알린 시각',
  name_enc            VARBINARY(255) NULL COMMENT '자녀 이름 암호문(연결 요청 때 입력)',
  appellation         VARCHAR(10) NULL COMMENT '자녀 호칭(예: 큰딸)',
  PRIMARY KEY (child_id),
  UNIQUE KEY uk_child_phone_hash (phone_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='자녀(Child)';

-- 2. 부부
CREATE TABLE IF NOT EXISTS couple (
  couple_id              CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부부 번호(UUID)',
  pseudonym_id           VARCHAR(64) CHARACTER SET ascii NOT NULL COMMENT '가명 번호(AI 추천 · 코스 사본 조회 키)',
  nickname               VARCHAR(10) NOT NULL COMMENT '부부 닉네임(한글 기준 10자 이하)',
  region_code            VARCHAR(32) CHARACTER SET ascii NULL COMMENT '추천 지역 코드',
  status                 VARCHAR(20) NOT NULL COMMENT 'CoupleStatus: PROXY_REGISTERED/ACTIVE',
  profile_version        INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '프로필 판 번호(E-1 순서 판단)',
  consent_version        INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '동의 판 번호(E-1 · E-2)',
  registered_by_child_id CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '대리등록한 자녀 번호',
  created_at             DATETIME(6) NOT NULL COMMENT '만든 시각',
  PRIMARY KEY (couple_id),
  UNIQUE KEY uk_couple_pseudonym (pseudonym_id),
  KEY idx_couple_child (registered_by_child_id),
  CONSTRAINT fk_couple_child FOREIGN KEY (registered_by_child_id) REFERENCES child (child_id),
  CONSTRAINT ck_couple_status CHECK (status IN ('PROXY_REGISTERED', 'ACTIVE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='부부(Couple)';

-- 3. 사람(부모님)
CREATE TABLE IF NOT EXISTS person (
  person_id              CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사람 번호(UUID)',
  couple_id              CHAR(36) CHARACTER SET ascii NULL COMMENT '부부 번호(두 분 정보 준비 전에는 NULL)',
  registered_by_child_id CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '대리등록한 자녀 번호',
  phone_enc              VARBINARY(255) NOT NULL COMMENT '휴대폰 번호 암호문',
  phone_hash             CHAR(64) CHARACTER SET ascii NOT NULL COMMENT '휴대폰 번호 검색값',
  appellation            VARCHAR(10) NOT NULL COMMENT '호칭(예: 아버지)',
  age_band_enc           VARBINARY(255) NULL COMMENT '연령대(AgeBand) 암호문',
  walking_pace_enc       VARBINARY(255) NULL COMMENT '걸음 빠르기(WalkingPaceOption) 암호문 - 따로 된 칸, 좁은 열람 권한(NFR-S06)',
  status                 VARCHAR(30) NOT NULL COMMENT 'PersonStatus',
  registered_at          DATETIME(6) NOT NULL COMMENT '대리등록 시각',
  delete_scheduled_at    DATETIME(6) NULL COMMENT '미동의 삭제 예정 시각(등록 + 7일), 동의 뒤 NULL',
  consented_at           DATETIME(6) NULL COMMENT '본인 동의 시각',
  first_started_at       DATETIME(6) NULL COMMENT '첫 시작(핀 설정 완료) 시각',
  day6_notice_sent_at    DATETIME(6) NULL COMMENT '6일째 자녀 안내 문자 작업 적재 시각(1번만)',
  PRIMARY KEY (person_id),
  UNIQUE KEY uk_person_phone_hash (phone_hash),
  KEY idx_person_couple (couple_id),
  KEY idx_person_child (registered_by_child_id),
  KEY idx_person_pending (delete_scheduled_at, first_started_at),
  CONSTRAINT fk_person_couple FOREIGN KEY (couple_id) REFERENCES couple (couple_id),
  CONSTRAINT fk_person_child FOREIGN KEY (registered_by_child_id) REFERENCES child (child_id),
  CONSTRAINT ck_person_status CHECK (status IN ('AWAITING_SMS_CONFIRM', 'SMS_CONFIRMED',
    'PROXY_REGISTERED', 'CONSENTED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='사람(Person, 부모님)';

-- 4. 기기(부모님 휴대폰)
CREATE TABLE IF NOT EXISTS device (
  device_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '기기 번호(UUID)',
  person_id            CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사람 번호',
  platform             VARCHAR(10) NOT NULL COMMENT 'Platform: ANDROID/IOS',
  model                VARCHAR(64) NULL COMMENT '기기 모델',
  app_version          VARCHAR(20) NULL COMMENT '앱 판',
  push_token           VARCHAR(512) NOT NULL COMMENT '푸시 알림 주소(S-3 응답)',
  status               VARCHAR(20) NOT NULL COMMENT 'DeviceStatus',
  pin_hash             VARCHAR(255) NULL COMMENT '간편 핀 해시(원문 저장 금지)',
  refresh_token_hash   VARCHAR(255) NULL COMMENT '갱신 토큰 해시(원문 저장 금지)',
  consecutive_failures INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '핀 연속 틀린 횟수',
  total_failures       INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '핀 누적 틀린 횟수(단계 잠김)',
  locked_until         DATETIME(6) NULL COMMENT '잠김 풀리는 시각',
  connected_at         DATETIME(6) NOT NULL COMMENT '첫 연결 시각',
  last_seen_at         DATETIME(6) NULL COMMENT '마지막 사용 시각',
  PRIMARY KEY (device_id),
  KEY idx_device_person_status (person_id, status),
  CONSTRAINT fk_device_person FOREIGN KEY (person_id) REFERENCES person (person_id) ON DELETE CASCADE,
  CONSTRAINT ck_device_platform CHECK (platform IN ('ANDROID', 'IOS')),
  CONSTRAINT ck_device_status CHECK (status IN ('AWAITING_CONSENT', 'AWAITING_PIN', 'CONNECTED', 'DISCONNECTED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='기기(Device)';

-- 5. 확인번호 · 시작번호
CREATE TABLE IF NOT EXISTS verification_code (
  code_id      CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '번호 기록 번호(UUID)',
  purpose      VARCHAR(20) NOT NULL COMMENT 'CodePurpose: SMS_CONFIRM/START_CODE/CHILD_DEVICE',
  phone_enc    VARBINARY(255) NOT NULL COMMENT '받는 휴대폰 번호 암호문',
  phone_hash   CHAR(64) CHARACTER SET ascii NOT NULL COMMENT '받는 휴대폰 번호 검색값',
  person_id    CHAR(36) CHARACTER SET ascii NULL COMMENT '사람 번호(부모님 대상일 때)',
  child_id     CHAR(36) CHARACTER SET ascii NULL COMMENT '자녀 번호(자녀 기기 재확인일 때)',
  code_hash    VARCHAR(255) NOT NULL COMMENT '번호 해시(원문 저장 금지)',
  issued_at    DATETIME(6) NOT NULL COMMENT '발급 시각',
  expires_at   DATETIME(6) NOT NULL COMMENT '만료 시각',
  failed_count INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '틀린 횟수',
  locked_until DATETIME(6) NULL COMMENT '잠김 풀리는 시각',
  used_at      DATETIME(6) NULL COMMENT '사용 시각',
  revoked_at   DATETIME(6) NULL COMMENT '폐기 시각(재발송 때 앞 번호)',
  PRIMARY KEY (code_id),
  KEY idx_code_phone_purpose (phone_hash, purpose, issued_at),
  KEY idx_code_person (person_id),
  KEY idx_code_child (child_id),
  KEY idx_code_expires (expires_at),
  CONSTRAINT fk_code_person FOREIGN KEY (person_id) REFERENCES person (person_id) ON DELETE CASCADE,
  CONSTRAINT fk_code_child FOREIGN KEY (child_id) REFERENCES child (child_id) ON DELETE CASCADE,
  CONSTRAINT ck_code_purpose CHECK (purpose IN ('SMS_CONFIRM', 'START_CODE', 'CHILD_DEVICE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='확인번호 · 시작번호(VerificationCode)';

-- 6. 자녀 링크 열쇠(Valet Key)
CREATE TABLE IF NOT EXISTS child_link_key (
  key_id                  CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '열쇠 번호(UUID, 토큰 클레임)',
  child_id                CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '자녀 번호',
  key_hash                VARCHAR(255) NOT NULL COMMENT '열쇠 해시(원문 저장 금지)',
  scopes                  JSON NOT NULL COMMENT '허용 범위 목록(대리등록 · 연결 요청 · 응원)',
  first_device_marker     VARCHAR(128) NULL COMMENT '처음 연 기기 표시값',
  verified_device_markers JSON NOT NULL COMMENT '재확인을 마친 기기 표시값 목록',
  expires_at              DATETIME(6) NOT NULL COMMENT '만료 시각(발급 + 72시간)',
  revoked_at              DATETIME(6) NULL COMMENT '폐기 시각',
  PRIMARY KEY (key_id),
  KEY idx_link_key_child (child_id, revoked_at),
  KEY idx_link_key_expires (expires_at),
  CONSTRAINT fk_link_key_child FOREIGN KEY (child_id) REFERENCES child (child_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='자녀 링크 열쇠(ChildLinkKey)';

-- 7. 자녀 연결 요청
CREATE TABLE IF NOT EXISTS child_connection (
  request_id        CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '연결 요청 번호(UUID)',
  child_id          CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '자녀 번호',
  parent_id         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부모님(사람) 번호',
  parent_appellation VARCHAR(10) NOT NULL COMMENT '자녀가 부르는 부모님 호칭',
  child_name_enc    VARBINARY(255) NOT NULL COMMENT '자녀 이름 암호문(부모님 수락 화면 표시)',
  child_appellation VARCHAR(10) NOT NULL COMMENT '자녀 호칭',
  status            VARCHAR(10) NOT NULL COMMENT 'ConnectionStatus: PENDING/ACCEPTED/REJECTED',
  requested_at      DATETIME(6) NOT NULL COMMENT '요청 시각',
  responded_at      DATETIME(6) NULL COMMENT '수락 · 거절 시각',
  pending_marker    TINYINT AS (IF(status = 'PENDING', 1, NULL)) PERSISTENT COMMENT '기술 칸: 같은 자녀 → 부모님 PENDING 1건',
  PRIMARY KEY (request_id),
  UNIQUE KEY uk_connection_open (child_id, parent_id, pending_marker),
  KEY idx_connection_parent_status (parent_id, status),
  KEY idx_connection_child_status (child_id, status),
  CONSTRAINT fk_connection_child FOREIGN KEY (child_id) REFERENCES child (child_id) ON DELETE CASCADE,
  CONSTRAINT fk_connection_parent FOREIGN KEY (parent_id) REFERENCES person (person_id) ON DELETE CASCADE,
  CONSTRAINT ck_connection_status CHECK (status IN ('PENDING', 'ACCEPTED', 'REJECTED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='자녀 연결 요청(ChildConnection)';

-- 8. 자녀 공개 설정
CREATE TABLE IF NOT EXISTS visibility_setting (
  parent_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '부모님(사람) 번호',
  child_id      CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '자녀 번호',
  enabled_items JSON NOT NULL COMMENT '켠 항목 목록(VisibilityItem), 수락 직후 빈 목록',
  updated_at    DATETIME(6) NOT NULL COMMENT '바꾼 시각',
  PRIMARY KEY (parent_id, child_id),
  KEY idx_visibility_child (child_id),
  CONSTRAINT fk_visibility_parent FOREIGN KEY (parent_id) REFERENCES person (person_id) ON DELETE CASCADE,
  CONSTRAINT fk_visibility_child FOREIGN KEY (child_id) REFERENCES child (child_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='자녀 공개 설정(VisibilitySetting)';

-- 9. 동의 판(약관)
CREATE TABLE IF NOT EXISTS consent_terms (
  consent_type VARCHAR(20) NOT NULL COMMENT 'ConsentType: PERSONAL_INFO/FITNESS_INFO/OPTIONAL/LOCATION',
  version      VARCHAR(20) NOT NULL COMMENT '판(예: 2026.12-v1)',
  title        VARCHAR(100) NOT NULL COMMENT '제목',
  summary      VARCHAR(1000) NOT NULL COMMENT '쉬운 말 요약',
  document_url VARCHAR(500) NULL COMMENT '전문 주소',
  effective_at DATETIME(6) NOT NULL COMMENT '기술 칸: 시행 시각(종류별 현재 판 = 시행 시각이 지난 것 중 가장 늦은 것)',
  PRIMARY KEY (consent_type, version),
  KEY idx_terms_current (consent_type, effective_at),
  CONSTRAINT ck_terms_type CHECK (consent_type IN ('PERSONAL_INFO', 'FITNESS_INFO', 'OPTIONAL', 'LOCATION'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='동의 판(ConsentTerms)';

-- 10. 동의 기록(추가 전용)
CREATE TABLE IF NOT EXISTS consent_record (
  record_id       CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '기록 번호(UUID)',
  person_id       CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사람 번호(FK 없음: 사람 삭제 뒤에도 증빙 보존)',
  kind            VARCHAR(30) NOT NULL COMMENT 'ConsentRecordKind: TERMS/CONNECTION_ACCEPTANCE/VISIBILITY',
  consent_type    VARCHAR(20) NULL COMMENT 'ConsentType(kind = TERMS일 때)',
  version         VARCHAR(20) NULL COMMENT '동의 판(kind = TERMS일 때)',
  child_id        CHAR(36) CHARACTER SET ascii NULL COMMENT '자녀 번호(연결 수락 · 공개 동의일 때)',
  item            VARCHAR(20) NULL COMMENT 'VisibilityItem(kind = VISIBILITY일 때)',
  status          VARCHAR(10) NOT NULL COMMENT 'ConsentRecordStatus: AGREED/WITHDRAWN',
  recorded_at     DATETIME(6) NOT NULL COMMENT '기록 시각',
  recorded_by_enc VARBINARY(255) NOT NULL COMMENT '동의 · 철회한 주체 암호문(본인 · 운영자 처리 구분)',
  PRIMARY KEY (record_id),
  KEY idx_consent_person (person_id, recorded_at),
  KEY idx_consent_person_type (person_id, consent_type, recorded_at),
  CONSTRAINT ck_consent_kind CHECK (kind IN ('TERMS', 'CONNECTION_ACCEPTANCE', 'VISIBILITY')),
  CONSTRAINT ck_consent_type CHECK (consent_type IS NULL
    OR consent_type IN ('PERSONAL_INFO', 'FITNESS_INFO', 'OPTIONAL', 'LOCATION')),
  CONSTRAINT ck_consent_item CHECK (item IS NULL OR item IN ('CHEER_RECEIVE', 'OUTING_FINISHED', 'REST_COUNT')),
  CONSTRAINT ck_consent_status CHECK (status IN ('AGREED', 'WITHDRAWN'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='동의 기록(ConsentRecord, 추가 전용)';

-- 11. 권리 요청
CREATE TABLE IF NOT EXISTS rights_request (
  request_id             VARCHAR(20) CHARACTER SET ascii NOT NULL COMMENT '요청 번호(RR-YYYYMMDD-NNNN)',
  person_id              CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '요청한 사람 번호(FK 없음: 처리 기록 보존)',
  couple_id              CHAR(36) CHARACTER SET ascii NULL COMMENT '부부 번호',
  requester_appellation  VARCHAR(10) NOT NULL COMMENT '요청자 호칭',
  requester_phone_masked VARCHAR(13) NOT NULL COMMENT '가린 번호(예: 010-****-1234)',
  request_type           VARCHAR(30) NOT NULL COMMENT 'RightsRequestType',
  memo                   VARCHAR(200) NULL COMMENT '접수 메모',
  status                 VARCHAR(10) NOT NULL COMMENT 'RightsRequestStatus: RECEIVED/COMPLETED',
  received_at            DATETIME(6) NOT NULL COMMENT '접수 시각',
  due_date               DATE NOT NULL COMMENT '처리 기한(접수 + 10일)',
  resolved_at            DATETIME(6) NULL COMMENT '처리 시각',
  resolver_id            VARCHAR(64) NULL COMMENT '처리 운영자 번호',
  resolution_note        VARCHAR(500) NULL COMMENT '처리 내용',
  PRIMARY KEY (request_id),
  KEY idx_rights_status (status, received_at),
  KEY idx_rights_person (person_id),
  CONSTRAINT ck_rights_type CHECK (request_type IN ('CORRECTION', 'DELETION', 'PROCESSING_SUSPENSION',
    'LOCATION_RECORD_DELETION', 'OPTIONAL_CONSENT_OFF', 'LOCATION_CONSENT_WITHDRAWAL', 'LOCATION_USAGE_HISTORY',
    'MEMORY_MAP_OFF', 'WITHDRAWAL')),
  CONSTRAINT ck_rights_status CHECK (status IN ('RECEIVED', 'COMPLETED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='권리 요청(RightsRequest)';

-- 12. 감사 기록(추가 전용)
CREATE TABLE IF NOT EXISTS audit_log (
  audit_id    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '기술 칸: 기록 순번(엔티티에 번호 없음)',
  actor_id    VARCHAR(64) NOT NULL COMMENT '한 사람 번호(사람 · 운영자 · 작업 이름)',
  actor_role  VARCHAR(30) NOT NULL COMMENT '한 사람 역할',
  action      VARCHAR(50) NOT NULL COMMENT '한 일',
  target_id   VARCHAR(64) NOT NULL COMMENT '대상 내부 번호(전화번호 원문 금지)',
  reason      VARCHAR(200) NULL COMMENT '사유(예: 7일 미동의)',
  occurred_at DATETIME(6) NOT NULL COMMENT '일어난 시각',
  PRIMARY KEY (audit_id),
  KEY idx_audit_target (target_id, occurred_at),
  KEY idx_audit_occurred (occurred_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='감사 기록(AuditEntry, 추가 전용)';

-- 13. 문자 발송 기록
CREATE TABLE IF NOT EXISTS sms_log (
  log_id         CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '기록 번호(UUID)',
  job_event_id   CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '문자 작업 사건 번호(outbox.event_id, FK 없음)',
  kind           VARCHAR(30) NOT NULL COMMENT 'SmsKind',
  person_id      CHAR(36) CHARACTER SET ascii NULL COMMENT '받는 사람 번호(부모님일 때, FK 없음)',
  phone_enc      VARBINARY(255) NOT NULL COMMENT '받는 번호 암호문',
  phone_hash     CHAR(64) CHARACTER SET ascii NOT NULL COMMENT '받는 번호 검색값',
  status         VARCHAR(15) NOT NULL COMMENT 'SmsDeliveryStatus: SENT/NOT_RECEIVED(PENDING은 기록 없음으로 표현)',
  attempted_at   DATETIME(6) NOT NULL COMMENT '시도 시각',
  failure_reason VARCHAR(200) NULL COMMENT '실패 사유',
  PRIMARY KEY (log_id),
  KEY idx_sms_phone_kind (phone_hash, kind, attempted_at),
  KEY idx_sms_person_kind (person_id, kind, attempted_at),
  KEY idx_sms_job (job_event_id),
  KEY idx_sms_attempted (attempted_at),
  CONSTRAINT ck_sms_kind CHECK (kind IN ('VERIFICATION_CODE', 'START_MESSAGE', 'CHILD_CONNECTION_GUIDE',
    'CONNECTION_RESULT', 'LINK_REISSUE', 'PARENT_STARTED', 'DAY6_NOTICE', 'RIGHTS_RESULT', 'FINISH_NOTICE')),
  CONSTRAINT ck_sms_status CHECK (status IN ('PENDING', 'SENT', 'NOT_RECEIVED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='문자 발송 기록(SmsLogEntry)';

-- 14. 아웃박스(공통 규약 OutboxRecord)
CREATE TABLE IF NOT EXISTS outbox (
  event_id       CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '사건 번호(UUID, 받는 쪽 중복 제거 키)',
  event_type     VARCHAR(100) NOT NULL COMMENT '사건 · 작업 종류',
  schema_version INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '실림 판',
  occurred_at    DATETIME(6) NOT NULL COMMENT '적은 시각',
  channel        VARCHAR(20) NOT NULL COMMENT 'OutboxChannel: SERVICE_EVENT/INNER_EVENT/DELIVERY_JOB',
  payload        JSON NULL COMMENT '실림(확인번호 · 시작번호 · 받는 번호는 값 단위 암호), 시작번호 문자는 보낸 뒤 NULL',
  status         VARCHAR(10) NOT NULL DEFAULT 'PENDING' COMMENT 'OutboxStatus: PENDING/SENT/FAILED',
  attempt_count  INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '시도 횟수',
  sent_at        DATETIME(6) NULL COMMENT '보낸 시각(mark_sent)',
  last_error     VARCHAR(500) NULL COMMENT '마지막 실패 사유(mark_failed)',
  PRIMARY KEY (event_id),
  KEY idx_outbox_pending (channel, status, occurred_at),
  KEY idx_outbox_sent (status, sent_at),
  CONSTRAINT ck_outbox_channel CHECK (channel IN ('SERVICE_EVENT', 'INNER_EVENT', 'DELIVERY_JOB')),
  CONSTRAINT ck_outbox_status CHECK (status IN ('PENDING', 'SENT', 'FAILED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='아웃박스(OutboxRecord)';

-- 15. 처리한 사건(공통 규약 ProcessedEventPort)
CREATE TABLE IF NOT EXISTS processed_event (
  event_id     CHAR(36) CHARACTER SET ascii NOT NULL COMMENT '받은 사건 번호(멱등 키)',
  event_type   VARCHAR(100) NOT NULL COMMENT '사건 종류(member는 OutingFinished)',
  processed_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) COMMENT '기술 칸: 처리 시각(보관 기간 정리용)',
  PRIMARY KEY (event_id),
  KEY idx_processed_at (processed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='처리한 사건(멱등 소비)';
```

# 나들이 서비스(outing) 데이터 설계서

## 데이터설계 요약

| 항목 | 내용 |
|------|------|
| DBMS | MariaDB 11.4(InnoDB, utf8mb4_unicode_ci), DB 이름 `outing_db` |
| 테이블 수 | 20개(걷기 7 · 위치 저장 칸 3 · 기록 5 · 응원포인트 3 · 공통 2) |
| 엔티티 매핑 | 저장 대상 엔티티 18개 + 값 객체 1개(MeasuredRecord, 칸으로 펼침) → 표 18개, 누락 0 |
| 클래스 밖 표 | outbox · processed_event(공통 허용), point_summary(PointLedgerPort 계약의 요약 표, 3.4절) |
| ID 형식 | UUID 번호 `CHAR(36) CHARACTER SET ascii`(4개 서비스 같은 형식, 클로니 결정 D), 사람 · 휴대폰 생성 번호 · 가명 번호 `VARCHAR(64)` |
| FK | 서비스 안 같은 묶음 안에서만 9개. 서비스 간 FK 0, 묶음 사이 FK 0(안쪽 사건으로 이어짐) |
| 위치 점 | 따로 된 DB 계정 · 앱 암호화 좌표 · `recorded_at` 월 RANGE 파티션 · 매일 밤 만료 묶음 삭제 |
| 덧붙이기 전용 | location_audit · admin_action_log: 수정 · 삭제 트리거 차단, 보존 기간 지난 해는 파티션째 정리 |
| 캐시 | 공유 캐시 서버 없음(MVP). 프로세스 안 설정 캐시 1종, 포인트 합계는 DB 요약 표. 2단계 Redis DB 3 |
| 시각 · 날짜 | 시각 `DATETIME(3)` UTC 저장, 날짜(outing_date · expires_on · base_date)는 한국 날짜 |
| 보관 기간 정리 | 위치 점: LocationRetentionService · 아웃박스 · 처리한 사건 · 끝난 예약: 표준 RetentionPort(5절) |
| 검증 | ERD PlantUML 검사 통과, 스키마 SQL 일회용 MariaDB 11.4 실행 오류 0(9절) |
| 산출물 | `outing-erd.puml`, `outing-schema.md`(실행 가능한 DDL) |

---

## 1. 개요

### 1.1 근거
- 엔티티: `docs/design/class/outing.puml`(도메인 `<<dataclass>>` · 포트 계약 노트), `common-base.puml`(OutboxRecord)  
- 데이터 소유 · 캐시 · 보유 기간: `docs/design/logical-architecture.md` '데이터 흐름 및 캐싱 전략'  
- API: `docs/design/api/outing-service-api.yaml`, 유저스토리: `docs/plan/design/userstory.md`  
  (UFR-WALK-240 · 310a · 310b · 320, NFR-COMM-060 · 070a · 070b)  

### 1.2 설계 원칙
- 데이터 독립: `outing_db`는 나들이 서비스만 씀. couple_id · course_id · person_id는 다른 서비스 번호를 값으로만 보관  
- 안쪽 묶음 3개(걷기 · 기록 · 응원포인트)는 같은 DB 안에서 절 · 테이블 이름으로 구분.  
  묶음끼리 FK 0개, 다른 묶음 표를 직접 읽지 않음(조회 창구 포트 · INNER_EVENT로만, NFR-X04)  
- 업무 저장과 아웃박스 기록은 한 트랜잭션(UnitOfWork). 위치 저장 칸은 UnitOfWork에 묶지 않음(클래스 계약)  
- 열거 값은 `VARCHAR` + `CHECK`(값 추가 때 표 재구성 없이 CHECK만 교체), 목록 · 묶음 값은 `JSON`  
- MVP 규모(시범 50쌍)에 맞춰 단순하게 두되, 나중에 표를 옮겨야 하는 결정(위치 점 키 · 파티션)은 지금 확정  

---

## 2. 엔티티 – 테이블 매핑표

### 2.1 저장 대상

| 묶음 | 엔티티(클래스) | 테이블 | 키 | 비고 |
|------|---------------|--------|----|------|
| 걷기 | Outing | outing | PK outing_id | participants는 자식 표 |
| 걷기 | Participant | outing_participant | PK (outing_id, person_id) | pause_windows는 자식 표 |
| 걷기 | PauseWindow | participant_pause_window | PK (outing_id, person_id, paused_at) | |
| 공통 | MeasuredRecord | outing_participant.measured_* · outing_record 칸 | - | 값 객체, 칸으로 펼침 |
| 걷기 | Rest | outing_rest | PK rest_id | |
| 걷기 | RestAlert | rest_alert | PK alert_id | |
| 걷기 | RestSignal | rest_signal | PK signal_id | 누른 사람 · 까닭 칸 없음 |
| 걷기 | StoredLocationPoint | location_point | PK (person_id, seq, recorded_at) | 4절 |
| 걷기 | ScheduleJob | schedule_job | PK job_id | |
| 걷기 | LocationAuditEntry | location_audit | PK (audit_seq, occurred_at) | 덧붙이기 전용 |
| 걷기 | AdminActionEntry | admin_action_log | PK (action_seq, acted_at) | 덧붙이기 전용 |
| 기록 | OutingRecord | outing_record | PK outing_id | |
| 기록 | Review | outing_review | PK review_id, UK (outing_id, writer_id) | |
| 기록 | Photo | outing_photo | PK (outing_id, photo_id) | 파일은 사진 저장소 |
| 기록 | SurveyAnswer | survey_answer | PK (outing_id, person_id) | 조회 창구 없음(NFR-C16) |
| 기록 | CourseLike | course_like | PK (person_id, course_id) | |
| 응원포인트 | Cheer | cheer | PK cheer_id, UK request_id | 돈 · 선물 칸 없음 |
| 응원포인트 | PointEntry | point_entry | PK entry_id, UK unique_key | |
| 응원포인트 | (PointLedgerPort 요약 표) | point_summary | PK couple_id | 엔티티 없음, 3.4절 |
| 공통 | OutboxRecord | outbox | PK event_id | common-base 모양 |
| 공통 | (ProcessedEventPort) | processed_event | PK event_id | common-base 계약 |

### 2.2 저장하지 않는 클래스(누락 아님)

| 클래스 | 저장하지 않는 까닭 |
|--------|------------------|
| OutingDraft | 나들이를 만들기 전 입력 묶음 → Outing으로 저장 |
| PushMessage | 푸시 사건으로 outbox(DELIVERY_JOB) payload에 실림 |
| AlertPlan · SignalDecision · CorrectionDecision · FinishOutcome · WithdrawalScope | 도메인 판정 결과(메모리 값) |
| MemorySource · ReviewDecision · PhotoUploadDecision | 조회 묶음 · 판정 결과 |
| CheerOpenDecision · PointDecision | 판정 결과 |
| ConfigSnapshot | 설정 저장소 값, 프로세스 안 캐시(6절) |
| ParentClaims · ChildLinkClaims · AdminClaims | 토큰 클레임(요청마다) |
| DepartureStatus · MemberNotificationProfile | S-2 · S-3 응답 변환값. 필요한 값은 outing · outing_participant에 고정 |
| QueuedLocationBatch · SavedBatch | 위치 대기열 메시지 · 저장 결과(DB 아님) |
| PushResult · RouteView · UploadKey · PhotoFileInfo · PointHistoryPage | 바깥 호출 결과 · 응답 묶음 |

- 매핑 누락: 0(저장 대상 엔티티 18개 + 값 객체 1개 모두 표 · 칸에 대응)  

---

## 3. 테이블 정의

- 칼럼 전체 · COMMENT · CHECK는 `outing-schema.md`가 기준. 여기는 칼럼 요약 · 키 · 인덱스 · 보유 기간  
- 보유 기간 열의 '가정'은 5절 가정 목록에 모음  

### 3.1 걷기 묶음(walk)

#### outing (나들이)
- 칼럼: outing_id, couple_id, pseudonym_id, course_id, course_name, bundle_version, start_request_id, status,  
  pacesetter_person_id, departure_check, weather_warning, config_version, policy(JSON), requested_at,  
  started_at, ended_at, last_correction_at, open_flag(생성 칸)  
- 키: PK outing_id, UK start_request_id(함께 시작 멱등), UK (couple_id, open_flag)  
- 인덱스: (couple_id, requested_at)  
- 부부당 진행 중 1건: open_flag는 진행 중 상태면 1, 끝나면 NULL인 PERSISTENT 생성 칸.  
  MariaDB는 부분 고유 인덱스가 없고, `CHAR` 칸을 생성 칸 식에 쓸 수 없어(오류 1901, 실행 확인)  
  상태만 보는 open_flag와 couple_id를 묶은 고유 키로 처리. NULL은 겹쳐도 되므로 끝난 나들이는 여러 건 가능  
- 보유 기간: 종료 뒤 90일(추억 지도 동의 참여자가 있으면 1년) 뒤 RETENTION_DELETE 작업이 자식 표와 함께 삭제(가정 A-3)  

#### outing_participant (참여자)
- 칼럼: outing_id, person_id, status, device_tokens(JSON), child_visibility(JSON), location_consent_version,  
  permissions_granted, location_visible_to_partner(기본 꺼짐), ready_at, last_activity_at, collection_stopped_at,  
  consent_withdrawn_at, finish_request_id, finish_type, finished_at, measured_walked_minutes,  
  measured_distance_meters, measured_rest_count, location_notice_seen, memory_map_consented_at  
- 키: PK (outing_id, person_id), FK outing_id → outing  
- 인덱스: (person_id, status) — 받은 참여 요청 · 진행 중 나들이 · 통보 미표시 조회,  
  (status, last_activity_at) — 무응답 작업자(`FOR UPDATE SKIP LOCKED`)  
- 보유 기간: outing과 같음  

#### participant_pause_window (멈춤 구간)
- 칼럼: outing_id, person_id, paused_at, resumed_at(NULL = 멈춤 중)  
- 키: PK (outing_id, person_id, paused_at), FK (outing_id, person_id) → outing_participant  
- 보유 기간: outing과 같음  

#### outing_rest (쉼)
- 칼럼: rest_id, outing_id, person_id, rest_stop_id, started_at  
- 키: PK rest_id(휴대폰 생성, 중복 추가 무시), FK outing_id → outing  
- 인덱스: (outing_id, person_id) — 쉰 곳 · 응원 열림 판단  
- 보유 기간: outing과 같음(쉰 곳은 경로와 함께 지움, UFR-WALK-320)  

#### rest_alert (쉬어가자 알림)
- 칼럼: alert_id, outing_id, rest_stop_id, target, status, decided_at, acknowledged_at, resent_at  
- 키: PK alert_id, FK outing_id → outing. 인덱스: (outing_id, decided_at)  
- 보유 기간: outing과 같음  

#### rest_signal ('우리 쉼' 신호)
- 칼럼: signal_id, outing_id, pressed_at, recorded_at. 누른 사람 · 까닭 칸 없음(NFR-C05)  
- 키: PK signal_id, FK outing_id → outing. 인덱스: (outing_id, pressed_at) — 직전 신호 시각(60초 묶음)  
- 보유 기간: outing과 같음  

#### schedule_job (DB 예약 표)
- 칼럼: job_id, kind, outing_id, person_id, ref_id, due_at, status, payload(JSON)  
- 키: PK job_id. outing FK 없음(보유 기간 삭제 예약이 나들이 행보다 오래 남음)  
- 인덱스: (status, kind, due_at) — 작업자 `FOR UPDATE SKIP LOCKED`(5초 주기), (outing_id, kind, status) — cancel  
- 보유 기간: DONE · CANCELLED 30일 뒤 삭제(가정 A-6)  

### 3.2 위치 저장 칸(walk, 따로 된 계정)

#### location_point (위치 점)
- 칼럼: person_id, seq, recorded_at, outing_id, coord_cipher(VARBINARY, 앱 암호화 위도 · 경도), accuracy_meters,  
  active, excluded_from_judgement, expires_on(NOT NULL: 저장 때 기록일 + 90일 임시값, 종료 · 추억 지도 동의 때 늘림)  
- 키: PK (person_id, seq, recorded_at). FK 없음(파티션 표는 FK 불가, 묶음 경계)  
- 인덱스: (outing_id, person_id, seq) — 경로 · 최근 점 · 만료일 확정, (expires_on, recorded_at) — 만료 삭제  
- 파티션: `RANGE (TO_DAYS(recorded_at))` 월 단위 + `p_future`  
- 보유 기간: 종료 뒤 90일, 추억 지도 동의분 1년(NFR-C09). 4절에 근거  

#### location_audit (위치정보 확인자료)
- 칼럼: audit_seq(저장용 순번), occurred_at, outing_id, person_id, kind, detail(JSON, 좌표 없음), withdrawn_mark  
- 키: PK (audit_seq, occurred_at). 인덱스: (person_id, occurred_at) — 본인 열람 요청 10일 안 응답,  
  (outing_id, kind) — 나들이별 누락 대조(NFR-COMM-060)  
- 덧붙이기 전용: `BEFORE UPDATE` · `BEFORE DELETE` 트리거가 `SIGNAL 45000`으로 막음(실행 확인).  
  막힌 시도 기록은 트리거 안에서 남기면 함께 롤백되므로 DB 감사 기록(MariaDB server_audit, 물리 설계)으로 남김  
- 파티션: `RANGE (TO_DAYS(occurred_at))` 연 단위. 보존 기간 지난 해는 `DROP PARTITION`(트리거 미발동, 관리 계정만)  
- 보유 기간: 설정값 임시값(법률 자문 확정 전, NFR-COMM-060). 위치 만료 삭제 · 운영자 일괄 삭제 대상 아님  

#### admin_action_log (운영자 조작 기록)
- 칼럼: action_seq(저장용 순번), acted_at, operator_id, request_type, target_person_id, target_outing_id,  
  base_date, rights_request_id  
- 키: PK (action_seq, acted_at). 인덱스: (operator_id, acted_at), (target_person_id, acted_at)  
- 덧붙이기 전용 트리거 · 연 파티션은 location_audit과 같음  
- 보유 기간: 2년 이상(NFR-S07). 만 2년이 지난 해 파티션만 정리  

### 3.3 기록 묶음(record)

#### outing_record (나들이 기록)
- 칼럼: outing_id, couple_id, pseudonym_id, person_ids(JSON), course_id, course_name, outing_date, started_at,  
  ended_at, walked_minutes, distance_meters, rest_count, finish_type, completed_to_end,  
  location_visible_person_ids(JSON). 좌표 칸 없음(요약에서 좌표 되살림 불가, UFR-WALK-320)  
- 키: PK outing_id(WalkEnded · WalkStopped 안쪽 사건으로 만듦, 이미 있으면 추가 안 함). outing FK 없음(묶음 경계)  
- 인덱스: (couple_id, outing_date, ended_at) — 메인 지난 나들이 · 추억 목록  
- 보유 기간: 부부 계정 유지 동안. 탈퇴(E-2) 때 보유 기간 규칙대로 RETENTION_DELETE(가정 A-4)  
- 위치 동의 철회(E-2) 때: 유지(사용자 결정 R-10, 2026-12-11). 좌표 칸 없는 추억 요약이라 지우지 않음  
  - 위험: 코스 · 날짜 · 완주가 묶이면 개인위치정보로 볼 여지 있음(인사이트 검토, 위치정보법 제24조제4항)  
  - 보완: 약관 · 동의 화면에 '나들이 요약' 보유 목적 · 기간을 위치정보와 따로 적고 별도 동의 근거 확보(피오),  
    출시 전 법률 자문으로 확정. 자문 결과 '파기 대상'이면 이 줄을 바꾸고 삭제 흐름 추가  
  - AI 추천 걷기 이력(walk_record)은 반대로 위치 동의 철회 때 삭제(클로니 결정, 화면에 안 보이는 파생 데이터)  

#### outing_review (후기)
- 칼럼: review_id, outing_id, writer_id, recipient_id, message, rating(1 ~ 5, 선택), request_id, created_at, updated_at  
- 키: PK review_id, UK (outing_id, writer_id) — 한 사람 1개, FK outing_id → outing_record  
- 보유 기간: outing_record와 같음. 위치 삭제 요청 때 남김(UFR-WALK-320)  

#### outing_photo (사진 키)
- 칼럼: outing_id, photo_id, uploader_id, photo_key, size_bytes, registered_at  
- 키: PK (outing_id, photo_id), UK photo_key, FK outing_id → outing_record  
- 보유 기간: outing_record와 같음(파일 삭제는 사진 저장소 수명 규칙과 함께, 물리 설계)  

#### survey_answer (질문 답)
- 칼럼: outing_id, person_id, skipped, walked_together_to_end, held_back, held_back_reason, satisfaction, answered_at  
- 키: PK (outing_id, person_id) — 첫 답 유지, FK outing_id → outing_record  
- 조회 창구 없음. 답은 SurveyAnswered 측정 사건(가명)으로만 밖에 나감(NFR-C16)  
- 보유 기간: outing_record와 같음  

#### course_like (코스 좋아요)
- 칼럼: person_id, course_id, outing_id, liked_at  
- 키: PK (person_id, course_id), FK outing_id → outing_record. 인덱스: (outing_id)  
- 보유 기간: outing_record와 같음  

### 3.4 응원포인트 묶음(cheerpoint)

#### cheer (자녀 응원)
- 칼럼: cheer_id, request_id, couple_id, child_id, sender_title, recipient_parent_id, preset_phrase_id, message,  
  status, opened_outing_id, opened_rest_id, opened_at, points  
- 키: PK cheer_id, UK request_id(보내기 멱등)  
- 인덱스: (couple_id, recipient_parent_id, status) — 쉼 때 열 응원, (recipient_parent_id, status) — 대기 한도,  
  (opened_outing_id, opened_at) — 직전 열림 · 추억 응원, (opened_rest_id, recipient_parent_id) — 쉼별 열린 응원  
- 보유 기간: outing_record와 같음  

#### point_entry (포인트 통장 원장)
- 칼럼: entry_id, couple_id, outing_id, reason, unique_key, points(0 이상), capped, earned_at  
- 키: PK entry_id, UK unique_key((나들이, 사유) 또는 (나들이, 쉼 번호), 중복 적립 0)  
- 인덱스: (couple_id, earned_at) — 포인트 이력 쪽 나눔, (outing_id) — 나들이별 합계  
- 보유 기간: outing_record와 같음. 포인트는 돈이 아님(NFR-C11)  

#### point_summary (포인트 요약 표)
- 칼럼: couple_id, total_points, updated_at  
- 키: PK couple_id. 적립 때 같은 트랜잭션에서 행 잠금 갱신(`SELECT … FOR UPDATE`), 원장과 정기 대조  
- 클래스 엔티티는 없으나 PointLedgerPort 계약('원장 행 추가 + 요약 표 행 잠금 갱신')과 논리 아키텍처 캐싱 전략  
  '포인트 합계 → 나들이 포인트 요약 표(Materialized View)'에 정해진 표라 포함. 클래스 설계에 엔티티 표기 권고(확인 C-1)  

### 3.5 공통

#### outbox (아웃박스)
- 칼럼: event_id, event_type, schema_version, occurred_at, channel, payload(JSON), status, attempt_count,  
  sent_at, last_error + 나들이 전용 notification_id(payload에서 뽑는 PERSISTENT 생성 칸) · received_at  
- 키: PK event_id(append 멱등). 인덱스: (channel, status, occurred_at) — fetch_pending(`SKIP LOCKED`),  
  (notification_id) — 푸시 받음 기록, (status, sent_at) — 정리  
- 받음 기록: `record_receipt`의 '알림 행'을 DELIVERY_JOB 푸시 행으로 해석.  
  `UPDATE outbox SET received_at = ? WHERE notification_id = ?`, 0건이면 False(확인 C-2)  
- 보유 기간: SENT 7일 뒤 삭제(푸시 실림에 기기 주소가 있으므로 짧게), FAILED는 처리 뒤 30일(가정 A-6)  

#### processed_event (처리한 사건 번호)
- 칼럼: event_id, event_type, processed_at. 키: PK event_id(중복 키 무시). 인덱스: (processed_at)  
- 보유 기간: 30일(가정 A-6, 대기열 재전달 최대 14일의 2배)  

---

## 4. 위치 점 기록 설계(키 · 파티션 · 삭제)

### 4.1 쓰기 양 추정
- 기준: 위치 주기 30 ~ 60초(NFR-A01), 동시 걷는 부부 시범 50쌍 → 1년차 500쌍 → 3년차 5,000쌍(NFR-X02)  
- 3년차 최대: 1만 명 × 30초 주기 = 초당 약 333점(NFR-X02 초당 약 350건과 맞음), 설계 기준 초당 700건  
- 보관 행 수(가정): 3년차 하루 평균 나들이 7,000건 × 2명 × 300점(2.5시간) = 하루 약 420만 점,  
  90일 보관 약 3.8억 행. 행당 데이터 · 인덱스 약 250 byte로 보면 약 95GB(가정 A-1)  
- 시범 50쌍은 하루 수만 행 수준. 규모 차이가 커서 '나중에 옮기지 않아도 되는 키 · 파티션'을 지금 정함  
  (UFR-WALK-310a '첫 위치부터 이 칸에 쌓임, 나중에 옮기는 일 0건')  

### 4.2 키
- PK (person_id, seq, recorded_at)  
  - 클래스 계약 고유 키는 (person_id, seq). MariaDB 파티션 표는 모든 고유 키에 파티션 칸을 넣어야 해서  
    recorded_at을 더함. 같은 점을 다시 보내면 세 값이 모두 같아 멱등 유지(휴대폰 6시간 보관 뒤 재전송)  
  - 사람별로 seq가 늘어나 InnoDB 군집 인덱스에 사람별 뒤붙이기로 쌓임(무작위 UUID 키보다 페이지 분할 적음)  
- 저장 문장: 묶음 단위 여러 행 `INSERT … ON DUPLICATE KEY UPDATE person_id = person_id`  
  (중복만 건너뜀, `INSERT IGNORE`는 다른 오류까지 삼키므로 쓰지 않음). 영향 행 수로 추가 · 건너뜀 건수 계산  
- 보조 인덱스는 2개만: (outing_id, person_id, seq) · (expires_on, recorded_at). 쓰기마다 B-트리 3개 갱신  

### 4.3 파티션

| 대안 | 내용 | 판단 |
|------|------|------|
| A. 파티션 없음 | 묶음 DELETE만 | 시범엔 충분하나 3년차 수억 행에서 파티션 전환 = 표 재구성(이관). 탈락 |
| B. expires_on 파티션 | 만료일 단위로 DROP | 만료일이 종료 · 추억 지도 동의로 바뀌어 행 이동, 고유 키에 만료일이 들어가 멱등 깨짐. 탈락 |
| C. recorded_at 월 파티션 | 행 단위 만료 삭제 + 빈 파티션 DROP | 채택 |
| D. 위치 전용 인스턴스 · 시계열 DB | 저장소 분리 | 2단계. LOCATION_DB_DSN이 이미 따로라 설정만 바꿔 옮김 |

- 채택 C의 근거  
  - 법정 경계(종료 뒤 89 · 90 · 91일, 동의분 364 · 365 · 366일)는 나들이마다 달라 파티션 경계로 못 맞춤 →  
    행 단위 삭제로 정확히 지킴  
  - 만료일 ≥ 기록일 + 90일이므로 `recorded_at < 오늘 − 89일` 조건을 더해 파티션 가지치기(실행 계획에서  
    해당 월 파티션만 읽음을 확인)  
  - 월말 + 366일이 지난 파티션은 추억 지도 동의분까지 모두 만료 → 행 0건 확인 뒤 `DROP PARTITION`으로 공간 반환  
- 파티션 관리: 매월 1일 관리 작업이 `REORGANIZE PARTITION p_future`로 3달 앞까지 미리 만듦.  
  늦어도 `p_future`가 받으므로 쓰기 실패 없음  

### 4.4 삭제

| 경우 | 방법 | 근거 |
|------|------|------|
| 매일 밤 만료(KST 03:00) | expires_on < 오늘 · recorded_at < 오늘 − 89일, 5,000건씩 반복 삭제 · 건수 기록 | UFR-WALK-320 |
| 저장 때 임시 만료일 | save_points: 기록일(KST) + 90일. 빈 만료일 행 0건(NOT NULL) | UFR-WALK-310a(클로니 결정 F) |
| 종료 때 만료일 확정 | confirm_expiry_for_outing: (outing_id) 인덱스로 종료일 + 90일, `GREATEST`로 늘리기만 | 클래스 계약 |
| 확정 누락 보정 | fill_pending_expiry: 종료됐는데 확정이 빠진 나들이를 다시 확정(멱등) | 클래스 계약(트랜잭션 밖 확정 실패 대비) |
| 추억 지도 동의 | set_expiry: 그 사람 · 그 나들이 점만 1년으로(늘리기만) | UFR-WALK-240 |
| 위치 동의 철회(E-2) · 삭제 요청 | delete_by_person: PK 앞부분 person_id로 묶음 5,000 반복 즉시 삭제 | FR-035, NFR-C03 |
| 탈퇴(E-2) | 진행 중 수집 멈춤, 나머지는 보유 기간 규칙(RETENTION_DELETE 예약) | 논리 아키텍처 E-2 |
| 운영자 일괄 삭제 | delete_expired_before(base_date), 조작 기록 먼저 덧붙임 | AFR-MEMB-010, NFR-S07 |

- 묶음 크기 5,000(설정값)으로 짧게 커밋: 큰 트랜잭션의 실행 취소 기록 · 잠금이 위치 쓰기를 막지 않게 함  
- 지운 점은 되살릴 수 없음. 백업은 정해진 순환 기간 안에 함께 사라짐(물리 설계 · 처리방침)  
- 지운 사실은 location_audit에 DESTROYED로 덧붙임. 확인자료 자체는 삭제 대상 아님  

### 4.5 암호 저장 · 열람 제한
- 좌표(위도 · 경도)는 앱에서 AES-256-GCM으로 암호화한 `coord_cipher`로만 저장(NFR-S05).  
  키는 키 관리 서비스, 키 번호는 환경변수 `LOCATION_ENCRYPTION_KEY_ID`, 키 판 번호는 암호문 머리에 넣어 키 교체 대응  
- 디스크 · 백업 암호화(저장 암호)는 물리 설계에서 한 겹 더  
- 열람 제한: location_point는 위치 전용 계정만 읽고 씀(7절). 운영자 열람은 역할 제한 + 열람 기록(NFR-S06 · S07)  

---

## 5. 보유 기간 · 삭제 정책 요약

| 대상 | 보유 기간 | 삭제 방법 |
|------|----------|----------|
| location_point | 종료 뒤 90일, 추억 지도 동의분 1년 | 매일 밤 묶음 삭제 + 빈 월 파티션 DROP |
| 걷기 운영 표(outing 외 5개) | 종료 뒤 90일(동의 참여자 있으면 1년) | RETENTION_DELETE 예약(가정 A-3) |
| 기록 · 응원포인트 표 | 부부 계정 유지 동안, 탈퇴 때 보유 기간 규칙 | RETENTION_DELETE 예약(가정 A-4) |
| location_audit | 설정값 임시값(법률 자문) | 연 파티션 DROP, 행 삭제 불가 |
| admin_action_log | 2년 이상 | 만 2년 지난 해 파티션 DROP |
| outbox | SENT 7일, FAILED 처리 뒤 30일 | RetentionPort 매일 밤 묶음 삭제(가정 A-6 기간) |
| processed_event · schedule_job(끝난 것) | 30일 | RetentionPort 매일 밤 묶음 삭제(가정 A-6 기간) |

- 정리 작업 연결(클로니 결정 E): `ScheduleWorker.run_retention_cleanup`(매일 밤, 이전 이름 run_nightly_retention) →  
  ① `LocationRetentionService.purge_expired`(위치 점 만료 삭제 · 확인자료 '파기') →  
  ② `RetentionCleanupService.purge` → `RetentionPort.purge_expired(now, policy)`(어댑터 `MariaDbRetentionRepository`,  
  `RetentionPolicy` = 아웃박스 SENT · FAILED · 처리한 사건 · 끝난 예약 작업 일수). common-base 표준 포트와 같은 모양  

### 가정
- A-1: 4.1 행 수 · 크기 추정(3년차 하루 7,000 나들이, 행당 250 byte). 시범 측정값으로 다시 셈  
- A-2: 확인자료 철회 표시는 덧붙이기로만 함. 철회 때 CONSENT_WITHDRAWN 행을 withdrawn_mark = 1로 덧붙이고,  
  '철회분'은 그 사람의 그 시각 이전 행으로 조회(기존 행 수정 없음). 법률 자문 결론 뒤 다시 정함  
- A-3: 걷기 운영 표(참여자 · 멈춤 구간 · 쉼 · 알림 · 신호)는 위치와 같은 보유 기간. 쉰 곳은 경로와 함께 지워야  
  하므로(UFR-WALK-320) 같은 기한에 묶음  
- A-4: 기록 · 후기 · 사진 키 · 응원 · 포인트는 계정 유지 동안 보관, 탈퇴 뒤 기한은 처리방침 값을 따름  
- A-5: 시각은 UTC 저장(세션 time_zone '+00:00'), 날짜 칸은 한국 날짜. 만료 판정 '오늘'은 한국 날짜  
- A-6: outbox · processed_event · schedule_job 정리 기한(SENT 7일 · FAILED 30일 · 30일)은 가정. 정리 작업은  
  표준 RetentionPort로 클래스에 반영(클로니 결정 E, 이전 '운영 작업(SQL)' 안 대체)  

---

## 6. 캐시 설계

### 6.1 MVP: 프로세스 안 캐시만

| 대상 | 위치 | 키 | 유효 시간 | 낡음 대응 |
|------|------|----|----------|----------|
| 설정 값 묶음(ConfigSnapshot) | 프로세스 안(ConfigStoreReader) | 요청 키 목록 | `CONFIG_CACHE_TTL_SECONDS` | 실패 때 마지막 값 |

- 설정 값은 못 읽으면 마지막 값을 쓰고, 한 번도 못 읽었으면 503(ConfigPort 계약)  
- 공유 캐시 서버(Redis)는 MVP에 두지 않음(논리 아키텍처 캐싱 전략)  
- 나들이 중 정책 값은 캐시가 아니라 outing.policy · config_version에 고정(걷는 중 서버 간 의존 0)  
- 포인트 누적 합계는 캐시가 아니라 DB 요약 표(point_summary, Materialized View)  
- AI · LLM 관련 저장소(벡터 DB · 프롬프트 · AI 응답 캐시): 나들이 서비스는 해당 없음  

### 6.2 2단계(인스턴스 3개 이상 · p95 위반 때)
- 예약 번호: Redis DB 3(나들이 전용, `cache-db-design.md` 할당표)  
- 후보 키(참고, MVP 미구현): `outing:point:total:{couple_id}`(5분), `outing:open:{couple_id}`(1분)  
- 위치 점 · 확인자료는 캐시 대상 아님(열람 제한 · 암호 저장 유지)  

---

## 7. 접근 권한(계정 나눔)

| 계정(예시 이름) | 쓰는 곳 | 권한 |
|----------------|--------|------|
| outing_app | API · 작업자(DB_DSN) | location_point 외 표 읽기 · 쓰기. 확인자료 · 조작 기록 표는 SELECT · INSERT만 |
| outing_location | EncryptedLocationStore(LOCATION_DB_DSN) | location_point만 SELECT · INSERT · UPDATE · DELETE |
| outing_maint | 파티션 관리 작업 | 파티션 ALTER(만들기 · 정리)만, 업무 표 쓰기 없음 |

- 계정 비밀번호 · 접속 문자열은 설계서 · 코드에 쓰지 않음. 환경변수 `DB_DSN`, `LOCATION_DB_DSN`,  
  `LOCATION_ENCRYPTION_KEY_ID`로만 받음(값은 비밀 저장소, 물리 설계)  
- 다른 서비스 계정은 outing_db 권한 없음(서비스별 DB 계정, 논리 아키텍처)  
- MVP는 같은 `outing_db` 안에서 계정으로 나눔. 2단계(NFR-X04 분리 신호)에서 location_point를 따로 된 인스턴스로  
  옮길 때 LOCATION_DB_DSN만 바꿈  

---

## 8. 확인 필요 → 클로니 결정 반영(2026-12-11)

- C-1(클로니 결정: 받아들임): point_summary는 클래스 엔티티가 없는 표. PointLedgerPort 계약 · 논리 아키텍처에 근거해 포함.  
  클래스 설계에 `PointSummary` 표기 추가는 개발 단계에서 함께 정리  
- C-2(클로니 결정: 받아들임): 푸시 '받았어요' 기록 위치. 클래스엔 '알림 행'만 있고 엔티티 칸이 없어 outbox 행(DELIVERY_JOB)에 기록.  
  공통 outbox 모양에 나들이 전용 칸 2개(notification_id 생성 칸 · received_at)가 더해짐  
- C-3(클로니 결정 F로 해소): UFR-WALK-310a '만료일 칸이 빈 위치 기록 0건'을 따름. `expires_on` NOT NULL,  
  저장 때 기록일 + 90일 임시값, 종료 · 추억 지도 동의 때 늘리기만 함(클래스 `StoredLocationPoint.expires_on: date`)  
- C-4(클로니 결정: 받아들임): 확인자료 · 조작 기록 표는 엔티티에 번호 칸이 없어 저장용 순번(audit_seq · action_seq)을 둠  

## 9. 검증 기록

| 검사 | 명령 · 방법 | 결과 |
|------|-----------|------|
| ERD 문법 | `.temp/check-outing-erd.puml`로 복사 → `check-plantuml.sh` | 통과(Success), 임시 파일 삭제 |
| 스키마 실행 | 일회용 `mariadb:11.4` 컨테이너(npd-sqlcheck-outing)에 sql 블록 전체 실행 | 오류 0, 표 20 · FK 9 · 트리거 4 |
| 다시 실행 | 같은 스크립트 두 번째 실행(IF NOT EXISTS) | 오류 0 |
| 진행 중 1건 | 같은 부부 진행 중 나들이 2번째 INSERT | 1062 중복 키로 막힘, 끝낸 뒤 새 나들이는 들어감 |
| 위치 멱등 | 같은 점 2번 INSERT | 1건만 저장 |
| 만료 삭제 가지치기 | `EXPLAIN PARTITIONS DELETE …` | 해당 월까지 파티션만 읽음, (expires_on) 인덱스 사용 |
| 덧붙이기 전용 | location_audit UPDATE · DELETE | 둘 다 45000 오류로 막힘 |
| 받음 기록 | DELIVERY_JOB 행 notification_id로 UPDATE | 1건 갱신, 다른 채널 행은 NULL |
| 파티션 관리 | `REORGANIZE PARTITION p_future` · `DROP PARTITION` | 오류 0 |
| 통합 재검사(2026-12-11, 클로니 결정 A ~ G 반영) | 일회용 `npd-sqlcheck-int`(mariadb:11.4) 한 대에 4개 서비스 sql 블록 차례 실행 · 두 번째 실행 | 1회차 · 2회차 모두 오류 0. 표 member 15 · course 21 · outing 20 · ai 12, UUID 칸 CHAR(36) 84개 모두 ascii, outbox 실패 사유 칸 4개 서비스 `last_error` |
| 통합 제약 시험 | location_point `expires_on` NULL 삽입 · 값 있는 삽입 | NULL은 1048 거부, 값 있는 행 저장. ERD 재검사 통과 |

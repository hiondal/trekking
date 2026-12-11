# 백킹서비스 설치 결과서

## 구성 환경
- 환경: docker compose(로컬 개발), 프로젝트 이름 `trekking-dev`, 파일 `docker-compose.yml`(프로젝트 루트 단일)  
- 기동 일시: 2026-12-11(Docker 27.5.1, Compose v2.32.4)  
- 활성화 프로파일: 기본 + `mock`(Prism 4개). `ai` 프로파일은 서비스 이미지가 없어 자리(주석)만 둠  
- 기존 사용자 구성(`infra/local/mariadb`의 `trekking-mariadb` · `trekking-mariadb-data`)은 건드리지 않음.  
  이 compose는 컨테이너 · 볼륨 이름을 모두 `trekking-dev-*`로 사용함  
- 호스트 포트는 모두 `127.0.0.1`에만 열음. 기존 `infra/local/mariadb`와 3306을 동시에 쓸 수 없음  
  (둘 다 켜려면 `.env`의 `MARIADB_PORT` 변경)

## 서비스 연결 정보

### MariaDB 11.4 (`trekking-dev-mariadb`)
| 항목 | 값 |
|------|---|
| Host · Port | localhost · 3306(`MARIADB_PORT`) |
| 문자셋 · 시간대 | utf8mb4 / utf8mb4_unicode_ci · 서버 `+00:00`(UTC) |
| 데이터베이스 | member_db · course_db · outing_db · ai_recommend_db (표는 만들지 않음, Alembic이 Phase 2에서 생성) |
| 런타임 계정 | `member_app` · `course_app` · `outing_app` · `ai_recommend_app` (자기 DB에만 SELECT · INSERT · UPDATE · DELETE · EXECUTE), 비밀번호 `DB_PASSWORD` |
| 마이그레이션 계정 | `member_migrator` · `course_migrator` · `outing_migrator` · `ai_recommend_migrator` (자기 DB ALL + GRANT OPTION), 비밀번호 `DB_MIGRATION_PASSWORD` |
| 위치 전용 계정 | `outing_location`(권한 없이 생성, `location_point` 표 권한은 outing 마이그레이션이 부여), 비밀번호 `LOCATION_DB_PASSWORD` |
| 관리 계정 | `root`, 비밀번호 `MARIADB_ROOT_PASSWORD` |
| 비밀번호 | `.env`에 없으면 compose의 로컬 전용 기본값(`dev_*_pw`) 사용. 값은 로컬 전용이며 운영에서 쓰지 않음 |
| 접속 문자열 예 | `mysql+pymysql://member_app:<DB_PASSWORD>@localhost:3306/member_db` (비밀번호 특수문자는 `URL.create()`로 조립) |

### moto 서버 5.2.7 (`trekking-dev-moto`, SNS · SQS · S3 · KMS)
| 항목 | 값 |
|------|---|
| 주소 | `AWS_ENDPOINT_URL=http://localhost:5000`(호스트) / `http://moto:5000`(compose 안), 리전 `ap-northeast-2`, 가짜 키 `test`/`test` |
| 주제 | `trekking-events` → `arn:aws:sns:ap-northeast-2:123456789012:trekking-events` |
| 구독 대기열 4 | `member-sub` · `course-sub` · `outing-sub` · `ai-sub` (원본 전달 + `event_type` 필터) |
| 그 밖 대기열 2 | `location-queue`(위치) · `ai-recompute`(AI 재계산). 둘은 주제를 구독하지 않음(직접 적재) |
| DLQ 6 | 위 6개마다 `<이름>-dlq`, 최대 수신 5회 · 가시성 60초 · 보존 위치 1일(DLQ 4일) / 나머지 4일(DLQ 14일) |
| 버킷 | `trekking-photo` · `trekking-bundle` |
| 대기열 주소 | `http://localhost:5000/123456789012/<이름>` (예: `SUBSCRIPTION_QUEUE_URL=http://localhost:5000/123456789012/member-sub`) |
| 구독 필터 | member-sub: OutingFinished / course-sub: CoupleConsentWithdrawn · CourseLiked · RecommendationComputed · RecommendationDeleted · ReasonSentencePublished / outing-sub: CoupleConsentWithdrawn / ai-sub: CoupleProfileChanged · CoupleConsentWithdrawn · CourseCandidatesPublished · WeatherBandChanged · OutingFinished · CourseLiked (logical-architecture.md E-1 ~ E-9) |
| 저장 | 메모리. 재기동하면 사라지므로 `moto-init`(자동) 또는 `docker compose run --rm moto-init`로 다시 만듦 |

### Prism 모의 서버 (`mock` 프로파일, `stoplight/prism:4`)
| 서비스 | 주소 | 명세 |
|--------|------|------|
| 회원 | http://localhost:4011 | docs/design/api/member-service-api.yaml |
| 코스 | http://localhost:4012 | course-service-api.yaml |
| 나들이 | http://localhost:4013 | outing-service-api.yaml |
| AI 추천 | http://localhost:4014 | ai-recommend-service-api.yaml |

### Redis
- 사용 안 함(MVP 캐시 서버 없음, dev-plan 10-2). 서비스 블록 없음

## 기동 명령어
```bash
cp .env.example .env                              # 이미 있으면 생략. 값을 비워 두면 로컬 기본값 사용
docker compose up -d                              # MariaDB + moto + moto-init
docker compose --profile mock up -d               # + Prism 4개
docker compose run --rm moto-init                 # moto를 재시작한 뒤 자원 다시 만들기(여러 번 실행 가능)
docker compose down                               # 중지(데이터 유지) / down -v 는 DB 볼륨까지 삭제
```
시험 스크립트: `tools/backing/verify_messaging.py`(Q-1, boto3 필요). 호스트에 boto3가 없으면 아래처럼 실행함.  
```bash
docker run --rm --network trekking-dev_default -e AWS_ENDPOINT_URL=http://moto:5000 \
  -v "$(pwd -W)/tools/backing:/work:ro" python:3.12-slim \
  sh -c "pip install -q boto3==1.44.22 && python /work/verify_messaging.py"
```

## 연결 확인 결과(모두 2026-12-11 실제 실행)
- [x] `docker compose ps`: mariadb · moto `healthy`, moto-init `Exited (0)`  
- [x] MariaDB: `SHOW DATABASES`에 4개 DB 확인, `SELECT @@global.time_zone` = `+00:00`, 버전 `11.4.14-MariaDB`, 문자셋 utf8mb4  
- [x] 계정: `*_app` 4 · `*_migrator` 4 · `outing_location` 1 생성. `member_migrator`로 표 생성 → `member_app`으로 INSERT · SELECT 성공 →  
  `member_app`의 DROP 거부 · `member_app`의 `course_db` 접근 거부(ERROR 1044) · `course_app`의 `SHOW DATABASES`에 `course_db`만 보임. 시험 표는 삭제함  
- [x] moto: `moto-init` 출력으로 주제 1 · 대기열 6(+DLQ 6) · 구독 4 · 버킷 2 생성 확인, 2회 더 실행해도 오류 없음(멱등), 호스트 `curl localhost:5000/moto-api/` = 200  
- [x] Q-1(아래), [x] Prism 4개: `/health` 4개 모두 HTTP 200(`{"status":"UP","service":"member|course|outing|ai-recommend",...}`),  
  `GET :4011/ready` 200, `GET :4012/courses/recommendations`(인증 없음) 401 `UNAUTHORIZED`(명세의 security 반영 확인)  
- [ ] 미실행: DLQ 이동(수신 5회 초과) 동작, S3 미리 서명 주소, KMS, SQS 호스트 주소(`localhost:5000/<계정>/<대기열>`)로 boto3 수신(compose 안 주소 `moto:5000`으로만 시험함)

### Q-1: moto SNS → SQS 원본 전달 + 메시지 속성 필터 — 통과
- 시험: `tools/backing/verify_messaging.py`. 사건 5종(CoupleProfileChanged · CoupleConsentWithdrawn · OutingFinished ·  
  RecommendationComputed · ReasonSentencePublished)을 `event_type` 메시지 속성과 함께 주제에 발행 → 구독 대기열 4개에서 수신  
- 결과: `OK` 4/4, `RESULT: PASS`  
  - member-sub: OutingFinished만 / course-sub: CoupleConsentWithdrawn · RecommendationComputed · ReasonSentencePublished /  
    outing-sub: CoupleConsentWithdrawn만 / ai-sub: CoupleProfileChanged · CoupleConsentWithdrawn · OutingFinished  
  - 본문이 발행한 EventEnvelope JSON과 정확히 같음(SNS 봉투 `Type`/`TopicArn` 없음 = 원본 전달 동작)  
  - 수신 메시지에 `event_type` · `traceparent` 메시지 속성이 보존됨  
- 결론: 발행 어댑터 우회(구독 대기열 직접 전송)는 필요 없음. 어댑터는 운영과 같은 코드(SNS Publish + `event_type` 속성)로 로컬 시험 가능

## 알려 둘 점
- Prism: `stoplight/prism:5`와 `latest`는 4개 yaml 모두 `Cannot read properties of undefined (reading 'isPrimary')`로 기동 실패 →  
  `stoplight/prism:4`로 고정함(Prism 4는 정상). yaml 문제인지 Prism 5 결함인지는 가르지 않음  
- 위치 칸 분리: 로컬 초기화에서는 `outing_app`이 `outing_db.*` 전체 DML 권한을 가짐(표가 아직 없어 표 단위 권한을 줄 수 없음).  
  outing.md 7절의 `location_point` 분리(앱 계정 제외 · `outing_location`만 허용)와 확인자료 표 SELECT · INSERT 전용은  
  outing 마이그레이션에서 db 단위 권한을 표 단위로 바꾸며 적용해야 함. `outing_migrator`는 root 없이 GRANT 가능하도록 GRANT OPTION을 가짐  
  (db 단위 권한 회수는 root만 가능 → 이 정리는 init 스크립트 수정 또는 마이그레이션 단계 결정 필요)  
- init 스크립트(`docker/mariadb/init/01-init-databases.sh`)는 DB 볼륨이 비어 있을 때만 실행됨. 반영하려면 `docker compose down -v` 후 재기동.  
  줄바꿈은 LF여야 하므로 `.gitattributes`에 `*.sh text eol=lf` 추가를 권장함(이 단계에서는 파일 범위 밖이라 추가하지 않음)  
- 대기열 · 버킷 초기화 스크립트 위치: dev-plan 1.2는 `infra/local/bootstrap_messaging.py`로 적었으나 `tools/backing/bootstrap_messaging.py`로 만듦(문서 정정 필요)  
- 현재 상태: `trekking-dev-mariadb` · `trekking-dev-moto` · prism 4개 실행 중(다음 단계에서 사용), `trekking-dev-moto-init`은 종료됨(정상)
- 로컬 포트 충돌(2026-12-11 Phase 1/Step 6): 다른 프로젝트 `trekking-mariadb`가 3306을 점유해 `.env`의 `MARIADB_PORT=3308`로 변경.  
  서비스 4개 `.run.xml`의 `DB_PORT`도 3308. 3306이 비어 있는 환경에서는 `.env` 값을 비우고 `DB_PORT`를 3306으로 되돌림  

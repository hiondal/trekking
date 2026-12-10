# 외부 연동 목록

- 작성: 아키(소프트웨어 아키텍트), 2026-12-11, 설계 Phase 3/Step 3  
- 기준 가이드: `resources/guides/design/external-integration.md`(npd 플러그인)  
- 검토한 입력: 외부 시퀀스 11개 · 내부 시퀀스 53개, 패키지 구조도 7.7(어댑터 표), 클래스 `Settings` 4개,  
  AI 서비스 설계서(2 · 3 · 6 · 12 · 18장), HighLevel 아키텍처(1.2 · 6.1 · 7.2.3 · 8 · 11장, 읽기만),  
  패턴 정의서, 논리 아키텍처, `.temp/design/rag-source-review.md`, `.temp/design/sequence-assumptions.md`, `.env.example`  
- 실제 키 · 비밀 값은 이 문서에 없음(이름만 기록). `.env` 파일은 열지 않음  
- AI 항목(EXT-01 · EXT-02 · EXT-17)은 AI 서비스 설계서 값을 그대로 옮김. 마법사 검토 대상

---

## 1. 요약

- 외부 연동 수: **17개 (필수 7, 선택 10)**

| 분류 | 수 | ID |
|------|:--:|----|
| LLM | 1 | EXT-01 |
| AI 부가 서비스 | 1 | EXT-02 |
| 메시징 | 2 | EXT-03 · EXT-04 |
| 위치 · 지도 | 1 | EXT-05 |
| 공공 · 도메인 데이터 | 4 | EXT-06 · EXT-07 · EXT-08 · EXT-09 |
| 인증 Provider | 1 | EXT-10 |
| 스토리지 · 클라우드(AWS 관리형 기반 시설) | 7 | EXT-11 ~ EXT-17 |

- 제공자 선택 방식: **자동 진행(권장안 적용)**. 대안이 있는 항목은 4장에 근거 기록  
- 제공자 미정: **0건**. 다만 EXT-07 · EXT-08은 '공식 자동 수집 경로가 확인되지 않은 부분'을 운영자 수기 확인으로 메움  
  (내부 시퀀스 `course-통제정보정기갱신` 2절, 4장 근거)  
- 시퀀스 외부 참여자 대조: 외부 · 기반 시설 참여자 24종 모두 연동 ID에 대응, 그 밖의 참여자 5종은 제외 사유 기록,  
  **누락 0**(7장)  
- 어댑터 대조: 패키지 구조도 7.7 표 **26행** 모두 대응(연동 20행 · 내부 부품 6행), 누락 0(8장).  
  위임 지시의 '24개'와 차이: 7.7 표 실제 행 수가 26행(RAG 반영으로 `RagEmbeddings` · `RagStore` 행 포함)  
- 사용자 키 상태

| 상태 | 키 · 계정 |
|------|----------|
| 보유(`.env`에 이름 있음) | `GROQ_API_KEY`(EXT-01), `OPENAI_API_KEY`(EXT-02) |
| 사용자 발급 완료(활용신청 승인은 API별 확인) | `DATA_GO_KR_SERVICE_KEY`(EXT-06 · EXT-07 · EXT-09, Decoding 일반 인증키 형식) |
| 발급 필요 | 네이버 클라우드 SENS 키 · 발신번호(EXT-03), 네이버 지도 Client ID(EXT-05), Firebase 서비스 계정 · APNs 인증 키(EXT-04), AWS 계정(EXT-10 · EXT-11 ~ EXT-17, 배포 단계) |
| 발급 없음 | EXT-08(공개 공지, 자격 증명 없음) |

---

## 2. 외부 연동 목록

| ID | 분류 | 제공자 | 용도 | 호출 서비스 | 필수 여부 |
|----|------|--------|------|-------------|----------|
| EXT-01 | LLM | Groq / `openai/gpt-oss-20b` | 추천 이유 문장 1개 생성(RAG 근거 인용) (UFR-CRSE-030b · NFR-COMM-080a) | ai-recommend(재계산 작업자) | 선택 |
| EXT-02 | AI 부가 서비스 | OpenAI Embeddings / `text-embedding-3-small`(1536차원) | RAG 근거 조각 · 조회문 임베딩 (UFR-CRSE-030b) | ai-recommend(색인 배치 · 재계산 작업자) | 선택 |
| EXT-03 | 메시징 | 네이버 클라우드 플랫폼 SENS(SMS · LMS) | 부모님 확인번호, 시작 · 마침 안내, 자녀 링크, 권리 요청 결과 문자 (UFR-MEMB-010 · 030 · 050 · 100, UFR-WALK-340, AFR-MEMB-010) | member(작업자, 아웃박스) | 필수 |
| EXT-04 | 메시징 | Firebase Cloud Messaging HTTP v1(`firebase-admin`), 아이폰은 FCM 경유 APNs | 함께 걷기 요청 · 쉬어가자 · '우리 쉼' 신호 · 미확인 재알림 · 떨어짐 위치 전달 푸시 (UFR-WALK-050a · 060 · 160 · 170) | outing(작업자) | 필수 |
| EXT-05 | 위치 · 지도 | 네이버 클라우드 플랫폼 Maps(네이버 지도 모바일 SDK) | 코스 경로 · 쉼터 · 화장실 지도 그림, 추억 지도 (UFR-CRSE-070 ~ 110, UFR-WALK-260 ~ 300) | 부모님 앱(휴대폰 SDK, 서버 경유 없음) | 선택 |
| EXT-06 | 공공 · 도메인 데이터 | 기상청(공공데이터포털): 단기예보 조회서비스 · 기상특보 조회서비스 | 추천 지역 격자 날씨 · 특보 → 날씨 구간(E-4) (UFR-CRSE-040 · 030b) | course(정기 작업 · 메인 조회) | 선택 |
| EXT-07 | 공공 · 도메인 데이터 | 산림청(공공데이터포털): 등산로정보 + 입산통제 정보 | 등산로 · 산불 입산통제 갱신 (AFR-CRSE-030, NFR-D04) | course(정기 작업) | 선택 |
| EXT-08 | 공공 · 도메인 데이터 | 국립공원공단(누리집 탐방로 통제 공지, 공식 오픈API 미확인) | 국립공원 탐방로 통제 확인 (AFR-CRSE-030, NFR-D04) | course(정기 작업, 기본 꺼짐 + 운영자 수기 확인) | 선택 |
| EXT-09 | 공공 · 도메인 데이터 | 한국관광공사 두루누비 정보 서비스(공공데이터포털) | RAG 원본(코스 · 길 소개 서술 필드) 수집 (UFR-CRSE-030b) | 수집 스크립트(서비스 밖, develop Phase 0 준비 도구) | 선택 |
| EXT-10 | 인증 Provider | Amazon Cognito 사용자 풀(운영자 전용, 다단계 인증) | 운영자 로그인 · 역할 토큰 (AFR-COMM-010) | 운영자 웹, API Gateway JWT 권한 부여 | 필수 |
| EXT-11 | 스토리지 · 클라우드 | Amazon SNS(사건 주제) + Amazon SQS(구독 대기열 4 · 위치 대기열 1 · 실패 대기열) | 사건 E-1 ~ E-9 발행 · 구독, 위치 적재, 재계산 작업 (NFR-COMM-070a 등) | member · course · outing · ai-recommend | 필수 |
| EXT-12 | 스토리지 · 클라우드 | Amazon S3 비공개 버킷(미리 서명된 주소) | 사진 저장소: 나들이 사진 · 운영자 쉼터 사진 올리기 · 보기 (UFR-WALK-210 · 260, AFR-CRSE-010) | outing · course | 선택 |
| EXT-13 | 스토리지 · 클라우드 | Amazon S3 + Amazon CloudFront | 정적 배포: 코스 묶음 · 설정 묶음, 자녀 문자 링크 웹 · 운영자 웹 (UFR-CRSE-100, AFR-CRSE-010) | course(묶음 발행), 부모님 앱 · 웹(받기) | 필수 |
| EXT-14 | 스토리지 · 클라우드 | Amazon API Gateway HTTP API + Lambda 권한 부여 + 기기 폐기 목록(Amazon DynamoDB 권장, H-3) | 진입점 토큰 검증 · 요청 제한, 연결 끊기 1분 안 반영 (NFR-S08) | member(폐기 목록 쓰기), 모든 클라이언트(진입) | 필수 |
| EXT-15 | 스토리지 · 클라우드 | Amazon CloudWatch Logs + AWS X-Ray(AWS Distro for OpenTelemetry) | 측정 저장소: 측정 사건 · 로그 · 추적 (NFR-COMM-080b, NFR-V05) | 4개 서비스(표준 출력 · OTLP) | 선택 |
| EXT-16 | 스토리지 · 클라우드 | AWS Secrets Manager + AWS KMS | DB 비밀번호 · 칸 암호 키 · 토큰 서명 키 · 외부 API 키 보관, 위치 칸 암호 키 (NFR-S 계열) | 4개 서비스(기동 때 주입) | 필수 |
| EXT-17 | 스토리지 · 클라우드 | Amazon S3(색인 세대 게시) + 파드 로컬 복사 | RAG 색인 세대 폴더(Chroma · BM25) 게시 · 내려받아 읽기 | ai-recommend(색인 Job 쓰기 · 작업자 읽기) | 선택 |

- 필수 여부 근거: 필수 = 이 연동 없이는 핵심 흐름(가입 확인번호, 둘 사이 쉼 신호, 운영자 코스 등록, 사건 전달,  
  코스 묶음 배포, 진입 인증, 비밀값 주입)이 동작 불가. 선택 = 시퀀스 alt 흐름의 대체 동작으로 화면이 계속 동작(5장)  
- EXT-07 · EXT-08 · EXT-06은 '선택'이지만 안전 관련 폴백(통제 의심 길 제외 · 특보 없음으로 바꾸지 않음)이 붙음

---

## 3. 크리덴셜 · 환경변수

### 3.1 연동별 크리덴셜

| ID | 필요 크리덴셜 | 환경변수 | 발급처 | 테스트 대체 수단 |
|----|--------------|----------|--------|-----------------|
| EXT-01 | API Key | `GROQ_API_KEY`(비밀), `GROQ_MODEL`(설정, 기본 `openai/gpt-oss-20b`) | https://console.groq.com/keys | Groq 무료 계획 키(한도 작음), 가짜 어댑터(`LanguageModelPort` 가짜 구현, 고정 JSON), 문장 틀 폴백 시험 |
| EXT-02 | API Key | `OPENAI_API_KEY`(비밀), `EMBEDDING_MODEL`(설정, 기본 `text-embedding-3-small`) | https://platform.openai.com/api-keys | 가짜 임베딩(문장 해시로 만든 고정 벡터), 시험 색인 견본(`test-data/rag/`), 교체 자리 BGE-M3 로컬(2.2) |
| EXT-03 | Access Key ID · Secret Key(서브 계정, SENS 권한만), SENS 서비스 ID, 사전 등록 발신번호 | `NCP_ACCESS_KEY` · `NCP_SECRET_KEY`(비밀), `NCP_SENS_SERVICE_ID`, `SMS_SENDER_NUMBER`, `SMS_API_URL`(설정) | https://console.ncloud.com (Simple & Easy Notification Service → 프로젝트 생성 · 발신번호 등록, 마이페이지 → 인증키 관리) | 샌드박스 없음 → 가짜 어댑터(`SmsGatewayPort` 가짜 구현: 보낼 내용을 로그 · 시험 표에 기록), 통합 시험은 팀원 본인 번호로 소량 실발송 |
| EXT-04 | Firebase 서비스 계정 JSON, APNs 인증 키(.p8, Firebase 콘솔에 올림), 앱 설정 파일(`google-services.json` · `GoogleService-Info.plist`) | `GOOGLE_APPLICATION_CREDENTIALS`(서비스 계정 JSON 경로, 비밀), 앱 빌드: `GOOGLE_SERVICES_JSON` · `GOOGLE_SERVICE_INFO_PLIST`(EAS 파일 비밀) | https://console.firebase.google.com (프로젝트 설정 → 서비스 계정), APNs 키: https://developer.apple.com/account (Certificates, IDs & Profiles → Keys) | `messaging.send(..., dry_run=True)` 검증 전송, 가짜 어댑터(`PushPort` 가짜 구현), 안드로이드 에뮬레이터(구글 플레이 포함) 실수신, 아이폰은 실기기 시험 |
| EXT-05 | Maps Client ID(앱에 들어가는 공개 식별자, 앱 패키지 · 번들 ID로 사용 제한) | `EXPO_PUBLIC_NAVER_MAP_CLIENT_ID`(앱 빌드) | https://console.ncloud.com (Maps → Application 등록) | 지도 없는 화면(단순 그림 + 쉼터 목록, 시퀀스 alt 흐름 그대로)으로 개발 · 시험, 무료 이용 한도는 발급 때 콘솔에서 확인(미확인) |
| EXT-06 | 공공데이터포털 일반 인증키(Decoding) + 활용신청 승인 2건 | `DATA_GO_KR_SERVICE_KEY`(비밀), `KMA_BASE_URL`(설정, 기본 `https://apis.data.go.kr/1360000`) | https://www.data.go.kr/data/15084084/openapi.do (단기예보), 기상특보 조회서비스(`WthrWrnInfoService`, 포털 ID 15000415로 보이나 미확인 → develop Phase 0에서 확인 후 활용신청) | 개발계정(일 트래픽 한도 있음), 고정 견본 응답 JSON(맑음 · 폭염 · 강풍 · 특보 · 오류 코드 22/30)으로 가짜 어댑터 |
| EXT-07 | 공공데이터포털 일반 인증키(Decoding) + 활용신청 승인 | `DATA_GO_KR_SERVICE_KEY`(비밀), `PUBLIC_DATA_BASE_URL`(설정, 기본 `https://apis.data.go.kr`) | https://www.data.go.kr/data/15158970/openapi.do (산림청 등산로정보), 입산통제 전용 API는 2026-12-11 검색에서 미확인 | 고정 견본 응답 JSON(통제 있음 · 없음 · 실패), 수기 확인 등록(운영자 웹)으로 통제 상태 시험 |
| EXT-08 | 없음(공개 공지 읽기) | `NATIONAL_PARK_BASE_URL`(설정), `NATIONAL_PARK_FETCH_ENABLED`(설정, 기본 `false`) | 발급 없음. 원천: https://www.knps.or.kr (탐방로 통제 공지) | 기본 꺼짐 + 운영자 수기 확인(시퀀스 2절). 자동 읽기를 켤 때는 저장한 견본 페이지로 변환 시험 |
| EXT-09 | 공공데이터포털 일반 인증키(Decoding) + 활용신청 승인, 요청 변수 `MobileApp`(서비스명) | `DATA_GO_KR_SERVICE_KEY`(비밀), `DATA_GO_KR_MOBILE_APP`(설정, 서비스명), `DURUNUBI_BASE_URL`(설정, 포털 상세 '서비스 URL' 값) | https://www.data.go.kr/data/15101974/openapi.do | 한 번 수집한 파일을 `rag-source/`에 커밋(라이선스 허용분) → 이후 키 없이 색인, 가상 합성 문서(`test-data/rag/`) |
| EXT-10 | 사용자 풀 ID · 앱 클라이언트 ID · 호스팅 로그인 도메인(비밀 아님), 발급자 주소 · 대상(API Gateway JWT 권한 부여 설정) | 운영자 웹 빌드: `VITE_COGNITO_USER_POOL_ID` · `VITE_COGNITO_CLIENT_ID` · `VITE_COGNITO_DOMAIN`, 배포 설정: `COGNITO_ISSUER_URL` · `COGNITO_AUDIENCE` | AWS 콘솔 → Amazon Cognito(ap-northeast-2) 사용자 풀 생성 | 개발용 사용자 풀(같은 AWS 계정), 로컬은 개발 전용 가짜 운영자 클레임 주입(운영 빌드에서 제외) |
| EXT-11 | IAM 역할(EKS 파드 단위), 로컬은 LocalStack 가짜 키 | `AWS_REGION`, `EVENT_TOPIC_ARN`, `SUBSCRIPTION_QUEUE_URL`(서비스마다 자기 대기열), `LOCATION_QUEUE_URL`(outing), `RECOMPUTE_QUEUE_URL`(ai-recommend), 로컬만 `AWS_ENDPOINT_URL` · `AWS_ACCESS_KEY_ID` · `AWS_SECRET_ACCESS_KEY` | AWS 계정(배포 단계, 인프라 코드로 생성) | LocalStack(SNS · SQS) 로컬 구성, 가짜 포트 구현 단위 시험 |
| EXT-12 | IAM 역할(버킷 읽기 · 쓰기 · 미리 서명) | `AWS_REGION`, `PHOTO_BUCKET`, 로컬만 `AWS_ENDPOINT_URL` | AWS 계정(배포 단계) | LocalStack S3 또는 MinIO, 미리 서명 주소 기한 경계 시험 |
| EXT-13 | IAM 역할(버킷 쓰기 · 필요 시 무효화) | `BUNDLE_BUCKET`, `CDN_DISTRIBUTION_ID`, `CDN_BASE_URL`(서비스), `EXPO_PUBLIC_CDN_BASE_URL`(앱 빌드) | AWS 계정(배포 단계) | LocalStack S3 + 로컬 정적 서버(묶음 파일 받기 시험) |
| EXT-14 | IAM 역할(폐기 목록 쓰기), 권한 부여 함수 실행 역할 | `REVOCATION_TABLE_NAME`(member, H-3 확정 전 권장 이름), 클라이언트 빌드: `EXPO_PUBLIC_API_BASE_URL` · `VITE_API_BASE_URL` | AWS 계정(배포 단계) | 로컬은 Gateway 없이 시험용 클레임 주입, 폐기 목록은 LocalStack DynamoDB 또는 가짜 포트 |
| EXT-15 | IAM 역할(Fluent Bit · ADOT 애드온) | `OTEL_EXPORTER_OTLP_ENDPOINT` · `OTEL_SERVICE_NAME`(OpenTelemetry 표준 이름) | AWS 계정(배포 단계) | 로컬은 표준 출력 JSON 로그만, 추적 수집기 없이 동작 |
| EXT-16 | IAM 역할(비밀 읽기 · 키 사용), External Secrets 연결 | `DB_PASSWORD`, `FIELD_ENCRYPTION_KEY`, `SEARCH_HASH_KEY`, `JWT_SIGNING_KEY`, `TOKEN_PUBLIC_KEY`, `INTERNAL_SERVICE_TOKEN`, `LOCATION_ENCRYPTION_KEY_ID`(KMS 키 ARN) + 3.2의 외부 API 키 | AWS 계정(배포 단계) | 로컬 `.env`에 개발용 키(개발자가 직접 만든 값), KMS는 LocalStack KMS 또는 로컬 대칭 키 가짜 구현 |
| EXT-17 | 없음(IRSA 역할로 S3 읽기 · 쓰기, 로컬은 폴더) | `RAG_INDEX_DIR`(기본 `./rag-index`), `RAG_SOURCE_DIR`(기본 `./rag-source`) | AWS 계정(배포 단계) | 로컬 Docker 볼륨 · 폴더 |

- 공공데이터포털 키 1개 원칙(클로니 결정): EXT-06 · EXT-07 · EXT-09는 모두 `DATA_GO_KR_SERVICE_KEY` 하나를 씀.  
  키는 계정 단위라 같은 값이지만 **API마다 활용신청 승인이 따로 필요**. 값은 Decoding(일반 인증키) 형식 기준이며  
  HTTP 클라이언트가 쿼리 문자열을 인코딩하므로 Encoding 형식 값을 넣으면 이중 인코딩 오류(포털 오류 코드 30)가 날 수 있음  
- 공개 식별자(EXT-05 Client ID, EXT-10 풀 · 클라이언트 ID)는 비밀이 아니지만 저장소 커밋 대신 빌드 환경변수로 넣음

### 3.2 서비스별 환경변수(`Settings` 칸 ↔ 환경변수)

| 서비스 | `Settings` 칸(클래스 설계) | 환경변수 | 연동 ID | 비고 |
|--------|---------------------------|----------|---------|------|
| member | `sms_api_url` · `sms_api_key` · `sms_sender_number` | `SMS_API_URL` · `NCP_ACCESS_KEY` + `NCP_SECRET_KEY` + `NCP_SENS_SERVICE_ID` · `SMS_SENDER_NUMBER` | EXT-03 | SENS는 키 2개 서명 방식 → `sms_api_key` 칸을 `ncp_access_key` · `ncp_secret_key` · `sens_service_id` 3칸으로 나눠야 함(개발 반영) |
| member | `revocation_api_url` · `revocation_api_key` | `REVOCATION_TABLE_NAME` | EXT-14 | H-3에서 DynamoDB 확정 시 칸 이름 변경(개발 반영). 다른 저장소로 정해지면 그에 맞춤 |
| member | `broker_url` · `event_topic` · `consume_queue` | `AWS_ENDPOINT_URL`(로컬만) · `EVENT_TOPIC_ARN` · `SUBSCRIPTION_QUEUE_URL` | EXT-11 | - |
| member | `jwt_signing_key` · `field_encryption_key` · `search_hash_key` · `internal_service_token` · `db_password` | `JWT_SIGNING_KEY` · `FIELD_ENCRYPTION_KEY` · `SEARCH_HASH_KEY` · `INTERNAL_SERVICE_TOKEN` · `DB_PASSWORD` | EXT-16 | - |
| course | `kma_base_url` · `kma_service_key` | `KMA_BASE_URL` · `DATA_GO_KR_SERVICE_KEY` | EXT-06 | - |
| course | `public_data_base_url` · `public_data_service_key` | `PUBLIC_DATA_BASE_URL` · `DATA_GO_KR_SERVICE_KEY` | EXT-07 | 같은 키 값 |
| course | `national_park_base_url` | `NATIONAL_PARK_BASE_URL` (+ `NATIONAL_PARK_FETCH_ENABLED`) | EXT-08 | 켜기 칸 추가 필요(개발 반영) |
| course | `photo_bucket` · `photo_key_ttl_seconds` | `PHOTO_BUCKET` | EXT-12 | - |
| course | `bundle_bucket` · `cdn_distribution_id` | `BUNDLE_BUCKET` · `CDN_DISTRIBUTION_ID` | EXT-13 | - |
| course | `broker_topic` | `EVENT_TOPIC_ARN` | EXT-11 | 코스 구독 대기열 칸이 `Settings`에 없음 → `subscription_queue_url` 추가 필요(개발 반영) |
| course | `member_base_url` | `MEMBER_SERVICE_URL` | 내부(S-1) | 외부 연동 아님 |
| outing | `location_queue_url` · `event_topic` | `LOCATION_QUEUE_URL` · `EVENT_TOPIC_ARN` | EXT-11 | 나들이 구독 대기열 칸 없음 → `subscription_queue_url` 추가 필요(개발 반영) |
| outing | `location_encryption_key_id` | `LOCATION_ENCRYPTION_KEY_ID` | EXT-16 | - |
| outing | `photo_bucket` | `PHOTO_BUCKET` | EXT-12 | course와 같은 버킷, 접두어로 구분(물리 설계 확정) |
| outing | `push_credentials_path` | `GOOGLE_APPLICATION_CREDENTIALS` | EXT-04 | `firebase-admin` 기본 자격 증명 이름과 같음 |
| outing | `member_base_url` · `course_base_url` | `MEMBER_SERVICE_URL` · `COURSE_SERVICE_URL` | 내부(S-2 · S-3) | 외부 연동 아님 |
| ai-recommend | `groq_api_key` · `groq_model` | `GROQ_API_KEY` · `GROQ_MODEL` | EXT-01 | `groq` SDK 기본 이름과 같음 |
| ai-recommend | `embedding_api_key` · `embedding_model` | `OPENAI_API_KEY` · `EMBEDDING_MODEL` | EXT-02 | AI 설계서 2.3 · 16장의 `EMBEDDING_API_KEY`를 `OPENAI_API_KEY`로 통일(6.3, 마법사 확인) |
| ai-recommend | `broker_url` · `recompute_queue_name` · `event_topic` | `AWS_ENDPOINT_URL`(로컬만) · `RECOMPUTE_QUEUE_URL` · `EVENT_TOPIC_ARN` | EXT-11 | 칸 이름 `recompute_queue_name` → URL 값 |
| ai-recommend | `rag_index_dir` · `rag_source_dir` | `RAG_INDEX_DIR` · `RAG_SOURCE_DIR` | EXT-17 | - |
| ai-recommend | `token_public_key` · `db_password` | `TOKEN_PUBLIC_KEY` · `DB_PASSWORD` | EXT-16 | - |

- 같은 연동은 서비스가 달라도 같은 이름 사용(`EVENT_TOPIC_ARN`, `PHOTO_BUCKET`, `DB_PASSWORD` 등)  
- `.env.example` 반영 대상(개발 Phase 0): 위 이름 목록. 값은 넣지 않음

---

## 4. 제공자 선택 근거

| ID | 선택 제공자 | 대안 | 선택 근거 |
|----|------------|------|----------|
| EXT-01 | Groq `openai/gpt-oss-20b` | OpenAI GPT-5.4 nano, Google Gemini 3.5 Flash-Lite, Groq `openai/gpt-oss-120b`(품질 상향 자리) | AI 설계서 2.2 그대로: 비교한 공개 단가 중 입력 · 출력 모두 가장 쌈, 구조화 출력 strict 지원, 논리 아키텍처 이후 'LLM = Groq' 유지. 키 이미 보유 |
| EXT-02 | OpenAI `text-embedding-3-small` | BGE-M3 · KURE 로컬, Groq 임베딩 | AI 설계서 2.2 그대로: 후보가 수십 청크라 모델 차이 작음, 이미지 · 메모리 증가 없음, 키 보유. Groq는 공식 운영 모델 표에 임베딩 없음(Q-1, 6.2) |
| EXT-03 | 네이버 클라우드 SENS | NHN Cloud Notification(SMS), 솔라피(CoolSMS), AWS End User Messaging SMS, 카카오 알림톡(2단계) | ① 국내 발신번호 사전 등록 방식이라 국내 번호로 표시(5060 부모님 · 자녀가 낯선 국제 발신을 스미싱으로 오해할 위험 줄임). AWS 문자는 한국 발신번호 표시 지원 여부가 불확실(미확인)해 제외 ② EXT-05 네이버 지도와 같은 네이버 클라우드 계정 · 결제 · 서브 계정 권한 관리 하나로 묶임 ③ HTTP 서명 API라 SDK 없이 어댑터 한 곳에서 호출. 알림톡은 비용이 낮지만 템플릿 심사 · 채널 개설이 필요해 2단계 검토 |
| EXT-04 | FCM HTTP v1(`firebase-admin`), 아이폰은 FCM 경유 APNs | Expo Push Service, APNs 직접 연동(두 번째 어댑터), AWS SNS 모바일 푸시 | 클래스 설계 `FcmPushGateway` · HLA 가정과 일치, 어댑터 1개로 두 운영체제 처리, 무료. Expo 문서상 `getDevicePushTokenAsync`는 아이폰에서 APNs 토큰을 주므로 앱은 FCM 등록 토큰을 따로 받아야 함(React Native Firebase 메시징 모듈, Sprint 0b 기술 시험 확인). `firebase-admin` 기본 제한 시간이 120초라 `httpTimeout` 3초로 지정 |
| EXT-05 | 네이버 지도 모바일 SDK(네이버 클라우드 Maps) | 카카오맵 SDK, Google Maps SDK | 논리 아키텍처 · PRD 이후 '네이버 지도' 고정, 국내 산길 · 지명 표기, EXT-03과 같은 계정. React Native 연결 범위 · 지도 내려받기는 열린 사항 A-3(Sprint 0b) |
| EXT-06 | 기상청 단기예보 · 기상특보(공공데이터포털) | 기상청 API허브(apihub.kma.go.kr, 별도 인증키), 민간 날씨 API | 공공데이터포털 키 1개로 EXT-07 · EXT-09와 함께 관리(클로니 결정), 무료, 격자(nx · ny) 단위가 코스 격자 저장 구조와 맞음 |
| EXT-07 | 산림청(공공데이터포털): 등산로정보 + 입산통제 | 지자체 · 산림청 공지 수기 확인만 | 등산로정보 API(15158970)는 '이용허락범위 제한 없음'(원천 검토 S11). 산불 입산통제 전용 오픈API는 2026-12-11 검색에서 찾지 못함 → develop Phase 0에서 포털 재검색, 없으면 `fetch_fire_restrictions`는 등산로정보 범위만 받고 입산통제는 운영자 수기 확인으로 운영(시퀀스 2절 경로 그대로) |
| EXT-08 | 국립공원공단 누리집 탐방로 통제 공지(기본 꺼짐) + 운영자 수기 확인 | 공식 오픈API(확인 시 교체), 수기 확인만 | 탐방로 통제 실시간 오픈API를 찾지 못함(포털에는 탐방코스 CSV 15165516만 확인, 통제 칸 없음). 클래스 설계도 키 없는 `NationalParkGateway`. 누리집 자동 읽기는 이용 조건 확인(인사이트) 뒤에만 켬. **검토 필요**: 공단 문의로 공식 제공 경로 확인 |
| EXT-09 | 두루누비 정보 서비스(공공데이터포털) | 두루누비 누리집 화면 글(ALL RIGHTS RESERVED, 제외), 서울둘레길(S17, 조건부) | 원천 검토 S01 · S02: '이용허락범위 제한 없음'으로 요약 · 재서술 가능. 실시간 호출 없음, 수집 스크립트만 |
| EXT-10 | Amazon Cognito(운영자만) | Auth0 · Keycloak, 자체 비밀번호 | 패턴 정의서 Federated Identity 결정, AWS 안에서 API Gateway JWT 권한 부여와 바로 연결, 다단계 인증 내장. 부모님 · 자녀 인증에는 쓰지 않음(핀 · 링크 열쇠) |
| EXT-11 | Amazon SNS + SQS | Amazon MQ, MSK(Kafka), EventBridge | HLA 8.3.1 그대로: 재생 요구 없음, 초당 수백 건, 대기열 깊이 기반 확장(KEDA), 관리 부담 최소 |
| EXT-12 | Amazon S3 비공개 버킷 + 미리 서명 주소 | 앱 서버 경유 올리기 | 패턴 Valet Key: 사진 바이트가 서비스를 거치지 않음 |
| EXT-13 | S3 + CloudFront | 서비스가 직접 묶음 제공 | 패턴 Static Content Hosting · Edge Workload Configuration, 판 번호 파일은 바뀌지 않아 캐시 무효화가 거의 없음 |
| EXT-14 | API Gateway HTTP API + Lambda 권한 부여, 폐기 목록은 DynamoDB 표(권장) | 폐기 목록을 S3 객체 · 회원 서비스 내부 API로 읽기 | 권한 부여 함수가 요청마다 빠르게 조회(키 1개 읽기), 토큰 기한이 지나면 TTL로 자동 삭제. 회원 내부 API 방식은 진입 경로가 회원 서비스 상태에 묶임. 자원 1종 추가라 물리 설계 H-3에서 최종 확정 |
| EXT-15 | CloudWatch Logs + X-Ray(ADOT) | Grafana Cloud · Datadog | HLA 8.4 그대로, 별도 계약 없음 |
| EXT-16 | Secrets Manager + KMS | HashiCorp Vault, 환경변수 직접 입력 | HLA 11.2.2 그대로, External Secrets로 주입, 주기 교체 |
| EXT-17 | Amazon S3 세대 게시 + 파드 로컬 복사 | Amazon EFS 공유 볼륨 | 클로니 결정(HLA 리뷰 AI-4 · OPS-5): Chroma 내장형은 SQLite 파일이라 여러 프로세스 동시 사용이 불안정 → 색인 Job이 S3에 세대 게시, 작업자가 시작 · 세대 변경 때 로컬로 내려받아 읽기 전용 사용. EFS는 대안 |

- 영향받는 설계서 갱신: HLA v1.1 1.2 · 11.2.2 · 12.7에 네이버 클라우드 SENS · FCM HTTP v1 · `OPENAI_API_KEY` 반영 완료,  
  AI 설계서 2.3 · 16장 `OPENAI_API_KEY` 반영 완료(클로니 2026-12-11)

---

## 5. 실패 시 동작

| ID | 타임아웃 | 폴백 | 관련 시퀀스 |
|----|---------|------|------------|
| EXT-01 | 3초(`llm_timeout_seconds`), 재시도 2회, 차단기 연속 5회 실패 → 300초 열림, 월 비용 100% 중지 | 같은 코스 지문의 저장 AI 문장 유지 또는 문장 틀(TemplateReason 기록), 다음 밤 재시도. 메인 화면은 영향 없음 | inner `ai-recommend-이유문장만들기`, outer `03-메인화면보기` |
| EXT-02 | 5초(`embedding_timeout_seconds`, 가정) | 조회문 실패 → 저장 AI 문장 유지 또는 틀. 색인 배치 실패 → 종료 코드 1, 이전 세대 포인터 유지 | inner `ai-recommend-RAG색인만들기` · `ai-recommend-이유문장만들기` |
| EXT-03 | 3초, 재시도 2회, 차단기 | 아웃박스에 남겨 작업자가 다시 보냄, 화면은 '문자가 늦어요 · 다시 보내기' 안내 | outer `01-자녀대리가입` · `02` · `09` · `10` · `11`, inner `member-시작문자발송` · `member-마침문자발송` |
| EXT-04 | 3초(`httpTimeout`), 재시도, 차단기, 알림 번호로 중복 막음 | 전달 실패 → 켜진 휴대폰으로 바로 다시 보냄('상대 휴대폰을 확인할 수 없어요'), 휴대폰 로컬 알림 · 진동, 5분 미확인 재알림 | outer `05-함께걷기` · `07-우리쉼신호` · `08`, inner `outing-미확인재알림` |
| EXT-05 | SDK 응답 없음(휴대폰 안 판단) | 단순 그림 + 쉼터 목록(내려받은 코스 묶음), 서버 호출 0회 | outer `04` · `05` · `06-가까운화장실찾기` · `09` |
| EXT-06 | 화면 경로 3초 · 재시도 없음 · 차단기, 작업자 3초 · 재시도 2회 | 격자 마지막 저장값(유효 3시간 안 '○시 기준'), 넘으면 고정 문구 · 날씨 빼고 추천. 특보를 '없음'으로 바꾸지 않음 | outer `03-메인화면보기`, inner `course-날씨정기갱신` · `course-메인추천조회` |
| EXT-07 | 3초, 재시도 2회, 차단기(작업자만) | 출처별 마지막 성공값 유지, 3일 넘으면 '확인 불가' → 통제 의심 길 추천 제외, 운영자 수기 확인 | outer `04`, inner `course-통제정보정기갱신` |
| EXT-08 | 3초, 재시도 2회, 차단기(켰을 때만) | EXT-07과 같음. 기본은 수기 확인만 | outer `04`, inner `course-통제정보정기갱신` |
| EXT-09 | 수집 스크립트 요청별 제한(개발 단계 설정) | 이전 수집 파일 유지, 색인은 이전 세대 유지. 서비스 영향 없음 | inner `ai-recommend-RAG색인만들기`(rag-source) |
| EXT-10 | 운영자 웹 로그인 화면 기준 | 운영자 기능만 멈춤. 부모님 · 자녀 기능 영향 없음 | outer `04-코스고르고쉼터확인` · `09` |
| EXT-11 | SDK 기본 + 재시도 | 아웃박스 표에 남아 다시 보냄(저장 뒤 보냄), 실패 대기열 1건 이상 경보, 소비자는 처리한 사건 표로 멱등 | inner `*-동의기록` · `course-코스묶음발행` · `outing-나들이마치기` · `ai-recommend-*` 등 |
| EXT-12 | 미리 서명 주소 수 분, 차단기(outing) | 휴대폰 사진 대기열(7일)에서 다시 올림, 보기 실패 시 사진 자리 표시 | outer `04` · `08` · `09`, inner `outing-사진남기기` · `outing-추억이력조회` · `course-코스등록` |
| EXT-13 | CDN 기본 | 휴대폰에 저장된 이전 판 묶음 사용, 발행 실패 시 이전 판 유지 | outer `01` · `04` · `10`, inner `course-코스묶음발행` |
| EXT-14 | 권한 부여 캐시 30초 이하 | 429 · 장애 시 휴대폰 대기열에 남기고 지수 대기 재전송, 폐기 목록 쓰기 실패는 재시도(1분 반영 목표) | inner `member-기기연결끊기` · `member-권리요청처리` · `member-휴대폰첫연결` |
| EXT-15 | 비동기 전송 | 로그 · 추적 유실 허용, 서비스 동작 영향 없음 | outer `03`(측정 저장소) |
| EXT-16 | 기동 때 읽기 | 읽기 실패 → 새 파드 준비 실패, 이전 파드 유지(배포 중단) | 해당 시퀀스 없음(어댑터 8장) |
| EXT-17 | 파일 읽기 | 색인 없음 → 저장 AI 문장 유지 또는 문장 틀 | inner `ai-recommend-이유문장만들기` · `ai-recommend-RAG색인만들기` |

---

## 6. 이 문서에서 정리한 미결 사항

### 6.1 동기 호출 포트 이름(클래스 단계 미결 1건) — 확정

- 규칙: 포트 `{대상 서비스}ClientPort`, 어댑터 `Http{대상 서비스}Client`(나들이 쪽 이름 2개가 이미 이 규칙)  
- 바꿀 이름: 코스 `MemberQueryPort` → `MemberClientPort`, `MemberHttpClient` → `HttpMemberClient`  
- 함께 정리한 어댑터 이름(같은 일은 같은 이름)

| 지금 이름 | 확정 이름 | 까닭 |
|----------|----------|------|
| 코스 `MemberQueryPort` · `MemberHttpClient` | `MemberClientPort` · `HttpMemberClient` | 위 규칙 |
| 회원 `BrokerQueueSubscriber` | `BrokerQueueConsumer` | AI 추천과 같은 일(구독 대기열 받기), 시퀀스 참여자 이름도 Consumer |
| 코스 `PhotoStorageGateway` | `S3PhotoStorage`(포트 `PhotoKeyPort` 유지) | 나들이와 같은 저장소 · 같은 기술 이름 접두어 |

- 반영: 클래스 · 내부 시퀀스 파일 이름 변경은 이 단계에서 하지 않음(지시 범위 밖). 개발 Phase 0 또는 클로니 지시로 반영

### 6.2 Q-1 Groq 임베딩 유무 — 닫힘

- AI 설계서 2.2 · 18장: Groq 공식 운영 모델 표에 임베딩 모델 없음(context7, 2026-12-11 확인) → 임베딩은 EXT-02 OpenAI  
- 남은 '계정 화면 최종 확인'은 결정에 영향 없음(Groq 임베딩이 있어도 업체 추가 없이 OpenAI 유지). 닫음

### 6.3 Q-7 임베딩 업체(OpenAI) 확인서 — 조건부 닫힘

- 보내는 데이터: 공개 문서 조각 · 운영 메모 조각(확인자 이름 · 연락처는 유형 토큰으로 가명처리) · 서비스가 만든 조회문.  
  부부 정보 0건(AI 설계서 6.1 · 4.2) → 개인정보 국외 이전 고지 대상 아님(설계 판단, 법률 자문 아님)  
- OpenAI API 데이터는 공개 정책상 기본적으로 모델 학습에 쓰지 않는다고 안내됨(이번 단계에서 원문 재확인 안 함) →  
  별도 확인서 대신 develop Phase 0에서 정책 원문 주소 · 확인 날짜를 `docs/develop/`에 기록하는 것으로 갈음  
- 조건: 운영 메모 가명처리 유지, 원문 확인 결과가 다르면 BGE-M3 로컬로 교체(`EMBEDDING_MODEL` · `--full` 재색인).  
  최종 확인: 인사이트(규제) · 마법사  
- 같은 기준을 LLM 업체 확인(R-06, Groq)에도 적용 권고

### 6.4 외부 시스템 이름 통일(시퀀스 가정 모음 4절) — 확정

| 표준 이름 | 시퀀스 · 문서에 쓰인 다른 이름 | 연동 ID |
|----------|------------------------------|---------|
| 문자 발송(SENS) | 문자 발송 | EXT-03 |
| 앱 푸시(FCM) | 앱 푸시 | EXT-04 |
| 네이버 지도 SDK | 네이버 지도, 네이버맵 | EXT-05 |
| 기상청 | 기상청 날씨 | EXT-06 |
| 공공데이터 포털(산림청) | 공공데이터 포털, 공공데이터 포털 · 국립공원 | EXT-07 |
| 국립공원 | 국립공원 통제 | EXT-08 |
| LLM(Groq) | LLM Groq | EXT-01 |
| 임베딩 API(OpenAI) | 임베딩 API | EXT-02 |
| 운영자 로그인(Cognito) | 운영자 로그인(외부 인증) | EXT-10 |
| 정적 배포(CDN + 객체 저장소) | CDN + 객체 저장소 | EXT-13 |

- 시퀀스 · 논리 아키텍처 파일 수정은 이 단계에서 하지 않음. 새 문서 · 다음 수정 때 표준 이름 사용

### 6.5 검토 필요(새로 발견)

| 번호 | 내용 | 영향 | 확인 대상 |
|------|------|------|----------|
| X-1 | 아이폰 '조용한 알림'(배경 푸시)은 운영체제가 전달을 미루거나 줄일 수 있음. 떨어짐 위치 전달(FL-4)을 조용한 알림에 기대면 300m 판정이 늦어질 수 있음 | UFR-WALK 떨어짐 보정 | 데브-프론트 · 가디언(Sprint 0b 실기기 시험) |
| X-2 | 산불 입산통제 · 국립공원 탐방로 통제의 공식 오픈API 미확인 | EXT-07 · EXT-08 자동 갱신 범위 | 인사이트(공단 · 산림청 제공 경로), develop Phase 0 |
| X-3 | 기상특보 조회서비스 포털 ID(15000415) 미확인 | EXT-06 활용신청 | develop Phase 0 |
| X-4 | `firebase-admin` 최신 문서에 메시지 수신자 `token` 칸 폐지 예고(`fid` 권장) 표시 | EXT-04 어댑터 구현 | 데브-백(개발 때 SDK 판 확인) |
| X-5 | 클래스 `Settings` 칸 보강: member SENS 3칸 · 폐기 목록 표 이름, course · outing 구독 대기열 URL, course 국립공원 켜기 | 3.2 | 개발 Phase 0 |

---

## 7. 대조: 시퀀스 외부 참여자 ↔ 연동 ID

- 방법: 외부 시퀀스는 `box "외부 시스템"` · `<<외부 시스템>>` 참여자와 기반 시설 참여자, 내부 시퀀스는 `(E)` 표시 참여자를  
  스크립트로 뽑아 이름별로 묶음(2026-12-11 실행). 클라이언트 · 서비스 · DB 참여자도 제외 사유와 함께 표기

| 참여자(시퀀스 표기) | 나온 파일 수 | 대표 파일 | 대응 |
|--------------------|:-----------:|----------|------|
| 문자 발송 | 6 | outer 01 · 02 · 09 · 10 · 11, inner member-시작문자발송 | EXT-03 |
| 앱 푸시 | 4 | outer 05 · 07 · 08, inner outing-미확인재알림 | EXT-04 |
| 네이버 지도 | 3 | outer 04 · 05 · 06 | EXT-05 |
| 네이버 지도 SDK | 1 | outer 09 | EXT-05 |
| 기상청 | 3 | outer 03, inner course-날씨정기갱신 · course-메인추천조회 | EXT-06 |
| 공공데이터 포털 | 2 | outer 04, inner course-통제정보정기갱신 | EXT-07 |
| 국립공원 | 2 | outer 04, inner course-통제정보정기갱신 | EXT-08 |
| LLM(Groq) | 2 | outer 03, inner ai-recommend-이유문장만들기 | EXT-01 |
| 임베딩 API | 2 | inner ai-recommend-RAG색인만들기 · 이유문장만들기 | EXT-02 |
| rag-source sources.yaml · 원본 | 1 | inner ai-recommend-RAG색인만들기 | EXT-09(수집 원천) + 저장소 폴더 |
| rag-index 볼륨(세대 · 포인터 포함) | 2 | inner ai-recommend-RAG색인만들기 · 이유문장만들기 | EXT-17 |
| 운영자 로그인(외부 인증) | 1 | outer 04 | EXT-10 |
| 사건 주제 | 10 | outer 02 · 03 · 04 · 05 · 09 · 10, inner 4개 | EXT-11 |
| 재계산 대기열 | 11 | outer 02 · 03 · 04 · 05 · 09, inner ai-recommend 6개 | EXT-11 |
| 위치 대기열 | 2 | outer 05, inner outing-위치받기저장 | EXT-11 |
| 회원 구독 대기열 | 1 | inner member-마침문자발송 | EXT-11 |
| 코스 구독 대기열 | 3 | inner course-부부정보삭제 · 좋아요반영 · 추천결과사본저장 | EXT-11 |
| 나들이 구독 대기열 | 1 | inner outing-위치기록삭제 | EXT-11 |
| 사진 저장소 | 7 | outer 04 · 08 · 09, inner course 2개 · outing 2개 | EXT-12 |
| 정적 배포(CDN + 객체 저장소) | 3 | outer 01 · 04, inner course-코스묶음발행 | EXT-13 |
| CDN + 객체 저장소 | 1 | outer 10 | EXT-13 |
| API Gateway | 38 | outer 10개, inner member 13개 · outing 15개 | EXT-14 |
| API Gateway 폐기 목록 | 3 | inner member-권리요청처리 · 기기연결끊기 · 휴대폰첫연결 | EXT-14 |
| 측정 저장소 | 1 | outer 03 | EXT-15 |
| 설정 저장소 | 6 | inner ai-recommend 2 · course 2 · member 1 · outing 1 | 제외: 서비스 DB 설정 표(HLA 1.2, 내부) |
| member_db · course_db · outing_db · ai_recommend_db · outing_db 위치 저장 칸 | 65 | 각 서비스 시퀀스 | 제외: 로컬 docker-compose MariaDB, 운영은 RDS(비밀번호만 EXT-16) |
| 회원 · 코스 · 나들이 · AI 추천 서비스 | 29 | 동기 호출 S-1 ~ S-3 · 사건 | 제외: 내부 마이크로서비스 |
| 부모님 앱 · 자녀 문자 링크 웹 · 운영자 웹 | 22 | 클라이언트 | 제외: 우리 클라이언트 |
| 운영자 · 배포 Job | 1 | inner ai-recommend-RAG색인만들기 | 제외: 사람 · 배포 작업(EXT-17에 쓰는 주체) |

- 결과: 외부 · 기반 시설 참여자 24종(표 위 24행) → 연동 ID 대응 24, 그 밖의 참여자 5종(표 아래 5행)은 제외 사유 기록.  
  **누락 0**

---

## 8. 대조: 어댑터(패키지 구조도 7.7) ↔ 연동 ID

| 서비스 | 어댑터 | 실현 포트 | 연동 ID | 비고 |
|--------|--------|-----------|---------|------|
| 회원 | SmsProviderGateway | SmsGatewayPort | EXT-03 | `Settings` 칸 보강(X-5) |
| 회원 | GatewayRevocationAdapter | RevocationListPort | EXT-14 | 폐기 목록 저장(H-3) |
| 회원 | JwtTokenIssuer | TokenIssuerPort | EXT-16 | 서명 키 보관 |
| 회원 | FieldCipher | (포트 없음) | EXT-16 | 칸 암호 키 보관 |
| 회원 | BrokerQueueSubscriber → BrokerQueueConsumer | (포트 없음) | EXT-11 | 이름 통일(6.1) |
| 코스 | MemberHttpClient → HttpMemberClient | MemberQueryPort → MemberClientPort | 내부(S-1) | 이름 확정(6.1) |
| 코스 | KmaWeatherGateway | WeatherApiPort | EXT-06 | - |
| 코스 | PublicDataPortalGateway | PublicDataPort | EXT-07 | - |
| 코스 | NationalParkGateway | NationalParkPort | EXT-08 | 기본 꺼짐 |
| 코스 | PhotoStorageGateway → S3PhotoStorage | PhotoKeyPort | EXT-12 | 이름 통일(6.1) |
| 코스 | CdnBundleStorage | BundleStoragePort | EXT-13 | - |
| 코스 | GpxFileParser | GpxParserPort | 내부 부품 | 파이썬 라이브러리, 계정 · 키 없음 |
| 나들이 | HttpCourseClient | CourseClientPort | 내부(S-2) | 규칙과 일치 |
| 나들이 | HttpMemberClient | MemberClientPort | 내부(S-3) | 규칙과 일치 |
| 나들이 | SqsLocationQueue | LocationQueuePort | EXT-11 | - |
| 나들이 | EncryptedLocationStore | LocationStorePort | EXT-16 | KMS 키(`LOCATION_ENCRYPTION_KEY_ID`), 저장은 outing_db |
| 나들이 | FcmPushGateway | PushPort | EXT-04 | - |
| 나들이 | S3PhotoStorage | PhotoStoragePort | EXT-12 | - |
| 나들이 | CircuitBreaker | (포트 없음) | 내부 부품 | S-2 · S-3 보호 |
| AI 추천 | GroqGateway | LanguageModelPort | EXT-01 | - |
| AI 추천 | BrokerRecomputeQueue | RecomputeQueuePort | EXT-11 | - |
| AI 추천 | BrokerQueueConsumer | (포트 없음) | EXT-11 | - |
| AI 추천 | JwtServiceTokenVerifier | ServiceTokenVerifierPort | EXT-16 | 공개 키 보관(내부 서비스 인증) |
| AI 추천 | CircuitBreaker · RateLimiter | (포트 없음) | 내부 부품 | EXT-01 보호 |
| AI 추천 | RagEmbeddings | (포트 없음) | EXT-02 | - |
| AI 추천 | RagStore | (포트 없음) | EXT-17 | - |

- 공통 어댑터(common-base): `BrokerEventPublisher` → EXT-11, `ConfigStoreReader` → 제외(서비스 DB 설정 표)  
- 결과: 26행 중 외부 연동 대응 20행(EXT-01 ~ EXT-04 · EXT-06 ~ EXT-08 · EXT-11 ~ EXT-14 · EXT-16 · EXT-17),  
  내부 부품 · 내부 호출 6행. **누락 0**  
- 어댑터가 없는 연동: EXT-05(휴대폰 SDK, 서버 어댑터 없음), EXT-09(서비스 밖 수집 스크립트), EXT-10(API Gateway가 검증),  
  EXT-15(표준 출력 · OTLP, 어댑터 없음)

---

## 9. 연동 그림

```mermaid
flowchart LR
    subgraph CL["클라이언트"]
        APP["부모님 앱"]
        WEB["자녀 웹 · 운영자 웹"]
    end
    subgraph SVC["서비스"]
        MEM["member"]
        CRS["course"]
        OUT["outing"]
        AI["ai-recommend"]
    end
    subgraph EXTN["외부 업체"]
        E01["EXT-01 Groq LLM"]
        E02["EXT-02 OpenAI 임베딩"]
        E03["EXT-03 SENS 문자"]
        E04["EXT-04 FCM 푸시"]
        E05["EXT-05 네이버 지도 SDK"]
        E06["EXT-06 기상청"]
        E07["EXT-07 산림청"]
        E08["EXT-08 국립공원"]
        E09["EXT-09 두루누비"]
    end
    subgraph AWS["AWS 기반 시설"]
        E10["EXT-10 Cognito"]
        E11["EXT-11 SNS · SQS"]
        E12["EXT-12 S3 사진"]
        E13["EXT-13 S3 · CloudFront"]
        E14["EXT-14 API Gateway"]
        E16["EXT-16 Secrets · KMS"]
        E17["EXT-17 S3 색인 세대"]
    end
    APP --> E05
    APP --> E14
    WEB --> E10
    WEB --> E14
    APP --> E13
    MEM --> E03
    MEM --> E14
    OUT --> E04
    OUT --> E12
    CRS --> E06
    CRS --> E07
    CRS -.-> E08
    CRS --> E13
    AI --> E01
    AI --> E02
    AI --> E17
    E09 -.->|"수집 스크립트"| E17
    MEM --> E11
    CRS --> E11
    OUT --> E11
    AI --> E11
    SVC --> E16
```

- EXT-15(측정 저장소)는 모든 서비스의 표준 출력 · OTLP라 그림에서 뺌. 점선 = 기본 꺼짐 또는 서비스 밖 경로

---

## 10. 품질 체크리스트

| 항목 | 결과 |
|------|------|
| 입력 산출물 전체 검토, 시퀀스 참여자 · 어댑터 1:1 대응 | 7장(참여자 24종 대응 · 5종 제외 사유) · 8장(26행) 누락 0 |
| 모든 항목에 환경변수 이름과 발급처 | 17개 모두 기재(EXT-08은 '발급 없음' + 원천 주소, AWS 항목은 'AWS 계정(배포 단계)') |
| '제공자 선택 필요' 0건 | 0건 |
| 필수 항목 테스트 대체 수단 명시 | 필수 7개 모두 기재 |
| 실제 키 · 비밀 값 미기록 | 이름만 기록 |
| Mermaid 검사 | 아래 '다이어그램 검사 결과' |

## 다이어그램 검사 결과

- 9장 Mermaid 1개: 블록을 뽑아 `check-mermaid.sh`로 검사(2026-12-11, 아키 실행) → "Mermaid syntax is valid"

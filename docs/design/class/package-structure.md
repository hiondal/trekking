# 패키지 구조도(클래스 설계 3단계: 통합 · 검증)

> 작성: 아키(소프트웨어 아키텍트) · 2026-12-11 · NPD 설계 Phase 2/Step 3-3 3단계  
> 근거: `docs/design/class/*.puml`(9개), `docs/design/api/*.yaml`(4개),  
> `docs/design/logical-architecture.md`(S-1 ~ S-3, E-1 ~ E-9)  
> 기준: `python-layered-architecture-guide.md` §3 표준 패키지 구조, 전 서비스 Layered Architecture(DIP)

## 1. 작성 기준

### 1.1 파일 배치 규칙

| 대상(puml) | 파일 위치 | 비고 |
|------------|-----------|------|
| domain `enum` | `app/domain/[하위]/enums.py` | 나들이만 하위 폴더(walk · record · cheerpoint) |
| domain `<<dataclass>>` | `app/domain/[하위]/entities.py` | 엔티티 · 값 객체 |
| domain `<<module>>` | `app/domain/[하위]/{모듈 이름}.py` | 순수 함수 모음, 모듈 이름 = 파일 이름 |
| application `models` | `app/application/models.py` | 나들이는 `models/` 패키지(common · walk · record · cheerpoint · events) |
| application `ports` | `app/application/ports.py` | `typing.Protocol` 포트 |
| application `services` | `app/application/services/{snake_case}.py` | 서비스 클래스 1개 = 파일 1개. 나들이는 walk · record · cheerpoint 하위 폴더 |
| infrastructure 어댑터 | `app/infrastructure/[하위]/{snake_case}.py` | `Settings` · `settings_loader`는 `settings.py` 한 파일 |
| presentation `*Router` | `app/presentation/routers/{snake_case}.py` | 4개 서비스 같은 규칙 |
| presentation 작업자(`*Worker` · `*Consumer` · `*Job(s)`) | `app/presentation/workers/{snake_case}.py` | 루트 `run_*.py`가 하나씩 띄움 |
| presentation `api` · `claims` · `error_handlers` | `app/presentation/*.py` | FastAPI 앱 · 토큰 클레임 · 오류 응답 |
| `bootstrap`, 서비스 묶음 dataclass | `app/bootstrap.py` | 회원 `MemberServices`만 `services/__init__.py`(puml 위치 그대로) |

- 이름 변환: 클래스 이름 → snake_case 파일 이름(`MariaDb` 접두어는 `mariadb_`). 클래스 이름은 puml과 같은 이름 그대로 표기  
- 제외: `Exception <<builtin>>`(파이썬 표준, 서비스마다 1개, 합계 4개)  
- `tests/`는 puml 클래스가 없으므로 폴더 역할만 적음. 가짜 포트 구현으로 domain · application 시험(가이드 §3)  
- 루트 실행 스크립트는 presentation 또는 bootstrap만 부름(가이드 §3). `run_api.py` + 작업자별 `run_*.py`  
- 간단 클래스 설계서(`*-simple.puml`)는 상세 puml의 부분 집합(묶음 표시 `InEvents` 등 별칭 제외)으로, 트리 기준은 상세 puml

### 1.2 클래스 수 요약

| 서비스 | 폴더 | 트리 클래스 수 | 파일 수 | puml 대비 누락 |
|--------|------|----------------|---------|----------------|
| 회원 | `member-service` | 203 | 66 | 0 |
| 코스 | `course-service` | 197 | 60 | 0 |
| 나들이 | `outing-service` | 243 | 100 | 0 |
| AI 추천 | `ai-recommend-service` | 129 | 51 | 0 |
| 합계 | - | 772 | 277 | 0 |

- 누락 검사: puml 파서로 뽑은 클래스(enum · interface · class) 이름이 트리 글자에 모두 있는지 스크립트로 대조함
- AI 추천 109 → 129 · 39 → 51: 이유 문장 RAG 적용(사용자 결정으로 변경(2026-12-11)) 16개 + 보관 기간 정리(DA-6) 4개 추가  
  (마법사 갱신, 6절)
- 회원 199 → 203 · 코스 192 → 197 · 나들이 239 → 243(데이터 설계 통합, 클로니 결정 E · B, 2026-12-11):  
  표준 보관 기간 정리 4개(RetentionPolicy · RetentionPort · RetentionCleanupService · MariaDbRetentionRepository) +  
  코스 TemplateReason 1개. 파일은 서비스마다 2개(`retention_cleanup_service.py` · `mariadb_retention_repository.py`) 추가(7.10)

## 2. 저장소 최상위 구조

```text
trekking/
├─ member-service/          회원 · 동의 · 기기 · 자녀 연결 · 문자(이미지 unicorn/trekking-member)
├─ course-service/          코스 · 쉼터 · 통제 · 날씨 · 추천 사본(이미지 unicorn/trekking-course)
├─ outing-service/          함께 걷기 · 위치 · 기록 · 응원 · 포인트(이미지 unicorn/trekking-outing)
├─ ai-recommend-service/    규칙 점수 순위 · 이유 문장(RAG 근거 포함, 이미지 unicorn/trekking-ai-recommend)
└─ docs/design/             설계 산출물
```

- 서비스 사이 import 0: 공통 규약(ErrorResponse · EventEnvelope · OutboxRecord 등)은 서비스마다  
  자기 `application/models`에 같은 모양으로 직접 정의(`common-base.puml` 규약)

## 3. 회원 서비스(member-service)

- 근거: `docs/design/class/member.puml`  
- 트리 클래스 203개 · 파일 66개(`__init__.py` 표기 생략), puml 대비 누락 0  
- 루트 실행 스크립트(presentation 진입점만 부름)  
  - `run_api.py`  
  - `run_event_consumer.py`  
  - `run_outbox_relay_worker.py`  
  - `run_pending_cleanup_job.py`

```text
member-service/
├─ app/
│  ├─ domain/
│  │  ├─ enums.py                      : AgeBand, WalkingPaceOption, FitnessLevel, ConsentType, CoupleConsentStatus,
│  │  │                                  VisibilityItem, RightsRequestType, RightsRequestStatus, DeadlineFlag,
│  │  │                                  WithdrawalType, PersonStatus, CoupleStatus, DeviceStatus, Platform,
│  │  │                                  CodePurpose, ConnectionStatus, ConsentRecordKind, ConsentRecordStatus,
│  │  │                                  SmsKind, SmsDeliveryStatus
│  │  ├─ entities.py                   : Couple, Person, Device, VerificationCode, Child, ChildLinkKey,
│  │  │                                  ChildConnection, VisibilitySetting, ConsentTerms, ConsentRecord,
│  │  │                                  RightsRequest, AuditEntry, SmsLogEntry, StartMessageState, Day6NoticeTarget,
│  │  │                                  SmsMessage, WalkingCondition, LockPolicy
│  │  ├─ access_rules.py               : access_rules
│  │  ├─ credential_rules.py           : credential_rules
│  │  ├─ message_rules.py              : message_rules
│  │  ├─ phone_rules.py                : phone_rules
│  │  ├─ profile_rules.py              : profile_rules
│  │  ├─ rights_rules.py               : rights_rules
│  │  ├─ signup_rules.py               : signup_rules
│  │  └─ walking_condition_rules.py    : walking_condition_rules
│  ├─ application/
│  │  ├─ models.py                     : MemberError, ErrorResponse, ErrorDetail, ParentClaims, ChildLinkClaims,
│  │  │                                  AdminClaims, IssuedToken, TokenPair, SmsSendResult, CleanupResult,
│  │  │                                  OutboxChannel, OutboxStatus, OutboxRecord, ConfigSnapshot, EventEnvelope,
│  │  │                                  CoupleProfileChangedEvent, CoupleConsentWithdrawnEvent, OutingFinishedEvent,
│  │  │                                  AcceptedResponse, ResendAcceptedResponse, ParentRegistrationRequest,
│  │  │                                  ParentNumberEntry, ParentRegistrationResponse, ParentRegistrationResult,
│  │  │                                  VerificationResendRequest, VerificationConfirmRequest,
│  │  │                                  VerificationConfirmResponse, NicknameSuggestionResponse,
│  │  │                                  CoupleProfileRequest, ParentProfileEntry, CoupleProfileResponse,
│  │  │                                  StartMessageStatusResponse, StartMessageStatusItem,
│  │  │                                  StartMessageResendRequest, DeviceInfo, FirstConnectionRequest,
│  │  │                                  FirstConnectionResponse, PinSetupRequest, PinLoginRequest, TokenResponse,
│  │  │                                  PinSetupResponse, ConsentDocument, MyPreparedProfile, ConsentFormResponse,
│  │  │                                  ConsentDecisionItem, ProfileCorrection, ConsentSubmitRequest,
│  │  │                                  ConsentSubmitResponse, ConnectedDevice, DisconnectableDeviceListResponse,
│  │  │                                  DeviceDisconnectResponse, ChildLinkParent, ChildLinkViewResponse,
│  │  │                                  ChildDeviceVerificationRequest, ChildDeviceVerificationResponse,
│  │  │                                  ChildConnectionRequest, ChildConnectionRequestResponse,
│  │  │                                  ChildConnectionRequestItem, ChildConnectionResultResponse,
│  │  │                                  ChildConnectionResultItem, ChildLinkReissueRequest, ConnectionRequestItem,
│  │  │                                  ConnectionRequestListResponse, ConnectionResponseRequest,
│  │  │                                  ConnectionResponseResult, VisibilityItemState, ChildVisibilitySetting,
│  │  │                                  VisibilitySettingsResponse, VisibilitySettingUpdateRequest,
│  │  │                                  RegionUpdateRequest, RegionUpdateResponse, ConsentHistoryItem,
│  │  │                                  MyInfoResponse, RightsRequestSubmitRequest, RightsRequestSubmitResponse,
│  │  │                                  RightsRequestSummary, RightsRequestListResponse, RightsResolutionRequest,
│  │  │                                  RightsResolutionResponse, WalkingConditionResponse,
│  │  │                                  NotificationTargetResponse, MemberNotificationTarget, PushTarget,
│  │  │                                  ChildVisibilityGrant, RetentionPolicy
│  │  ├─ ports.py                      : UnitOfWorkPort, ConfigPort, CoupleRepositoryPort, ChildRepositoryPort,
│  │  │                                  VerificationRepositoryPort, DeviceRepositoryPort, RevocationListPort,
│  │  │                                  TokenIssuerPort, ConsentRepositoryPort, AuditLogRepositoryPort,
│  │  │                                  RightsRequestRepositoryPort, SmsGatewayPort, SmsLogRepositoryPort,
│  │  │                                  OutboxPort, ProcessedEventPort, EventPublisherPort, RetentionPort
│  │  └─ services/
│  │     ├─ __init__.py                   : MemberServices
│  │     ├─ auth_service.py               : AuthService
│  │     ├─ child_link_service.py         : ChildLinkService
│  │     ├─ consent_service.py            : ConsentService
│  │     ├─ couple_query_service.py       : CoupleQueryService
│  │     ├─ couple_service.py             : CoupleService
│  │     ├─ device_service.py             : DeviceService
│  │     ├─ event_relay_service.py        : EventRelayService
│  │     ├─ finish_notice_service.py      : FinishNoticeService
│  │     ├─ my_info_service.py            : MyInfoService
│  │     ├─ outbox_factory.py             : outbox_factory
│  │     ├─ pending_cleanup_service.py    : PendingCleanupService
│  │     ├─ retention_cleanup_service.py  : RetentionCleanupService
│  │     ├─ rights_request_service.py     : RightsRequestService
│  │     ├─ sharing_service.py            : SharingService
│  │     ├─ signup_service.py             : SignupService
│  │     └─ sms_service.py                : SmsService
│  ├─ infrastructure/
│  │  ├─ settings.py                   : Settings, settings_loader
│  │  ├─ broker_event_publisher.py     : BrokerEventPublisher
│  │  ├─ broker_queue_subscriber.py    : BrokerQueueSubscriber
│  │  ├─ config_store_reader.py        : ConfigStoreReader
│  │  ├─ db_session_context.py         : DbSessionContext
│  │  ├─ field_cipher.py               : FieldCipher
│  │  ├─ gateway_revocation_adapter.py : GatewayRevocationAdapter
│  │  ├─ jwt_token_issuer.py           : JwtTokenIssuer
│  │  ├─ mariadb_audit_log_repository.py : MariaDbAuditLogRepository
│  │  ├─ mariadb_child_repository.py   : MariaDbChildRepository
│  │  ├─ mariadb_consent_repository.py : MariaDbConsentRepository
│  │  ├─ mariadb_couple_repository.py  : MariaDbCoupleRepository
│  │  ├─ mariadb_device_repository.py  : MariaDbDeviceRepository
│  │  ├─ mariadb_outbox_repository.py  : MariaDbOutboxRepository
│  │  ├─ mariadb_processed_event_repository.py : MariaDbProcessedEventRepository
│  │  ├─ mariadb_retention_repository.py : MariaDbRetentionRepository
│  │  ├─ mariadb_rights_request_repository.py : MariaDbRightsRequestRepository
│  │  ├─ mariadb_sms_log_repository.py : MariaDbSmsLogRepository
│  │  ├─ mariadb_unit_of_work.py       : MariaDbUnitOfWork
│  │  ├─ mariadb_verification_repository.py : MariaDbVerificationRepository
│  │  └─ sms_provider_gateway.py       : SmsProviderGateway
│  ├─ presentation/
│  │  ├─ routers/
│  │  │  ├─ admin_rights_router.py        : AdminRightsRouter
│  │  │  ├─ auth_router.py                : AuthRouter
│  │  │  ├─ child_router.py               : ChildRouter
│  │  │  ├─ consent_router.py             : ConsentRouter
│  │  │  ├─ couple_router.py              : CoupleRouter
│  │  │  ├─ device_router.py              : DeviceRouter
│  │  │  ├─ internal_router.py            : InternalRouter
│  │  │  ├─ my_info_router.py             : MyInfoRouter
│  │  │  └─ signup_router.py              : SignupRouter
│  │  ├─ workers/
│  │  │  ├─ event_consumer.py             : EventConsumer
│  │  │  ├─ outbox_relay_worker.py        : OutboxRelayWorker
│  │  │  └─ pending_cleanup_job.py        : PendingCleanupJob
│  │  ├─ api.py                        : api
│  │  ├─ claims.py                     : claims
│  │  └─ error_handlers.py             : error_handlers
│  └─ bootstrap.py                  : bootstrap
├─ tests/
│  ├─ conftest.py                    : 가짜 포트 구현 주입(bootstrap 대신)
│  ├─ fakes.py                       : 포트별 가짜 구현(메모리 저장 · 고정 시계 · 가짜 브로커)
│  ├─ unit/
│  │  ├─ domain/                     : 도메인 규칙 · 엔티티 시험
│  │  └─ application/                : 서비스 흐름 시험(가짜 포트)
│  └─ integration/                   : 라우터 · 어댑터 시험(시험용 DB · 브로커)
├─ run_api.py
├─ run_event_consumer.py
├─ run_outbox_relay_worker.py
├─ run_pending_cleanup_job.py
└─ pyproject.toml
```
## 4. 코스 서비스(course-service)

- 근거: `docs/design/class/course.puml`  
- 트리 클래스 197개 · 파일 60개(`__init__.py` 표기 생략), puml 대비 누락 0  
- 루트 실행 스크립트(presentation 진입점만 부름)  
  - `run_api.py`  
  - `run_course_event_consumer.py`  
  - `run_outbox_relay_worker.py`  
  - `run_scheduled_jobs.py`

```text
course-service/
├─ app/
│  ├─ domain/
│  │  ├─ enums.py                      : CourseStatus, ControlStatus, ControlSourceType, CheckMethod, ShelterType,
│  │  │                                  ShelterAvailability, ShelterCheckStatus, ReportType, SentenceType,
│  │  │                                  TemplateReason, VerificationStatus, SlopeLevel, Season, WeatherBand,
│  │  │                                  WarningType, WeatherStatus, FitnessLevel, FallbackReason, DepartureBlockReason,
│  │  │                                  CourseChangeReason, DeficiencyReason, WithdrawalType
│  │  ├─ entities.py                   : GeoLocation, MeasuredValue, Course, CourseSegment, Checkpoint, Shelter,
│  │  │                                  AccessPath, CourseControl, ControlSource, ManualControlCheck,
│  │  │                                  SourceFetchResult, LicenseInfo, PublicTrailInfo, RouteInfo, Deficiency,
│  │  │                                  SafetyPolicy, WalkingCondition, WeatherGrid, WeatherObservation,
│  │  │                                  WeatherSnapshot, SentenceComboKey, ReasonSentence, SentenceChoice,
│  │  │                                  RankedEntry, RecommendationView, SavedCourse, PassInterest,
│  │  │                                  ShelterReportGroup, DailyShelterCheck, DepartureDecision, OperationLog,
│  │  │                                  CourseBundle, ConfigBundle
│  │  ├─ control_rules.py              : control_rules
│  │  ├─ ranking_rules.py              : ranking_rules
│  │  ├─ registration_rules.py         : registration_rules
│  │  ├─ safety_rules.py               : safety_rules
│  │  ├─ saved_course_rules.py         : saved_course_rules
│  │  ├─ sentence_rules.py             : sentence_rules
│  │  ├─ shelter_rules.py              : shelter_rules
│  │  ├─ sun_rules.py                  : sun_rules
│  │  ├─ walk_time_rules.py            : walk_time_rules
│  │  └─ weather_rules.py              : weather_rules
│  ├─ application/
│  │  ├─ models.py                     : CourseError, ErrorResponse, ErrorDetail, EventEnvelope, OutboxChannel,
│  │  │                                  OutboxStatus, OutboxRecord, ConfigSnapshot, MeasuredNumber, GeoPoint,
│  │  │                                  RecommendationResponse, RecommendationCard, WeatherNotice,
│  │  │                                  CourseDetailResponse, CourseSummary, ConfirmedFacts, ShelterItem,
│  │  │                                  ControlNotice, ControlSourceStatus, DataAttribution, PassFeatureGuide,
│  │  │                                  PassFeature, SaveCourseRequest, SaveCourseResponse, SavedCourseListResponse,
│  │  │                                  SavedCourseItem, ControlAlert, PassInterestRequest, PassInterestResponse,
│  │  │                                  ShelterReportRequest, ShelterReportResponse, PhotoUploadKeyRequest,
│  │  │                                  PhotoUploadKeyResponse, PhotoUploadKey, CourseRegistrationRequest,
│  │  │                                  CourseSegmentInput, CheckpointInput, ShelterInput, AccessPathInput,
│  │  │                                  ControlSourceInput, CourseRegistrationResponse,
│  │  │                                  CourseValidationErrorResponse, CourseDeficiency, ControlCheckRequest,
│  │  │                                  ControlCheckResponse, ShelterRecheckListResponse, ShelterRecheckItem,
│  │  │                                  PendingShelterReport, ShelterRecheckRequest, ShelterRecheckResponse,
│  │  │                                  DepartureCheckResponse, SourceCheckTime, CourseCandidatesPublishedEvent,
│  │  │                                  CourseCandidate, WeatherBandChangedEvent, CoupleConsentWithdrawnEvent,
│  │  │                                  CourseLikedEvent, RecommendationComputedEvent, RankedCourse, SentenceKey,
│  │  │                                  InputVersion, RecommendationDeletedEvent, ReasonSentencePublishedEvent,
│  │  │                                  RetentionPolicy
│  │  ├─ ports.py                      : UnitOfWorkPort, MemberQueryPort, CourseRepositoryPort, WeatherCachePort,
│  │  │                                  WeatherApiPort, RecommendationViewPort, SavedCourseRepositoryPort,
│  │  │                                  InterestRepositoryPort, ShelterReportRepositoryPort, PhotoKeyPort,
│  │  │                                  GpxParserPort, OperationLogPort, PublicDataPort, NationalParkPort,
│  │  │                                  BundleStoragePort, OutboxPort, ProcessedEventPort, EventPublisherPort,
│  │  │                                  ConfigPort, RetentionPort
│  │  └─ services/
│  │     ├─ bundle_publish_service.py     : BundlePublishService
│  │     ├─ control_status_service.py     : ControlStatusService
│  │     ├─ couple_data_cleanup_service.py : CoupleDataCleanupService
│  │     ├─ course_detail_service.py      : CourseDetailService
│  │     ├─ course_like_service.py        : CourseLikeService
│  │     ├─ course_registration_service.py : CourseRegistrationService
│  │     ├─ departure_check_service.py    : DepartureCheckService
│  │     ├─ event_relay_service.py        : EventRelayService
│  │     ├─ interest_service.py           : InterestService
│  │     ├─ recommendation_service.py     : RecommendationService
│  │     ├─ recommendation_view_service.py : RecommendationViewService
│  │     ├─ retention_cleanup_service.py  : RetentionCleanupService
│  │     ├─ saved_course_service.py       : SavedCourseService
│  │     ├─ shelter_check_service.py      : ShelterCheckService
│  │     ├─ shelter_report_service.py     : ShelterReportService
│  │     └─ weather_refresh_service.py    : WeatherRefreshService
│  ├─ infrastructure/
│  │  ├─ settings.py                   : Settings, settings_loader
│  │  ├─ broker_event_publisher.py     : BrokerEventPublisher
│  │  ├─ cdn_bundle_storage.py         : CdnBundleStorage
│  │  ├─ config_store_reader.py        : ConfigStoreReader
│  │  ├─ gpx_file_parser.py            : GpxFileParser
│  │  ├─ kma_weather_gateway.py        : KmaWeatherGateway
│  │  ├─ mariadb_course_repository.py  : MariaDbCourseRepository
│  │  ├─ mariadb_interest_repository.py : MariaDbInterestRepository
│  │  ├─ mariadb_operation_log_repository.py : MariaDbOperationLogRepository
│  │  ├─ mariadb_outbox_repository.py  : MariaDbOutboxRepository
│  │  ├─ mariadb_processed_event_repository.py : MariaDbProcessedEventRepository
│  │  ├─ mariadb_recommendation_view_repository.py : MariaDbRecommendationViewRepository
│  │  ├─ mariadb_retention_repository.py : MariaDbRetentionRepository
│  │  ├─ mariadb_saved_course_repository.py : MariaDbSavedCourseRepository
│  │  ├─ mariadb_shelter_report_repository.py : MariaDbShelterReportRepository
│  │  ├─ mariadb_unit_of_work.py       : MariaDbUnitOfWork
│  │  ├─ mariadb_weather_grid_repository.py : MariaDbWeatherGridRepository
│  │  ├─ member_http_client.py         : MemberHttpClient
│  │  ├─ national_park_gateway.py      : NationalParkGateway
│  │  ├─ photo_storage_gateway.py      : PhotoStorageGateway
│  │  └─ public_data_portal_gateway.py : PublicDataPortalGateway
│  ├─ presentation/
│  │  ├─ routers/
│  │  │  ├─ admin_course_router.py        : AdminCourseRouter
│  │  │  ├─ course_router.py              : CourseRouter
│  │  │  └─ internal_course_router.py     : InternalCourseRouter
│  │  ├─ workers/
│  │  │  ├─ course_event_consumer.py      : CourseEventConsumer
│  │  │  ├─ outbox_relay_worker.py        : OutboxRelayWorker
│  │  │  └─ scheduled_jobs.py             : ScheduledJobs
│  │  ├─ api.py                        : api
│  │  └─ error_handlers.py             : error_handlers
│  └─ bootstrap.py                  : CourseServices, bootstrap
├─ tests/
│  ├─ conftest.py                    : 가짜 포트 구현 주입(bootstrap 대신)
│  ├─ fakes.py                       : 포트별 가짜 구현(메모리 저장 · 고정 시계 · 가짜 브로커)
│  ├─ unit/
│  │  ├─ domain/                     : 도메인 규칙 · 엔티티 시험
│  │  └─ application/                : 서비스 흐름 시험(가짜 포트)
│  └─ integration/                   : 라우터 · 어댑터 시험(시험용 DB · 브로커)
├─ run_api.py
├─ run_course_event_consumer.py
├─ run_outbox_relay_worker.py
├─ run_scheduled_jobs.py
└─ pyproject.toml
```
## 5. 나들이 서비스(outing-service)

- 근거: `docs/design/class/outing.puml`  
- 트리 클래스 243개 · 파일 100개(`__init__.py` 표기 생략), puml 대비 누락 0  
- 루트 실행 스크립트(presentation 진입점만 부름)  
  - `run_api.py`  
  - `run_event_consumer.py`  
  - `run_inner_event_consumer.py`  
  - `run_location_queue_consumer.py`  
  - `run_outbox_relay_worker.py`  
  - `run_schedule_worker.py`

```text
outing-service/
├─ app/
│  ├─ domain/
│  │  ├─ entities.py                   : MeasuredRecord
│  │  ├─ cheerpoint/
│  │  │  ├─ enums.py                      : CheerStatus, PointReason
│  │  │  ├─ entities.py                   : Cheer, PointEntry, CheerOpenDecision, PointDecision
│  │  │  ├─ cheer_point_rules.py          : cheer_point_rules
│  │  │  ├─ cheer_rules.py                : cheer_rules
│  │  │  └─ point_rules.py                : point_rules
│  │  ├─ record/
│  │  │  ├─ enums.py                      : CoverType, ReviewAction, HeldBackReason
│  │  │  ├─ entities.py                   : OutingRecord, Review, Photo, SurveyAnswer, CourseLike, MemorySource,
│  │  │  │                                  ReviewDecision, PhotoUploadDecision
│  │  │  ├─ memory_rules.py               : memory_rules
│  │  │  ├─ photo_rules.py                : photo_rules
│  │  │  ├─ record_rules.py               : record_rules
│  │  │  ├─ review_rules.py               : review_rules
│  │  │  └─ survey_rules.py               : survey_rules
│  │  └─ walk/
│  │     ├─ enums.py                      : OutingStatus, ParticipantStatus, FinishType, DepartureCheck, PauseAction,
│  │     │                                  AlertTarget, AlertStatus, SignalResult, ScheduleKind, ScheduleStatus,
│  │     │                                  AuditKind, AdminRequestType
│  │     ├─ entities.py                   : Outing, Participant, PauseWindow, OutingDraft, Rest, RestAlert,
│  │     │                                  RestSignal, StoredLocationPoint, ScheduleJob, PushMessage,
│  │     │                                  LocationAuditEntry, AdminActionEntry, AlertPlan, SignalDecision,
│  │     │                                  CorrectionDecision, FinishOutcome, WithdrawalScope
│  │     ├─ alert_rules.py                : alert_rules
│  │     ├─ finish_rules.py               : finish_rules
│  │     ├─ inactivity_rules.py           : inactivity_rules
│  │     ├─ location_rules.py             : location_rules
│  │     ├─ outing_rules.py               : outing_rules
│  │     ├─ retention_rules.py            : retention_rules
│  │     ├─ separation_rules.py           : separation_rules
│  │     └─ signal_rules.py               : signal_rules
│  ├─ application/
│  │  ├─ models/
│  │  │  ├─ cheerpoint.py                 : CheerItem, RestCheerResponse, CheerSendRequest, CheerSendResponse,
│  │  │  │                                  PointHistoryPage
│  │  │  ├─ common.py                     : OutingError, ErrorResponse, ErrorDetail, RecordedResponse, OutboxChannel,
│  │  │  │                                  OutboxStatus, OutboxRecord, ConfigSnapshot, ParentClaims, ChildLinkClaims,
│  │  │  │                                  AdminClaims, RetentionPolicy
│  │  │  ├─ events.py                     : EventEnvelope, OutingFinishedEvent, CourseLikedEvent, SurveyAnsweredEvent,
│  │  │  │                                  CoupleConsentWithdrawnEvent, WalkEndedEvent, RestStartedEvent,
│  │  │  │                                  PointEarningEvent
│  │  │  ├─ record.py                     : OutingResultResponse, RecordPendingResponse, ReviewUpsertRequest,
│  │  │  │                                  ReviewUpsertResponse, PhotoUploadKeyRequest, PhotoUploadKeyResponse,
│  │  │  │                                  PhotoRegisterRequest, PhotoRegisterResponse, SurveyAnswerRequest,
│  │  │  │                                  SurveyAnswerResponse, MemoryCard, MemorySummaryResponse, PointHistoryItem,
│  │  │  │                                  PointHistoryResponse, ReviewItem, PhotoItem, MemoryCheers,
│  │  │  │                                  MemoryDetailResponse, RoutePoint, RestPlace, MemoryRouteResponse,
│  │  │  │                                  CourseLikeResponse, RouteView, UploadKey, PhotoFileInfo
│  │  │  └─ walk.py                       : OutingStartRequest, OutingStartResponse, PendingInvitation,
│  │  │                                     PendingInvitationListResponse, OutingReadyRequest, OutingReadyResponse,
│  │  │                                     LocationPoint, LocationBatchRequest, LocationBatchAcceptedResponse,
│  │  │                                     LocationPauseRequest, LocationPauseResponse, RestAlertRequest,
│  │  │                                     RestAlertAcceptedResponse, RestAlertAckRequest, RestAlertAckResponse,
│  │  │                                     NotificationReceiptRequest, RestSignalRequest, RestSignalResponse,
│  │  │                                     RestStartRequest, RestStartAcceptedResponse, StillWalkingResponse,
│  │  │                                     MeasuredValues, OutingFinishRequest, OutingFinishResponse, LocationNotice,
│  │  │                                     LocationNoticeListResponse, MemoryMapEnableResponse, AdminLocationRequest,
│  │  │                                     AdminLocationResult, DepartureStatus, MemberNotificationProfile,
│  │  │                                     QueuedLocationBatch, SavedBatch, PushResult
│  │  ├─ ports.py                      : UnitOfWorkPort, OutboxPort, ProcessedEventPort, EventPublisherPort,
│  │  │                                  ConfigPort, OutingRepositoryPort, LocationQueuePort, LocationStorePort,
│  │  │                                  LocationAuditPort, AdminActionLogPort, AlertRepositoryPort, SchedulePort,
│  │  │                                  PushPort, CourseClientPort, MemberClientPort, RecordRepositoryPort,
│  │  │                                  PhotoStoragePort, CheerQueryPort, PointQueryPort, RouteQueryPort,
│  │  │                                  CheerRepositoryPort, PointLedgerPort, RetentionPort
│  │  └─ services/
│  │     ├─ cheerpoint/
│  │     │  ├─ cheer_open_service.py         : CheerOpenService
│  │     │  ├─ cheer_send_service.py         : CheerSendService
│  │     │  └─ point_accrual_service.py      : PointAccrualService
│  │     ├─ event_relay_service.py        : EventRelayService
│  │     ├─ retention_cleanup_service.py  : RetentionCleanupService
│  │     ├─ record/
│  │     │  ├─ course_like_service.py        : CourseLikeService
│  │     │  ├─ memory_query_service.py       : MemoryQueryService
│  │     │  ├─ photo_service.py              : PhotoService
│  │     │  ├─ record_query_service.py       : RecordQueryService
│  │     │  ├─ record_save_service.py        : RecordSaveService
│  │     │  ├─ review_service.py             : ReviewService
│  │     │  └─ survey_service.py             : SurveyService
│  │     └─ walk/
│  │        ├─ inactivity_check_service.py   : InactivityCheckService
│  │        ├─ location_ingest_service.py    : LocationIngestService
│  │        ├─ location_notice_service.py    : LocationNoticeService
│  │        ├─ location_pause_service.py     : LocationPauseService
│  │        ├─ location_retention_service.py : LocationRetentionService
│  │        ├─ location_save_service.py      : LocationSaveService
│  │        ├─ memory_map_consent_service.py : MemoryMapConsentService
│  │        ├─ push_dispatch_service.py      : PushDispatchService
│  │        ├─ rest_alert_service.py         : RestAlertService
│  │        ├─ rest_service.py               : RestService
│  │        ├─ rest_signal_service.py        : RestSignalService
│  │        ├─ separation_correction_service.py : SeparationCorrectionService
│  │        ├─ unconfirmed_alert_service.py  : UnconfirmedAlertService
│  │        ├─ walk_finish_service.py        : WalkFinishService
│  │        └─ walk_start_service.py         : WalkStartService
│  ├─ infrastructure/
│  │  ├─ settings.py                   : Settings, settings_loader
│  │  ├─ broker_event_publisher.py     : BrokerEventPublisher
│  │  ├─ cheerpoint/
│  │  │  ├─ cheer_point_facade.py         : CheerPointFacade
│  │  │  ├─ mariadb_cheer_repository.py   : MariaDbCheerRepository
│  │  │  └─ mariadb_point_ledger.py       : MariaDbPointLedger
│  │  ├─ circuit_breaker.py            : CircuitBreaker
│  │  ├─ config_store_reader.py        : ConfigStoreReader
│  │  ├─ mariadb_outbox_repository.py  : MariaDbOutboxRepository
│  │  ├─ mariadb_processed_event_repository.py : MariaDbProcessedEventRepository
│  │  ├─ mariadb_retention_repository.py : MariaDbRetentionRepository
│  │  ├─ mariadb_unit_of_work.py       : MariaDbUnitOfWork
│  │  ├─ record/
│  │  │  ├─ mariadb_record_repository.py  : MariaDbRecordRepository
│  │  │  └─ s3_photo_storage.py           : S3PhotoStorage
│  │  └─ walk/
│  │     ├─ encrypted_location_store.py   : EncryptedLocationStore
│  │     ├─ fcm_push_gateway.py           : FcmPushGateway
│  │     ├─ http_course_client.py         : HttpCourseClient
│  │     ├─ http_member_client.py         : HttpMemberClient
│  │     ├─ mariadb_admin_action_log.py   : MariaDbAdminActionLog
│  │     ├─ mariadb_alert_repository.py   : MariaDbAlertRepository
│  │     ├─ mariadb_location_audit_log.py : MariaDbLocationAuditLog
│  │     ├─ mariadb_outing_repository.py  : MariaDbOutingRepository
│  │     ├─ mariadb_schedule_table.py     : MariaDbScheduleTable
│  │     ├─ sqs_location_queue.py         : SqsLocationQueue
│  │     └─ walk_route_facade.py          : WalkRouteFacade
│  ├─ presentation/
│  │  ├─ routers/
│  │  │  ├─ admin_location_router.py      : AdminLocationRouter
│  │  │  ├─ alert_router.py               : AlertRouter
│  │  │  ├─ cheer_router.py               : CheerRouter
│  │  │  ├─ location_router.py            : LocationRouter
│  │  │  ├─ memory_router.py              : MemoryRouter
│  │  │  ├─ photo_router.py               : PhotoRouter
│  │  │  ├─ record_router.py              : RecordRouter
│  │  │  ├─ rest_router.py                : RestRouter
│  │  │  ├─ signal_router.py              : SignalRouter
│  │  │  ├─ survey_router.py              : SurveyRouter
│  │  │  └─ walk_router.py                : WalkRouter
│  │  ├─ workers/
│  │  │  ├─ event_consumer.py             : EventConsumer
│  │  │  ├─ inner_event_consumer.py       : InnerEventConsumer
│  │  │  ├─ location_queue_consumer.py    : LocationQueueConsumer
│  │  │  ├─ outbox_relay_worker.py        : OutboxRelayWorker
│  │  │  └─ schedule_worker.py            : ScheduleWorker
│  │  ├─ api.py                        : api
│  │  ├─ claims.py                     : claims
│  │  └─ error_handlers.py             : error_handlers
│  └─ bootstrap.py                  : ServiceContainer, bootstrap
├─ tests/
│  ├─ conftest.py                    : 가짜 포트 구현 주입(bootstrap 대신)
│  ├─ fakes.py                       : 포트별 가짜 구현(메모리 저장 · 고정 시계 · 가짜 브로커)
│  ├─ unit/
│  │  ├─ domain/                     : 도메인 규칙 · 엔티티 시험
│  │  └─ application/                : 서비스 흐름 시험(가짜 포트)
│  └─ integration/                   : 라우터 · 어댑터 시험(시험용 DB · 브로커)
├─ run_api.py
├─ run_event_consumer.py
├─ run_inner_event_consumer.py
├─ run_location_queue_consumer.py
├─ run_outbox_relay_worker.py
├─ run_schedule_worker.py
└─ pyproject.toml
```
## 6. AI 추천 서비스(ai-recommend-service)

- 근거: `docs/design/class/ai-recommend.puml`  
- 트리 클래스 129개 · 파일 51개(`__init__.py` 표기 생략), puml 대비 누락 0  
- 사용자 결정으로 변경(2026-12-11): 이유 문장 RAG 적용. RAG 파일 배치는 `rag-indexing-retrieval.md` 6장 매핑을 따르고  
  클래스 이름 → 파일 이름 규칙(1.1)과도 맞춤(`RagRetriever` → `rag_retriever.py` 등)  
- 루트 실행 스크립트(presentation 진입점만 부름)  
  - `run_api.py`  
  - `run_event_consumer.py`  
  - `run_nightly_job.py`(밤 재시도 · 보관 기간 정리)  
  - `run_outbox_relay_worker.py`  
  - `run_rag_index.py`(RAG 색인 배치, `python -m app.presentation.rag_index_cli`와 같음. 서버 기동 때 부르지 않음)  
  - `run_recompute_worker.py`

```text
ai-recommend-service/
├─ app/
│  ├─ domain/
│  │  ├─ enums.py                      : WeatherBand, Season, SentenceType, TemplateReason, SentenceStatus, DocType
│  │  ├─ entities.py                   : SentenceKey, InputVersion, CoupleInput, CourseCandidate, WalkRecord,
│  │  │                                  RankingInput, ScoredCourse, RankedCourse, Recommendation, SentenceMaterial,
│  │  │                                  ReasonSentence, SentenceCheckResult, RagQuery, RetrievedChunk
│  │  ├─ llm_call_rules.py             : llm_call_rules
│  │  ├─ rag_rules.py                  : rag_rules
│  │  ├─ recommend_rules.py            : recommend_rules
│  │  └─ sentence_rules.py             : sentence_rules
│  ├─ application/
│  │  ├─ models.py                     : AiRecommendError, LlmErrorKind, LanguageModelError, ErrorResponse,
│  │  │                                  ErrorDetail, HealthResponse, ReadinessResponse, ReadinessChecks,
│  │  │                                  RecomputeRequest, RecomputeAcceptedResponse, MetricsResponse,
│  │  │                                  LlmUsageMetrics, LatencyStats, CircuitBreakerMetrics, SentenceStatsMetrics,
│  │  │                                  QueueMetrics, TokenUsage, PipelineMetadata, EventEnvelope,
│  │  │                                  RecommendationComputedEvent, RecommendationDeletedEvent,
│  │  │                                  ReasonSentencePublishedEvent, CoupleProfileChangedEvent,
│  │  │                                  CoupleConsentWithdrawnEvent, CourseCandidatesPublishedEvent,
│  │  │                                  WeatherBandChangedEvent, OutingFinishedEvent, CourseLikedEvent,
│  │  │                                  OutboxChannel, OutboxStatus, OutboxRecord, ConfigSnapshot, RecomputeJobType,
│  │  │                                  RecomputeJob, RecomputeTarget, ProfileOrder, RankingWeights,
│  │  │                                  SentenceSettings, GenerationResult, SentenceLookup, LlmUsageSnapshot,
│  │  │                                  ServiceClaims, HandleOutcome, IndexSummary, RetentionPolicy
│  │  ├─ ports.py                      : RecommendRepositoryPort, SentenceRepositoryPort, RankingPort,
│  │  │                                  LanguageModelPort, LlmUsagePort, RecomputeQueuePort, UnitOfWorkPort,
│  │  │                                  ClockPort, ServiceTokenVerifierPort, OutboxPort, ProcessedEventPort,
│  │  │                                  EventPublisherPort, ConfigPort, RetrieverPort, DocumentIndexerPort,
│  │  │                                  RetentionPort
│  │  └─ services/
│  │     ├─ event_intake_service.py       : EventIntakeService
│  │     ├─ event_relay_service.py        : EventRelayService
│  │     ├─ ops_status_service.py         : OpsStatusService
│  │     ├─ rag_index_service.py          : RagIndexService
│  │     ├─ ranking_service.py            : RankingService
│  │     ├─ reason_sentence_service.py    : ReasonSentenceService
│  │     └─ retention_cleanup_service.py  : RetentionCleanupService
│  ├─ infrastructure/
│  │  ├─ settings.py                   : Settings, settings_loader
│  │  ├─ broker_event_publisher.py     : BrokerEventPublisher
│  │  ├─ broker_queue_consumer.py      : BrokerQueueConsumer
│  │  ├─ broker_recompute_queue.py     : BrokerRecomputeQueue
│  │  ├─ circuit_breaker.py            : CircuitBreaker
│  │  ├─ config_store_reader.py        : ConfigStoreReader
│  │  ├─ groq_gateway.py               : GroqGateway
│  │  ├─ jwt_service_token_verifier.py : JwtServiceTokenVerifier
│  │  ├─ mariadb_llm_usage_repository.py : MariaDbLlmUsageRepository
│  │  ├─ mariadb_outbox_repository.py  : MariaDbOutboxRepository
│  │  ├─ mariadb_processed_event_repository.py : MariaDbProcessedEventRepository
│  │  ├─ mariadb_recommend_repository.py : MariaDbRecommendRepository
│  │  ├─ mariadb_retention_repository.py : MariaDbRetentionRepository
│  │  ├─ mariadb_sentence_repository.py : MariaDbSentenceRepository
│  │  ├─ mariadb_unit_of_work.py       : MariaDbUnitOfWork
│  │  ├─ prompts.py                    : prompts
│  │  ├─ rag_chunker.py                : rag_chunker
│  │  ├─ rag_embeddings.py             : RagEmbeddings
│  │  ├─ rag_indexer.py                : RagIndexer
│  │  ├─ rag_loader.py                 : rag_loader
│  │  ├─ rag_retriever.py              : RagRetriever
│  │  ├─ rag_store.py                  : RagStore
│  │  ├─ rag_tokenizer.py              : RagTokenizer
│  │  ├─ rate_limiter.py               : RateLimiter
│  │  ├─ rule_score_ranker.py          : RuleScoreRanker
│  │  └─ system_clock.py               : SystemClock
│  ├─ presentation/
│  │  ├─ routers/
│  │  │  ├─ health_router.py              : HealthRouter
│  │  │  └─ internal_router.py            : InternalRouter
│  │  ├─ workers/
│  │  │  ├─ event_consumer.py             : EventConsumer
│  │  │  ├─ nightly_job.py                : NightlyJob
│  │  │  ├─ outbox_relay_worker.py        : OutboxRelayWorker
│  │  │  └─ recompute_worker.py           : RecomputeWorker
│  │  ├─ api.py                        : api
│  │  ├─ error_handlers.py             : error_handlers
│  │  └─ rag_index_cli.py              : rag_index_cli
│  └─ bootstrap.py                  : bootstrap
├─ rag-source/                       : RAG 원본(공개 문서는 라이선스 허용분만 커밋, 실제 운영 메모는 Git 제외)
│  ├─ sources.yaml                   : 문서별 확보 방법 · 라이선스 · 출처 · doc_type · 등급 · 코스 번호 · 길 키
│  ├─ dictionary.yaml                : BM25 사용자 사전(코스 · 길 · 산 · 숲길 · 시설 이름)
│  ├─ course/                        : 두루누비 코스 서술 필드(JSON)
│  ├─ route/                         : 두루누비 길 소개(JSON)
│  ├─ safety/                        : 안전 안내(Markdown · PDF)
│  └─ operator/                      : 운영자 확인 메모(시범 전 합성)
├─ rag-index/                        : RAG 색인 생성물(Git 제외, 볼륨). active_generation.json + generations/{세대}/
│                                      (chroma/ · bm25/ · chunks.jsonl · manifest.json · scope_map.json)
├─ test-data/
│  └─ rag/                           : 가상 문서 · eval-set.jsonl(평가 22문항, 커밋)
├─ tests/
│  ├─ conftest.py                    : 가짜 포트 구현 주입(bootstrap 대신)
│  ├─ fakes.py                       : 포트별 가짜 구현(메모리 저장 · 고정 시계 · 가짜 브로커)
│  ├─ unit/
│  │  ├─ domain/                     : 도메인 규칙 · 엔티티 시험
│  │  └─ application/                : 서비스 흐름 시험(가짜 포트)
│  └─ integration/                   : 라우터 · 어댑터 시험(시험용 DB · 브로커)
├─ run_api.py
├─ run_event_consumer.py
├─ run_nightly_job.py
├─ run_outbox_relay_worker.py
├─ run_rag_index.py
├─ run_recompute_worker.py
└─ pyproject.toml
```

## 7. 통합 검증 결과

- 방법: 9개 puml을 파서로 읽어 클래스 · 필드 표로 만들고, 4개 yaml `components.schemas`와 스크립트로 대조  
- 기준: 동기 호출은 제공 측 yaml 응답 스키마, 사건은 발행 측 yaml 사건 스키마(EventEnvelope + 실림 정보)  
- 판정: 일치 / 부분 수신(구독 측이 필요한 필드만 받음, pydantic 기본값으로 나머지 무시) / 불일치

### 7.1 동기 호출 S-1 ~ S-3

| 항목 | 제공 측(yaml) | 호출 측(puml) | 일치 여부 | 조치 |
|------|---------------|---------------|-----------|------|
| S-1 경로 · 인자 | 회원 `GET /internal/couples/{couple_id}/walking-conditions`, couple_id uuid | 코스 `MemberQueryPort.get_walking_condition(couple_id: str)` | 불일치(타입) | 코스 couple_id를 UUID로 고침(포트 · 서비스 · 저장 포트 전체) |
| S-1 응답 필드 | `WalkingConditionResponse` 6개(pseudonym_id · consent_status · weaker_fitness_level · age_band · region_code · profile_version) | 코스 `WalkingCondition` 6개 + `region_name` | 불일치(필드 추가) | 코스 `WalkingCondition.region_name` 삭제. 이름은 코스 지역 코드표(코드 → 이름)로 채움(C-1 클로니 결정 반영, 코스 yaml 설명 갱신) |
| S-1 값 목록 | FitnessLevel LOW · MEDIUM · HIGH | 코스 FitnessLevel 같은 3값, consent_status · age_band는 str 수신 | 일치 | - |
| S-2 경로 · 인자 | 코스 `GET /internal/courses/{course_id}/departure-check?bundle_version` | 나들이 `CourseClientPort.check_departure(course_id: UUID, bundle_version: int)` | 일치 | - |
| S-2 응답 필드 | `DepartureCheckResponse` 14개(course_name · departure_allowed · has_overdue_shelter · has_severe_warning 등) | 나들이 `DepartureStatus` 5개(변환 모델: verified · closed · check_expired · current_bundle_version · weather_warning) | 부분 불일치 | `course_name`이 없어 `Outing.course_name` 출처가 끊김 → `DepartureStatus` · `OutingDraft`에 `course_name` 추가, 변환 규칙을 `CourseClientPort` 노트에 적음. `closed`만 시작 거절, `check_expired`는 안내만(C-2 클로니 결정 반영, 노트) |
| S-3 경로 · 인자 | 회원 `GET /internal/couples/{couple_id}/notification-targets` | 나들이 `MemberClientPort.get_notification_profile(couple_id: UUID)` | 일치 | - |
| S-3 가명 번호 | `pseudonym_id` | `MemberNotificationProfile.pseudonym_id` | 일치 | - |
| S-3 기기 알림 주소 | `members[].devices[]`(device_id · platform · push_token, 사람별 여러 대) | `device_tokens: dict[str, str]`(사람별 1개) | 불일치(개수) | `MemberNotificationProfile` · `OutingDraft` · `WalkEndedEvent`를 `dict[str, list[str]]`, `Participant.device_tokens: list[str]`로 고침(C-3 클로니 결정 반영) |
| S-3 자녀 공개 설정 | `members[].child_visibility[]`(child_id · enabled_items 항목 목록) | `child_share_settings: dict[str, bool]` | 불일치(단위) | `child_share_settings: dict[str, dict[str, list[str]]]`(사람 → 자녀 → 켠 항목), `Participant.child_visibility: dict[str, list[str]]`로 고침. 보낼지는 항목 포함 여부로 판단(C-4 클로니 결정 반영) |

### 7.2 사건 E-1 ~ E-9

| 사건 | 발행 측(yaml · puml) | 구독 측(puml) | 일치 여부 | 조치 |
|------|----------------------|---------------|-----------|------|
| 공통 봉투 | 4개 yaml `EventEnvelope`(event_id uuid · event_type · schema_version · occurred_at) | 4개 puml `EventEnvelope` 같은 4필드, 사건 DTO는 상속 | 일치 | - |
| E-1 CoupleProfileChanged | 회원: pseudonym_id · consent_status · weaker_fitness_level(FitnessLevel 문자) · age_band · region_code · consent_version · profile_version | AI: 같은 7필드, 단 `weaker_fitness_level: int` | 불일치(타입) | AI 수신 DTO를 `str`로 고침(AI 안 단계 숫자 `CoupleInput.weaker_fitness_level: int`로의 변환은 수신 서비스 몫) |
| E-2 CoupleConsentWithdrawn | 회원: couple_id · pseudonym_id · target_person_id(선택) · withdrawal_type 6종 · consent_version | 코스: 5필드 같음. AI: pseudonym_id · withdrawal_type · consent_version(가명만). 나들이: couple_id · `person_id` · withdrawal_type | 불일치(이름) | 나들이 `person_id` → `target_person_id: str | None`으로 고침. 철회 종류 6종은 회원 · 코스 enum 같음, AI · 나들이 str 수신 |
| E-3 CourseCandidatesPublished | 코스: region_code · candidate_version · candidates(CourseCandidate 10필드) | AI: 같은 3필드, CourseCandidate 10필드 이름 같음(course_id · 경사 단계는 str 수신) | 일치 | `source_ref` 추가 안 함: 코스 엔티티에 공공 원천 ID 없음(클로니 결정 C, sources.yaml 매핑, 7.10) |
| E-4 WeatherBandChanged | 코스: region_code · weather_band(5값) · season(4값) · base_time | AI: 같은 4필드, WeatherBand · Season 값 같음 | 일치 | - |
| E-5 OutingFinished | 나들이: outing_id · couple_id · course_id(uuid) · pseudonym_id · completed_to_end · rest_count · opened_cheer_count · outing_date | 회원: 8필드, 단 outing_id · couple_id · course_id `str`. AI: 5필드(가명만), ID `str` | 불일치(타입) | 회원 3개 · AI 2개 ID 필드를 `UUID`로 고침. AI의 couple_id 등 미수신은 부분 수신(의도) |
| E-6 CourseLiked | 나들이: outing_id · pseudonym_id · course_id(uuid) | 코스 · AI: 같은 3필드, outing_id · course_id `str` | 불일치(타입) | 코스 · AI 각 2개 ID 필드를 `UUID`로 고침 |
| E-7 RecommendationComputed | AI: pseudonym_id · region · rankings · computed_at · input_version · weight_version · metadata | 코스: 같은 7필드(metadata는 dict 수신), InputVersion 4필드 같음(멱등 키) | 부분 불일치 | 코스 SentenceType에 COMPARISON_TEMPLATE 추가(puml · yaml, C-5), 지역 필드 `region` → `region_code`(AI yaml · puml, 코스 수신 DTO, C-7). 클로니 결정 반영 |
| E-8 RecommendationDeleted | AI: pseudonym_id · deleted_at · cause_event_id(선택) | 코스: 같은 3필드 | 일치 | - |
| E-9 ReasonSentencePublished | AI: sentence_key · sentence · sentence_type(AI · TEMPLATE) · template_reason(TemplateReason 9값) · generated_at · metadata | 코스: 같은 6필드(template_reason은 코스 TemplateReason 9값, sentence_type은 코스 SentenceType) | 일치 | 코스 TemplateReason enum 추가(RAG 2종 포함, 클로니 결정 B, 7.10) |
| SentenceKey(E-7 · E-9) | AI: course_id · weather_band · stage · season | 코스: 같은 4필드, WeatherBand · Season 값 같음 | 일치 | - |

### 7.3 표준 포트 · 어댑터(4개 서비스)

| 항목 | 기준(common-base) | 서비스별 상태 | 일치 여부 | 조치 |
|------|-------------------|---------------|-----------|------|
| OutboxPort | append · fetch_pending · mark_sent · mark_failed | 4개 서비스 메서드 · 인자 같음 | 일치 | - |
| ProcessedEventPort | is_processed · mark_processed | 4개 같음 | 일치 | - |
| EventPublisherPort | publish(record) | 4개 같음 | 일치 | - |
| ConfigPort | get_snapshot(keys) | 4개 같음 | 일치 | - |
| UnitOfWorkPort | (기준에 없었음) | 회원 `atomic()`, 코스 · 나들이 · AI `transaction()` | 불일치(이름) | 회원을 `transaction()`으로 고침(포트 · 어댑터 · 노트 8곳). common-base에 UnitOfWorkPort · MariaDbUnitOfWork 추가 |
| MariaDbUnitOfWork | (추가) transaction · current_session | AI만 `session(): Session` · 필드 `current_session` | 불일치(이름) | AI를 `current_session(): object` · 필드 `current`로 고침. 회원은 DbSessionContext 구성(암호화 세션)이라 생성자만 다름(허용) |
| MariaDbOutboxRepository · MariaDbProcessedEventRepository | 생성자 `session_factory` | 코스만 `session_source` | 불일치(인자 이름) | 코스 DB 어댑터 9개 생성자 인자를 `session_factory`로 고침. 회원은 DbSessionContext(허용) |
| BrokerEventPublisher · ConfigStoreReader | 생성자 · 메서드 | 4개 같음 | 일치 | - |
| OutboxRecord · ConfigSnapshot · OutboxChannel · OutboxStatus | 필드 · 값 | 4개 같음(AI만 `from_event` 정적 메서드 추가) | 일치 | - |
| ErrorResponse | code · message · details · trace_id(클로니 결정) | 기준에 details · trace_id 없음, 코스 yaml만 4개 모두 필수, puml 타입 서비스마다 다름 | 불일치 | common-base에 details · trace_id 추가. 4개 puml을 `details: list[ErrorDetail] | None`, `trace_id: str | None`로 맞춤. 코스 yaml required를 code · message로 맞춤(나머지 3개 yaml과 같게) |
| ErrorDetail | field · reason | 4개 같음 | 일치 | common-base 노트의 옛 차이 설명 갱신 |
| EventRelayService | relay_pending | 4개 같음(나들이만 안쪽 사건 메서드 3개 추가) | 일치 | - |
| OutboxRelayWorker | run_once(service) | 회원(문자 작업 포함) · 코스(서비스 묶음) 인자 다름 | 차이(허용) | 진입점 작업 범위 차이라 그대로 둠 |
| RetentionPort · RetentionCleanupService(7.10 추가) | purge_expired(now, policy) · purge | 4개 서비스 포트 · 어댑터 같은 모양. AI만 ClockPort로 purge() | 일치(시각 공급 차이 허용) | common-base 표준 포트로 추가, 진입점 메서드 `run_retention_cleanup` 통일 |

### 7.4 명명 규칙 · 값 형식

| 항목 | 상태 | 일치 여부 | 조치 |
|------|------|-----------|------|
| domain 규칙 모듈 이름 | 회원 · 코스 · 나들이 snake_case, AI만 PascalCase(SentenceRules · RecommendRules · LlmCallRules) | 불일치 | AI를 `sentence_rules` · `recommend_rules` · `llm_call_rules`로 고침(상세 · 간단 puml, 내부 시퀀스 참여자 이름표 1곳) |
| 추천 지역 코드 형식 | 회원 yaml pattern `^[A-Z0-9-]{2,32}$`(대문자), 코스 · AI yaml 예시 소문자(`seoul-northeast`) | 불일치 | 코스 · AI yaml 예시를 대문자로 고침, 코스 RegionCode에 같은 pattern 추가 |
| ID 타입(UUID 결정) | couple_id · outing_id · course_id 사건 · 호출 경계 DTO | 7.1 · 7.2에서 고침 | AI 안 course_id(RankedCourse · SentenceKey · CourseCandidate)는 str로 두고 직렬화 호환(uuid 문자열)으로 판단 |
| 사람 번호 타입 | 회원 UUID, 나들이 str(person_id 전반) | 차이(허용) | 나들이 안에서 일관, 경계에서 문자열로 주고받음 |
| 코스 DB 어댑터 이름 | 이전 이름 `CourseDbRepository` · `WeatherGridRepository` 등 7개, 다른 서비스는 `MariaDb*` | 차이 | `MariaDb` 접두어로 7개 이름 고침(상세 · 간단 puml, 코스 내부 시퀀스 14개, C-6 클로니 결정 반영) |
| E-7 지역 필드 이름 | E-7만 `region`, 나머지 사건 · 응답은 `region_code` | 차이 | `region_code`로 고침(7.2 E-7, C-7 클로니 결정 반영) |
| 동기 호출 포트 이름 | 코스 `MemberQueryPort` · `MemberHttpClient`, 나들이 `MemberClientPort` · `HttpMemberClient` | 차이 | 7.7 외부 연동 목록에 둠(Phase 3/Step 3에서 확정) |

### 7.5 고친 파일

| 파일 | 고친 내용 |
|------|-----------|
| `docs/design/class/common-base.puml` | UnitOfWorkPort · MariaDbUnitOfWork 추가(실현 관계 포함), ErrorResponse에 details · trace_id 추가, 오류 노트 갱신 |
| `docs/design/class/member.puml` | UnitOfWorkPort `atomic` → `transaction`, OutingFinishedEvent ID 3개 UUID |
| `docs/design/class/course.puml` | couple_id 전부 UUID, WalkingCondition.region_name 삭제, CourseLikedEvent ID 2개 UUID, `session_source` → `session_factory`, ErrorResponse 타입, SentenceType COMPARISON_TEMPLATE, E-7 `region_code`, DB 어댑터 7개 `MariaDb` 접두어 |
| `docs/design/class/course-simple.puml` | DB 어댑터 7개 `MariaDb` 접두어 |
| `docs/design/class/outing.puml` | CoupleConsentWithdrawnEvent `target_person_id`, DepartureStatus · OutingDraft `course_name` 추가, S-2 · S-3 변환 규칙 노트, ErrorResponse 타입, 기기 목록 · 자녀 공개 항목 목록(Participant · OutingDraft · MemberNotificationProfile · WalkEndedEvent) |
| `docs/design/class/ai-recommend.puml` | E-1 weaker_fitness_level str, E-5 · E-6 ID UUID, MariaDbUnitOfWork 이름, 규칙 모듈 snake_case, ErrorResponse 타입, E-7 `region_code` |
| `docs/design/class/ai-recommend-simple.puml` | 규칙 모듈 snake_case |
| `docs/design/api/course-service-api.yaml` | ErrorResponse required, RegionCode pattern · 예시, region_name 설명(지역 코드표), SentenceType COMPARISON_TEMPLATE |
| `docs/design/api/ai-recommend-service-api.yaml` | 지역 코드 예시 대문자, RecommendationComputedEvent `region` → `region_code`(required · 예시 포함) |
| `docs/design/sequence/inner/ai-recommend-이유문장만들기.puml` | 참여자 이름표 `SentenceRules` → `sentence_rules` |
| `docs/design/sequence/inner/course-*.puml` 14개 | 코스 DB 어댑터 이름 `MariaDb` 접두어 |

### 7.6 확인 필요(클로니 결정 반영)

| 번호 | 내용 | 클로니 결정 | 반영 |
|------|------|-------------|------|
| C-1 | 메인 추천 응답 `region_name` 출처(S-1은 지역 코드만 줌) | 코스 서비스가 자기 지역 코드표(코드 → 이름)로 채움, S-1은 코드만 | 클로니 결정 반영: 코스 yaml region_name 설명 갱신, 코스 WalkingCondition에 이름 없음 |
| C-2 | S-2 `check_expired` 의미와 시작 거절 여부 | 쉼터 확인 기한 넘김은 거절 안 함(응답 값 · 안내 문구만), 통제 · 막음 사유만 거절 | 클로니 결정 반영: 나들이 `CourseClientPort` 노트 |
| C-3 | S-3 기기 알림 주소 개수(사람별 여러 대) | 사람별 기기 목록 | 클로니 결정 반영: 나들이 DTO · 엔티티 4곳 목록 타입 |
| C-4 | S-3 자녀 공개 설정 단위 | 항목 목록(VisibilityItem 목록), 보낼지는 항목 포함 여부 | 클로니 결정 반영: 나들이 DTO · 엔티티 목록 타입, `MemberClientPort` 노트(값 · 판단 규칙) |
| C-5 | E-7 `COMPARISON_TEMPLATE`을 코스가 모름 | 코스 SentenceType에 추가 | 클로니 결정 반영: 코스 puml enum · yaml enum · 설명 |
| C-6 | 코스 DB 어댑터 이름에 `MariaDb` 접두어 없음 | 접두어 붙임 | 클로니 결정 반영: 7개 이름(상세 · 간단 puml, 코스 내부 시퀀스 14개) |
| C-7 | E-7만 지역 필드가 `region` | `region_code`로 통일 | 클로니 결정 반영: AI yaml · puml, 코스 수신 DTO |

- 남은 확인 필요: 0건(이번 통합 범위)  
- 2단계 보고에서 넘어온 기존 확인 항목(UFR-MEMB-050 '시작 알림 공개' 항목 불일치, 토큰 갱신 API 미포함)은 그대로 유지

### 7.7 외부 연동 어댑터 목록(Phase 3/Step 3 외부 연동 목록에서 확정 예정, 이번에 고치지 않음)

| 서비스 | 어댑터(puml 이름) | 실현 포트 | 연동 대상(설계 기준) |
|--------|-------------------|-----------|----------------------|
| 회원 | SmsProviderGateway | SmsGatewayPort | 문자 발송 업체 |
| 회원 | GatewayRevocationAdapter | RevocationListPort | API Gateway 토큰 폐기 목록 |
| 회원 | JwtTokenIssuer | TokenIssuerPort | 토큰 서명 키 |
| 회원 | FieldCipher | (포트 없음, 저장 어댑터가 사용) | 개인정보 칸 암호화 키 |
| 회원 | BrokerQueueSubscriber | (포트 없음, 작업자가 사용) | 메시지 브로커 대기열 |
| 코스 | MemberHttpClient | MemberQueryPort | 회원 서비스 S-1 |
| 코스 | KmaWeatherGateway | WeatherApiPort | 기상청 API |
| 코스 | PublicDataPortalGateway | PublicDataPort | 공공데이터 포털 |
| 코스 | NationalParkGateway | NationalParkPort | 국립공원 통제 정보 |
| 코스 | PhotoStorageGateway | PhotoKeyPort | 사진 저장소(올리기 열쇠) |
| 코스 | CdnBundleStorage | BundleStoragePort | CDN 코스 묶음 |
| 코스 | GpxFileParser | GpxParserPort | GPX 파일(외부 라이브러리) |
| 나들이 | HttpCourseClient | CourseClientPort | 코스 서비스 S-2 |
| 나들이 | HttpMemberClient | MemberClientPort | 회원 서비스 S-3 |
| 나들이 | SqsLocationQueue | LocationQueuePort | 위치 대기열 |
| 나들이 | EncryptedLocationStore | LocationStorePort | 위치 저장 칸(암호화 키) |
| 나들이 | FcmPushGateway | PushPort | 앱 푸시 |
| 나들이 | S3PhotoStorage | PhotoStoragePort | 사진 저장소 |
| 나들이 | CircuitBreaker | (포트 없음, 동기 호출 어댑터가 사용) | S-2 · S-3 차단기 |
| AI 추천 | GroqGateway | LanguageModelPort | LLM 제공사 |
| AI 추천 | BrokerRecomputeQueue | RecomputeQueuePort | 재계산 대기열 |
| AI 추천 | BrokerQueueConsumer | (포트 없음, 작업자가 사용) | 메시지 브로커 대기열 |
| AI 추천 | JwtServiceTokenVerifier | ServiceTokenVerifierPort | 내부 서비스 인증 |
| AI 추천 | CircuitBreaker · RateLimiter | (포트 없음, LLM 어댑터가 사용) | LLM 호출 보호 |
| AI 추천 | RagEmbeddings | (포트 없음, RagIndexer · RagRetriever가 사용) | 임베딩 제공자(OpenAI Embeddings API 가정, 사용자 결정으로 변경(2026-12-11)) |
| AI 추천 | RagStore | (포트 없음, RAG 어댑터가 사용) | rag-index 볼륨(Chroma · BM25 파일) |

- 명명 차이 메모(확정 때 함께 정리): 사진 저장소 `PhotoStorageGateway`(코스) · `S3PhotoStorage`(나들이),  
  회원 조회 `MemberHttpClient`(코스) · `HttpMemberClient`(나들이), 대기열 수신 `BrokerQueueSubscriber`(회원) ·  
  `BrokerQueueConsumer`(AI 추천)

### 7.8 재검사 결과

| 대상 | 검사 | 결과 |
|------|------|------|
| `docs/design/class/*.puml` 9개 | `.temp/check-int.puml`로 복사 후 `check-plantuml.sh` | 9개 모두 "PlantUML syntax is valid", 종료 코드 0 |
| `docs/design/sequence/inner/` 고친 15개(ai-recommend 1 · course 14) | 같은 검사 | 15개 모두 통과 |
| `docs/design/api/*.yaml` 4개 | `swagger-cli validate` | 4개 모두 valid |
| 트리 클래스 누락 | puml 파서 이름 목록 ↔ 트리 글자 대조 | 4개 서비스 누락 0 |
| 데이터 설계 통합 재검사(아키, 2026-12-11) | 고친 puml 7개(common-base · member · member-simple · course · course-simple · outing · outing-simple)를 `.temp/check-dataint.puml`로 복사 후 `check-plantuml.sh`, yaml 4개 `swagger-cli validate`, 트리 이름 대조 | 7개 통과(ai-recommend 2개도 함께 재검사 통과), 4개 valid, 4개 서비스 누락 0 |
| RAG 반영 재검사(마법사, 2026-12-11) | `ai-recommend.puml` · `ai-recommend-simple.puml`을 `.temp/check-rag.puml`로 복사 후 `check-plantuml.sh`, yaml은 `swagger-cli validate`, 트리는 이름 대조 | 2개 puml 통과, `ai-recommend-service-api.yaml` valid, 129개 누락 0 |

### 7.9 집계

| 구분 | 수 | 내역 |
|------|----|------|
| 대조 항목 | 39 | S-1 ~ S-3 9 · 사건 11 · 표준 포트 · 어댑터 12 · 명명 · 형식 7(트리 누락 검사는 7.8에 따로) |
| 불일치(차이 포함) | 19 | 호출 5 · 사건 5 · 표준 포트 4 · 명명 5 |
| 고친 것 | 18 | 1차 13(S-1 2 · S-2 1 · E-1 · E-2 · E-5 · E-6 · UnitOfWork 2 · 생성자 인자 · ErrorResponse · 규칙 모듈 이름 · 지역 코드 형식) + 클로니 결정 5(C-3 ~ C-7) |
| 고치지 않은 것 | 1 | 동기 호출 포트 이름(7.7로 넘김) |
| 확인 필요 | 0 | C-1 ~ C-7 모두 클로니 결정 반영(7.6) |

### 7.10 데이터 설계 통합 반영(아키, 2026-12-11, 클로니 결정 A ~ G)

| 결정 | 클래스 · API 반영 | 데이터 반영 |
|------|------------------|-------------|
| A. AI 추천 RAG | 클래스는 마법사 반영분 그대로(ReasonSentence 근거 칸 6개 · TemplateReason 2종) | reason_sentence 칸 · CHECK, region_weather_band.candidate_version(DA-7), 7.1 벡터 DB |
| B. TemplateReason 코스 쪽 | `course.puml` enum TemplateReason(9값), ReasonSentence · E-9 수신 DTO 타입, `course-service-api.yaml` TemplateReason 스키마 | course reason_sentence CHECK `ck_sentence_reason` |
| C. 코스 ↔ 소개글 연결 | 변경 없음(코스 엔티티에 공공 원천 ID 없음 → E-3 `source_ref` 미추가) | sources.yaml 매핑으로 둔다는 사실만 기록(ai-recommend.md 7.1 · course.md CD-8) |
| D. 서비스 간 통일 | 변경 없음 | course outbox `failed_reason` → `last_error`, UUID 칸 4개 서비스 `CHAR(36) CHARACTER SET ascii` |
| E. 보관 기간 정리 | common-base · member · course · outing에 RetentionPolicy · RetentionPort · RetentionCleanupService · MariaDbRetentionRepository, 진입점 `run_retention_cleanup`(outing은 `run_nightly_retention` 이름 변경) | member C-1 · outing A-6 해소, course 3.6 · AI 5절 연결 |
| F. 위치 만료일 | `StoredLocationPoint.expires_on: date`, 만료일 늘리기만 · fill_pending_expiry 의미 정리 | location_point.expires_on NOT NULL, outing C-3 해소 |
| G. 받아들인 결정 | - | course CD-2 · outing C-1 · C-2 · C-4에 '클로니 결정' 표시 |


# 나들이 서비스 행위 계약 테스트 분기 대조표

- 근거 가이드: `resources/guides/develop/design-contract-compile.md`  
- 시퀀스: `docs/design/sequence/inner/outing-*.puml` 17개, API: `docs/design/api/outing-service-api.yaml`  
- 이 파일 작성 시점의 대조는 정규식 카운트 스크립트(python 일회성 실행)로 한 결과이며, 테스트 코드 자체는 실행하지 않음  
- `npx tsc --noEmit`은 `package.json` · `tsconfig.json`(AI+통합 담당 아키 몫)이 아직 없어 실행하지 못함. 미검증 상태임  

## 1. 표기 규칙

- `it('[B-n] ...')` : 시퀀스의 alt / else / opt / loop 분기 1개당 it() 1개 (분기 번호는 파일 위에서 아래 순서)  
- `it('[M] ...')` : 분기는 아니지만 시퀀스 본문 · note의 기본 흐름 · 경계값 · 설계 의도 검증  
- `it('[S] ...')` : API 명세(yaml) 응답 스키마 · 오류 응답(400 · 403 · 404 · 409 등) assertion (규칙 6)  
- 분기 대조 기준 : `B-` 개수 = alt + else + opt + loop 개수 (가이드 요약표가 opt · loop도 it()로 변환하도록 정함)  
- 가이드 품질 기준의 "alt + else 개수 = it() 개수"로만 세면 alt 24 + else 28 = 52개이며, opt 5 + loop 8을 더한 65개와 모두 일치함  

## 2. 시퀀스별 대조표

| 시퀀스(inner) | spec 파일 | alt | else | opt | loop | 분기 합 | B it() | M | S | 전체 it() | 누락 |
|--------------|-----------|----:|-----:|----:|-----:|-------:|------:|--:|--:|---------:|-----:|
| outing-위치받기저장 | location-ingest.spec.ts | 1 | 0 | 0 | 1 | 2 | 2 | 4 | 3 | 9 | 0 |
| outing-쉬어가자알림접수 | rest-alert.spec.ts | 1 | 1 | 0 | 0 | 2 | 2 | 2 | 2 | 6 | 0 |
| outing-쉼시작응원열림 | rest-start-cheer.spec.ts | 2 | 2 | 0 | 0 | 4 | 4 | 0 | 3 | 7 | 0 |
| outing-우리쉼신호보내기 | rest-signal.spec.ts | 2 | 2 | 0 | 0 | 4 | 4 | 0 | 3 | 7 | 0 |
| outing-무응답확인중단 | inactivity-stop.spec.ts | 0 | 0 | 1 | 2 | 3 | 3 | 2 | 2 | 7 | 0 |
| outing-함께걷기시작 | walk-start.spec.ts | 4 | 5 | 0 | 0 | 9 | 9 | 3 | 6 | 18 | 0 |
| outing-나들이결과조회 | outing-result.spec.ts | 1 | 1 | 0 | 0 | 2 | 2 | 4 | 4 | 10 | 0 |
| outing-떨어짐보정위치전달 | separation-correction.spec.ts | 1 | 1 | 0 | 0 | 2 | 2 | 1 | 0 | 3 | 0 |
| outing-후기남기기 | review.spec.ts | 1 | 2 | 0 | 0 | 3 | 3 | 1 | 0 | 4 | 0 |
| outing-사진남기기 | photo.spec.ts | 2 | 2 | 0 | 0 | 4 | 4 | 0 | 2 | 6 | 0 |
| outing-포인트적립 | point-accrual.spec.ts | 1 | 1 | 0 | 0 | 2 | 2 | 3 | 0 | 5 | 0 |
| outing-세가지질문답하기 | survey.spec.ts | 0 | 0 | 1 | 1 | 2 | 2 | 4 | 1 | 7 | 0 |
| outing-나들이마치기 | walk-finish.spec.ts | 1 | 1 | 2 | 0 | 4 | 4 | 5 | 1 | 10 | 0 |
| outing-추억이력조회 | memory-history.spec.ts | 2 | 2 | 0 | 0 | 4 | 4 | 4 | 7 | 15 | 0 |
| outing-위치기록삭제 | location-retention.spec.ts | 2 | 4 | 0 | 0 | 6 | 6 | 3 | 1 | 10 | 0 |
| outing-자녀응원미리보내기 | child-cheer.spec.ts | 2 | 3 | 0 | 0 | 5 | 5 | 0 | 2 | 7 | 0 |
| outing-미확인재알림 | unconfirmed-alert-push.spec.ts | 1 | 1 | 1 | 4 | 7 | 7 | 0 | 4 | 11 | 0 |
| **합계(시퀀스 17 · spec 17)** | | 24 | 28 | 5 | 8 | **65** | **65** | 36 | 41 | **142** | **0** |
| (보완) 운영 창구 /health · /ready | ops-health.spec.ts | - | - | - | - | - | - | - | 3 | 3 | - |

- 전체 spec 18개 = 시퀀스 대응 17개 + 운영 창구 보완 1개(시퀀스가 없는 yaml 보완 엔드포인트용)  
- 전체 it() 145개 = 시퀀스 대응 142개 + 운영 창구 3개  
- 최상위 describe는 spec마다 1개(시퀀스 title과 같은 문구), `== 섹션 ==`은 중첩 describe  

## 3. 분기 번호 ↔ 시퀀스 분기 매핑

| spec | 분기 번호 : 시퀀스 분기 |
|------|-------------------------|
| location-ingest | B-1 loop 대기열에 메시지가 있는 동안 / B-2 alt 저장 실패(DB 일시 오류) |
| rest-alert | B-1 alt 같은 알림 번호가 이미 있음 / B-2 else 새 알림 |
| rest-start-cheer | B-1 alt 처음 받은 쉼 / B-2 else 같은 쉼이 다시 옴 / B-3 alt 이미 처리한 사건 / B-4 else 처음 처리 |
| rest-signal | B-1 alt 같은 신호 번호 / B-2 else 새 신호 / B-3 alt 60초 안 연타 / B-4 else 새로 보냄 |
| inactivity-stop | B-1 loop 정해진 주기 / B-2 loop 대상마다 / B-3 opt 나들이 닫힘 |
| walk-start | B-1 alt 이미 대기 · 진행 중 / B-2 else 진행 중 없음 / B-3 alt S-2 응답 성공 / B-4 else S-2 시간 초과 / B-5 alt 통제 중 / B-6 else 특보 / B-7 else 출발 가능 / B-8 alt S-3 실패 / B-9 else S-3 성공 |
| outing-result | B-1 alt 기록 저장 전 / B-2 else 기록 있음 |
| separation-correction | B-1 alt 보정 전달 필요 / B-2 else 보정 불필요 |
| review | B-1 alt 검증 실패 / B-2 else 처음 등록 / B-3 else 고치기 |
| photo | B-1 alt 불가 / B-2 else 가능 / B-3 alt 파일 없음 / B-4 else 파일 있음 |
| point-accrual | B-1 alt 이미 처리한 사건 / B-2 else 처음 처리 |
| survey | B-1 loop 예약마다 / B-2 opt 답 없음 |
| walk-finish | B-1 opt 나들이 닫힘(트랜잭션 안) / B-2 opt 나들이 닫힘(만료일 확정) / B-3 alt 이미 처리 / B-4 else 처음 처리 |
| memory-history | B-1 alt 경로 지워짐 / B-2 else 경로 있음 / B-3 alt 이미 누름 / B-4 else 처음 |
| location-retention | B-1 alt 이미 처리 / B-2 else 처음 처리 / B-3 alt 위치 기록 삭제 / B-4 else 동의 철회 / B-5 else 추억 지도 끄기 / B-6 else 기간 도래 일괄 삭제 |
| child-cheer | B-1 alt 미수락 부모님 / B-2 else 수락한 부모님 / B-3 alt 같은 요청 번호 / B-4 else 한도 초과 / B-5 else 저장 가능 |
| unconfirmed-alert-push | B-1 loop 5초마다 / B-2 loop 예약마다 / B-3 opt 재알림 필요 / B-4 loop 짧은 주기 / B-5 loop 사건마다 / B-6 alt 접수 성공 / B-7 else 실패 |

## 4. API 엔드포인트 응답 스키마 assertion 대응(규칙 6, 32개)

| 엔드포인트(operationId) | spec |
|------------------------|------|
| getHealth · getReadiness | ops-health |
| startOuting · getPendingInvitations · markOutingReady · getOuting | walk-start |
| listOutingNotifications · recordNotificationReceipt | unconfirmed-alert-push |
| submitLocationBatch · toggleLocationPause | location-ingest |
| submitRestAlert · acknowledgeRestAlert | rest-alert |
| sendRestSignal | rest-signal |
| startRest · getRestCheer | rest-start-cheer |
| confirmStillWalking | inactivity-stop |
| finishOuting | walk-finish |
| getUnseenLocationNotices · markLocationNoticeSeen · enableMemoryMap · getOutingResult | outing-result |
| upsertMyReview | review |
| issuePhotoUploadKey · registerPhoto | photo |
| submitSurveyAnswer | survey |
| getMemorySummary · getMemoryDetail · getMemoryRoute · likeCourse · getPointHistory | memory-history |
| sendChildCheer | child-cheer |
| processAdminLocationRequest | location-retention |

## 5. 알아 둘 점(정직 보고)

- 공개 API가 없는 흐름(위치 대기열 소비 · 예약 작업자 · 아웃박스 중계 · E-2 소비 · 포인트 적립 · 떨어짐 보정)은  
  `_helpers.ts`의 `worker` · `locationQueue` · `db` · `ext` 대역 함수로 '입력 → 저장 · 발행 결과' 형태로 씀.  
  이 대역은 구현 단계에서 연결할 자리(호출하면 오류를 던짐)이며 실행되지 않음  
- DB 확인에 쓴 표 이름은 `docs/design/database/outing-schema.md` 기준. 열 이름(`event_kind`, `expires_pending`, `person_id` 등)  
  일부는 설계서에 없어 시험 의도를 보여 주려고 붙인 가칭이므로 구현 때 스키마 열에 맞춰 고칠 것  
- 일부 `db.seed('__...__')` 호출은 장애 주입 · 선행 자료 준비용 가칭 훅임  
- 시퀀스에 없는 분기를 새로 만들지 않음. 다만 API yaml에만 있는 400 · 403 · 404 · 409 응답은 [S]로 보강함  
- 401(토큰 없음 · 만료)은 API Gateway 검증 몫이라 서비스 시험에서 따로 만들지 않음  

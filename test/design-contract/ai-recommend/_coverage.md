# AI 추천 서비스 행위 계약 테스트 대조표

내부 시퀀스 6개(`inner/ai-recommend-*.puml`)와 spec의 분기 대응표. 규칙 1 ~ 7 적용.

## 요약

| spec 파일 | 원본 시퀀스 | 분기 수(alt · else · opt · loop) | 태그 수 | 누락 | it() 수 |
|---|---|---|---|---|---|
| couple-ranking.spec.ts | inner/ai-recommend-부부추천순위계산.puml | 13 | 13 | 0 | 16 |
| couple-result-deletion.spec.ts | inner/ai-recommend-부부추천결과삭제.puml | 5 | 5 | 0 | 7 |
| ops-status.spec.ts | inner/ai-recommend-운영상태확인.puml | 2 | 2 | 0 | 8 |
| rag-indexing.spec.ts | inner/ai-recommend-RAG색인만들기.puml | 17 | 17 | 0 | 14 |
| reason-sentence.spec.ts | inner/ai-recommend-이유문장만들기.puml | 33 | 33 | 0 | 30 |
| recompute-intake.spec.ts | inner/ai-recommend-재계산요청받기.puml | 22 | 22 | 0 | 21 |
| 합계 | 6개 | 92 | 92 | 0 | 96 |

대조 방법: `python verify-structure.py`가 시퀀스의 분기 줄과 spec의 `// @분기종류 조건` 태그를  
같은 값끼리 대조함. 누락 · 초과 0건이어야 통과.  
it() 수는 분기 대응 테스트 외에 응답 스키마(규칙 6) · 오류 응답 · 설계 의도 note 확인용 테스트를 포함함. it.each는 1건으로 셈.  

## couple-ranking.spec.ts

원본: `docs/design/sequence/inner/ai-recommend-부부추천순위계산.puml`

| 분기 | 조건 | 대응 테스트 |
|---|---|---|
| alt | 부부 입력 없음(동의 전 · 철회 뒤 늦게 꺼낸 작업) | 부부 입력이 없으면 계산하지 않고 ack함(동의 전 계산 0건, NFR-C07) |
| else | 후보 0개 | 후보가 0개면 빈 순위로 결과를 만들고 E-7 rankings는 빈 배열(코스가 "맞는 길이 없어요" 표시) |
| else | 입력 있음 | 입력 있음 |
| alt | 이미 계산함(중복 작업) | 같은 입력 판 묶음으로 이미 계산했으면 건너뛰고(멱등) 결과 · E-7이 늘지 않음 |
| else | 처음 계산 | 처음 계산 |
| alt | 배정 없음(처음) | 비교 묶음 배정이 없으면 가명 번호와 비율로 한 번 정해 저장하고 이후 바꾸지 않음 |
| loop | 순위 목록의 코스마다 | 순위 목록의 코스마다 문장 키(코스 · 날씨 구간 · 단계 · 계절)를 붙이고 E-7 rankings에 sentence_key · sentence_type만 실음 |
| alt | 비교 묶음 부부 | 비교 묶음 부부는 검사 통과 문장이 있어도 문장 종류가 TEMPLATE(비교 묶음 틀) |
| else | 일반 부부 | 일반 부부는 저장된 AI 문장이 있는 키는 AI, 틀 표시 · 없음은 TEMPLATE으로 정함 |
| opt | 문장 없음(아직 안 만든 조합) | 문장이 없는 조합은 문장 만들기 작업 목록에 넣음 |
| opt | 만들 문장 키가 있음 | 만들 문장 키가 있음 |
| loop | 문장 키마다 | 문장 키마다 문장 만들기 작업을 넣고, 같은 키를 여러 부부가 넣어도 한 번만 만드는 조합 키 멱등을 따름 |
| loop | 사건마다 | 보내지 않은 사건마다 사건 주제로 발행하고 발행 완료 시각을 기록함(E-7 · E-8 · E-9 · 측정 사건) |

## couple-result-deletion.spec.ts

원본: `docs/design/sequence/inner/ai-recommend-부부추천결과삭제.puml`

| 분기 | 조건 | 대응 테스트 |
|---|---|---|
| alt | 이미 처리한 사건 | 이미 처리한 E-2는 건너뜀(데이터 변경 · E-8 발행 없음) |
| else | 처음 받은 사건 | 처음 받은 사건 |
| alt | ALL — 탈퇴 · 삭제 요청 · 처리정지 · 체력 동의 철회 | ALL — 탈퇴 · 삭제 요청 · 처리정지 · 체력 동의 철회 |
| else | WALK_HISTORY — 위치 동의 철회 | WALK_HISTORY는 걷기 이력만 지우고 이력 판 + 1, 부부 입력 · 결과 · 비교 묶음은 유지하며 E-8 · 철회 기록 없이 재계산 작업을 넣음 |
| else | NONE — 선택 동의 철회 | NONE은 데이터를 바꾸지 않고 사건 번호 처리 완료만 기록함(E-8 · 재계산 없음) |

## ops-status.spec.ts

원본: `docs/design/sequence/inner/ai-recommend-운영상태확인.puml`

| 분기 | 조건 | 대응 테스트 |
|---|---|---|
| alt | 둘 다 정상 | DB · 재계산 대기열이 모두 정상이면 200 READY와 checks(database · recompute_queue = UP) |
| else | 하나라도 실패 | DB 또는 대기열 연결 하나라도 실패하면 503 NOT_READY(실패한 칸이 DOWN) |

## rag-indexing.spec.ts

원본: `docs/design/sequence/inner/ai-recommend-RAG색인만들기.puml`

| 분기 | 조건 | 대응 테스트 |
|---|---|---|
| loop | sources.yaml 문서마다 | sources.yaml 문서마다 |
| alt | 라이선스 제외 | 공공누리 3 · 4유형 · 미확인 문서는 건너뛰고 요약에 라이선스 제외로 기록함 |
| else | 색인 가능 | 색인 가능(공공누리 0 · 1유형 · AI유형 · 이용허락범위 제한 없음 · 자체 저작물) |
| alt | 지문 · 처리 정책 · 문서 프로필 같음, --full 아님 | 원본 지문 · 처리 정책 · 문서 프로필이 같고 --full이 아니면 이전 세대 청크를 재사용함(로드 ~ 청킹 생략) |
| else | 변경 · 신규 | 변경 · 신규 |
| alt | 추출된 텍스트 없음 | 추출된 텍스트가 없으면(OCR 필요) 색인 실패로 종료 코드 1이고 포인터를 유지함 |
| else | 텍스트 있음 | 텍스트가 있으면 정제 · 가명처리(전화 · 이메일 · 확인자 이름 → 유형 토큰) · 청킹 · 메타데이터를 붙여 청크 목록을 만듦 |
| alt | --dry-run | --dry-run은 변경 판정 요약(바뀐 문서 · 삭제 · 라이선스 제외)만 돌려주고 게시하지 않음 |
| else | 바뀐 문서 · 삭제 없음, 임베딩 설정 같음 | 바뀐 문서 · 삭제가 없고 임베딩 설정이 같으면 요약(no-op)만 돌려주고 게시하지 않으며 문장 작업도 넣지 않음 |
| else | 새 세대 만들기 | 새 세대 만들기 |
| loop | 새로 임베딩할 청크 64개 묶음마다 | 새로 임베딩할 청크를 64개 묶음으로 임베딩 API에 보내고 같은 text_hash 벡터는 재사용함 |
| alt | 성공 | 임베딩 성공 시 벡터 목록을 받아 다음 단계로 감 |
| else | 재시도 뒤에도 실패 | 임베딩이 재시도 뒤에도 실패하면 색인 실패(종료 코드 1)로 일부만 임베딩된 세대는 게시하지 않고 포인터를 유지함 |
| alt | 검증 실패 | 벡터 ID = 청크 ID = BM25 문서 수 · 차원 일치 · 청크 1개 이상 검증이 실패하면 게시를 중단하고 종료 코드 1, 포인터는 이전 세대 유지 |
| else | 통과 | 검증 통과 시 포인터를 임시 파일 → os.replace로 원자적으로 교체하고 보관 3세대를 넘는 옛 세대를 삭제함 |
| opt | 새 세대 게시됨 | 새 세대 게시됨 |
| loop | 조합 키마다 | 바뀐 코스(공통 문서가 바뀌면 전체)의 조합 키마다 문장 만들기 작업을 넣고 JSON 요약에 넣은 작업 수를 담아 종료 코드 0 |

## reason-sentence.spec.ts

원본: `docs/design/sequence/inner/ai-recommend-이유문장만들기.puml`

| 분기 | 조건 | 대응 테스트 |
|---|---|---|
| alt | 게시된 세대 없음 | 게시된 세대 없음 |
| alt | 색인 없음 · 임베딩 실패 | 색인 없음 · 임베딩 실패(근거 찾기 오류) |
| alt | 저장된 AI 문장 있음(코스 재료 · 지시문 판 그대로) | 저장된 AI 문장이 있으면 건너뛰고 덮어쓰지 않으며 ack함 |
| else | 저장된 AI 문장 없음 | 저장된 AI 문장이 없으면 결과 = TEMPLATE(GENERATION_FAILED)로 저장하고 다음 밤 재시도 대상이 됨 |
| else | 세대 있음 | 세대 있음 |
| alt | 임베딩 실패 | 조회문 임베딩이 실패하면 근거 찾기 오류로 끝나 LLM을 부르지 않음 |
| else | 성공 | 임베딩 성공 시 권한(public · internal) · 범위(코스 · 공통 안전 안내) 필터 후 Vector 0.6 + BM25 0.4 융합 Top-K 5 이하를 돌려줌 |
| else | 근거 찾기 끝남(0건 포함) | 근거 찾기 끝남(0건 포함) |
| alt | 같은 입력 지문의 검사 통과 AI 문장이 이미 있음 | 같은 입력 지문(코스 재료 · 지시문 판 · 근거 지문 · 임베딩 설정)의 검사 통과 AI 문장이 있으면 재사용하고 LLM 호출 0회 |
| else | 만들어야 함 | 만들어야 함 |
| alt | 비용 비율 100% 이상(Throttling, NFR-X07) | 이번 달 비용 비율이 100% 이상이면 만들기를 중지하고 결과 = TEMPLATE(COST_LIMIT) |
| else | 근거 0건(④ 기본선: 0건만 판정) | 근거 청크가 0건이면 LLM을 부르지 않고 결과 = TEMPLATE(NO_EVIDENCE) |
| else | 비용 여유 있음 · 근거 있음 | 비용 여유 있음 · 근거 있음 |
| loop | 첫 작성 + 재작성 최대 2번(인용 검증 통과 · 근거 없음 응답 · 재시도 안 하는 오류면 끝, 키당 LLM 호출 상한 5회) | 인용 검증이 계속 실패하면 첫 작성 + 재작성 최대 2번까지만 부르고 키당 LLM 호출은 5회를 넘지 않음 |
| loop | 첫 시도 + 일시 실패 재시도 최대 2번(성공하거나 재시도 안 하는 오류면 끝) | 일시 실패(3초 초과 · 429)는 지수 대기 + 흔들림으로 최대 2번 재시도하고 429는 retry-after를 따름 |
| alt | 차단기 열림 또는 허용 목록 위반 | 차단기 열림 또는 허용 목록 위반은 호출하지 않고 재시도 없이 오류로 끝남 |
| else | 호출 | 호출 |
| alt | 성공 | 성공 |
| alt | 형식 맞음 | JSON 형식 · 문장 0 ~ 1개가 맞으면 문장 · 청크 ID · 인용문 · missing · 사용 토큰 수를 돌려줌 |
| else | 형식 오류 | 형식 오류는 재작성 대상 오류로 돌려주고 재작성 한도 뒤에도 실패면 TEMPLATE(CITATION_FAILED) |
| else | 3초 초과 · 일시 실패 · 429 | 3초 초과 · 일시 실패 · 429면 재시도 가능 오류(대기 시간 포함)를 돌려줌 |
| opt | 호출이 이루어짐(성공 · 실패 포함) | 호출이 이루어지면 사용 토큰 · 비용을 월 사용량 표에 누적함 |
| opt | 이번 달 처음 80% 넘음 | 이번 달 처음 비용 80%를 넘으면 측정 사건 "LLM 비용 80% 도달"을 아웃박스에 적음(NFR-X07) |
| opt | 문장 받음(빈 배열 아님) | 문장 받음 → 인용 검증 |
| opt | 실패 | 검증 실패 사유는 다음 작성(재작성)의 피드백으로 LLM 요청에 실림 |
| alt | 일시 실패 재시도까지 실패 · 차단기 열림 · 허용 목록 위반 | 재시도까지 실패 · 차단기 열림 · 허용 목록 위반이면 TEMPLATE(GENERATION_FAILED 또는 CIRCUIT_OPEN)이며 다음 밤 재시도 대상 |
| else | 근거 없음 응답(sentences 빈 배열) | LLM이 sentences 빈 배열(근거 없음)로 답하면 TEMPLATE(NO_EVIDENCE)이며 버린 응답은 저장하지 않음 |
| else | 재작성 2번까지 인용 검증 · 형식 실패 | 재작성 2번까지 인용 검증 · 형식이 실패하면 TEMPLATE(CITATION_FAILED)이며 버린 문장은 저장하지 않음 |
| else | 인용 검증 통과 | 인용 검증 통과 → 출력 검사 3종 + 길이(UFR-CRSE-030a) |
| alt | 탈락 |  |
| else | 통과 | 검사 통과 시 AI 문장(근거 청크 ID · 인용문 · 출처 · 색인 세대 함께)으로 저장함 |
| opt | 결과가 정해짐(건너뜀이 아님) | 결과가 정해지면 문장 저장과 E-9 아웃박스 적기가 한 트랜잭션이며 E-9에는 근거 · 인용문을 싣지 않음 |
| loop | 조합 키마다 | 밤 작업은 만들기 실패 · 차단기 열림 · 비용 한도 틀 조합만 문장 만들기 작업으로 다시 넣고 넣은 작업 수를 돌려줌 |

## recompute-intake.spec.ts

원본: `docs/design/sequence/inner/ai-recommend-재계산요청받기.puml`

| 분기 | 조건 | 대응 테스트 |
|---|---|---|
| alt | 이미 처리한 사건 | 이미 처리한 사건 번호면 건너뛰고 ack하며 입력 · 작업이 늘지 않음 |
| else | 처음 받은 사건 | 처음 받은 사건이면 입력 저장과 처리한 사건 번호 기록이 한 트랜잭션으로 묶이고 ack함 |
| alt | 사건 종류 = E-1 | 사건 종류 = E-1 |
| alt | 받은 프로필 판 번호 <= 저장된 프로필 판 번호 | 받은 프로필 판 번호가 저장된 번호 이하면 반영하지 않고 재계산 작업도 넣지 않음 |
| else | 받은 동의 판 <= 철회한 동의 판 | 받은 동의 판이 철회한 동의 판 이하면 철회 앞의 옛 E-1로 보고 반영하지 않음(철회 뒤 계산 0건, NFR-C07) |
| else | 더 새 프로필 | 더 새 프로필 |
| loop | 지역마다 | 후보가 있는 지역 수만큼 부부 재계산 작업을 넣고 작업에는 판 번호를 싣지 않음 |
| else | 사건 종류 = E-3 | 사건 종류 = E-3 CourseCandidatesPublished(코스 → 안전 필터 통과 후보) |
| alt | 받은 후보 판 번호 <= 저장된 판 번호 | 받은 후보 판 번호가 저장된 번호 이하면 낡은 후보로 보고 반영하지 않음 |
| else | 더 새 후보 | 더 새 후보 |
| loop | 부부마다 | 그 지역 부부마다 부부 재계산 작업을 1건씩 넣고 후보를 새 판으로 교체함 |
| loop | 새 코스 · 수치 바뀐 코스의 조합 키마다(코스 · 현재 날씨 구간 · 단계 1 ~ 3 · 계절) | 새 코스 · 수치가 바뀐 코스는 현재 날씨 구간 × 단계 1 ~ 3 조합 키마다 문장 만들기 작업을 넣음 |
| else | 사건 종류 = E-4 | 사건 종류 = E-4 WeatherBandChanged(새벽 몰림) |
| opt | 갱신됨 | 기준 시각이 더 새 값이라 갱신됨 |
| loop | 부부마다 | 그 지역 부부마다 부부 재계산 작업을 넣음 |
| loop | 없는 조합 키마다 | 저장 문장이 없는 새 날씨 구간 조합 키만 문장 만들기 작업을 넣고 있는 조합은 다시 쓰므로 넣지 않음(LLM 0회) |
| else | 사건 종류 = E-5 또는 E-6 | 사건 종류 = E-5 OutingFinished 또는 E-6 CourseLiked |
| alt | 부부 입력 없음 | 부부 입력이 없는(동의 전 · 철회) 부부의 E-5는 반영하지 않음(동의 전 계산 0건, NFR-C07) |
| else | 있음 | 부부 입력이 있으면 걷기 이력을 나들이 번호 고유 키로 1회 저장하고 이력 판을 1 올림 |
| opt | 반영됨 | 반영되면 그 부부의 추천 지역 재계산 작업을 넣음(걸은 위치 · 세 가지 질문 답은 받지 않음) |
| opt | 처리 중 오류(DB 끊김 등) | 처리 중 오류가 나면 ack하지 않아 대기열이 다시 전달하고, 재전달돼도 한 번만 반영됨 |
| loop | 부부 · 지역마다 | 202 접수와 넣은 작업 수를 돌려주고 부부 · 지역마다 재계산 작업을 1건씩 넣음 |
## API 명세 대조(규칙 6) - ai-recommend-service-api.yaml

| 엔드포인트 | 응답 | 대응 spec | 비고 |
|---|---|---|---|
| GET /health | 200 HealthResponse | ops-status.spec.ts | 필드 존재 · X-Request-Id 확인 |
| GET /ready | 200 · 503 ReadinessResponse | ops-status.spec.ts | LLM 차단 시에도 200 확인 |
| POST /internal/recompute | 202 · 400 · 401 · 403 | recompute-intake.spec.ts | 응답 스키마 5개 필드 확인 |
| GET /internal/metrics | 200 · 401 · 403 | ops-status.spec.ts | 타입 확인 · 가명 번호 미포함 확인 |
| 사건 E-7 RecommendationComputed | 발행 실림 정보 | couple-ranking.spec.ts | 필수 필드 · input_version 구조 |
| 사건 E-8 RecommendationDeleted | 발행 실림 정보 | couple-result-deletion.spec.ts | pseudonym_id · cause_event_id |
| 사건 E-9 ReasonSentencePublished | 발행 실림 정보 | reason-sentence.spec.ts | TEMPLATE이면 sentence null |

경로 4개(health · ready · recompute · metrics) 모두 대응 테스트 있음. 누락 0건.  

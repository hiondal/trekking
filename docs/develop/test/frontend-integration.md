# 실제 API 연동 체크리스트 (React)

> 실행일 2026-12-11, 데브-프론트(연동). 브라우저 Playwright(Chrome), 부모님 390x844 · 운영자 1280x800  
> 스크립트와 스크린샷: `.temp/fe-int/` (lib.js, f*.js, t*.js, *.png)  
> 모든 호출은 Vite 개발 프록시(`/api/member|course|outing` → 8081 ~ 8083)를 거침. CORS 오류 없음

## 환경 전환
- [x] 실서비스 연결: `MOCK_MODE=false` → `runtime-env.js`의 HOST가 `/api/*`(프록시)로 생성됨
- [x] Prism 복귀: 루트 `.env`의 `MOCK_MODE=true` + `npm run dev` 재시작(`tools/generate-runtime-env.sh`가 4011 ~ 4014로 생성). 코드 변경 없음(미실행, 스크립트 로직 확인만)
- [x] 추가 런타임 값 `CONTROL_STALE_HOURS`(기본 72, `VITE_CONTROL_STALE_HOURS`), 고객센터 번호는 `frontend/.env`의 `VITE_SUPPORT_PHONE`

## 인증 흐름
- [x] 부모님 핀 로그인 `POST /auth/pin-login` 200, 접근 토큰은 메모리, 갱신 토큰은 기기 저장소
- [x] 토큰 만료 401 → `POST /auth/token/refresh` 200 → 원 요청 재시도(동시 401은 갱신 1회)
- [x] 갱신 실패/끊긴 기기: 핀 입력 시 401 → 연결 화면(02)으로(기기 12로 확인)
- [x] 첫 연결 `POST /auth/first-connection` → 동의 → 핀 만들기 `POST /auth/pin` → 메인 (대리가입 신규 부부 2명)
- [x] 운영자 로컬 로그인 `POST /admin/auth/local-login` 200(ops-course, ops-rights)
- [x] 자녀 링크 열쇠 `?k=` + 기기 확인(49) → `POST /child-link/device-verification` 200
- [x] 핀 로그인·핀 만들기 2중 호출 결함 수정(mutation 객체가 deps에 있어 핀 6자리 후 2번 전송됨)

## 흐름별 결과
| 흐름 | 결과 | 근거 |
|------|------|------|
| 대리가입 40 → 42 → 43 → 44 | PASS | registrations 201, verifications/confirm 200, couple-profile 201, start-messages 200 |
| 부모님 연결 02 → 03 → 04 → 05 → 07 (2명) | PASS | first-connection, consents/form, consents, auth/pin 200 |
| 자녀 연결 요청 수락 09 → 10 | PASS | connection-requests/{id}/response 200, visibility-settings 200 |
| 자녀 45 연결 상태 · 46 → 47 응원 | PASS | 재시험(시드 열쇠 6): cheers 201, 47 '응원을 담았어요'. 같은 사람에게 재전송은 409(화면 문구 표시) |
| 메인 07 추천 · 코스 11 · 12 · 13 | PASS | recommendations, saved, courses/{id} 200 |
| 길 정보 받기 15(해시 대조) | PASS | manifest → bundles/courses/{id}/4.json 200, 100% · 다 받았어요 |
| 함께 걷기 시작 11 → 16 → 17 → 18 → 19 → 20 | PASS | outings 201, readiness 200, locations 202 |
| 걷는 중 쉬어가자 · 우리 쉼(21 · 22) · 마치기 26 | PASS | rest-signals 202, finish 200, 상대 휴대폰에 '우리 잠깐 쉬어 가요' 표시 |
| 결과 27 | PASS | 재시험: result 200, 화면 표시(걸은 시간 0분 · 거리 '-'는 시험 위치 점이 적어서) |
| 후기 28 · 사진 29 · 추억 32 | PASS | 재시험(코스 1): reviews/me 201, photos/upload-keys 200, photos 201, memories 200(한 줄 · 쉼 0번 표시) |
| 설문 30 · 마침 31 · 포인트 33 | PASS | survey-answers 201 → 31 표시, points/history 200(사진 등록 · 후기 +5점 확인) |
| 내 정보 34 · 요청 35 · 끊기 37 | PASS | rights-requests 201, devices/{id}/disconnect 200 |
| 운영자 61 · 62 · 63 · 64 | PASS(조회) | recheck-list, control-status, rights-requests 200. 코스 등록(GPX 올리기)은 미실행 |

## 확인 항목
1. 18번 위치 동의서: PASS. `GET /consent-documents/LOCATION`(신규, 부모님 토큰)으로 받음. 동의 판은 19번 `readiness`의 `location_consent_version`에 기록(18에서 `POST /consents` 호출 제거)
2. 통제 정보 오래됨: PASS. 7일 상수 삭제 → `runtime-env.js`의 `CONTROL_STALE_HOURS`(기본 72, 코스 서비스 `control_stale_after_hours`와 같음)
3. 43번 제출 PASS(couple-profile 201), 37번 끊기 PASS, 15번 해시 대조 PASS: 정상 파일 다운로드 완료, 묶음 JSON 한 바이트 변조 시
   '받은 길 정보가 맞지 않아요' 표시 · 이전 받은 정보 유지(.temp/fe-int/15-tamper.png)
4. 오프라인: 위치 PASS(오프라인 중 점 6개 대기 → 복귀 시 `/locations` 202, 대기열 0). 사진 PASS(오프라인 [다 골랐어요] → 대기열 1장 →
   결과 27 이동 → 복귀 시 upload-keys 200 · photos 201, 대기열 0).
   시험 중 발견·수정: 오프라인에서 27 화면 조각을 못 받아 오류 화면 → 29에서 27 · 32 조각을 미리 받음, 27 · 32에 `online` 때 대기 사진 전송 추가
5. 21 · 22 안내 띠 PASS(길 정보 없는 기기로 화면 시험: 둘 다 '이 길 정보를 아직 받지 않았어요'), 35번 `VITE_SUPPORT_PHONE` 비면 '요청 보내기'로 동작 PASS

## 에러 케이스
- [x] 401: 갱신 후 재시도, 실패 시 02 · 06으로
- [x] 네트워크 끊김: 걷기 화면 '전파가 약해요. 받아 둔 내용은 그대로 볼 수 있어요.' 띠
- [x] 403 · 빈 상태: 빈 코스 · 빈 나들이 문구 확인(부부 6 빈 상태는 시험 안 함)

## Mock 상수 제거
- [x] `grep -rnE "MOCK_|SAMPLE_|FAKE_" frontend/src | grep -v "ALLOW:"` 0건
- [ ] Prism 중단 상태 확인: 시험 내내 Prism 미사용(실서비스만)

## 백엔드 결함 · 환경 이슈
- 1차 시험의 결함 1 ~ 5(응원 401, 기록 404, 문자 파일, 시드 번호, 코스 묶음)는 재적재 · 수정 뒤 재시험에서 모두 해소 확인
- 남은 문제: 위치 점이 시험 환경(고정 좌표)에서 적어 결과 27의 걸은 시간 0분 · 거리 '-'(화면은 정상 문구). 기상청 · 두루누비 키 미승인은 Phase 3 별도

## 백엔드 결함 수정 (데브-백(결함수정), 2026-12-11)
| 번호 | 원인 | 수정 | 확인 근거 |
|------|------|------|-----------|
| 1 | 코드 결함 아님. 나들이 작업자를 낱개로 띄우면서 `run_inner_event_consumer`(안쪽 사건 분배)와 `run_schedule_worker`가 빠짐. 걷기 마침 사건(WalkEnded)은 안쪽 사건 분배 작업자가 읽어 기록 행(`outing_record`)을 만드는데 이 작업자가 없어 `INNER_EVENT` 1건이 PENDING으로 남았고, 후기 · 사진 · 추억 API는 기록 행이 없으면 명세대로 404 `OUTING_NOT_FOUND`를 줌(명세에 다른 코드 없음, 결과 조회만 202) | `tools/backing/run_workers.py outing`으로 `run_worker_bundle`(작업자 5개: 위치 · 구독 · 안쪽 사건 · 아웃박스 · 예약)을 띄움. 시험 `test_bundle_runs_every_worker_including_inner_event_dispatch` 추가 | PENDING 1건 → 기동 즉시 SENT, 기록 45 → 68행(밀린 건 처리). 새 나들이 걷기 마침 → ENDED → result 200 → `PUT reviews/me` 201 → `POST photos/upload-keys` 200 → `GET /memories/{id}` 200 |
| 2 | 설정 이름이 `SMS_FAKE_OUTBOX_FILE` → `SMS_LOCAL_OUTBOX_FILE`로 바뀌는 중 옛 이름으로 띄운 프로세스가 파일을 안 씀. 현재 코드 · `member.run.xml`은 새 이름으로 일치 | 실행 프로파일 시험 `member/tests/unit/test_run_profile.py` 추가(설정 SMS 필수 칸 이름이 run.xml에 모두 있고 기록 경로가 `.temp/member/sms-outbox.jsonl`인지 확인) | `run-backend.py`로 member 재기동 → `POST /signup/registrations` 201 → `sms-outbox.jsonl` 78 → 80줄(확인번호 문자 2건) |
| 3 | 시드 결함 아님. 문서의 전화번호 규칙(`0100000NNNN`)이 모호해 부모 7 번호를 `01000000007`로 쓰면 형식 오류 400. 실제 규칙은 부모 n = `0100000` + (2000 + n) | `docs/develop/test-data.md` 1장에 규칙 · 짝 명시 | `POST /auth/first-connection` 부모 7(`01000002007`) + 482915 = 200, 부모 8(`01000002008`) + 482916 = 200, 부모 9 + 759310 = 410 `START_CODE_EXPIRED`(의도) |
| 4 | 시드 코스는 묶음 판 0으로 시작하고, 묶음은 코스 서비스 발행 경로로만 만들어져 코스 31 외에는 없었음 | `course/run_publish_bundles.py` + `publish_bundles()`(시험 2개) 추가, `test-data/load.py`가 적재 뒤 대표 코스 9개(1 · 2 · 3 · 10 · 11 · 20 · 22 · 30 · 31)의 묶음 v1 발행(`--no-bundles`로 생략) | 재적재 뒤 `GET /bundles/manifest.json`에 대표 9개 모두 v1. 코스 1 걷기 시작 `POST /outings` 201 |
| 참고 | 자녀 응원 401(프론트 결함 1)은 회원 수정 · 재기동 뒤 해소 | - | 시드 열쇠 key1로 `POST /child-link/cheers` 201 PENDING |

- 작업자 기동: `python3 tools/backing/run_workers.py outing` (낱개 작업자 · 이전 묶음을 먼저 종료, 로그 `logs/outing-workers.log`, 중지 `--stop`)  
- 통합 시험 중 대기열 경합: outing pytest는 `run_workers.py outing --stop`으로 작업자를 멈춘 뒤 실행하고 끝나면 다시 띄움  
- course 통합 시험은 환경변수(run.xml 값)가 있어야 돎: 없으면 10여 개가 '통합 환경 없음'으로 건너뜀
- 위치 대기열의 `outing_id` 없는 메시지 1건: 이미 `location-queue-dlq`로 이동돼 있음(최대 수신 5회 뒤 사망함). 새 로그에 재전달 오류 0건이라 정리 불필요
- 적재 · 작업자 경합(추가 결함 5): 시드의 위치 삭제 예약(`RETENTION_DELETE`)이 활동 중인 부모 1에게 걸려 있어, 예약 작업자가 돌면 그 사람 점 전부(15개)를 지우고 `load.py` 행 수 검증이 매번 실패했음.
  이 예약은 '그 사람 점 전부 삭제'라 위치 동의를 철회한 부모 16(나들이 130)에게만 걸어야 맞음 → 시드 생성기 수정 + 시험 `test-data/tests/test_seed_jobs.py`.
  작업자 켠 채 `load.py` 2회 연속 '행 수 확인 통과(14개 표)', 20초 뒤에도 location_point 44 유지
- 주의: 작업자를 (재)기동하면 밤 정리가 한 번 돌아 만료일 지난 시드 점(나들이 2)이 지워짐(설계된 동작). 그러므로 순서는 '작업자 기동 → `load.py`'로 함

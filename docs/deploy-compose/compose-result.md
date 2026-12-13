# Compose 배포 결과서

## 배포 환경

- 검증 일시 2026-12-13 18:11 KST, 배포 소스 `9453e1b`.  
- 공개 주소 [쉬엄쉬엄](https://13.124.48.44.nip.io/). AWS `trekking` VM, Ubuntu 26.04, Docker Compose.  
- Python 3.14 서비스 4개와 React 프론트엔드. VM 사양 8 vCPU, 메모리 31 GiB, 디스크 30 GiB.  
- Nginx 게이트웨이에서만 TCP 80·443 공개. 회원·코스·나들이 API는 서비스별 HTTPS 경로로 연결.  
- 마이그레이션 4개와 Moto 초기 설정 1개 종료 코드 0. 상시 컨테이너 15개 `running`, 이 중 상태 검사 8개 `healthy`.  
- 기존 교육관리 컨테이너 9개는 사용자 요청에 따라 중지. 이름 있는 교육관리 볼륨 5개 보존 확인.

## 서비스 상태

| 서비스 | 이미지 | 확인 상태 |  
| --- | --- | --- |  
| 게이트웨이 | `nginx:stable-alpine` | `healthy`, TCP 80·443 공개 |  
| 프론트엔드 | `trekking/frontend:local` | `healthy`, HTTPS 화면 응답 200 |  
| 회원·코스·나들이·AI 추천 | `trekking/{서비스}:local` | 각각 `healthy`, 내부 `/health` 200 |  
| MariaDB | `mariadb:11.4` | `healthy`, 전용 볼륨 사용 |  
| Moto | `motoserver/moto:5.2.7` | `healthy`, 내부 메시지 및 파일 저장을 실습용으로 대신함 |  
| 회원 2·코스 1·나들이 1·AI 추천 3 작업자 | 해당 서비스의 이미지 | 7개 `running` |  
| 마이그레이션 4개·Moto 초기화 | 해당 서비스의 이미지 | 5개 `Exited (0)` |

## 실제 접속 검증

| 항목 | 실측 결과 |  
| --- | --- |  
| 공개 접속 | HTTP `/` 301 → HTTPS, HTTPS `HEAD /` 200, Chrome 보안 연결 확인 |  
| 인증서 | Let's Encrypt YE1, 요청 도메인 일치, 2027-03-13 17:08 KST 만료 |  
| 자동 갱신 | 매주 월요일 03:00 UTC 등록. 시험 인증 서버에서 갱신 성공, Nginx 재읽기 후 HTTPS 200 |  
| 브라우저 설정 | `runtime-env.js` 200, `Cache-Control: no-store`, 동일 HTTPS 주소로 API 3종 호출 |  
| 로그인·화면 | 합성 부모님 PIN 200, 메인과 ‘솔숲 둘레길 1코스’ 화면 표시 및 코스 상세 응답 200 |  
| 로그인 후 조회 | 회원 내 정보 200, 나들이 추억 목록 200 및 카드 5건 반환, 코스 묶음 목록 200 |  
| 접근 제어 | 미로그인 회원·코스·나들이 조회 각 401, 부모님 계정의 코스 운영자 창구 조회 403 |  
| 공개 차단 | 회원·코스·나들이의 상태·문서·내부 경로 21개와 AI 경로 1개가 모두 404 |

- 합성 시드 SQL 1,531행 적재. 14개 표 행 수 대조 통과. 재실행 시 기존 데이터가 있는 DB 4개 건너뜀 확인.  
- 대표 코스 묶음 11개 발행과 내부 사진 58개 적재 확인. 합성 계정은 [테스트 데이터 명세](../develop/test-data.md) 참조.  
- AI 검색 색인 세대 `g-20261213-090600-641659` 게시. 임베딩 88개 생성, 추천 재계산 45개 예약.  
- 첫 시험에서 추억 목록 응답 500 발생. 배포 키 줄바꿈 처리 수정 후 9개 컨테이너에서 기존 키 판독 성공 및 추억 목록 200 확인.  
- 키 설정 반영을 위한 컨테이너 교체 직후 회원 요청에서 일시 502 발생. 게이트웨이 연결 회복 후 전체 재시험 통과.

## 실습 배포 범위

- 추억 목록의 사진 주소 5건은 내부 Moto를 가리킴. 공개 브라우저의 사진 표시와 업로드는 이번 구성에서 지원하지 않음.  
- 실문자(SENS)와 앱 알림(FCM)은 미연동. 운영자 Cognito 인증과 개발용 운영자 계정은 배포에서 비활성화.  
- AI 답변 형식 오류 시 기본 문장 표시 확인. 처음 교착을 겪은 AI 사건 4개는 재시도 후 재계산·실패 대기열 0건 확인.  
- 외부 서비스와 앱 기능별 시험 범위는 [개발 최종 보고서](../develop/test/final-report.md) 참조.

## 운영 명령

VM의 `~/workspace/trekking/deployment/compose`에서 실행. 배포 환경파일의 `COMPOSE_FILE`로 HTTPS 설정 적용.

| 작업 | 명령 |  
| --- | --- |  
| 재배포 | `git pull --ff-only && docker compose up -d --build` |  
| 상태·로그 | `docker compose ps -a` 또는 `docker compose logs -f --tail=100 <서비스>` |  
| 중지 | `docker compose stop` |  
| 다시 시작 | `docker compose up -d` |  
| HTTPS 설정 검사 | `docker compose exec -T gateway nginx -t` |

- MariaDB와 AI 색인은 이름 있는 볼륨으로 유지. Moto 재시작 시 실습 메시지·객체는 다시 준비해야 함.  
- 접속 시험 기록과 코스 상세 스크린샷은 로컬 `.temp/deploy-compose/`에 보관.

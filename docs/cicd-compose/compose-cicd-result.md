# Compose CI/CD 결과서

## 구성

| 항목 | 값 |  
| --- | --- |  
| 워크플로 | [compose-cicd.yaml](../../.github/workflows/compose-cicd.yaml) |  
| 실행 조건 | `main`의 배포 관련 파일 변경 또는 `main`에서 수동 실행 |  
| 배포 대상 | AWS `trekking` VM의 `~/workspace/trekking`, GitHub `production` 환경 |  
| 서비스 주소 | [쉬엄쉬엄](https://13.124.48.44.nip.io/) |  
| 검증 범위 | `TEST_MODE=false`, Python 3.14 서비스 4개 컴파일 및 Node.js 22 프론트엔드 빌드 |  
| 배포 직렬화 | `compose-deploy` 작업 그룹, 동시 배포 차단 및 실행 중인 배포의 자동 취소 방지 |

- GitHub Actions에서 빌드 검증 후 배포 전용 SSH 키와 등록된 호스트 키로 VM에 접속함.  
- VM `main`의 대상 커밋 일치 확인 후 HTTPS Compose 설정 검사, 이미지 빌드, 기동 상태 대기 및 외부 접속 시험 수행.  
- VM에서 실패한 단계의 상세 로그는 `.temp/cicd-deploy.*`에 보관하며 Actions에는 서비스 상태와 확인 경로만 표시함.

## 첫 실행 결과

| 항목 | 값 |  
| --- | --- |  
| 실행 | [GitHub Actions #49092803530](https://github.com/hiondal/trekking/actions/runs/49092803530) |  
| 트리거 | `main` push |  
| 작업 시각 | 2026-12-13 18:28:23 ~ 18:29:27 KST, 64초 |  
| 배포 커밋 | `57591a3a2a415ca7e4ad0ad2a777838f7c648ff0`, VM `HEAD` 일치 |  
| 빌드 검증 | `verify` 성공, 26초 |  
| VM 배포 및 스모크 | `deploy` 성공, 30초 |  
| 실행 시도 | 1회, 재실행 없이 성공 |

- 상시 컨테이너 15개 실행, 상태 검사가 있는 8개 `healthy`. 마이그레이션 4개와 Moto 초기화 모두 종료 코드 `0`.  
- 회원·코스·나들이·AI 추천 DB 4개에서 기존 데이터 확인 후 합성 시드 적재 생략.  
- VM의 Git 설정에서 `x-access-token` 사용 표기 0건 확인.

| 공개 접속 시험 | 결과 |  
| --- | --- |  
| HTTP `/` | `301`, HTTPS로 이동 |  
| HTTPS `/`, `/runtime-env.js` | 각 `200` |  
| `/api/member/me/info`, `/api/outing/points/history` | 토큰 없이 각 `401` |  
| `/api/course/bundles/manifest.json` | `200` |

- 로컬 검증에서 `actionlint 1.7.12`, YAML과 Bash 구문, HTTPS Compose 설정 검사 통과.  
- 깨끗한 체크아웃에서 Python 3.14.5 컴파일과 Node.js 22.24.0 잠금 파일 기반 설치 및 빌드 통과.

## 등록 항목

- GitHub Secrets `VM_SSH_KEY`, `VM_KNOWN_HOSTS`.  
- GitHub Variables `VM_HOST`, `VM_USER`, `VM_APP_DIR`, `PUBLIC_URL`.

## 운영

| 작업 | 방법 |  
| --- | --- |  
| 수동 재배포 | `gh workflow run compose-cicd.yaml --ref main` |  
| 긴급 재배포 | 빌드 검증을 생략하려면 수동 명령에 `-f skip_checks=true` 추가 |  
| 소스 롤백 | `git revert <대상 커밋>` 후 `main`에 푸시하여 되돌린 소스 배포 |  
| 환경파일 갱신 | 수정한 환경파일을 VM에 전송한 뒤 저장소 루트에서 `bash deployment/compose/scripts/deploy.sh` 실행 |  
| 배포 키 교체 | 새 공개키로 SSH 접속 확인, `VM_SSH_KEY` 갱신·시험 후 이전 공개키 등록 해제 |

- Markdown만 바뀐 push는 자동 배포 대상에서 제외함. 이미지에 들어가는 안전 안내 원문도 반영하려면 수동 실행 필요.  
- 배포 전 단위 시험을 추가하려면 단계별 진행 모드에서 `/npd:cicd-compose`의 `TEST_MODE=true` 선택.  
- Moto를 재시작하면 메모리에 둔 실습용 메시지와 파일이 사라짐. 묶음, 사진 및 AI 색인 게시물 상태를 확인해 필요 시 재준비.  
- 기존 실습 배포 범위와 운영 명령은 [Compose 배포 결과서](../deploy-compose/compose-result.md) 참조.

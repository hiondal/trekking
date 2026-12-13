# 쉬엄쉬엄

걷는 힘이 서로 다른 50 ~ 60대 부부가 두 사람에게 편한 길을 고르고, 함께 걷고, 그날을 추억으로 남기는 서비스임.

- 두 분 중 걷는 힘이 약한 쪽에 맞춘 코스 추천과 화장실·쉴 곳 안내  
- 출발 전 길 정보 내려받기, 함께 걷는 동안 위치와 쉼 안내  
- 두 분의 산책 기록과 사진·후기 저장, 자녀 링크로 응원 보내기  
- 운영자 웹에서 코스·쉼터 정보 관리

## 구성

| 구성 | 기술 | 로컬 포트 |
| --- | --- | --- |
| 부모님·자녀·운영자 웹 | React, Vite, TypeScript | 3000 |
| 회원·코스·나들이 | Python 3.14, FastAPI, SQLAlchemy, Alembic | 8081 · 8082 · 8083 |
| AI 추천 | FastAPI, Groq, OpenAI 임베딩, Chroma, BM25 | 8084 |
| 데이터·대기열·파일 | MariaDB 11.4, moto의 SNS·SQS·S3, Docker Compose | 3308 · 5000 |

코스 서비스는 회원 조건과 추천 결과 사본을 모아 화면에 제공함. AI 추천이 응답하지 않아도 규칙 추천을 제공함.  
나들이 서비스는 걷기 시작과 기록을 맡으며, 대기열을 통해 위치 저장과 알림을 처리함.  
자세한 구성은 [개발 계획서](docs/develop/dev-plan.md)에 정리함.

## 로컬에서 실행하기

Python 3.14, uv, Node.js 22.12 이상, Docker Compose 필요. 이미 설정한 로컬 환경에서는 해당 설정을 재사용함.  
최초 설치 시 `cp -n .env.example .env`로 틀을 만든 뒤 데이터베이스·서명·암호화 설정을 채움.  
실행 프로파일은 MariaDB `3308`과 moto `5000`을 사용함. 루트 `.env`의 `MARIADB_PORT`에는 `3308`을 지정함.  
회원 서명 쌍은 `member/.env`의 `MEMBER_TOKEN_PRIVATE_KEY`와 `MEMBER_TOKEN_PUBLIC_KEY`에서 읽음.  
서명 키 쌍과 암호화 키 구성은 [로컬 인증 규약](docs/develop/dev-plan.md#10-3-보안-구성)과  
[환경 변수 예시](.env.example) 참고. 기존 시드와 운영자 계정은 생성 당시의 개발용 키와 쌍을 이룸.

```sh
for service in member course outing; do
  (cd "$service" && uv sync --extra dev) || exit 1
done
(cd ai-recommend && uv sync)
(cd frontend && npm ci)
docker compose up -d --wait mariadb moto
docker compose run --rm moto-init
```

새 데이터베이스에는 네 서비스의 스키마 적용 필요. 실행 프로파일과 같은 설정으로 마이그레이션함.

```sh
python3 - <<'PY'
import os
import subprocess
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / 'tools' / 'backing'))
from run_workers import load_env

for service in ('member', 'course', 'outing', 'ai-recommend'):
    directory = root / service
    subprocess.run(
        [str(directory / '.venv' / 'bin' / 'python'), '-m', 'alembic', 'upgrade', 'head'],
        cwd=directory, env={**os.environ, **load_env(service)}, check=True,
    )
PY
```

```sh
python3 tools/run-backend.py --config-dir . --delay 5
python3 test-data/load.py
for service in member course outing ai-recommend; do
  python3 tools/backing/run_workers.py "$service"
done
python3 tools/run-frontend.py start --background
python3 tools/run-frontend.py status
```

실행 뒤 [부모님 웹](http://localhost:3000)과 [운영자 로그인](http://localhost:3000/admin/60)을 열 수 있음.  
[로컬 시험 계정](docs/develop/test-data.md#1-테스트-계정) 참고. `test-data/load.py` 재실행 시 로컬 시험 데이터가 초기화됨.  
루트의 백엔드 실행 도구가 AI 추천도 `8084`에서 시작함. AI 컨테이너 프로파일 사용 시 로컬 AI 프로세스와 포트가 겹침.

```sh
python3 tools/run-frontend.py stop
for service in member course outing ai-recommend; do
  python3 tools/backing/run_workers.py "$service" --stop
done
python3 tools/run-backend.py --config-dir . --stop
docker compose down
```

## 주요 API

| 서비스 | 메서드와 경로 | 용도 |
| --- | --- | --- |
| 회원 | `POST /auth/pin-login` | 부모님 간편 로그인 |
| 코스 | `GET /courses/recommendations` | 두 분의 조건에 맞는 추천 |
| 나들이 | `POST /outings`, `GET /outings/{outing_id}/result` | 함께 걷기 시작과 결과 조회 |
| AI 추천 | `POST /internal/recompute` | 추천 재계산 요청 |

전체 계약은 [OpenAPI 명세](docs/design/api) 참고.

## 로컬 브라우저 시험

Chrome과 로컬 서비스·작업자가 실행 가능한 환경 필요. 시나리오는 합성 시험 데이터를 사용하므로 시험 전 새로 적재함.  
[브라우저 시험 코드](e2e/tests/scenarios.spec.ts)와 [시험 데이터 설명](docs/develop/test-data.md) 참고.

```sh
(cd e2e && npm ci && npx playwright test)
```

## 검증 결과

- 브라우저 54건 중 완전 통과 10, 부분 확인 39, 미검증 5, 실패 0건임  
- 제품 재시험 2건 통과. 제품 책임자와 서비스 기획자의 최종 검증에서 치명·중대 문제와 회귀 의심 0건임  
- 실제 문자·푸시·지도·기상 특보·119 통화, 화면 꺼짐 상태의 위치·알림은 검증 범위가 제한됨

[최종 검증 보고서](docs/develop/test/final-report.md)에서 판정 기준, 남은 시험과 외부 연동별 상태를 확인할 수 있음.

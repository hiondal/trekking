#!/usr/bin/env bash
# 루트 .env 를 읽어 frontend/public/runtime-env.js 를 만듦(npm run dev · build 앞에서 자동 실행).
# MOCK_MODE=true 이면 모든 서비스 주소를 Prism 모의 서버(회원 4011 · 코스 4012 · 나들이 4013 · AI 4014)로,
# 아니면 개발 프록시 경로(/api/member 등, Vite 가 실서비스 8081 ~ 8083 으로 전달)로 둠.
# 비밀 값(키 · 토큰)은 읽지 않음. VITE_ 로 시작하는 공개 설정만 전달.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="${1:-$PROJECT_ROOT/.env}"
OUTPUT_FILE="$PROJECT_ROOT/frontend/public/runtime-env.js"

if [ ! -f "$ENV_FILE" ]; then
  echo "WARN: .env not found ($ENV_FILE), using defaults"
fi

get_env() {
  local key="$1" default="$2" value=""
  if [ -f "$ENV_FILE" ]; then
    value=$(grep -E "^${key}=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d'=' -f2- | tr -d '\r' || true)
    value="${value%\"}"; value="${value#\"}"
  fi
  echo "${value:-$default}"
}

MOCK_MODE=$(get_env "MOCK_MODE" "false")
APP_ENV=$(get_env "APP_ENV" "development")
API_GROUP=$(get_env "API_GROUP" "")
OPS_AUTH_MODE=$(get_env "VITE_OPS_AUTH_MODE" "local")
CONTROL_STALE_HOURS=$(get_env "VITE_CONTROL_STALE_HOURS" "72")

if [ "$MOCK_MODE" = "true" ]; then
  MEMBER_HOST="http://localhost:$(get_env "PRISM_MEMBER_PORT" "4011")"
  COURSE_HOST="http://localhost:$(get_env "PRISM_COURSE_PORT" "4012")"
  OUTING_HOST="http://localhost:$(get_env "PRISM_OUTING_PORT" "4013")"
  AI_HOST="http://localhost:$(get_env "PRISM_AI_PORT" "4014")"
  CDN_BASE="$COURSE_HOST"
else
  MEMBER_HOST=$(get_env "VITE_API_MEMBER" "/api/member")
  COURSE_HOST=$(get_env "VITE_API_COURSE" "/api/course")
  OUTING_HOST=$(get_env "VITE_API_OUTING" "/api/outing")
  AI_HOST=$(get_env "VITE_API_AI" "")
  CDN_BASE=$(get_env "VITE_CDN_BASE" "/api/course")
fi

mkdir -p "$(dirname "$OUTPUT_FILE")"
cat > "$OUTPUT_FILE" <<EOT
// 자동 생성 파일(tools/generate-runtime-env.sh). 직접 고치지 않음.
window.__runtime_config__ = {
  APP_ENV: "${APP_ENV}",
  API_GROUP: "${API_GROUP}",
  MOCK_MODE: ${MOCK_MODE},
  MEMBER_HOST: "${MEMBER_HOST}",
  COURSE_HOST: "${COURSE_HOST}",
  OUTING_HOST: "${OUTING_HOST}",
  AI_HOST: "${AI_HOST}",
  CDN_BASE: "${CDN_BASE}",
  OPS_AUTH_MODE: "${OPS_AUTH_MODE}",
  CONTROL_STALE_HOURS: ${CONTROL_STALE_HOURS}
};
EOT

echo "OK: $OUTPUT_FILE generated (MOCK_MODE=$MOCK_MODE)"

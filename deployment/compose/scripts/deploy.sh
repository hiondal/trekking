#!/usr/bin/env bash
# GitHub Actions와 VM 수동 배포에서 공통으로 실행.
set -euo pipefail
umask 077

cd "$(dirname "$0")/.."
compose_dir=$PWD
app_dir=$(git rev-parse --show-toplevel)
export COMPOSE_FILE=docker-compose.yml:compose.https.yml
wait_timeout=${WAIT_TIMEOUT:-300}
[[ "$wait_timeout" =~ ^[1-9][0-9]*$ ]]

mkdir -p "$app_dir/.temp"
logs=$(mktemp -d "$app_dir/.temp/cicd-deploy.XXXXXX")
fixtures=$logs/fixtures
mkdir "$fixtures"

cleanup() {
  local result=$?
  find "$fixtures" -depth -delete
  if (( result == 0 )); then
    find "$logs" -depth -delete
  else
    printf '배포 실패. VM에서 확인할 로그 경로 %s\n' "$logs" >&2
    docker compose ps -a --format '{{.Service}} {{.State}} {{.Health}} {{.ExitCode}}' 2>"$logs/status.log" || true
  fi
}
trap cleanup EXIT

printf 'Compose HTTPS 설정 확인\n'
docker compose config -q >"$logs/config.log" 2>&1
printf '이미지 빌드와 서비스 기동 확인\n'
docker compose up -d --build --wait --wait-timeout "$wait_timeout" >"$logs/up.log" 2>&1

for service in member-migrate course-migrate outing-migrate ai-recommend-migrate moto-init; do
  container=$(docker compose ps -aq "$service")
  [[ -n "$container" ]]
  state=$(docker inspect --format '{{.State.Status}} {{.State.ExitCode}}' "$container")
  printf '%s %s\n' "$service" "$state"
  [[ "$state" == 'exited 0' ]]
done
docker compose exec -T gateway nginx -t >"$logs/nginx.log" 2>&1

printf '시험 데이터 확인과 빈 DB 적재\n'
docker run --rm --network none --user "$(id -u):$(id -g)" \
  --volume "$app_dir:/workspace:ro" --volume "$fixtures:/fixtures" \
  --entrypoint python trekking/member:local /workspace/test-data/tools/make_seeds.py \
  --member-env /workspace/deployment/compose/env/member.env \
  --outing-env /workspace/deployment/compose/env/outing.env --seed-dir /fixtures \
  >"$logs/fixtures-generate.log" 2>&1
python3 "$app_dir/test-data/load.py" --if-empty --seed-dir "$fixtures" \
  --compose-file "$compose_dir/docker-compose.yml" --compose-env-file "$compose_dir/.env" \
  --no-photos --no-bundles >"$logs/fixtures-load.log" 2>&1
grep -E '^(적재 완료|건너뜀\(데이터 있음\)|행 수 확인 통과)' "$logs/fixtures-load.log"

if grep -q '^적재 완료:' "$logs/fixtures-load.log"; then
  docker compose run --rm -T --no-deps demo-photos >"$logs/fixtures-photos.log" 2>&1
fi
if grep -q '^적재 완료: 02-course.sql$' "$logs/fixtures-load.log"; then
  bundle_ids=$(PYTHONPATH="$app_dir/test-data:$app_dir/test-data/tools" python3 -c \
    'from load import BUNDLE_COURSES; from seedgen.common import course_id; print(*map(course_id, BUNDLE_COURSES))')
  read -r -a courses <<< "$bundle_ids"
  docker compose exec -T course python run_publish_bundles.py "${courses[@]}" >"$logs/fixtures-bundles.log" 2>&1
fi

docker compose ps --format '{{.Service}} {{.State}} {{.Health}}'
printf '배포 완료 %s\n' "$(git rev-parse HEAD)"

#!/usr/bin/env bash
# 쉬엄쉬엄 홍보 사이트 다시 올리기: 묶기(build-site.sh) → Netlify에 올리기
# 사용: bash tools/site/deploy.sh            실제 주소에 반영
#       bash tools/site/deploy.sh --draft    미리보기 주소에만 올림(실제 주소는 그대로)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/tools/site/site.env"

if command -v netlify >/dev/null 2>&1; then NL=(netlify); else NL=(npm exec --yes --package=netlify-cli -- netlify); fi

bash "$ROOT/tools/site/build-site.sh"

MODE=(--prod)
[[ "${1:-}" == "--draft" ]] && MODE=()

"${NL[@]}" deploy --dir "$ROOT/.temp/site" --no-build ${MODE[@]+"${MODE[@]}"} \
  --site "$NETLIFY_SITE_ID" --message "deploy.sh $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"

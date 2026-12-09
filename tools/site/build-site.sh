#!/usr/bin/env bash
# 같이걷길 홍보 사이트 묶기: 랜딩페이지(/)와 프로토타입 v2(/prototype/)를 한 폴더로 모음
# 사용: bash tools/site/build-site.sh  → .temp/site 생성 후 Netlify에 올림
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
UIUX="$ROOT/docs/plan/design/uiux"
OUT="$ROOT/.temp/site"

rm -rf "$OUT" && mkdir -p "$OUT/prototype"
rsync -a --exclude '*.md' --exclude '.DS_Store' "$UIUX/landing/"      "$OUT/"
rsync -a --exclude '*.md' --exclude '.DS_Store' "$UIUX/prototype-v2/" "$OUT/prototype/"
cp "$ROOT/tools/site/_headers" "$OUT/_headers"
cp "$ROOT/tools/site/404.html" "$OUT/404.html"

# 공개 키만 넣었는지 확인 (비밀 키가 섞이면 멈춤)
if grep -v "^ *//" "$OUT/config.js" | grep -qiE "service_role|sb_secret_"; then
  echo "config.js에 비밀 키가 들어 있어 멈춤. 공개 키(publishable/anon)만 넣어 주세요" >&2; exit 1
fi
echo "ok: $OUT ($(find "$OUT" -type f | wc -l | tr -d ' ') files, $(du -sh "$OUT" | cut -f1))"

#!/bin/sh
# API 시험 전체 실행: 시드 재적재 -> 스크립트 순차 실행 -> 마지막에 시드 복구
# 사용: sh test/api/run_all.sh   (MariaDB · moto · 4개 서비스 · 작업자 기동 상태 필요)
cd "$(dirname "$0")/../.." || exit 1
PY=member/.venv/bin/python
rm -f test/api/.results.json
for s in t1_member_signup t2_member_rest t3_course t4_outing t5_ai t6_security; do
  python3 test-data/load.py > .temp/api-load.log 2>&1 || { echo "적재 실패"; exit 2; }
  echo "=== $s ==="
  $PY test/api/$s.py > .temp/api-$s.log 2>&1
  grep -c '^\[PASS\]' .temp/api-$s.log | sed 's/^/  PASS /'
  grep -c '^\[FAIL\]' .temp/api-$s.log | sed 's/^/  FAIL /'
done
python3 test-data/load.py > .temp/api-load.log 2>&1 && echo "시드 복구 완료"

#!/bin/bash
# 서비스별 DB 4개 + 서비스별 계정 생성 (DB 볼륨이 비어 있을 때 1회 실행)
# - 표(테이블)는 만들지 않음: 각 서비스가 Alembic으로 {svc}_migrator 계정을 써서 만듦(develop Phase 2)
# - 계정 3종(dev-plan 10-2): {svc}_app(런타임 DML) · {svc}_migrator(DDL, Alembic 전용) · outing_location(위치 칸 전용)
# - 로컬 전용 스크립트. 비밀번호는 compose 환경변수로 받음(작은따옴표 사용 금지)
# 이 스크립트는 권한이 없으면 entrypoint가 source로 실행하므로 set -u · exit를 쓰지 않음
set -eo pipefail

CLIENT=$(command -v mariadb || command -v mysql)
ROOT_PW="${MARIADB_ROOT_PASSWORD}"
APP_PW="${APP_DB_PASSWORD}"
MIGRATION_PW="${MIGRATION_DB_PASSWORD}"
LOCATION_PW="${LOCATION_DB_PASSWORD}"

# 서비스명:DB명 (docs/design/database/*.md)
SERVICES="member:member_db course:course_db outing:outing_db ai_recommend:ai_recommend_db"

for entry in $SERVICES; do
  svc="${entry%%:*}"
  db="${entry##*:}"
  "$CLIENT" -uroot -p"$ROOT_PW" <<SQL
CREATE DATABASE IF NOT EXISTS \`${db}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- 런타임 계정: 자기 DB의 데이터 읽기·쓰기만(DDL 불가)
CREATE USER IF NOT EXISTS '${svc}_app'@'%' IDENTIFIED BY '${APP_PW}';
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON \`${db}\`.* TO '${svc}_app'@'%';

-- 마이그레이션 계정: 자기 DB의 DDL(Alembic). 표 단위 권한 나눔(GRANT)을 마이그레이션에서 하도록 GRANT OPTION 포함
CREATE USER IF NOT EXISTS '${svc}_migrator'@'%' IDENTIFIED BY '${MIGRATION_PW}';
GRANT ALL PRIVILEGES ON \`${db}\`.* TO '${svc}_migrator'@'%' WITH GRANT OPTION;
SQL
done

# 위치 저장 칸 전용 계정(outing_db.location_point). 표가 아직 없으므로 권한은 outing 마이그레이션이
# outing_migrator(GRANT OPTION)로 location_point에만 부여함(outing.md 7절)
"$CLIENT" -uroot -p"$ROOT_PW" <<SQL
CREATE USER IF NOT EXISTS 'outing_location'@'%' IDENTIFIED BY '${LOCATION_PW}';
FLUSH PRIVILEGES;
SQL

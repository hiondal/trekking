-- 서비스별 데이터베이스 (이벤트 스토밍 결과: 회원 · 코스 · 나들이 서비스 3개)
-- 컨테이너를 처음 만들 때(데이터 볼륨이 비어 있을 때) 한 번만 실행됨
CREATE DATABASE IF NOT EXISTS member_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS course_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS outing_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

GRANT ALL PRIVILEGES ON member_db.* TO 'trekking'@'%';
GRANT ALL PRIVILEGES ON course_db.* TO 'trekking'@'%';
GRANT ALL PRIVILEGES ON outing_db.* TO 'trekking'@'%';
FLUSH PRIVILEGES;

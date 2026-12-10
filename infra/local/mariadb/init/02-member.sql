-- 회원 테이블 (간단 버전) + 샘플 데이터
-- 샘플 인물·전화번호는 모두 지어낸 값임
USE member_db;

CREATE TABLE IF NOT EXISTS member (
  member_id     BIGINT       NOT NULL AUTO_INCREMENT COMMENT '회원 번호',
  name          VARCHAR(50)  NOT NULL                COMMENT '이름',
  nickname      VARCHAR(30)  NOT NULL                COMMENT '앱에서 부르는 이름',
  phone         VARCHAR(20)  NOT NULL                COMMENT '휴대폰 번호(로그인 열쇠)',
  birth_year    SMALLINT     NULL                    COMMENT '태어난 해',
  gender        CHAR(1)      NULL                    COMMENT 'M/F',
  walk_level    VARCHAR(10)  NOT NULL DEFAULT 'NORMAL' COMMENT '걷는 힘: WEAK/NORMAL/STRONG',
  partner_id    BIGINT       NULL                    COMMENT '함께 걷는 배우자 회원 번호',
  status        VARCHAR(10)  NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE/WITHDRAWN',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (member_id),
  UNIQUE KEY uk_member_phone (phone),
  KEY idx_member_partner (partner_id),
  CONSTRAINT fk_member_partner FOREIGN KEY (partner_id) REFERENCES member (member_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='회원';

INSERT INTO member (member_id, name, nickname, phone, birth_year, gender, walk_level) VALUES
  (1, '김철수', '산돌이',   '010-0000-0001', 1964, 'M', 'STRONG'),
  (2, '이영희', '꽃길',     '010-0000-0002', 1966, 'F', 'WEAK'),
  (3, '박민호', '느린걸음', '010-0000-0003', 1961, 'M', 'WEAK'),
  (4, '최순자', '바람',     '010-0000-0004', 1963, 'F', 'NORMAL'),
  (5, '정대현', '둘레길',   '010-0000-0005', 1968, 'M', 'NORMAL'),
  (6, '한미경', '햇살',     '010-0000-0006', 1969, 'F', 'NORMAL'),
  (7, '오상철', '새내기',   '010-0000-0007', 1959, 'M', 'NORMAL');

-- 부부 연결 (7번은 아직 배우자 미가입)
UPDATE member SET partner_id = 2 WHERE member_id = 1;
UPDATE member SET partner_id = 1 WHERE member_id = 2;
UPDATE member SET partner_id = 4 WHERE member_id = 3;
UPDATE member SET partner_id = 3 WHERE member_id = 4;
UPDATE member SET partner_id = 6 WHERE member_id = 5;
UPDATE member SET partner_id = 5 WHERE member_id = 6;

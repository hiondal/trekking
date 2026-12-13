#!/usr/bin/env python3
"""4개 서비스 시드 SQL을 만듦(test-data/seed/*.sql).

실행: member/.venv/bin/python test-data/tools/make_seeds.py   (앱의 칸 암호 · 해시 함수를 쓰므로 member 가상환경 필요)
- 전화번호 · 이름 · 체력 · 좌표는 앱과 같은 암호 · 해시로 만든 값만 저장(원문은 SQL에 없음)
- 자녀 링크 열쇠 원문은 .temp/test-data/child-link-keys.txt(git 제외)에 따로 저장
- 배포 시 --member-env, --outing-env, --seed-dir로 별도 키와 출력 디렉터리 지정
- 시각은 모두 적재 시점 기준 상대 식이라 언제 적재해도 '방금 만든 데이터'처럼 보임
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from seedgen import ai_seed, course_seed, member_seed, outing_seed   # noqa: E402
from seedgen.common import write_private  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="네 서비스의 테스트 SQL 생성")
    parser.add_argument("--member-env", type=Path, default=ROOT / "member" / ".env", help="회원 암호·해시·서명 환경파일")
    parser.add_argument("--outing-env", type=Path, default=ROOT / ".env", help="나들이 위치 암호 환경파일")
    parser.add_argument("--seed-dir", type=Path, help="시드 SQL 디렉터리 (기본: test-data/seed)")
    parser.add_argument("--link-key-out", type=Path, help="자녀 링크 열쇠 파일 (기본: 지정한 시드 디렉터리 또는 .temp/test-data)")
    args = parser.parse_args()

    out = args.seed_dir or ROOT / "test-data" / "seed"
    link_key_out = args.link_key_out or (args.seed_dir or ROOT / ".temp" / "test-data") / "child-link-keys.txt"
    outing, walk = outing_seed.build(env_file=args.outing_env)
    member = member_seed.build(link_key_out, env_file=args.member_env)
    course = course_seed.build()
    ai = ai_seed.build(walk)
    for name, sql in (("01-member.sql", member), ("02-course.sql", course), ("03-outing.sql", outing), ("04-ai-recommend.sql", ai)):
        write_private(out / name, sql.text())
        total = sum(sql.counts.values())
        print(f"{name}: {total}행 / 표 {len(sql.counts)}개")
        for t, n in sql.counts.items():
            print(f"    {t}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""4개 서비스 시드 SQL을 만듦(test-data/seed/*.sql).

실행: member/.venv/bin/python test-data/tools/make_seeds.py   (앱의 칸 암호 · 해시 함수를 쓰므로 member 가상환경 필요)
- 전화번호 · 이름 · 체력 · 좌표는 앱과 같은 암호 · 해시로 만든 값만 저장(원문은 SQL에 없음)
- 자녀 링크 열쇠 원문은 .temp/test-data/child-link-keys.txt(git 제외)에 따로 저장
- 시각은 모두 적재 시점 기준 상대 식이라 언제 적재해도 '방금 만든 데이터'처럼 보임
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from seedgen import ai_seed, course_seed, member_seed, outing_seed   # noqa: E402


def main() -> int:
    out = ROOT / "test-data" / "seed"
    out.mkdir(parents=True, exist_ok=True)
    member = member_seed.build(ROOT / ".temp" / "test-data" / "child-link-keys.txt")
    course = course_seed.build()
    outing, walk = outing_seed.build()
    ai = ai_seed.build(walk)
    for name, sql in (("01-member.sql", member), ("02-course.sql", course), ("03-outing.sql", outing), ("04-ai-recommend.sql", ai)):
        (out / name).write_text(sql.text(), encoding="utf-8")
        total = sum(sql.counts.values())
        print(f"{name}: {total}행 / 표 {len(sql.counts)}개")
        for t, n in sql.counts.items():
            print(f"    {t}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

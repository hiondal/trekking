#!/usr/bin/env python3
"""테스트 데이터 적재(로컬 MariaDB 컨테이너 안 `mariadb` 클라이언트 실행, 비밀번호는 컨테이너 환경변수 사용).

로컬 초기화:   python3 test-data/load.py [--service member|course|outing|ai-recommend]
배포(첫 배포): python3 test-data/load.py --if-empty --seed-dir <시드 디렉터리> --compose-file deployment/compose/docker-compose.yml
선택 단계:     --no-photos(moto 사진 올리기 생략) · --rag-index(마법사 RAG 문서로 색인, 외부 임베딩 호출 비용 있음)

- 시드 파일은 `-- db:` · `-- check-table:` 헤더를 가짐. 파일 하나를 단일 트랜잭션으로 실행하고 실패하면 변경 없이 롤백함
- 각 시드가 해당 DB의 시험 데이터를 먼저 지우므로(마이그레이션이 채운 설정 표는 유지) 시험이 남긴 행도 함께 정리됨
- 자녀 링크 열쇠 원문 · 시드 재생성: member/.venv/bin/python test-data/tools/make_seeds.py
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "test-data" / "seed"
CLIENT = 'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" mariadb -uroot --default-character-set=utf8mb4 '
# 적재 직후 기대 행 수(명세 3장과 같은 값). 키: (DB, 표)
EXPECTED = {
    ("member_db", "person"): 18, ("member_db", "couple"): 8, ("member_db", "child"): 7, ("member_db", "rights_request"): 45,
    ("course_db", "course"): 18, ("course_db", "shelter"): 120, ("course_db", "control_source"): 34,
    ("outing_db", "outing"): 48, ("outing_db", "outing_record"): 45, ("outing_db", "point_entry"): 168, ("outing_db", "location_point"): 44,
    ("ai_recommend_db", "couple_input"): 6, ("ai_recommend_db", "course_candidate"): 15, ("ai_recommend_db", "ranked_course"): 7,
}
MOTO = os.environ.get("TEST_DATA_MOTO_URL", "http://127.0.0.1:5000")
IMAGES = ROOT / "docs" / "plan" / "design" / "uiux" / "prototype-v2" / "images"


def header(path: pathlib.Path, key: str) -> str:
    m = re.search(rf"^-- {key}:\s*(\S+)", path.read_text(encoding="utf-8"), re.M)
    if not m:
        sys.exit(f"{path.name}: '-- {key}:' 헤더 없음")
    return m.group(1)


def client(base, db, args, sql=None):
    cmd = base + ["sh", "-c", CLIENT + args, "_", db]
    if sql is None:
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return subprocess.run(cmd, cwd=ROOT, input=sql, capture_output=True)


def load_file(base, f: pathlib.Path) -> bool:
    db = header(f, "db")
    m = re.search(r"^-- truncate:\s*(.+?)(\s{2,}\(|$)", f.read_text(encoding="utf-8"), re.M)
    if m:   # 추가 전용 표(DELETE 금지 트리거)는 트랜잭션 앞에서 비움. 이 표들의 INSERT는 파일 안에서 트랜잭션으로 실행됨
        r = client(base, db, '-e "' + "; ".join(f"TRUNCATE TABLE {t}" for t in m.group(1).split()) + '" "$1"', None)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-800:])
            return False
    body = b"START TRANSACTION;\n" + f.read_bytes() + b"\nCOMMIT;\n"
    r = client(base, db, '"$1"', body)
    if r.returncode != 0:
        sys.stderr.write(r.stderr.decode("utf-8", "replace")[-1500:])
        return False
    return True


def count(base, db, table) -> int:
    r = client(base, db, f'-N -e "SELECT COUNT(*) FROM {table}" "$1"')
    if r.returncode != 0:
        sys.exit(f"{db}.{table} 조회 실패 (백킹서비스 기동 · 마이그레이션 후 재시도)\n{r.stderr}")
    return int(r.stdout.strip())


def put(key: str, data: bytes, bucket: str) -> bool:
    req = urllib.request.Request(f"{MOTO}/{bucket}/{key}", data=data, method="PUT", headers={"Content-Type": "image/jpeg"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except urllib.error.HTTPError as e:
        return e.code == 403   # 사진 버킷은 같은 키를 덮어쓰지 못함(이미 올라가 있음) -> 성공으로 봄
    except (urllib.error.URLError, OSError):
        return False


def upload_photos() -> int:
    """moto 사진 버킷에 프로토타입 그림을 올림(코스 표지 · 쉼터 사진 · 나들이 사진). moto가 꺼져 있으면 건너뜀."""
    sys.path.insert(0, str(ROOT / "test-data" / "tools"))
    from seedgen.common import course_id, outing_id
    from seedgen.world import COURSES
    pic = {"pine": "course-pine.jpg", "valley": "course-valley.jpg", "lake": "course-lake.jpg", "ridge": "course-ridge.jpg"}
    data = {n: (IMAGES / n).read_bytes() for n in set(pic.values()) | {"rest-bench.jpg", "restroom.jpg", "couple-walk.jpg", "memory-hands.jpg"}
            if (IMAGES / n).exists()}
    done = fail = 0
    items = []
    for cno, c in COURSES.items():
        if c["photos"] and pic[c["photos"][0]] in data:
            items.append((f"course/{course_id(cno)}/cover.jpg", data[pic[c["photos"][0]]]))
    if "rest-bench.jpg" in data:
        items += [(f"course/{course_id(1)}/shelter-{i}.jpg", data["rest-bench.jpg" if i == 2 else "restroom.jpg"]) for i in (1, 2, 5)]
    if "couple-walk.jpg" in data:
        prefix = os.environ.get("TEST_DATA_OUTING_PHOTO_PREFIX", "")
        items += [(f"{prefix}{outing_id(i)}/ph_{i:03d}.jpg", data["couple-walk.jpg" if i % 2 else "memory-hands.jpg"])
                  for i in range(1, 43)]
    for key, blob in items:
        if put(key, blob, "trekking-photo"):
            done += 1
        else:
            fail += 1
    print(f"사진 올리기: {done}건 완료 · {fail}건 실패" + (" (moto 꺼짐 또는 버킷 없음: docker compose run --rm moto-init)" if fail else ""))
    return fail


# 시험용 대표 코스(지역마다 1개 이상, 프론트 · QA가 걷기 시작을 시험하는 코스): 북부 1 · 2 · 3, 동부 10 · 11, 남부 20 · 22,
# 경기 북부 30 · 31, 경기 남부 40, 인천 · 경기 서부 50
BUNDLE_COURSES = (1, 2, 3, 10, 11, 20, 22, 30, 31, 40, 50)


def publish_bundles() -> None:
    """대표 코스의 길 정보 묶음을 코스 서비스의 운영과 같은 발행 경로로 만듦(시드는 묶음 판 0에서 시작하므로)."""
    sys.path.insert(0, str(ROOT / "tools" / "backing"))
    sys.path.insert(0, str(ROOT / "test-data" / "tools"))
    import os
    from run_workers import load_env
    from seedgen.common import course_id
    ids = [course_id(n) for n in BUNDLE_COURSES]
    r = subprocess.run([str(ROOT / "course" / ".venv" / "bin" / "python"), "run_publish_bundles.py", *ids],
                       cwd=ROOT / "course", env={**os.environ, **load_env("course")}, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    if r.returncode != 0:
        sys.exit(f"묶음 발행 실패 (moto · 코스 설정 확인)\n{r.stderr[-800:]}")
    print(f"길 정보 묶음 발행: 대표 코스 {len(ids)}개")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--service", help="파일명에 포함된 이름만 적재(member · course · outing · ai-recommend)")
    ap.add_argument("--if-empty", action="store_true", help="check-table에 데이터가 있으면 건너뜀 (배포용)")
    ap.add_argument("--compose-file", help="compose 파일 경로 (기본: 루트 docker-compose.yml)")
    ap.add_argument("--compose-env-file", type=pathlib.Path, help="compose 보간 환경파일 경로")
    ap.add_argument("--db-service", default="mariadb", help="DB compose 서비스명")
    ap.add_argument("--seed-dir", type=pathlib.Path, default=SEED_DIR, help="시드 SQL 디렉터리 (기본: test-data/seed)")
    ap.add_argument("--no-photos", action="store_true", help="moto에 사진 올리기 생략")
    ap.add_argument("--no-bundles", action="store_true", help="대표 코스 길 정보 묶음 발행 생략(코스 서비스 · moto 없이 적재할 때)")
    ap.add_argument("--rag-index", action="store_true", help="적재 뒤 AI RAG 색인(ai-recommend/run_rag_index.py) 실행")
    ap.add_argument("--no-verify", action="store_true", help="적재 뒤 기대 행 수 확인 생략")
    args = ap.parse_args()
    base = ["docker", "compose"]
    if args.compose_file:
        base += ["-f", str(pathlib.Path(args.compose_file).resolve())]
    if args.compose_env_file:
        base += ["--env-file", str(args.compose_env_file.resolve())]
    base += ["exec", "-T", args.db_service]
    seed_files = sorted(args.seed_dir.glob("*.sql"))
    if not seed_files:
        ap.error(f"시드 SQL 파일 없음: {args.seed_dir}")
    loaded: set[str] = set()
    for f in seed_files:
        if args.service and args.service not in f.name:
            continue
        db, table = header(f, "db"), header(f, "check-table")
        if args.if_empty and count(base, db, table) > 0:
            print(f"건너뜀(데이터 있음): {f.name}")
            continue
        if not load_file(base, f):
            sys.exit(f"적재 실패: {f.name} (변경 없이 롤백됨)")
        loaded.add(db)
        print(f"적재 완료: {f.name}")
    if loaded and not args.no_verify:
        bad = [(k, count(base, *k), v) for k, v in EXPECTED.items() if k[0] in loaded and count(base, *k) != v]
        for (db, t), got, want in bad:
            print(f"행 수 불일치: {db}.{t} = {got} (기대 {want})")
        if bad:
            sys.exit(1)
        print(f"행 수 확인 통과({sum(1 for k in EXPECTED if k[0] in loaded)}개 표)")
    if "course_db" in loaded and not args.no_bundles:
        publish_bundles()
    if loaded and not args.no_photos and "outing_db" in loaded:
        upload_photos()
    if args.rag_index and "ai_recommend_db" in loaded:
        py = ROOT / "ai-recommend" / ".venv" / "bin" / "python"
        sys.exit(subprocess.run([str(py), "run_rag_index.py"], cwd=ROOT / "ai-recommend").returncode)

"""시드 생성 공통 도우미: SQL 값 만들기 · 고정 ID 규칙 · 상대 시각 식. 모든 시각은 적재 시점 기준 상대값."""
from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path


def read_env(path: Path) -> dict[str, str]:
    """환경파일의 값을 현재 프로세스 환경에 섞지 않고 읽음."""
    from dotenv import dotenv_values

    with path.open(encoding="utf-8") as stream:
        return {key: value for key, value in dotenv_values(stream=stream, interpolate=False).items() if value is not None}


def write_private(path: Path, text: str) -> None:
    """비밀 출력은 권한 0600인 파일에 쓴 뒤 원자적으로 교체함."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class Raw(str):
    """따옴표 없이 SQL에 그대로 넣을 식."""


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, Raw):
        return str(v)
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return repr(v) if isinstance(v, float) else str(v)
    if isinstance(v, (bytes, bytearray)):
        return "X'" + bytes(v).hex() + "'"
    s = str(v).replace("\\", "\\\\").replace("'", "''")
    return "'" + s + "'"


def ago(seconds: int = 0, *, minutes: int = 0, hours: int = 0, days: int = 0, prec: int = 6) -> Raw:
    """지금보다 과거(음수면 미래) 시각 식(UTC)."""
    total = seconds + minutes * 60 + hours * 3600 + days * 86400
    op = "-" if total >= 0 else "+"
    return Raw(f"(UTC_TIMESTAMP({prec}) {op} INTERVAL {abs(total)} SECOND)")


def kst_date(days_ago: int = 0, months_ago: int = 0) -> Raw:
    """한국 날짜(UTC+9) 기준 오늘에서 과거로 이동한 날짜 식."""
    expr = "DATE(UTC_TIMESTAMP() + INTERVAL 9 HOUR)"
    if months_ago:
        expr = f"DATE_SUB({expr}, INTERVAL {months_ago} MONTH)"
    if days_ago:
        expr = f"DATE_SUB({expr}, INTERVAL {days_ago} DAY)" if days_ago > 0 else f"DATE_ADD({expr}, INTERVAL {-days_ago} DAY)"
    return Raw(expr)


def uid(kind: str, n: int) -> str:
    return f"{kind}0000000-0000-4000-8000-{n:012d}"


def couple_id(n: int) -> str: return uid("c", n)
def person_id(n: int) -> str: return uid("a", n)
def child_id(n: int) -> str: return uid("d", n)
def device_id(n: int) -> str: return uid("9", n)
def course_id(n: int) -> str: return uid("b", n)
def outing_id(n: int) -> str: return uid("f", n)
def shelter_id(course_no: int, seq: int) -> str: return uid("e", course_no * 1_000_000 + seq)
def pseudonym(couple_no: int) -> str: return f"ps_c{couple_no:023x}"
def uuid_of(label: str) -> str:
    """라벨에서 항상 같은 UUID를 만듦(알림 · 기록 번호용)."""
    import uuid
    return str(uuid.uuid5(uuid.UUID("11111111-2222-4333-8444-555555555555"), label))


class Sql:
    """한 시드 파일 본문을 쌓음."""

    def __init__(self, db: str, check_table: str, title: str):
        self.lines = [f"-- db: {db}", f"-- check-table: {check_table}",
                      f"-- {title}", "-- 자동 생성 파일(test-data/tools/make_seeds.py). 직접 고치지 말고 생성기를 고친 뒤 다시 만듦.",
                      "SET NAMES utf8mb4;", ""]
        self.counts: dict[str, int] = {}

    def raw(self, text: str) -> None:
        self.lines.append(text)

    def clear(self, tables: list[str]) -> None:
        self.lines.append("-- 초기화: 외래 키 검사를 끄고 지운 뒤 다시 켬(트랜잭션 안 DELETE)")
        self.lines.append("SET FOREIGN_KEY_CHECKS = 0;")
        for t in tables:
            self.lines.append(f"DELETE FROM `{t}`;")
        self.lines.append("SET FOREIGN_KEY_CHECKS = 1;")
        self.lines.append("")

    def insert(self, table: str, cols: list[str], rows: list[list], comment: str | None = None) -> None:
        if not rows:
            return
        if comment:
            self.lines.append(f"-- {comment}")
        col_sql = ", ".join(f"`{c}`" for c in cols)
        for i in range(0, len(rows), 40):
            chunk = rows[i:i + 40]
            body = ",\n  ".join("(" + ", ".join(lit(v) for v in r) + ")" for r in chunk)
            self.lines.append(f"INSERT INTO `{table}` ({col_sql}) VALUES\n  {body};")
        self.counts[table] = self.counts.get(table, 0) + len(rows)
        self.lines.append("")

    def text(self) -> str:
        return "\n".join(self.lines).rstrip() + "\n"


def encode_polyline(points: list[tuple[float, float]]) -> str:
    """course/app/domain/polyline.py와 같은 인코딩(소수 5자리)."""
    def enc(value: int) -> str:
        shifted = ~(value << 1) if value < 0 else value << 1
        out = []
        while shifted >= 0x20:
            out.append(chr((0x20 | (shifted & 0x1F)) + 63))
            shifted >>= 5
        out.append(chr(shifted + 63))
        return "".join(out)
    res, pl, pg = [], 0, 0
    for lat, lng in points:
        a, b = round(lat * 100000), round(lng * 100000)
        res += [enc(a - pl), enc(b - pg)]
        pl, pg = a, b
    return "".join(res)


def route_points(lat: float, lng: float, n: int = 12, heading: float = 0.6) -> list[tuple[float, float]]:
    """시작점에서 완만하게 굽는 가상 길 점 목록."""
    pts = []
    for i in range(n):
        t = i / (n - 1)
        pts.append((round(lat + 0.0042 * t + 0.0004 * math.sin(i * 1.3), 6),
                    round(lng + 0.0058 * t * heading + 0.0005 * math.cos(i * 0.9), 6)))
    return pts

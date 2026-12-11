"""시드 예약 작업 시험: 작업자가 켜진 채 적재해도 행 수 기대값이 깨지지 않아야 함.

위치 삭제 예약(RETENTION_DELETE)은 '그 사람 점 전부 삭제'라 동의를 철회한 사람(부모 16)에게만 걸려야 함.
활동 중인 부모 1에게 걸려 있으면 예약 작업자가 돌 때 점 15개가 지워져 적재 검증(location_point 44)이 매번 실패함.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))

from seedgen import outing_seed  # noqa: E402
from seedgen.common import outing_id, person_id  # noqa: E402


def _retention_rows() -> list[str]:
    sql, _walk = outing_seed.build()
    return [line for line in sql.text().splitlines() if "RETENTION_DELETE" in line]


def test_retention_delete_job_targets_only_a_person_who_withdrew_location_consent():
    rows = _retention_rows()
    assert rows, "RETENTION_DELETE 예약 시드가 있어야 함"
    for row in rows:
        assert person_id(16) in row and outing_id(130) in row
        assert person_id(1) not in row

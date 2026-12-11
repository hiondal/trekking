"""로컬 운영자 시드 계정 읽기 어댑터."""
import json
from pathlib import Path

from app.application.models.auth import OperatorAccount
from app.application.ports import OperatorDirectoryPort


class SeedFileOperatorDirectory(OperatorDirectoryPort):
    """OperatorDirectoryPort를 시드 JSON 파일로 구현함(로컬 로그인 전용). 출입 번호는 해시만 들어 있음."""

    def __init__(self, path: str):
        self._path = Path(path)

    def find(self, operator_id: str) -> OperatorAccount | None:
        """운영자 번호로 계정을 찾음. 파일 형식이 틀리면 ValueError."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            for item in data["operators"]:
                if item["operator_id"] == operator_id:
                    return OperatorAccount(operator_id=item["operator_id"], access_code_hash=item["access_code_hash"],
                                           roles=list(item["roles"]))
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            raise ValueError("운영자 시드 파일 형식이 올바르지 않음") from error
        return None

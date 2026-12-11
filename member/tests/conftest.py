"""공용 시험 설정: 통합 시험용 환경변수를 실행 프로파일(member.run.xml)에서 읽음(비밀은 .env가 공급)."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_XML = ROOT / ".run" / "member.run.xml"


def load_profile_env() -> None:
    """실행 프로파일의 env를 아직 없는 환경변수로만 채움. 시험이 쓰는 위치 파일 경로는 임시 폴더로 바꿈."""
    text = RUN_XML.read_text(encoding="utf-8")
    for name, value in re.findall(r'<env name="([^"]+)" value="([^"]*)"', text):
        os.environ.setdefault(name, value.replace("$PROJECT_DIR$", str(ROOT.parent)))
    os.environ["SMS_LOCAL_OUTBOX_FILE"] = str(ROOT.parent / ".temp" / "member" / "pytest-sms.jsonl")
    os.environ["SECRET_HASH_COST"] = "12"  # 시험은 느린 해시 비용을 낮춰 속도를 확보
    os.environ["OPERATOR_SEED_FILE"] = str(ROOT / "seed" / "operators.json")


os.chdir(ROOT)  # .env · seed 상대 경로 기준
load_profile_env()

"""실행 프로파일(member.run.xml) 시험: 로컬 문자 대체 기록 파일이 설정 이름대로 지정돼 있는지 확인.

설정 이름을 바꿨는데 프로파일이 옛 이름을 쓰면 재기동한 서비스가 확인번호 문자를 기록하지 않음(프론트 실연동 결함 2).
"""
import json
import re
from pathlib import Path

from app.infrastructure.settings import Settings
from app.infrastructure.sms_provider_gateway import FakeSmsGateway

RUN_XML = Path(__file__).resolve().parents[2] / ".run" / "member.run.xml"


def _profile_env() -> dict[str, str]:
    text = RUN_XML.read_text(encoding="utf-8")
    return dict(re.findall(r'<env name="([^"]+)" value="([^"]*)"', text))


def test_profile_defines_every_sms_setting_by_its_settings_name():
    """Settings의 SMS_* 필수 칸 이름이 프로파일 env에 모두 있음(이름 불일치 방지)."""
    env = _profile_env()
    required = [f"SMS_{name.removeprefix('sms_').upper()}"
                for name, field in Settings.model_fields.items()
                if name.startswith("sms_") and field.is_required()]
    assert "SMS_LOCAL_OUTBOX_FILE" in required
    assert [name for name in required if name not in env] == []


def test_profile_outbox_path_is_the_developer_readable_file():
    """로컬 대체 문자는 .temp/member/sms-outbox.jsonl에 적힘(대리가입 시험이 이 파일에서 확인번호를 읽음)."""
    value = _profile_env()["SMS_LOCAL_OUTBOX_FILE"]
    assert value == "$PROJECT_DIR$/.temp/member/sms-outbox.jsonl"


def test_local_gateway_appends_line_to_profile_file(tmp_path):
    """가짜 발송기는 설정 경로에 한 줄씩 추가(폴더가 없으면 만듦)."""
    path = tmp_path / "새 폴더" / "sms-outbox.jsonl"
    gateway = FakeSmsGateway(str(path))
    assert gateway.send("01000000000", "확인번호는 123456예요.").success
    assert gateway.send("01000000001", "두 번째").success
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [line["to"] for line in lines] == ["01000000000", "01000000001"]

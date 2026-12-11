"""요청 불리언은 JSON true/false만 받음(명세 type: boolean). 'yes' · 'no' 같은 문자열은 400이 되도록 거절."""
import pytest
from pydantic import ValidationError

from app.application.models.api import ConnectionResponseRequest, VisibilitySettingUpdateRequest


@pytest.mark.parametrize("value", ["no", "yes", "true", 1, 0])
def test_boolean_fields_reject_strings_and_numbers(value):
    with pytest.raises(ValidationError):
        ConnectionResponseRequest(accept=value)
    with pytest.raises(ValidationError):
        VisibilitySettingUpdateRequest(child_id="11111111-1111-1111-1111-111111111111", item="LOCATION", enabled=value)


def test_boolean_fields_accept_real_booleans():
    assert ConnectionResponseRequest(accept=False).accept is False

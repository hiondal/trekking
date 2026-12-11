"""문자 발송 어댑터 시험: SENS 서명 · 재시도 · 차단기와 가짜 발송 파일 기록."""
import base64
import hashlib
import hmac
import json

import httpx

from app.infrastructure.sms_provider_gateway import FakeSmsGateway, SmsProviderGateway


def _gateway(handler, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    args = dict(base_url="https://sens.test", service_id="svc", access_key="ak", secret_key="sk",
                sender_number="0200000000", lms_subject="제목", timeout_seconds=1, retry_attempts=2,
                breaker_failure_threshold=2, breaker_open_seconds=60, client=client)
    args.update(kw)
    return SmsProviderGateway(**args)


def test_sens_request_is_signed_and_short_text_is_sms():
    """요청에 서명 머리가 붙고 짧은 문구는 SMS 유형으로 감."""
    seen = {}

    def handler(request: httpx.Request):
        seen["headers"], seen["body"] = request.headers, json.loads(request.content)
        return httpx.Response(202, json={})

    assert _gateway(handler).send("01011112222", "안녕").success
    ts = seen["headers"]["x-ncp-apigw-timestamp"]
    expected = base64.b64encode(hmac.new(b"sk", f"POST /sms/v2/services/svc/messages\n{ts}\nak".encode(),
                                         hashlib.sha256).digest()).decode()
    assert seen["headers"]["x-ncp-apigw-signature-v2"] == expected
    assert seen["headers"]["x-ncp-iam-access-key"] == "ak"
    assert seen["body"]["type"] == "SMS" and seen["body"]["messages"] == [{"to": "01011112222"}]


def test_long_text_becomes_lms_with_subject():
    """90바이트를 넘으면 LMS 유형과 제목을 붙임."""
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(202)

    _gateway(handler).send("01011112222", "가" * 60)
    assert seen["body"]["type"] == "LMS" and seen["body"]["subject"] == "제목"


def test_retry_then_success():
    """첫 시도가 5xx여도 재시도로 성공하면 성공을 반환함."""
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500 if len(calls) == 1 else 202)

    assert _gateway(handler).send("01011112222", "a").success
    assert len(calls) == 2


def test_breaker_opens_after_threshold_and_skips_calls():
    """연속 실패가 한도에 닿으면 차단기가 열려 바깥 호출 없이 실패를 반환함."""
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503)

    gateway = _gateway(handler)
    assert not gateway.send("01011112222", "a").success
    assert not gateway.send("01011112222", "a").success
    before = len(calls)
    result = gateway.send("01011112222", "a")
    assert result.failure_reason == "BREAKER_OPEN" and len(calls) == before


def test_network_error_is_reported_without_exception():
    """연결 오류도 예외 없이 실패 결과로 반환함."""
    def handler(request):
        raise httpx.ConnectError("down")

    assert not _gateway(handler).send("01011112222", "a").success


def test_fake_gateway_appends_jsonl(tmp_path):
    """가짜 발송은 보낸 문자를 줄 단위 JSON으로 파일에 남김."""
    path = tmp_path / "out" / "sms.jsonl"
    gateway = FakeSmsGateway(str(path))
    assert gateway.send("01011112222", "첫째").success and gateway.send("01033334444", "둘째").success
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [x["text"] for x in lines] == ["첫째", "둘째"]

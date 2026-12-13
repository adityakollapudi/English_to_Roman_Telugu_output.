"""API client against the shared fixtures (same cases as the Chrome extension)."""
import json
from pathlib import Path

import httpx
import pytest

from teluguconnect_desktop.api import ApiClient, ApiError

FIXTURES = Path(__file__).resolve().parents[2] / "shared" / "test-data" / "api-fixtures"
URL = "http://127.0.0.1:8000"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def client_for(f: dict, calls: list | None = None) -> ApiClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(request)
        body = f["raw_body"] if "raw_body" in f else json.dumps(f["body"], ensure_ascii=False)
        headers = {"Content-Type": "application/json", **f.get("headers", {})}
        return httpx.Response(f["status"], content=body.encode("utf-8"), headers=headers)
    return ApiClient(URL, transport=httpx.MockTransport(handler))


def test_all_fixtures_present():
    assert len(list(FIXTURES.glob("*.json"))) >= 15


def test_valid_both():
    t = client_for(fixture("translate_200_both")).translate("Where are you going?")
    assert t.telugu == "ఎక్కడికి వెళుతున్నావు?" and t.roman_telugu == "Ekkadiki velutunnavu?"


def test_roman_only_accepted_only_when_requested():
    f = fixture("translate_200_roman_only")
    assert client_for(f).translate("Thank you", output_format="roman").roman_telugu == "Dhanyavaadaalu"
    with pytest.raises(ApiError) as e:
        client_for(f).translate("Thank you", output_format="both")
    assert e.value.failure.kind == "invalid_response"


def test_multiline_emoji_untouched():
    assert client_for(fixture("translate_200_multiline_emoji")).translate("x").telugu == "హాయ్!\nగొప్ప పని!! 🎉"


@pytest.mark.parametrize("name,kind,retryable,text", [
    ("error_422_validation", "validation", False, "Text must not be empty"),
    ("error_413_too_large", "too_large", False, "Message too long"),
    ("error_429_rate_limited", "rate_limited", True, "Wait 10 s"),
    ("error_503_engine_unavailable", "unavailable", True, "starting or unavailable"),
    ("error_503_busy", "unavailable", True, "starting or unavailable"),
    ("error_401_unauthorized", "unauthorized", False, "Access key missing or wrong"),
    ("error_500_internal", "server", True, "went wrong"),
    ("invalid_502_html_proxy", "network", True, "Can't reach"),
    ("invalid_200_malformed_json", "invalid_response", True, "invalid response"),
    ("invalid_200_missing_fields", "invalid_response", True, "invalid response"),
    ("invalid_200_wrong_types", "invalid_response", True, "invalid response"),
    ("invalid_200_empty_body", "invalid_response", True, "invalid response"),
])
def test_failures(name, kind, retryable, text):
    with pytest.raises(ApiError) as e:
        client_for(fixture(name)).translate("Hi")
    f = e.value.failure
    assert (f.kind, f.retryable) == (kind, retryable)
    assert text.lower() in f.message.lower()


def test_rate_limit_carries_retry_after():
    with pytest.raises(ApiError) as e:
        client_for(fixture("error_429_rate_limited")).translate("Hi")
    assert e.value.failure.retry_after_seconds == 10


def test_network_error_and_timeout():
    def refuse(_):
        raise httpx.ConnectError("refused")
    with pytest.raises(ApiError) as e:
        ApiClient(URL, transport=httpx.MockTransport(refuse)).translate("Hi")
    assert e.value.failure.kind == "network" and e.value.failure.retryable

    def slow(_):
        raise httpx.ReadTimeout("slow")
    with pytest.raises(ApiError) as e:
        ApiClient(URL, transport=httpx.MockTransport(slow)).translate("Hi")
    assert e.value.failure.kind == "timeout"


def test_no_automatic_retry_and_request_shape():
    calls: list[httpx.Request] = []
    with pytest.raises(ApiError):
        client_for(fixture("error_500_internal"), calls).translate("Hi", tone="formal")
    assert len(calls) == 1
    req = calls[0]
    assert req.method == "POST" and str(req.url) == f"{URL}/api/v1/translate"
    assert json.loads(req.content) == {"text": "Hi", "target_language": "te", "output_format": "both", "tone": "formal"}
    assert req.headers["user-agent"].startswith("TeluguConnect-Windows/")


def test_health_rejects_non_teluguconnect_server():
    with pytest.raises(ApiError) as e:
        client_for({"status": 200, "body": {"hello": "world"}}).health()
    assert "not a TeluguConnect server" in e.value.failure.message


# ------------------------------------------------------------ access key (Phase 8)
def _capture(calls):
    def handler(request):
        calls.append(request)
        f = fixture("translate_200_both")
        return httpx.Response(200, content=json.dumps(f["body"]).encode(), headers={"Content-Type": "application/json"})
    return httpx.MockTransport(handler)


def test_access_key_sent_as_bearer_on_every_call():
    calls = []
    c = ApiClient(URL, access_key=" tc_abcdefgh12345678 ", transport=_capture(calls))
    c.translate("Hi")
    assert calls[0].headers["authorization"] == "Bearer tc_abcdefgh12345678"


def test_no_authorization_header_without_key():
    calls = []
    ApiClient(URL, transport=_capture(calls)).translate("Hi")
    assert "authorization" not in calls[0].headers


def test_malformed_key_refused_without_request():
    calls = []
    with pytest.raises(ApiError) as e:
        ApiClient(URL, access_key="bad key\r\nX-Evil: 1", transport=_capture(calls)).translate("Hi")
    assert e.value.failure.kind == "unauthorized" and calls == []

"""Against the real backend. Opt-in: set RUN_LIVE=1 (backend on 127.0.0.1:8000)."""
import os

import pytest

from teluguconnect_desktop.api import ApiClient, ApiError

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 with the backend running")
URL = os.environ.get("TELUGUCONNECT_URL", "http://127.0.0.1:8000")


@pytest.fixture
def client():
    c = ApiClient(URL)
    yield c
    c.close()


def test_health_and_settings(client):
    assert client.health()["status"] == "ok"
    assert client.server_settings()["limits"]["max_text_length"] > 0


def test_casual_and_formal(client):
    casual = client.translate("Where are you going?", tone="casual")
    formal = client.translate("Where are you going?", tone="formal")
    assert casual.telugu and casual.roman_telugu and "మీరు" not in casual.telugu
    assert casual.telugu != formal.telugu


def test_server_validation_message(client):
    with pytest.raises(ApiError) as e:
        client.translate("   ")
    assert e.value.failure.kind == "validation" and not e.value.failure.retryable

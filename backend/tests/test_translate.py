import logging

import pytest

URL = "/api/v1/translate"


def test_translate_both_casual(client):
    r = client.post(URL, json={"text": "Where are you going?", "tone": "casual"})
    assert r.status_code == 200
    assert r.json() == {
        "original": "Where are you going?",
        "telugu": "నువ్వు ఎక్కడికి వెళ్తున్నావు?",
        "roman_telugu": "Nuvvu ekkadiki veltunnavu?",
        "tone": "casual",
        "output_format": "both",
        "engine": {"translation": "mock", "transliteration": "mock"},
    }


def test_translate_formal(client):
    r = client.post(URL, json={"text": "Where are you going?", "tone": "formal"})
    assert r.json()["telugu"] == "మీరు ఎక్కడికి వెళ్తున్నారు?"


@pytest.mark.parametrize(
    "fmt,has_te,has_roman", [("telugu", True, False), ("roman", False, True), ("both", True, True)]
)
def test_output_formats(client, fmt, has_te, has_roman):
    body = client.post(URL, json={"text": "How are you?", "output_format": fmt}).json()
    assert (body["telugu"] is not None) == has_te
    assert (body["roman_telugu"] is not None) == has_roman


def test_whitespace_and_case_are_normalised(client):
    r = client.post(URL, json={"text": "   where   ARE you going?  "})
    assert r.status_code == 200
    assert r.json()["original"] == "where ARE you going?"


@pytest.mark.parametrize("text", ["", "    ", "\n\t", "?!...", "​"])
def test_empty_or_meaningless_input_rejected(client, text):
    r = client.post(URL, json={"text": text})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_too_long_text_rejected(client):
    r = client.post(URL, json={"text": "a" * 2001})
    assert r.status_code == 422


def test_body_size_limit(client):
    r = client.post(URL, content=b'{"text": "' + b"a" * 20000 + b'"}',
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "request_too_large"


@pytest.mark.parametrize(
    "payload",
    [
        {"text": "Hello", "target_language": "hi"},
        {"text": "Hello", "tone": "rude"},
        {"text": "Hello", "output_format": "pdf"},
        {"text": "Hello", "unexpected": 1},
        {"text": 123},
        {},
    ],
)
def test_invalid_fields(client, payload):
    assert client.post(URL, json=payload).status_code == 422


def test_malformed_json(client):
    r = client.post(URL, content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_mock_unknown_text_is_honest(client):
    r = client.post(URL, json={"text": "The meeting is at 5 pm tomorrow."})
    assert r.status_code == 501
    assert r.json()["error"]["code"] == "mock_no_match"


def test_validation_error_does_not_echo_text(client):
    secret = "x" * 2001
    r = client.post(URL, json={"text": secret})
    assert secret not in r.text


def test_message_text_not_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    client.post(URL, json={"text": "Where are you going?"})
    client.post(URL, json={"text": "Private unknown sentence 42"})
    assert "Where are you going" not in caplog.text
    assert "Private unknown sentence" not in caplog.text
    assert "path=/api/v1/translate" in caplog.text

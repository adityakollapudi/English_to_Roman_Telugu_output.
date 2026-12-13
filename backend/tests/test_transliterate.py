URL = "/api/v1/transliterate"


def test_transliterate(client):
    r = client.post(URL, json={"text": "నువ్వు ఎక్కడికి వెళ్తున్నావు?"})
    assert r.status_code == 200
    assert r.json() == {
        "original": "నువ్వు ఎక్కడికి వెళ్తున్నావు?",
        "roman_telugu": "Nuvvu ekkadiki veltunnavu?",
        "engine": {"translation": None, "transliteration": "mock"},
    }


def test_requires_telugu_script(client):
    r = client.post(URL, json={"text": "hello"})
    assert r.status_code == 422


def test_empty_rejected(client):
    assert client.post(URL, json={"text": " "}).status_code == 422


def test_unknown_telugu_with_mock(client):
    r = client.post(URL, json={"text": "రేపు కలుద్దాం"})
    assert r.status_code == 501

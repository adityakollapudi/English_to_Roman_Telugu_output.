def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["engines"]["translation"] == {"name": "mock", "ready": True}
    assert "x-request-id" in r.headers


def test_settings(client):
    r = client.get("/api/v1/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["supported_target_languages"] == ["te"]
    assert body["features"]["history"] is False
    assert "where are you going?" in body["mock_examples"]


def test_openapi_available_in_dev(client):
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200


def test_cors_allows_configured_origin(client):
    r = client.options(
        "/api/v1/translate",
        headers={"Origin": "http://localhost:8000", "Access-Control-Request-Method": "POST"},
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:8000"


def test_cors_rejects_unknown_origin(client):
    r = client.options(
        "/api/v1/translate",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in r.headers

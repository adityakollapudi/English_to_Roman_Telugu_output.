"""Phase 8: access keys, rate limit, busy guard, security headers, production checks."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import check_production, create_app
from app.security import RateLimiter, hash_key, parse_key_hashes

KEY = "tc_test-key-123"
OTHER = "tc_other-key-456"
BODY = {"text": "Where are you going?"}


def make_client(**overrides) -> TestClient:
    s = Settings(translation_engine="mock", transliteration_engine="mock", **overrides)
    return TestClient(create_app(s))


# ------------------------------------------------------------------ access keys
def test_open_server_needs_no_key(client):
    assert client.post("/api/v1/translate", json=BODY).status_code == 200
    assert client.get("/health").json()["auth_required"] is False


def test_access_key_required_when_configured():
    with make_client(access_key_hashes=f"{hash_key(KEY)},{hash_key(OTHER)}") as c:
        assert c.get("/health").status_code == 200  # health stays open: clients learn auth is needed
        assert c.get("/health").json()["auth_required"] is True
        for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": KEY}, {"Authorization": "Basic x"}):
            r = c.post("/api/v1/translate", json=BODY, headers=headers)
            assert r.status_code == 401
            assert r.json() == {"error": {"code": "unauthorized", "message": "Missing or invalid access key."}}
            assert r.headers["www-authenticate"] == "Bearer"
        assert c.get("/api/v1/settings").status_code == 401  # lets clients verify the key on "Test & save"
        for key in (KEY, OTHER):
            h = {"Authorization": f"Bearer {key}"}
            assert c.post("/api/v1/translate", json=BODY, headers=h).status_code == 200
            assert c.get("/api/v1/settings", headers=h).status_code == 200


def test_cors_preflight_and_errors_readable_by_browsers():
    with make_client(access_key_hashes=hash_key(KEY)) as c:
        origin = {"Origin": "http://localhost:8000"}
        pre = c.options("/api/v1/translate", headers={**origin, "Access-Control-Request-Method": "POST",
                                                      "Access-Control-Request-Headers": "authorization,content-type"})
        assert pre.status_code == 200
        r = c.post("/api/v1/translate", json=BODY, headers=origin)
        assert r.status_code == 401 and r.headers["access-control-allow-origin"] == "http://localhost:8000"


def test_bad_hash_config_is_rejected():
    with pytest.raises(ValueError):
        parse_key_hashes("not-a-hash")
    assert parse_key_hashes(f" {hash_key(KEY).upper()} ,") == [hash_key(KEY)]


# ------------------------------------------------------------------- rate limit
def test_rate_limiter_window():
    now = [1000.0]
    rl = RateLimiter(3, clock=lambda: now[0])
    assert [rl.check("a") for _ in range(3)] == [0, 0, 0]
    assert rl.check("a") == 60          # full: wait for the oldest hit to leave the window
    assert rl.check("b") == 0           # other callers unaffected
    now[0] += 30
    assert rl.check("a") == 30
    now[0] += 30.5
    assert rl.check("a") == 0


def test_rate_limit_returns_429_with_retry_after():
    with make_client(rate_limit_per_minute=2) as c:
        assert [c.post("/api/v1/translate", json=BODY).status_code for _ in range(2)] == [200, 200]
        r = c.post("/api/v1/translate", json=BODY)
        assert r.status_code == 429
        assert r.json()["error"]["code"] == "rate_limited"
        assert 1 <= int(r.headers["retry-after"]) <= 60
        assert c.get("/api/v1/settings").status_code == 200  # only model endpoints are limited
        assert c.get("/health").status_code == 200


def test_rate_limit_is_per_key_when_keys_are_on():
    with make_client(access_key_hashes=f"{hash_key(KEY)},{hash_key(OTHER)}", rate_limit_per_minute=1) as c:
        a, b = ({"Authorization": f"Bearer {k}"} for k in (KEY, OTHER))
        assert c.post("/api/v1/translate", json=BODY, headers=a).status_code == 200
        assert c.post("/api/v1/translate", json=BODY, headers=a).status_code == 429
        assert c.post("/api/v1/translate", json=BODY, headers=b).status_code == 200


# --------------------------------------------------------------------- busy guard
def test_busy_guard_answers_503_instead_of_queueing(monkeypatch):
    with make_client(max_pending_translations=1, rate_limit_per_minute=0) as c:
        pipeline = c.app.state.pipeline
        real = pipeline.translate
        started, release = threading.Event(), threading.Event()

        def slow(*args):
            started.set()
            release.wait(5)
            return real(*args)

        monkeypatch.setattr(pipeline, "translate", slow)
        first = {}
        t = threading.Thread(target=lambda: first.setdefault("r", c.post("/api/v1/translate", json=BODY)))
        t.start()
        assert started.wait(5)
        r = c.post("/api/v1/translate", json=BODY)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "busy" and r.headers["retry-after"] == "5"
        release.set()
        t.join(5)
        assert first["r"].status_code == 200
        assert c.post("/api/v1/translate", json=BODY).status_code == 200  # slot freed again


def test_busy_slot_freed_after_errors():
    with make_client(max_pending_translations=1) as c:
        for _ in range(3):
            assert c.post("/api/v1/translate", json={"text": ""}).status_code == 422
        assert c.post("/api/v1/translate", json=BODY).status_code == 200


# ------------------------------------------------------------------ headers
def test_security_headers(client):
    for r in (client.get("/health"), client.post("/api/v1/translate", json=BODY),
              client.post("/api/v1/translate", json={"text": ""})):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["cache-control"] == "no-store"
        assert "default-src 'none'" in r.headers["content-security-policy"]
        assert "strict-transport-security" not in r.headers  # development
    assert "content-security-policy" not in client.get("/docs").headers  # Swagger UI needs scripts


def test_hsts_in_production():
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    from app.security import SecurityMiddleware

    inner = Starlette(routes=[Route("/health", lambda r: JSONResponse({}))])
    app = SecurityMiddleware(inner, key_hashes=[], rate_limit_per_minute=0, max_pending=0, production=True)
    with TestClient(app) as c:
        assert c.get("/health").headers["strict-transport-security"] == "max-age=31536000"


# ------------------------------------------------------------- production checks
def _prod(**kw) -> Settings:
    base = dict(app_env="production", translation_engine="indictrans2", transliteration_engine="indicxlit",
                cors_origins="https://example.com")
    return Settings(**{**base, **kw})


def test_production_refuses_unsafe_settings():
    for bad in (dict(cors_origins="*"), dict(cors_origin_regex=".*"), dict(translation_engine="mock"),
                dict(log_level="DEBUG")):
        with pytest.raises(RuntimeError):
            check_production(_prod(**bad), [])
    check_production(_prod(), [hash_key(KEY)])  # fine


def test_production_hides_api_docs():
    app = create_app(_prod(access_key_hashes=hash_key(KEY)))  # models load only when serving starts
    paths = {getattr(r, "path", "") for r in app.routes}
    assert not paths & {"/openapi.json", "/docs", "/redoc"}
    assert "/api/v1/translate" in paths


def test_production_warns_when_open(caplog):
    check_production(_prod(), [])
    assert "ACCESS_KEY_HASHES" in caplog.text


def test_keys_and_ips_never_logged(caplog):
    with make_client(access_key_hashes=hash_key(KEY), rate_limit_per_minute=1) as c:
        c.post("/api/v1/translate", json=BODY, headers={"Authorization": f"Bearer {KEY}"})
        c.post("/api/v1/translate", json=BODY, headers={"Authorization": f"Bearer {KEY}"})
        c.post("/api/v1/translate", json=BODY, headers={"Authorization": "Bearer nope"})
    assert KEY not in caplog.text and hash_key(KEY) not in caplog.text and "testclient" not in caplog.text
    assert BODY["text"] not in caplog.text


def test_pending_counter_threads_do_not_leak():
    # Many quick requests in parallel: every slot is returned.
    with make_client(max_pending_translations=4, rate_limit_per_minute=0) as c:
        codes = []
        threads = [threading.Thread(target=lambda: codes.append(c.post("/api/v1/translate", json=BODY).status_code))
                   for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        assert set(codes) <= {200, 503} and 200 in codes
        time.sleep(0.05)
        assert c.post("/api/v1/translate", json=BODY).status_code == 200

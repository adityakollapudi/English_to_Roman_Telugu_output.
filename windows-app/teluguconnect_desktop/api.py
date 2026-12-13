"""HTTP client for the TeluguConnect backend.

Same behaviour as the Chrome extension (shared/test-data/api-fixtures/README.md):
  * 15 s timeout, no automatic retries
  * a response is accepted only if it is usable for the requested output format
  * every failure becomes a Failure with a user-facing message
Blocking: call it from a worker thread (see worker.py), never from the UI thread.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from . import __version__

DEFAULT_TIMEOUT = 15.0
FailureKind = Literal[
    "validation", "unauthorized", "too_large", "rate_limited", "unavailable", "server", "invalid_response", "timeout", "network",
]


@dataclass(frozen=True)
class Failure:
    kind: FailureKind
    message: str
    retryable: bool
    retry_after_seconds: int | None = None


@dataclass(frozen=True)
class Translation:
    original: str
    telugu: str | None
    roman_telugu: str | None
    tone: str


class ApiError(Exception):
    def __init__(self, failure: Failure):
        super().__init__(failure.message)
        self.failure = failure


def _fail(kind: FailureKind, message: str, retryable: bool, after: int | None = None) -> ApiError:
    return ApiError(Failure(kind, message, retryable, after))


_KEY_RE = re.compile(r"[A-Za-z0-9._~+/=-]{8,200}")
UNAUTHORIZED_MESSAGE = "Access key missing or wrong. Check Settings."


def valid_access_key(key: str) -> bool:
    """Access keys are plain tokens; spaces or line breaks are refused before anything is sent."""
    return bool(_KEY_RE.fullmatch(key))


class ApiClient:
    def __init__(self, base_url: str, *, access_key: str | None = None, timeout: float = DEFAULT_TIMEOUT,
                 transport: httpx.BaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        headers = {"User-Agent": f"TeluguConnect-Windows/{__version__}"}
        key = (access_key or "").strip()
        self._bad_key = bool(key) and not valid_access_key(key)
        if key and not self._bad_key:
            headers["Authorization"] = f"Bearer {key}"
        self._client = httpx.Client(
            timeout=timeout,
            transport=transport,
            headers=headers,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    # ------------------------------------------------------------------ core
    def _request(self, method: str, path: str, *, json_body: dict | None = None, timeout: float | None = None) -> Any:
        if self._bad_key:
            raise _fail("unauthorized", UNAUTHORIZED_MESSAGE, False)
        kwargs: dict[str, Any] = {}
        if json_body is not None:
            kwargs["json"] = json_body
        if timeout is not None:
            kwargs["timeout"] = timeout
        try:
            response = self._client.request(method, self.base_url + path, **kwargs)
        except httpx.TimeoutException:
            raise _fail("timeout", "Translation timed out. Please try again.", True) from None
        except httpx.HTTPError:
            raise _fail("network", "Can't reach the TeluguConnect server.", True) from None

        body: Any = None
        if "application/json" in response.headers.get("content-type", "") and response.content:
            try:
                body = response.json()
            except (json.JSONDecodeError, UnicodeDecodeError):
                body = None

        if response.is_success:
            if body is None:
                raise _fail("invalid_response", "The server sent an invalid response.", True)
            return body

        error = body.get("error") if isinstance(body, dict) else None
        error = error if isinstance(error, dict) else {}
        status = response.status_code
        if status == 422:
            details = error.get("details") or []
            detail = details[0].get("message") if details and isinstance(details[0], dict) else None
            text = (detail or "").removeprefix("Value error, ").strip() or error.get("message") or "Please check your text."
            raise _fail("validation", text[:1].upper() + text[1:], False)
        if status == 401:
            raise _fail("unauthorized", UNAUTHORIZED_MESSAGE, False)
        if status == 413:
            raise _fail("too_large", "Message too long.", False)
        if status == 429:
            try:
                after = int(response.headers.get("retry-after", "")) or None
            except ValueError:
                after = None
            msg = f"Too many requests. Wait {after} s." if after else "Too many requests. Wait a moment."
            raise _fail("rate_limited", msg, True, after)
        if status == 503:
            raise _fail("unavailable", "Translator is starting or unavailable. Try again shortly.", True)
        if status >= 500:
            if body is None:  # proxy error page etc.
                raise _fail("network", "Can't reach the TeluguConnect server.", True)
            raise _fail("server", "Something went wrong on the server.", True)
        raise _fail("server", f"Unexpected response ({status}).", False)

    # ------------------------------------------------------------- endpoints
    def translate(self, text: str, tone: str = "casual", output_format: str = "both") -> Translation:
        body = self._request("POST", "/api/v1/translate", json_body={
            "text": text, "target_language": "te", "output_format": output_format, "tone": tone,
        })
        if not valid_translation(body, output_format):
            raise _fail("invalid_response", "The server sent an invalid response.", True)
        return Translation(body["original"], body.get("telugu"), body.get("roman_telugu"), body.get("tone", tone))

    def health(self) -> dict:
        body = self._request("GET", "/health", timeout=5.0)
        if not isinstance(body, dict) or body.get("status") not in ("ok", "degraded") or not isinstance(body.get("engines"), dict):
            raise _fail("invalid_response", "This URL is not a TeluguConnect server.", False)
        return body

    def server_settings(self) -> dict:
        body = self._request("GET", "/api/v1/settings", timeout=5.0)
        limits = body.get("limits") if isinstance(body, dict) else None
        if not isinstance(limits, dict) or not isinstance(limits.get("max_text_length"), int):
            raise _fail("invalid_response", "The server sent an invalid response.", False)
        return body


def valid_translation(body: Any, output_format: str) -> bool:
    if not isinstance(body, dict) or not isinstance(body.get("original"), str):
        return False
    te, ro = body.get("telugu"), body.get("roman_telugu")
    if not (te is None or isinstance(te, str)) or not (ro is None or isinstance(ro, str)):
        return False
    if output_format != "roman" and not (isinstance(te, str) and te.strip()):
        return False
    if output_format != "telugu" and not (isinstance(ro, str) and ro.strip()):
        return False
    return True

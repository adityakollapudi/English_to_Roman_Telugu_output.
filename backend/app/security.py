"""Phase 8 protections, as one ASGI middleware (no extra dependencies).

  * Access keys (optional): when ACCESS_KEY_HASHES is set, every /api/v1/* request needs
    `Authorization: Bearer <key>`. Only SHA-256 hashes live on the server; each person
    types their own key into their app (keys are never built into a client).
  * Rate limit: RATE_LIMIT_PER_MINUTE translation requests per caller (access key, or IP
    when keys are off), sliding 60 s window, 429 + Retry-After.
  * Busy guard: the model runs one request at a time, so at most MAX_PENDING_TRANSLATIONS
    may wait. Beyond that the server answers 503 at once instead of letting clients time out.
  * Security headers on every response.

Callers are kept in memory only (never logged, gone on restart).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import threading
import time
from collections import OrderedDict, deque

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("teluguconnect.security")

API_PREFIX = "/api/v1/"
HEAVY_PATHS = {"/api/v1/translate", "/api/v1/transliterate"}  # run the models
WINDOW_SECONDS = 60.0
MAX_TRACKED_CALLERS = 10_000
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def parse_key_hashes(raw: str) -> list[str]:
    hashes = [h.strip().lower() for h in raw.split(",") if h.strip()]
    for h in hashes:
        if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
            raise ValueError("ACCESS_KEY_HASHES must be comma-separated SHA-256 hex digests "
                             "(create them with scripts/make_access_key.py)")
    return hashes


class RateLimiter:
    """Sliding-window counter per caller. Thread-safe; memory bounded."""

    def __init__(self, per_minute: int, clock=time.monotonic) -> None:
        self.per_minute = per_minute
        self.clock = clock
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, caller: str) -> int:
        """Records a hit and returns 0, or returns the seconds to wait (hit not recorded)."""
        now = self.clock()
        with self._lock:
            hits = self._hits.get(caller)
            if hits is None:
                hits = self._hits[caller] = deque()
                if len(self._hits) > MAX_TRACKED_CALLERS:
                    self._hits.popitem(last=False)  # forget the least recently seen caller
            self._hits.move_to_end(caller)
            while hits and hits[0] <= now - WINDOW_SECONDS:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return max(1, math.ceil(hits[0] + WINDOW_SECONDS - now))
            hits.append(now)
            return 0


def _json(status: int, code: str, message: str, extra_headers: list[tuple[bytes, bytes]] = ()) -> tuple:
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
               *extra_headers]
    return status, headers, body


class SecurityMiddleware:
    def __init__(self, app: ASGIApp, *, key_hashes: list[str], rate_limit_per_minute: int,
                 max_pending: int, production: bool) -> None:
        self.app = app
        self.key_hashes = key_hashes
        self.limiter = RateLimiter(rate_limit_per_minute) if rate_limit_per_minute > 0 else None
        self.max_pending = max_pending
        self.production = production
        self._pending = 0
        self._pending_lock = threading.Lock()

    # ----------------------------------------------------------------- helpers
    def _headers(self, path: str) -> list[tuple[bytes, bytes]]:
        h = [(b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
             (b"x-frame-options", b"DENY")]
        if not path.startswith(DOCS_PATHS):  # Swagger UI (development only) needs scripts
            h.append((b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"))
        if path.startswith(API_PREFIX) or path == "/health":
            h.append((b"cache-control", b"no-store"))
        if self.production:
            h.append((b"strict-transport-security", b"max-age=31536000"))
        return h

    def _caller(self, scope: Scope, key_hash: str | None) -> str:
        if key_hash:
            return "k:" + key_hash
        client = scope.get("client")
        return "ip:" + (client[0] if client else "unknown")

    def _key_hash(self, scope: Scope) -> str | None:
        for name, value in scope.get("headers") or []:
            if name == b"authorization":
                scheme, _, token = value.decode("latin-1").partition(" ")
                if scheme.lower() == "bearer" and token.strip():
                    return hash_key(token.strip())
        return None

    def _authorized(self, key_hash: str | None) -> bool:
        if key_hash is None:
            return False
        ok = False
        for h in self.key_hashes:  # compare against every hash: no early exit
            ok |= hmac.compare_digest(h, key_hash)
        return ok

    async def _reply(self, send: Send, path: str, response: tuple) -> None:
        status, headers, body = response
        await send({"type": "http.response.start", "status": status, "headers": headers + self._headers(path)})
        await send({"type": "http.response.body", "body": body})

    # -------------------------------------------------------------------- ASGI
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope.get("path", "")
        method = scope.get("method", "GET")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + self._headers(path)
            await send(message)

        if not path.startswith(API_PREFIX) or method == "OPTIONS":  # CORS preflight carries no key
            await self.app(scope, receive, send_with_headers)
            return

        key_hash = self._key_hash(scope)
        if self.key_hashes and not self._authorized(key_hash):
            logger.info("auth_rejected path=%s", path)
            await self._reply(send, path, _json(401, "unauthorized", "Missing or invalid access key.",
                                                [(b"www-authenticate", b"Bearer")]))
            return

        if path not in HEAVY_PATHS or method != "POST":
            await self.app(scope, receive, send_with_headers)
            return

        if self.limiter:
            wait = self.limiter.check(self._caller(scope, key_hash if self.key_hashes else None))
            if wait:
                logger.info("rate_limited path=%s retry_after=%s", path, wait)
                await self._reply(send, path, _json(429, "rate_limited", "Too many requests.",
                                                    [(b"retry-after", str(wait).encode())]))
                return

        with self._pending_lock:
            busy = self.max_pending > 0 and self._pending >= self.max_pending
            if not busy:
                self._pending += 1
        if busy:
            logger.warning("busy pending=%s", self.max_pending)
            await self._reply(send, path, _json(503, "busy", "Server is busy. Try again in a few seconds.",
                                                [(b"retry-after", b"5")]))
            return
        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            with self._pending_lock:
                self._pending -= 1

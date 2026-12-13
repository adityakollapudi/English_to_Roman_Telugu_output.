"""Local server that misbehaves on purpose, for the Phase 7 cross-client run.

  /fx/<fixture>/...  answers every request with shared/test-data/api-fixtures/<fixture>.json
  /slow/...          waits SLOW_SECONDS, then answers with a valid translation

Standard library only. Binds to 127.0.0.1 on a free port.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "shared" / "test-data" / "api-fixtures"
SLOW_SECONDS = 4.0


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep the run output clean
        pass

    def _drain_body(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)

    def _send(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        self.send_response(status)
        merged = {"Content-Type": "application/json"}
        merged.update(headers)
        for k, v in merged.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _handle(self) -> None:
        self._drain_body()
        parts = self.path.strip("/").split("/")
        if parts[0] == "fx" and len(parts) >= 2:
            path = FIXTURES_DIR / f"{parts[1]}.json"
            if not path.is_file():
                self._send(404, b'{"error":{"message":"unknown fixture"}}', {})
                return
            fx = json.loads(path.read_text(encoding="utf-8"))
            body = fx["raw_body"] if "raw_body" in fx else json.dumps(fx["body"], ensure_ascii=False)
            self._send(fx["status"], body.encode("utf-8"), fx.get("headers", {}))
            return
        if parts[0] == "slow":
            time.sleep(SLOW_SECONDS)
            body = {"original": "Hello", "telugu": "హలో", "roman_telugu": "Halo", "tone": "casual", "output_format": "both"}
            try:
                self._send(200, json.dumps(body, ensure_ascii=False).encode("utf-8"), {})
            except OSError:
                pass  # the client gave up first (timeout), as it should
            return
        self._send(404, b'{"error":{"message":"not found"}}', {})

    do_GET = _handle
    do_POST = _handle


def start() -> tuple[ThreadingHTTPServer, int]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


if __name__ == "__main__":
    srv, port = start()
    print(f"fault server on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()

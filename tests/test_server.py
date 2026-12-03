from __future__ import annotations

import http.server
import sys
import threading
from pathlib import Path

from maya_studio.core import server
from maya_studio.core.process import Process


def test_command(tmp_path: Path) -> None:
    spec = server.ServerSpec(
        repo=tmp_path,
        config=tmp_path / "maya.json",
        gpus=(1, 2),
        host="127.0.0.1",
        port=8080,
    )
    command = server.command(spec)
    assert command[0] == str(tmp_path / "maya.sh")
    assert command[command.index("--gpus") + 1] == "1,2"
    assert command[command.index("--port") + 1] == "8080"
    assert "--plain" in command


def test_health() -> None:
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = b'{"status": "ok", "model": "test"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        data = server.health("127.0.0.1", port)
        assert data is not None
        assert data["status"] == "ok"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_wait_ready() -> None:
    calls = {"count": 0}

    def health_fn(host: str, port: int):
        calls["count"] += 1
        return {"status": "ok"} if calls["count"] >= 2 else None

    data = server.wait_ready(timeout=5, interval=0.01, health_fn=health_fn)
    assert data == {"status": "ok"}


def test_stop_pid() -> None:
    process = Process([sys.executable, "-c", "import time; time.sleep(30)"]).start()
    assert process.pid is not None
    assert server.stop_pid(process.pid, timeout=2)
    assert not process.is_running()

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


def test_chat_url_is_the_root() -> None:
    """Le chat est à `/` : Maya imprime `ready: …/v1`, mais /v1 est l'API, pas la page web."""
    url = server.chat_url("127.0.0.1", 8080)
    assert url == "http://127.0.0.1:8080/"
    assert not url.rstrip("/").endswith("/v1")


def test_api_url_is_v1() -> None:
    assert server.api_url("127.0.0.1", 8080) == "http://127.0.0.1:8080/v1"


def test_urls_use_loopback_for_a_wildcard_or_empty_host() -> None:
    assert server.chat_url("0.0.0.0", 8081) == "http://127.0.0.1:8081/"
    assert server.api_url("::", 8081) == "http://127.0.0.1:8081/v1"
    assert server.chat_url("", 8081) == "http://127.0.0.1:8081/"


def test_command_passes_api_key_and_gpu_order(tmp_path: Path) -> None:
    spec = server.ServerSpec(
        repo=tmp_path,
        config=tmp_path / "maya.json",
        gpus=(3, 1, 2),
        host="0.0.0.0",
        port=8080,
        api_key="s3cret",
    )
    command = server.command(spec)
    assert command[command.index("--gpus") + 1] == "3,1,2"
    assert command[command.index("--host") + 1] == "0.0.0.0"
    assert command[command.index("--api-key") + 1] == "s3cret"


def test_is_wildcard_host() -> None:
    assert server.is_wildcard_host("0.0.0.0")
    assert server.is_wildcard_host("::")
    assert server.is_wildcard_host("")
    assert not server.is_wildcard_host("127.0.0.1")
    assert not server.is_wildcard_host("192.168.1.20")


def test_lan_urls_with_an_explicit_host() -> None:
    assert server.lan_url(8080, "192.168.1.20") == "http://192.168.1.20:8080/"
    assert server.lan_api_url(8080, "192.168.1.20") == "http://192.168.1.20:8080/v1"

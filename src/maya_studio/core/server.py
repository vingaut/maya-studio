"""Serveur Maya : commande, santé (`/health`), démarrage et arrêt."""

from __future__ import annotations

import json
import os
import signal
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .process import LineHandler, Process

HealthFn = Callable[[str, int], "dict[str, Any] | None"]


@dataclass(frozen=True)
class ServerSpec:
    repo: Path
    config: Path
    gpus: tuple[int, ...] = ()
    host: str = "127.0.0.1"
    port: int = 8080
    api_key: str | None = None


def command(spec: ServerSpec) -> list[str]:
    cmd = [str(Path(spec.repo) / "maya.sh"), "--config", str(spec.config)]
    if spec.gpus:
        # L'ordre compte : Maya découpe les couches dans cet ordre.
        cmd += ["--gpus", ",".join(str(index) for index in spec.gpus)]
    cmd += ["--host", spec.host, "--port", str(spec.port)]
    if spec.api_key:
        cmd += ["--api-key", spec.api_key]
    cmd += ["--plain"]
    return cmd


WILDCARD_HOSTS = ("", "0.0.0.0", "::", "[::]")


def is_wildcard_host(host: str) -> bool:
    """Vrai pour une écoute sur toutes les interfaces (réseau local)."""
    return (host or "").strip() in WILDCARD_HOSTS


def _connect_host(host: str) -> str:
    return "127.0.0.1" if is_wildcard_host(host) else host.strip()


def lan_addresses() -> list[str]:
    """Les IPv4 de cette machine sur son réseau local, sans loopback ni link-local.

    La première est celle de la route par défaut (ce qu'un autre appareil doit taper) ; les
    autres viennent du nom d'hôte. Aucun paquet n'est envoyé.
    """
    first: str | None = None
    found: set[str] = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            first = sock.getsockname()[0]
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass

    def usable(ip: str | None) -> bool:
        return bool(ip) and not str(ip).startswith(("127.", "169.254.", "0."))

    return ([first] if usable(first) else []) + sorted(
        ip for ip in found if usable(ip) and ip != first
    )


def lan_ip() -> str | None:
    """La première adresse réseau locale, ou None."""
    addresses = lan_addresses()
    return addresses[0] if addresses else None


def lan_url(port: int = 8080, host: str | None = None) -> str:
    """L'URL de chat vue depuis un autre appareil du réseau local."""
    ip = host or lan_ip()
    return f"http://{ip}:{port}/" if ip else ""


def lan_api_url(port: int = 8080, host: str | None = None) -> str:
    """L'URL de l'API OpenAI-compatible vue depuis le réseau local."""
    ip = host or lan_ip()
    return f"http://{ip}:{port}/v1" if ip else ""


def chat_url(host: str = "127.0.0.1", port: int = 8080) -> str:
    """La page de chat de Maya : la **racine** du serveur.

    Maya imprime `ready: http://…:8080/v1` au démarrage, mais `/v1` est l'API OpenAI-compatible,
    pas la page web. Ouvrir `/v1` dans un navigateur renvoie une page d'erreur : le chat est à `/`.
    """
    return f"http://{_connect_host(host)}:{port}/"


def api_url(host: str = "127.0.0.1", port: int = 8080) -> str:
    """Le point d'entrée OpenAI-compatible (`/v1`), pour les clients API."""
    return f"http://{_connect_host(host)}:{port}/v1"


def health(host: str = "127.0.0.1", port: int = 8080, timeout: float = 2.0) -> dict[str, Any] | None:
    url = f"http://{_connect_host(host)}:{port}/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None


def wait_ready(
    host: str = "127.0.0.1",
    port: int = 8080,
    timeout: float = 600.0,
    interval: float = 2.0,
    health_fn: HealthFn = health,
) -> dict[str, Any] | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = health_fn(host, port)
        if data and data.get("status") == "ok":
            return data
        time.sleep(interval)
    return None


class Server:
    def __init__(self, spec: ServerSpec, on_line: LineHandler | None = None):
        self.spec = spec
        self.on_line = on_line
        self.process: Process | None = None

    def start(self) -> Process:
        self.process = Process(
            command(self.spec), cwd=self.spec.repo, on_line=self.on_line
        ).start()
        return self.process

    def is_running(self) -> bool:
        return bool(self.process and self.process.is_running())

    def stop(self, timeout: float = 90.0) -> bool:
        return self.process.stop(timeout) if self.process else False

    def wait_ready(self, timeout: float = 600.0) -> dict[str, Any] | None:
        return wait_ready(self.spec.host, self.spec.port, timeout)


def stop_pid(pid: int, timeout: float = 90.0) -> bool:
    """SIGTERM au groupe du PID, puis SIGKILL. Utile quand le serveur a été lancé ailleurs."""
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return True
        time.sleep(0.5)
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass
    return True

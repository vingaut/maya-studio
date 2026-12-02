"""Rapport de diagnostic expurgé, exportable en zip."""

from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import __version__, paths
from . import hardware
from .settings import Settings
from .state import State

TOKEN_RE = re.compile(
    r"(hf_[A-Za-z0-9]{8,}|Bearer\s+[A-Za-z0-9._\-]+|api_key\"?\s*[:=]\s*\"?[^\s\",]+)",
    re.IGNORECASE,
)

_MAX_LOG_BYTES = 200_000


def redact(text: str) -> str:
    if not text:
        return ""

    def _mask(match: re.Match[str]) -> str:
        value = match.group(0)
        if value.lower().startswith("api_key"):
            return "api_key: …[redacted]"
        return value[:6] + "…[redacted]"

    return TOKEN_RE.sub(_mask, text)


def _redact_tree(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("…[redacted]" if _is_secret_key(key) else _redact_tree(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_tree(item) for item in value]
    if isinstance(value, str):
        return redact(value)
    return value


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in ("token", "secret", "password", "api_key"))


def build_report(
    settings: Settings | None = None,
    state: State | None = None,
    snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = settings or Settings.load()
    state = state or State.load()
    snapshot = snapshot or hardware.snapshot()
    return {
        "schema": 1,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "studio": {"version": __version__},
        "hardware": snapshot,
        "settings": _redact_tree(settings.as_dict()),
        "state": _redact_tree(state.as_dict()),
    }


def export_zip(
    target: Path | str,
    report: dict[str, Any] | None = None,
    logs_dir: Path | None = None,
) -> Path:
    """Écrit le rapport et les dernières lignes de journaux dans un zip."""
    target = Path(target).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = report if report is not None else build_report()
    import json

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "report.json", json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        )
        folder = logs_dir or paths.logs_dir()
        if folder.is_dir():
            for log in sorted(folder.glob("*.log")):
                try:
                    data = log.read_bytes()[-_MAX_LOG_BYTES:]
                except OSError:
                    continue
                archive.writestr(f"logs/{log.name}", redact(data.decode("utf-8", "replace")))
    return target

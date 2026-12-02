"""Répertoires de Maya Studio, selon XDG.

`MAYA_STUDIO_HOME` remplace la racine de tous les répertoires (tests, mode portable) :

    $MAYA_STUDIO_HOME/config   ~/.config/maya-studio
    $MAYA_STUDIO_HOME/data     ~/.local/share/maya-studio
    $MAYA_STUDIO_HOME/cache    ~/.cache/maya-studio
"""

from __future__ import annotations

import os
from pathlib import Path

APP = "maya-studio"


def _override() -> Path | None:
    raw = os.environ.get("MAYA_STUDIO_HOME")
    return Path(raw).expanduser() if raw else None


def _xdg(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable) or fallback).expanduser()


def config_dir() -> Path:
    root = _override()
    if root is not None:
        return root / "config"
    return _xdg("XDG_CONFIG_HOME", "~/.config") / APP


def data_dir() -> Path:
    root = _override()
    if root is not None:
        return root / "data"
    return _xdg("XDG_DATA_HOME", "~/.local/share") / APP


def cache_dir() -> Path:
    root = _override()
    if root is not None:
        return root / "cache"
    return _xdg("XDG_CACHE_HOME", "~/.cache") / APP


def runtime_dir() -> Path:
    root = _override()
    if root is not None:
        return root / "run"
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base:
        return Path(base).expanduser() / APP
    return data_dir() / "run"


def settings_file() -> Path:
    return config_dir() / "settings.json"


def state_file() -> Path:
    return data_dir() / "state.json"


def secrets_dir() -> Path:
    return config_dir() / "secrets"


def profiles_dir() -> Path:
    return config_dir() / "profiles"


def logs_dir() -> Path:
    return data_dir() / "logs"


def repo_dir() -> Path:
    return data_dir() / "repo"


def models_dir() -> Path:
    return data_dir() / "models"


def downloads_dir() -> Path:
    return data_dir() / "downloads"


def backups_dir() -> Path:
    return data_dir() / "backups"


def lock_file() -> Path:
    return runtime_dir() / "studio.lock"


def ensure_layout() -> None:
    """Crée les répertoires dont l'application a besoin. Idempotent."""
    for path in (
        config_dir(),
        data_dir(),
        cache_dir(),
        runtime_dir(),
        logs_dir(),
        backups_dir(),
        secrets_dir(),
        profiles_dir(),
    ):
        path.mkdir(parents=True, exist_ok=True)


def is_portable() -> bool:
    return bool(os.environ.get("MAYA_STUDIO_HOME"))

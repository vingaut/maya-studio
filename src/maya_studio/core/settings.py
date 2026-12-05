"""Préférences persistantes (`settings.json`).

Écriture atomique, permissions 0600, schéma versionné, clés inconnues conservées.
Aucun secret dans ce fichier : le token HF vit dans `secrets.py`.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

from .. import paths, util

SCHEMA_VERSION = 2


class SettingsError(Exception):
    """Le fichier de préférences est illisible ou d'un schéma trop récent."""


def discover_repo() -> Path | None:
    """Le dépôt Maya déjà présent sur la machine (hors mode portable/test)."""
    if os.environ.get("MAYA_STUDIO_HOME"):
        return None
    for candidate in (
        Path("~/IA/project-maya").expanduser(),
        Path("~/project-maya").expanduser(),
        Path("~/maya").expanduser(),
    ):
        if (candidate / "maya.sh").is_file() and (candidate / "VERSION").is_file():
            return candidate
    return None


def discover_models() -> Path | None:
    """Le dossier de modèles déjà présent (hors mode portable/test)."""
    if os.environ.get("MAYA_STUDIO_HOME"):
        return None
    for candidate in (
        Path("~/IA/lm_modeles").expanduser(),
        Path("~/Maya-data/models").expanduser(),
    ):
        if candidate.is_dir():
            return candidate
    return None


def default_settings() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "app": {
            "language": "fr",
            "theme": "dark",
            "check_updates_on_start": True,
            "channel": "stable",
        },
        "paths": {
            "repo": str(discover_repo() or paths.repo_dir()),
            "models": str(discover_models() or paths.models_dir()),
            "logs": str(paths.logs_dir()),
            "downloads": str(paths.downloads_dir()),
        },
        "repo": {
            "url": "https://github.com/mw00/project-maya.git",
            "managed": True,
            "allow_local_patches": True,
        },
        "toolchain": {
            "cuda_dir": None,
            "jobs": 0,
            "auto_install_packages": False,
        },
        "server": {
            "host": "127.0.0.1",
            "port": 8080,
            "gpus": "auto",
            "api_key": None,
            "open_browser": True,
        },
        "hf": {
            "endpoint": "https://huggingface.co",
            "token_source": "keyring",
            # le token de `hf auth login` n'est jamais lu implicitement
            "read_cli_token": False,
        },
        "logging": {"level": "info", "redact": True},
    }


class Settings:
    def __init__(self, data: dict[str, Any], path: Path | None = None):
        self.data = data
        self.path = Path(path) if path else paths.settings_file()

    # ------------------------------------------------------------------ chargement
    @classmethod
    def load(cls, path: Path | None = None, defaults: dict[str, Any] | None = None) -> "Settings":
        target = Path(path) if path else paths.settings_file()
        base = copy.deepcopy(defaults) if defaults is not None else default_settings()
        raw = util.read_json(target, None)
        if raw is None:
            return cls(base, target)
        if not isinstance(raw, dict):
            raise SettingsError(f"{target} ne contient pas un objet JSON")
        settings = cls(util.deep_merge(base, raw), target)
        if settings.migrate():
            settings.save()
        settings.validate()
        return settings

    def save(self) -> None:
        self.data["schema_version"] = SCHEMA_VERSION
        util.write_json(self.path, self.data, mode=0o600)

    # ------------------------------------------------------------------ migration
    def migrate(self) -> bool:
        version = int(self.data.get("schema_version", 1) or 1)
        if version > SCHEMA_VERSION:
            raise SettingsError(
                f"schéma {version} plus récent que celui de ce Maya Studio ({SCHEMA_VERSION})"
            )
        changed = False
        if version < 2:
            server = self.data.setdefault("server", {})
            # v1 ne connaissait que des index ; on les garde tels quels (convertis en UUID au
            # premier démarrage, par gpus.resolve) au lieu de les perdre.
            legacy = server.pop("gpu", None)
            if legacy is not None:
                # v1 ne connaissait que des index ; on les garde tels quels (convertis en UUID au
                # premier démarrage, par gpus.resolve) au lieu de les perdre.
                server["gpus"] = legacy
                changed = True
            self.data["schema_version"] = 2
            changed = True
        return changed

    def validate(self) -> None:
        port = self.get("server.port", 8080)
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise SettingsError(f"port invalide : {port!r}")
        host = self.get("server.host", "127.0.0.1")
        if not isinstance(host, str) or not host:
            raise SettingsError(f"hôte invalide : {host!r}")
        selection = self.get("server.gpus", "auto")
        if not (
            selection == "auto"
            or isinstance(selection, list)
            or (isinstance(selection, str) and selection)
        ):
            raise SettingsError(f"sélection de GPU invalide : {selection!r}")

    # ------------------------------------------------------------------ accès
    def get(self, dotted: str, default: Any = None) -> Any:
        return util.deep_get(self.data, dotted, default)

    def set(self, dotted: str, value: Any) -> None:
        util.deep_set(self.data, dotted, value)

    @property
    def gpu_selection(self) -> Any:
        return self.get("server.gpus", "auto")

    def set_gpu_selection(self, selection: Any) -> None:
        self.set("server.gpus", selection)

    @property
    def repo_path(self) -> Path:
        return util.expand_path(self.get("paths.repo", paths.repo_dir()))

    @property
    def models_path(self) -> Path:
        return util.expand_path(self.get("paths.models", paths.models_dir()))

    @property
    def logs_path(self) -> Path:
        return util.expand_path(self.get("paths.logs", paths.logs_dir()))

    @property
    def host(self) -> str:
        return str(self.get("server.host", "127.0.0.1"))

    @property
    def port(self) -> int:
        return int(self.get("server.port", 8080))

    def as_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self.data)

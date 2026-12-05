"""Compatibilité avec le CLI de `maya.py`.

Deux responsabilités :

1. traduire un id du catalogue en arguments `--model` / `--ds4-quant` / … réellement acceptés ;
2. détecter les drapeaux disponibles dans un `--help` au lieu de les coder en dur (le CLI change
   entre versions).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from . import catalog

FLAG_RE = re.compile(r"--[a-z0-9][a-z0-9-]*")

#: Moteurs qui n'implémentent pas `--help` : la validation doit être court-circuitée.
ENGINES_WITHOUT_HELP = frozenset({"maya-hy4", "maya-ik2"})

ENGINE_TARGETS: tuple[str, ...] = (
    "maya",
    "maya-ds4",
    "maya-mm3",
    "maya-hy4",
    "maya-ik2",
    "maya-ling",
    "maya-qwen4moe",
)


class UnmappedModel(Exception):
    """Le catalogue ne sait pas traduire ce modèle en arguments CLI."""


@dataclass(frozen=True)
class SetupPlan:
    entry: catalog.CatalogEntry

    @property
    def model(self) -> str:
        assert self.entry.maya_model is not None
        return self.entry.maya_model

    def model_args(self) -> list[str]:
        args = ["--model", self.model]
        if self.entry.quant_flag and self.entry.quant_value:
            args += [self.entry.quant_flag, self.entry.quant_value]
        return args

    def flags(self) -> set[str]:
        return set(self.model_args()[::2]) | {"--setup", "--model"}


def plan_for(catalog_id: str) -> SetupPlan:
    try:
        entry = catalog.by_id(catalog_id)
    except KeyError as exc:
        raise UnmappedModel(str(exc)) from exc
    if entry.manual_reason:
        raise UnmappedModel(f"{catalog_id} : {entry.manual_reason}")
    if not entry.maya_model:
        raise UnmappedModel(f"{catalog_id} : aucun id --model connu")
    return SetupPlan(entry)


def setup_command(
    catalog_id: str,
    repo: Path | str,
    models_dir: Path | str,
    context: int | None = None,
    gpu_indices: Sequence[int] | None = None,
    extra: Iterable[str] = (),
) -> list[str]:
    """La commande `--setup` complète : build + téléchargement + pack + config, sans démarrer."""
    plan = plan_for(catalog_id)
    args = ["./maya.sh", "--setup", *plan.model_args()]
    if context:
        args += ["--context", str(int(context))]
    if gpu_indices:
        args += ["--gpus", ",".join(str(int(index)) for index in gpu_indices)]
    args += [
        "--models-dir",
        str(models_dir),
        "--download-model",
        "--no-start",
        "--yes",
        "--plain",
    ]
    args += list(extra)
    return args


def parse_flags(help_text: str) -> set[str]:
    """Tous les drapeaux `--xxx` présents dans un texte d'aide."""
    return set(FLAG_RE.findall(help_text or ""))


def unknown_flags(help_text: str, used: Iterable[str]) -> set[str]:
    """Les drapeaux utilisés qui ne figurent pas dans l'aide (hors `--help`)."""
    available = parse_flags(help_text) | {"--help"}
    return {flag for flag in used if flag not in available}


def engine_supports_help(engine: str) -> bool:
    return Path(engine).name not in ENGINES_WITHOUT_HELP


def validate_engine_flags(
    engine: str, help_text: str, used: Iterable[str]
) -> tuple[bool, set[str]]:
    """→ (validable, drapeaux inconnus). Un moteur sans `--help` n'est pas validable."""
    if not engine_supports_help(engine):
        return False, set()
    return True, unknown_flags(help_text, used)


def engine_path(repo: Path | str, target: str) -> Path:
    return Path(repo) / "build" / target


def engine_available(repo: Path | str, target: str) -> bool:
    path = engine_path(repo, target)
    return path.is_file() and path.stat().st_mode & 0o111 != 0

"""Token Hugging Face : Secret Service (GNOME Keyring) puis fichier 0600.

Le token n'est jamais passé en argument de commande (visible dans `ps`) : il va dans
l'environnement du seul sous-processus, ou sur stdin de `secret-tool`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Sequence

from .. import paths, util

SERVICE = "maya-studio"
KEY = "hf_token"
ENV_VARS = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")

Runner = Callable[[Sequence[str], str | None], "tuple[int, str, str]"]


def run(cmd: Sequence[str], stdin: str | None = None) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            [str(part) for part in cmd],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return 127, "", "unavailable"


def keyring_available() -> bool:
    return shutil.which("secret-tool") is not None


def token_file() -> Path:
    return paths.secrets_dir() / "hf_token"


def get_token(
    runner: Runner = run,
    legacy: Path | None = None,
    allow_cli_token: bool = False,
) -> tuple[str | None, str]:
    """→ (token, source). Sources : env, keyring, file, huggingface, none.

    Le token de `hf auth login` (`~/.cache/huggingface/token`) n'est lu que si
    `allow_cli_token` est vrai : jamais par défaut, et jamais embarqué dans le binaire.
    """
    for variable in ENV_VARS:
        value = os.environ.get(variable)
        if value:
            return value.strip(), f"env:{variable}"

    if keyring_available():
        code, out, _ = runner(
            ["secret-tool", "lookup", "service", SERVICE, "key", KEY], None
        )
        if code == 0 and out.strip():
            return out.strip(), "keyring"

    path = token_file()
    try:
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value, "file"
    except OSError:
        pass

    if allow_cli_token:
        legacy_path = (
            legacy
            if legacy is not None
            else Path("~/.cache/huggingface/token").expanduser()
        )
        try:
            value = legacy_path.read_text(encoding="utf-8").strip()
            if value:
                return value, "huggingface"
        except OSError:
            pass

    return None, "none"


def import_cli_token(runner: Runner = run, legacy: Path | None = None) -> str | None:
    """Importe explicitement le token de `hf auth login` dans le keyring (ou le fichier 0600).

    Retourne « keyring » ou « file » ; None si aucun token n'est trouvé. Cette fonction n'est
    appelée que par `--import-hf-token` : le token n'est jamais lu implicitement.
    """
    path = (
        legacy if legacy is not None else Path("~/.cache/huggingface/token").expanduser()
    )
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not value:
        return None
    return set_token(value, runner)


def set_token(token: str, runner: Runner = run) -> str:
    """Enregistre le token ; → « keyring » ou « file »."""
    value = token.strip()
    if not value:
        raise ValueError("token vide")
    if keyring_available():
        code, _, _ = runner(
            [
                "secret-tool",
                "store",
                "--label",
                "Maya Studio · token Hugging Face",
                "service",
                SERVICE,
                "key",
                KEY,
            ],
            value,
        )
        if code == 0:
            return "keyring"
    util.atomic_write_text(token_file(), value + "\n", mode=0o600)
    return "file"


def delete_token(runner: Runner = run) -> None:
    if keyring_available():
        runner(["secret-tool", "clear", "service", SERVICE, "key", KEY], None)
    token_file().unlink(missing_ok=True)


def masked(token: str | None) -> str:
    return util.mask(token)


def for_subprocess(token: str | None) -> dict[str, str]:
    """Environnement à ajouter au seul sous-processus HF (jamais à tout le Studio)."""
    return {"HF_TOKEN": token} if token else {}

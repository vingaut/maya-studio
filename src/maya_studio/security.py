"""Détection de secrets dans les fichiers et les binaires.

Utilisé par `tests/test_no_secrets.py`, `scripts/check_no_secrets.py` et le build PyInstaller.
Aucun secret n'est lu depuis la configuration utilisateur : on cherche des motifs dans des
fichiers choisis explicitement.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

# Un token Hugging Face réel fait ~37 caractères ; on exige 30+ pour éviter les exemples.
TOKEN_RE = re.compile(r"hf_[A-Za-z0-9]{30,}")
ASSIGN_RE = re.compile(r"(?:HF_TOKEN|HUGGING_FACE_HUB_TOKEN)\s*[=:]\s*['\"]?hf_[A-Za-z0-9]{20,}")
BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._\-]{40,}")
PATTERNS: tuple[re.Pattern[str], ...] = (TOKEN_RE, ASSIGN_RE, BEARER_RE)
BINARY_RE = re.compile(rb"hf_[A-Za-z0-9]{30,}")

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist"}
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
    ".zip", ".gz", ".xz", ".bz2", ".whl", ".deb", ".appimage",
    ".so", ".dylib", ".dll", ".exe", ".bin", ".gguf", ".safetensors",
}
MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int | None
    kind: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else str(self.path)
        return f"{where}: secret potentiel ({self.kind})"


def scan_text(text: str, path: Path = Path("<text>")) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), 1):
        for pattern in PATTERNS:
            if pattern.search(line):
                findings.append(Finding(path, number, "token"))
    return findings


def scan_file(path: Path) -> list[Finding]:
    path = Path(path)
    if path.suffix.lower() in SKIP_SUFFIXES:
        return []
    try:
        if path.stat().st_size > MAX_BYTES:
            return []
        data = path.read_bytes()
    except OSError:
        return []
    if b"\x00" in data[:4096]:
        return []
    return scan_text(data.decode("utf-8", "replace"), path)


def scan_paths(paths: Iterable[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for path in paths:
        findings.extend(scan_file(Path(path)))
    return findings


def tracked_files(root: Path) -> list[Path]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []
    return [root / name for name in proc.stdout.decode("utf-8", "replace").split("\0") if name]


def working_tree_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in Path(root).rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        files.append(path)
    return files


def scan_repo(root: Path | str = Path(".")) -> list[Finding]:
    """Scanne l'arbre de travail (pas seulement l'index) : attrape un secret avant le commit."""
    root = Path(root).resolve()
    return scan_paths(working_tree_files(root))


def scan_binary(path: Path | str) -> list[Finding]:
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError:
        return []
    return [Finding(path, None, "token binaire")] if BINARY_RE.search(data) else []


def main(argv: Sequence[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    targets = [Path(arg) for arg in args] or [Path.cwd()]
    findings: list[Finding] = []
    for target in targets:
        findings.extend(scan_binary(target) if target.is_file() else scan_repo(target))
    for finding in findings:
        print(finding)
    if findings:
        print(f"{len(findings)} secret(s) potentiel(s) détecté(s)", file=sys.stderr)
        return 1
    print("aucun secret détecté")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

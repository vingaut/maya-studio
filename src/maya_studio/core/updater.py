"""Mises à jour : binaire Maya Studio (manifeste + SHA256 + installation atomique).

Le binaire livré est un dossier onedir. Une mise à jour ne remplace donc pas un fichier en
cours d'exécution : elle installe `versions/<version>/` et bascule un lien symbolique
`current` de façon atomique (`os.replace` sur le lien). N-1 et N-2 sont conservés.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import __version__, paths
from .exec import Runner, run
from .repo import Repo, RepoError

MANIFEST_URL = (
    "https://github.com/vingaut/maya-studio/releases/latest/download/update-manifest.json"
)
CHANNELS = ("stable", "beta")

ProgressFn = Callable[[int, int], None]


class UpdateError(Exception):
    """Manifeste, téléchargement ou installation invalide."""


# --------------------------------------------------------------------------- versions
def version_key(text: str) -> tuple[int, ...]:
    """Clé comparable : 2.0.0.dev0 < 2.0.0 < 2.0.1."""
    cleaned = str(text).strip().lstrip("vV")
    match = re.match(r"^(\d+(?:\.\d+)*)(.*)$", cleaned)
    if not match:
        return (0,)
    numbers = [int(part) for part in match.group(1).split(".")]
    numbers = (numbers + [0, 0, 0])[:3]
    suffix = match.group(2).lower().lstrip(".-+")
    rank = 4  # release
    for name, value in (("dev", 0), ("alpha", 1), ("a", 1), ("beta", 2), ("b", 2), ("rc", 3)):
        if suffix.startswith(name):
            rank = value
            break
    return tuple(numbers) + (rank,)


def is_newer(candidate: str, current: str) -> bool:
    return version_key(candidate) > version_key(current)


# --------------------------------------------------------------------------- manifeste
@dataclass
class UpdateManifest:
    version: str
    url: str
    sha256: str
    channel: str = "stable"
    min_maya: str | None = None
    notes: str = ""
    released_at: str | None = None
    signature: str | None = None
    schema: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UpdateManifest":
        if not isinstance(data, dict):
            raise UpdateError("manifeste : objet JSON attendu")
        for key in ("version", "url", "sha256"):
            if not data.get(key):
                raise UpdateError(f"manifeste incomplet : {key} manquant")
        return cls(
            version=str(data["version"]),
            url=str(data["url"]),
            sha256=str(data["sha256"]).lower(),
            channel=str(data.get("channel", "stable")),
            min_maya=data.get("min_maya"),
            notes=str(data.get("notes", "")),
            released_at=data.get("released_at"),
            signature=data.get("signature"),
            schema=int(data.get("schema", 1)),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "channel": self.channel,
            "version": self.version,
            "released_at": self.released_at,
            "min_maya": self.min_maya,
            "url": self.url,
            "sha256": self.sha256,
            "signature": self.signature,
            "notes": self.notes,
        }


def fetch_manifest(url: str = MANIFEST_URL, timeout: float = 15.0) -> UpdateManifest:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"MayaStudio/{__version__}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise UpdateError(f"manifeste inaccessible : {exc}") from exc
    return UpdateManifest.from_dict(data)


def check_studio_update(
    current: str | None = None,
    url: str = MANIFEST_URL,
    channel: str = "stable",
) -> UpdateManifest | None:
    current = current or __version__
    manifest = fetch_manifest(url)
    if channel != "beta" and manifest.channel != "stable":
        return None
    return manifest if is_newer(manifest.version, current) else None


# --------------------------------------------------------------------------- fichiers
def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def download(
    url: str,
    dest: Path | str,
    expected_sha256: str | None = None,
    on_progress: ProgressFn | None = None,
    timeout: float = 60.0,
) -> Path:
    """Télécharge avec reprise (`.part`) et vérifie le SHA256."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": f"MayaStudio/{__version__}"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    try:
        response = urllib.request.urlopen(
            urllib.request.Request(url, headers=headers), timeout=timeout
        )
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and offset:  # déjà complet
            response = None
        else:
            raise UpdateError(f"téléchargement impossible : {exc}") from exc
    except (OSError, urllib.error.URLError) as exc:
        raise UpdateError(f"téléchargement impossible : {exc}") from exc

    if response is not None:
        status = getattr(response, "status", 200)
        if offset and status == 200:  # le serveur ignore Range
            offset = 0
            part.unlink(missing_ok=True)
        total = int(response.headers.get("Content-Length") or 0) + offset
        done = offset
        with open(part, "ab" if offset else "wb") as handle:
            while True:
                block = response.read(1 << 20)
                if not block:
                    break
                handle.write(block)
                done += len(block)
                if on_progress is not None:
                    on_progress(done, total)
        response.close()

    if expected_sha256:
        actual = sha256_file(part)
        if actual.lower() != expected_sha256.lower():
            part.unlink(missing_ok=True)
            raise UpdateError(
                f"SHA256 invalide : {actual} au lieu de {expected_sha256}"
            )
    os.replace(part, dest)
    return dest


# --------------------------------------------------------------------------- installation
@dataclass
class StudioInstall:
    root: Path
    current: Path
    bin_link: Path

    @classmethod
    def default(cls) -> "StudioInstall":
        root = paths.data_dir() / "studio"
        return cls(
            root=root,
            current=root / "current",
            bin_link=Path("~/.local/bin/maya-studio").expanduser(),
        )

    @property
    def versions_dir(self) -> Path:
        return self.root / "versions"

    def versions(self) -> list[Path]:
        if not self.versions_dir.is_dir():
            return []
        return [path for path in self.versions_dir.iterdir() if path.is_dir()]

    def current_version(self) -> str | None:
        if not self.current.is_symlink():
            return None
        try:
            target = self.current.resolve()
        except OSError:
            return None
        return target.name if target.is_dir() else None


def install_kind(executable: str | Path | None = None) -> str:
    """« deb » (paquet système), « user » (installation gérée) ou « portable »."""
    exe = Path(executable or sys.executable).resolve()
    if str(exe).startswith("/opt/maya-studio"):
        return "deb"
    if str(exe).startswith(str((paths.data_dir() / "studio").resolve())):
        return "user"
    return "portable"


def _safe_extract(archive: Path, dest: Path) -> None:
    dest = dest.resolve()
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            target = (dest / member.name).resolve()
            if target != dest and not str(target).startswith(str(dest) + os.sep):
                raise UpdateError(f"archive non sûre : {member.name}")
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # Python < 3.12
            tar.extractall(dest)


def _switch_link(install: StudioInstall, version_dir: Path) -> None:
    if install.current.exists() and not install.current.is_symlink():
        raise UpdateError(
            f"{install.current} existe et n'est pas un lien symbolique"
        )
    temporary = install.root / f".current-{os.getpid()}"
    temporary.unlink(missing_ok=True)
    os.symlink(os.path.relpath(version_dir, install.root), temporary)
    os.replace(temporary, install.current)

    install.bin_link.parent.mkdir(parents=True, exist_ok=True)
    target = install.current / "maya-studio"
    if install.bin_link.is_symlink() or install.bin_link.exists():
        install.bin_link.unlink()
    os.symlink(target, install.bin_link)


def install_archive(
    archive: Path | str,
    version: str,
    install: StudioInstall | None = None,
    keep: int = 2,
) -> Path:
    """Installe une archive onedir dans `versions/<version>/` et bascule `current`."""
    install = install or StudioInstall.default()
    install.versions_dir.mkdir(parents=True, exist_ok=True)
    version_dir = install.versions_dir / version
    if version_dir.exists():
        shutil.rmtree(version_dir)

    with tempfile.TemporaryDirectory(dir=install.root, prefix=".extract-") as temp:
        temp_path = Path(temp)
        _safe_extract(Path(archive), temp_path)
        entries = [entry for entry in temp_path.iterdir()]
        if len(entries) == 1 and entries[0].is_dir():
            os.replace(entries[0], version_dir)
        else:
            version_dir.mkdir(parents=True)
            for entry in entries:
                os.replace(entry, version_dir / entry.name)

    _switch_link(install, version_dir)
    _prune(install, keep)
    return version_dir


def _prune(install: StudioInstall, keep: int) -> None:
    current = install.current_version()
    versions = sorted(install.versions(), key=lambda path: version_key(path.name), reverse=True)
    removable = [path for path in versions if path.name != current]
    for path in removable[max(0, keep - 1) :]:
        shutil.rmtree(path, ignore_errors=True)


def rollback(install: StudioInstall | None = None, version: str | None = None) -> str:
    install = install or StudioInstall.default()
    current = install.current_version()
    versions = sorted(
        [path for path in install.versions() if path.name != current],
        key=lambda path: version_key(path.name),
        reverse=True,
    )
    if version:
        target = install.versions_dir / version
        if not target.is_dir():
            raise UpdateError(f"version absente : {version}")
    else:
        if not versions:
            raise UpdateError("aucune version précédente")
        target = versions[0]
    _switch_link(install, target)
    return target.name


def update_studio(
    manifest: UpdateManifest,
    archive: Path | str | None = None,
    install: StudioInstall | None = None,
    on_progress: ProgressFn | None = None,
    keep: int = 2,
) -> Path:
    archive = Path(archive) if archive else (
        paths.cache_dir() / "updates" / f"maya-studio-{manifest.version}.tar.gz"
    )
    download(manifest.url, archive, manifest.sha256, on_progress=on_progress)
    return install_archive(archive, manifest.version, install, keep=keep)


# --------------------------------------------------------------------------- signature
def verify_signature(
    manifest: UpdateManifest,
    archive: Path | str,
    public_key: str | None = None,
    runner: Runner = run,
) -> tuple[bool, str]:
    """Vérifie une signature minisign si le manifeste en porte une."""
    if not manifest.signature:
        return False, "manifeste non signé (SHA256 vérifié)"
    tool = shutil.which("minisign")
    if not tool:
        return False, "minisign absent"
    if not public_key:
        return False, "clé publique absente"
    handle, name = tempfile.mkstemp(suffix=".minisig")
    os.close(handle)
    signature = Path(name)
    try:
        signature.write_text(manifest.signature, encoding="utf-8")
        code, out, err = runner(
            [tool, "-Vm", str(archive), "-x", str(signature), "-P", public_key], None
        )
        return code == 0, (out or err).strip()
    finally:
        signature.unlink(missing_ok=True)


# --------------------------------------------------------------------------- dépôt Maya
def check_repo_update(repo: Repo) -> tuple[str | None, str | None]:
    """→ (tag courant, tag plus récent ou None)."""
    current = repo.status().tag
    try:
        repo.fetch_tags()
    except RepoError:
        return current, None
    latest = repo.latest_tag()
    if latest and latest != current:
        return current, latest
    return current, None


def apply_repo_update(repo: Repo, tag: str | None = None) -> tuple[str | None, str | None]:
    return repo.update(tag)

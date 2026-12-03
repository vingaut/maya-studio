"""Dépôt Maya : clone, adoption, fetch, checkout, mise à jour, rollback.

`git pull` n'est jamais utilisé : sur un tag détaché (le cas normal ici), il échoue. On fait
`git fetch --tags` puis `git checkout <tag>`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .exec import Runner, run

DEFAULT_URL = "https://github.com/mw00/project-maya.git"


class RepoError(Exception):
    """Le dépôt est absent, invalide, modifié, ou une commande git a échoué."""


@dataclass
class RepoStatus:
    path: Path
    exists: bool = False
    is_repo: bool = False
    is_maya: bool = False
    version: str | None = None
    tag: str | None = None
    commit: str | None = None
    dirty: bool = False
    remote: str | None = None
    error: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "exists": self.exists,
            "is_repo": self.is_repo,
            "is_maya": self.is_maya,
            "version": self.version,
            "tag": self.tag,
            "commit": self.commit,
            "dirty": self.dirty,
            "remote": self.remote,
            "error": self.error,
        }


def read_version(path: Path) -> str | None:
    """Lit `VERSION` en retirant le `\\r` historique."""
    try:
        text = (Path(path) / "VERSION").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    value = text.replace("\r", "").strip()
    return value or None


class Repo:
    def __init__(self, path: Path | str, url: str = DEFAULT_URL, runner: Runner = run):
        self.path = Path(path).expanduser()
        self.url = url
        self.runner = runner

    # ------------------------------------------------------------------ lecture
    def _git(self, *args: str) -> tuple[int, str, str]:
        return self.runner(["git", "-C", str(self.path), *args], None)

    def status(self) -> RepoStatus:
        if not self.path.is_dir():
            return RepoStatus(path=self.path, error="dossier absent")
        code, out, _ = self._git("rev-parse", "--is-inside-work-tree")
        if code != 0 or out.strip() != "true":
            return RepoStatus(path=self.path, exists=True, error="pas un dépôt git")
        version = read_version(self.path)
        is_maya = (self.path / "maya.sh").is_file() and version is not None
        _, tag, _ = self._git("describe", "--tags", "--always")
        _, commit, _ = self._git("rev-parse", "HEAD")
        _, porcelain, _ = self._git("status", "--porcelain")
        _, remote, _ = self._git("remote", "get-url", "origin")
        return RepoStatus(
            path=self.path,
            exists=True,
            is_repo=True,
            is_maya=is_maya,
            version=version,
            tag=tag.strip() or None,
            commit=commit.strip()[:12] or None,
            dirty=bool(porcelain.strip()),
            remote=remote.strip() or None,
        )

    def tags(self) -> list[str]:
        code, out, _ = self._git("tag", "--sort=-v:refname")
        if code != 0:
            return []
        return [line.strip() for line in out.splitlines() if line.strip()]

    def latest_tag(self) -> str | None:
        tags = self.tags()
        return tags[0] if tags else None

    # ------------------------------------------------------------------ actions
    def ensure(self, tag: str | None = None, filter_blobs: bool = True) -> RepoStatus:
        """Adopte un dépôt existant, sinon le clone. Idempotent."""
        status = self.status()
        if status.is_repo:
            return self.adopt()
        if status.exists and any(self.path.iterdir()):
            raise RepoError(
                f"{self.path} existe, n'est pas un dépôt git et n'est pas vide"
            )
        return self.clone(tag=tag, filter_blobs=filter_blobs)

    def adopt(self) -> RepoStatus:
        status = self.status()
        if not status.is_repo:
            raise RepoError(f"{self.path} n'est pas un dépôt git")
        if not status.is_maya:
            raise RepoError(
                f"{self.path} ne ressemble pas à Project Maya (maya.sh / VERSION absent)"
            )
        return status

    def clone(self, tag: str | None = None, filter_blobs: bool = True) -> RepoStatus:
        if self.path.exists() and any(self.path.iterdir()):
            return self.adopt()
        command = ["git", "clone", "--no-checkout"]
        if filter_blobs:
            command.append("--filter=blob:none")
        command += [self.url, str(self.path)]
        code, _, err = self.runner(command, None)
        if code != 0:
            raise RepoError(f"git clone a échoué : {err.strip() or code}")
        # un clone --no-checkout a un index vide : `status` le voit « modifié », on ne passe
        # donc pas par checkout() (garde-fou réservé aux dépôts déjà installés)
        code, _, err = self._git("checkout", tag or "HEAD")
        if code != 0:
            raise RepoError(f"git checkout {tag or 'HEAD'} a échoué : {err.strip() or code}")
        return self.status()

    def fetch_tags(self) -> None:
        code, _, err = self._git("fetch", "--tags", "--prune")
        if code != 0:
            raise RepoError(f"git fetch a échoué : {err.strip() or code}")

    def checkout(self, ref: str) -> None:
        status = self.status()
        if status.is_repo and status.dirty:
            raise RepoError(
                "le dépôt a des modifications locales : committer ou stasher avant"
            )
        code, _, err = self._git("checkout", ref)
        if code != 0:
            raise RepoError(f"git checkout {ref} a échoué : {err.strip() or code}")

    def update(self, tag: str | None = None) -> tuple[str | None, str | None]:
        """`fetch` puis `checkout` du tag demandé (ou du plus récent). → (avant, après)."""
        before = self.status().tag
        self.fetch_tags()
        target = tag or self.latest_tag()
        if not target:
            raise RepoError("aucun tag dans le dépôt")
        if target == before:
            return before, before
        self.checkout(target)
        return before, target

    def rollback(self, tag: str) -> None:
        self.checkout(tag)

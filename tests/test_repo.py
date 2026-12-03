from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from maya_studio.core.repo import Repo, RepoError, read_version


def git(path: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *args],
        cwd=path,
        check=True,
        capture_output=True,
    )


def make_repo(path: Path, version: str = "1.1.91", tag: str = "v1.1.91") -> Path:
    path.mkdir(parents=True)
    (path / "maya.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (path / "VERSION").write_text(version + "\n", encoding="utf-8")
    git(path, "init", "-q")
    git(path, "add", ".")
    git(path, "commit", "-qm", "init")
    git(path, "tag", tag)
    return path


def test_status_and_adopt(tmp_path: Path) -> None:
    path = make_repo(tmp_path / "maya")
    status = Repo(path).adopt()
    assert status.is_maya
    assert status.version == "1.1.91"
    assert status.tag == "v1.1.91"
    assert not status.dirty


def test_version_strips_crlf(tmp_path: Path) -> None:
    path = tmp_path / "m"
    path.mkdir()
    (path / "VERSION").write_bytes(b"1.1.50\r\n")
    assert read_version(path) == "1.1.50"


def test_clone_local(tmp_path: Path) -> None:
    origin = make_repo(tmp_path / "origin")
    target = tmp_path / "clone"
    status = Repo(target, url=str(origin)).clone(filter_blobs=False)
    assert status.is_maya
    assert status.version == "1.1.91"
    assert (target / "maya.sh").is_file()


def test_update_and_rollback(tmp_path: Path) -> None:
    origin = make_repo(tmp_path / "origin")
    repo = Repo(tmp_path / "clone", url=str(origin))
    repo.clone(filter_blobs=False)

    (origin / "VERSION").write_text("1.1.92\n", encoding="utf-8")
    git(origin, "add", "VERSION")
    git(origin, "commit", "-qm", "bump")
    git(origin, "tag", "v1.1.92")

    before, after = repo.update("v1.1.92")
    assert (before, after) == ("v1.1.91", "v1.1.92")
    assert repo.status().version == "1.1.92"

    repo.rollback("v1.1.91")
    assert repo.status().version == "1.1.91"


def test_not_maya(tmp_path: Path) -> None:
    path = tmp_path / "plain"
    path.mkdir()
    (path / "x").write_text("x", encoding="utf-8")
    git(path, "init", "-q")
    git(path, "add", ".")
    git(path, "commit", "-qm", "x")
    with pytest.raises(RepoError):
        Repo(path).adopt()


def test_dirty_blocks_checkout(tmp_path: Path) -> None:
    path = make_repo(tmp_path / "maya")
    (path / "maya.sh").write_text("changed\n", encoding="utf-8")
    with pytest.raises(RepoError):
        Repo(path).checkout("v1.1.91")


def test_ensure_clones_only_when_missing(tmp_path: Path) -> None:
    origin = make_repo(tmp_path / "origin")
    repo = Repo(tmp_path / "clone", url=str(origin))
    first = repo.ensure(filter_blobs=False)
    second = repo.ensure(filter_blobs=False)
    assert first.is_maya and second.is_maya

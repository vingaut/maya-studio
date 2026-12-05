from __future__ import annotations

import hashlib
import http.server
import tarfile
import threading
from pathlib import Path

import pytest

from maya_studio import paths
from maya_studio.core import updater


def make_tarball(tmp_path: Path, version: str) -> Path:
    root = tmp_path / f"pkg-{version}" / "maya-studio"
    root.mkdir(parents=True)
    executable = root / "maya-studio"
    executable.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
    executable.chmod(0o755)
    (root / "_internal").mkdir()
    archive = tmp_path / f"maya-studio-{version}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root, arcname="maya-studio")
    return archive


def make_install(tmp_path: Path) -> updater.StudioInstall:
    root = tmp_path / "studio"
    return updater.StudioInstall(
        root=root, current=root / "current", bin_link=tmp_path / "bin" / "maya-studio"
    )


def test_version_key() -> None:
    assert updater.version_key("2.0.0.dev0") < updater.version_key("2.0.0")
    assert updater.version_key("2.0.0") < updater.version_key("2.0.1")
    assert updater.version_key("2.0.0rc1") < updater.version_key("2.0.0")
    assert updater.version_key("v2.0.1") == updater.version_key("2.0.1")
    assert updater.is_newer("v2.0.1", "2.0.0")


def test_manifest_roundtrip() -> None:
    data = {
        "schema": 1,
        "channel": "stable",
        "version": "2.0.1",
        "url": "https://example/x.tar.gz",
        "sha256": "a" * 64,
        "min_maya": "1.2.0",
        "notes": "notes",
    }
    manifest = updater.UpdateManifest.from_dict(data)
    assert manifest.version == "2.0.1"
    assert manifest.as_dict()["sha256"] == "a" * 64


def test_manifest_incomplete() -> None:
    with pytest.raises(updater.UpdateError):
        updater.UpdateManifest.from_dict({"version": "1"})


def test_check_studio_update(monkeypatch) -> None:
    manifest = updater.UpdateManifest(version="2.0.1", url="x", sha256="a")
    monkeypatch.setattr(updater, "fetch_manifest", lambda url=updater.MANIFEST_URL: manifest)
    assert updater.check_studio_update(current="2.0.0") is manifest
    assert updater.check_studio_update(current="2.0.1") is None


def test_sha256_file(tmp_path: Path) -> None:
    path = tmp_path / "f"
    path.write_bytes(b"hello")
    assert updater.sha256_file(path) == hashlib.sha256(b"hello").hexdigest()


def test_download(tmp_path: Path) -> None:
    payload = b"hello world" * 1000

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        dest = tmp_path / "file.bin"
        digest = hashlib.sha256(payload).hexdigest()
        updater.download(f"http://127.0.0.1:{port}/f", dest, digest)
        assert dest.read_bytes() == payload
    finally:
        server.shutdown()
        server.server_close()


def test_download_bad_sha(tmp_path: Path) -> None:
    payload = b"data"

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(updater.UpdateError):
            updater.download(
                f"http://127.0.0.1:{port}/f", tmp_path / "file.bin", "0" * 64
            )
        assert not (tmp_path / "file.bin").exists()
    finally:
        server.shutdown()
        server.server_close()


def test_install_and_rollback(tmp_path: Path) -> None:
    install = make_install(tmp_path)
    archive1 = make_tarball(tmp_path, "2.0.0")
    archive2 = make_tarball(tmp_path, "2.0.1")

    updater.install_archive(archive1, "2.0.0", install)
    assert install.current_version() == "2.0.0"
    assert install.bin_link.is_symlink()

    updater.install_archive(archive2, "2.0.1", install)
    assert install.current_version() == "2.0.1"

    assert updater.rollback(install) == "2.0.0"
    assert install.current_version() == "2.0.0"


def test_prune_keeps_two(tmp_path: Path) -> None:
    install = make_install(tmp_path)
    for version in ("2.0.0", "2.0.1", "2.0.2"):
        updater.install_archive(make_tarball(tmp_path, version), version, install)
    names = sorted(path.name for path in install.versions())
    assert names == ["2.0.1", "2.0.2"]


def test_install_kind(tmp_path: Path) -> None:
    assert updater.install_kind("/opt/maya-studio/maya-studio") == "deb"
    assert updater.install_kind(tmp_path / "maya-studio") == "portable"
    managed = paths.data_dir() / "studio" / "versions" / "2.0.0" / "maya-studio"
    assert updater.install_kind(managed) == "user"


def test_verify_signature_without_signature(tmp_path: Path) -> None:
    manifest = updater.UpdateManifest(version="2.0.1", url="x", sha256="a")
    ok, message = updater.verify_signature(manifest, tmp_path / "x")
    assert not ok
    assert "non signé" in message

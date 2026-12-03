from __future__ import annotations

import os
import stat
from pathlib import Path

from maya_studio.core import secrets


def test_file_fallback(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(secrets, "keyring_available", lambda: False)
    assert secrets.set_token("hf_abcdefghijklmnop") == "file"
    token, source = secrets.get_token(legacy=tmp_path / "none")
    assert token == "hf_abcdefghijklmnop"
    assert source == "file"
    assert stat.S_IMODE(os.stat(secrets.token_file()).st_mode) == 0o600


def test_env_has_priority(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HF_TOKEN", "hf_env")
    token, source = secrets.get_token(legacy=tmp_path / "none")
    assert token == "hf_env"
    assert source == "env:HF_TOKEN"


def test_delete(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(secrets, "keyring_available", lambda: False)
    secrets.set_token("hf_x")
    secrets.delete_token()
    assert not secrets.token_file().exists()
    token, source = secrets.get_token(legacy=tmp_path / "none")
    assert token is None
    assert source == "none"


def test_masked() -> None:
    assert "…" in secrets.masked("hf_abcdefghijklmnop")
    assert secrets.masked(None) == ""


def test_cli_token_is_opt_in(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(secrets, "keyring_available", lambda: False)
    legacy = tmp_path / "token"
    legacy.write_text("hf_legacy_token_value\n", encoding="utf-8")

    token, source = secrets.get_token(legacy=legacy)
    assert token is None
    assert source == "none"

    token, source = secrets.get_token(legacy=legacy, allow_cli_token=True)
    assert token == "hf_legacy_token_value"
    assert source == "huggingface"


def test_import_cli_token(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(secrets, "keyring_available", lambda: False)
    legacy = tmp_path / "token"
    legacy.write_text("hf_legacy_token_value\n", encoding="utf-8")

    assert secrets.import_cli_token(legacy=legacy) == "file"
    token, source = secrets.get_token(legacy=tmp_path / "none")
    assert token == "hf_legacy_token_value"
    assert source == "file"

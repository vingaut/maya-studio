from __future__ import annotations

from pathlib import Path

from maya_studio import security
from maya_studio.core.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def test_repo_has_no_secrets() -> None:
    findings = security.scan_repo(ROOT)
    assert findings == [], "\n".join(str(item) for item in findings)


def test_scanner_detects_a_token(tmp_path: Path) -> None:
    path = tmp_path / "leak.txt"
    path.write_text("token = " + "hf_" + "a" * 40 + "\n", encoding="utf-8")
    assert security.scan_file(path)


def test_binary_scan(tmp_path: Path) -> None:
    path = tmp_path / "binary"
    path.write_bytes(b"\x00\x01" + b"hf_" + b"b" * 40)
    assert security.scan_binary(path)


def test_settings_never_hold_a_token() -> None:
    data = Settings.load().as_dict()
    assert "hf_" not in str(data)

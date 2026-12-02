from __future__ import annotations

import json
import zipfile
from pathlib import Path

from helpers import snapshot
from maya_studio.core import diagnostics
from maya_studio.core.settings import Settings
from maya_studio.core.state import State


def test_redact() -> None:
    assert "…" in diagnostics.redact("token hf_abcdefghijklmnop")
    assert "…" in diagnostics.redact("Authorization: Bearer abc.def.ghi")
    assert "…" in diagnostics.redact('api_key: "secret"')


def test_export_zip(tmp_path: Path) -> None:
    settings = Settings.load()
    state = State.load()
    report = diagnostics.build_report(settings, state, snapshot())
    target = diagnostics.export_zip(tmp_path / "report.zip", report)
    with zipfile.ZipFile(target) as archive:
        data = json.loads(archive.read("report.json"))
    assert data["studio"]["version"]
    assert "settings" in data
    assert "state" in data

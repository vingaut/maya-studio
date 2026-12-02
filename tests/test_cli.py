from __future__ import annotations

import json

from helpers import gpu, snapshot
from maya_studio import cli
from maya_studio.core import hardware


def test_detect_json(monkeypatch, capsys) -> None:
    monkeypatch.setattr(hardware, "snapshot", lambda: snapshot(gpu(0, "GPU-a")))
    code = cli.main(["--detect", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["selection"]["indices"] == [0]
    assert payload["hardware"]["gpu_count"] == 1


def test_startup_json(monkeypatch, capsys) -> None:
    monkeypatch.setattr(hardware, "snapshot", lambda: snapshot(gpu(0, "GPU-a")))
    code = cli.main(["--startup", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state_step"] == "HARDWARE_CHECKED"


def test_status_json(monkeypatch, capsys) -> None:
    monkeypatch.setattr(hardware, "snapshot", lambda: snapshot(gpu(0, "GPU-a")))
    code = cli.main(["--status", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"]["step"] == "NEW"
    assert payload["selection"]["indices"] == [0]

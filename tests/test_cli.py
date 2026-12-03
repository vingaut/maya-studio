from __future__ import annotations

import json

from helpers import gpu, snapshot
from maya_studio import cli
from maya_studio.core import hardware
from maya_studio.core import probe as probe_module
from maya_studio.core import toolchain as toolchain_module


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


def test_catalog(capsys) -> None:
    code = cli.main(["--catalog"])
    assert code == 0
    output = capsys.readouterr().out
    assert "glm-maya-s" in output
    assert len(output.splitlines()) == 33


def test_probe_json(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        probe_module,
        "run_check",
        lambda repo, **kwargs: probe_module.ProbeResult(ok=True, verdict="ok"),
    )
    code = cli.main(["--probe", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True


def test_toolchain_json(monkeypatch, capsys) -> None:
    report = toolchain_module.ToolchainReport(
        packages={},
        missing=[],
        cuda={"found": True, "version": "13.1", "nvcc": "/usr/local/cuda/bin/nvcc"},
        driver="595.99.02",
        recommended_cuda="13.1",
        driver_ok=True,
        pkexec=True,
        warnings=[],
    )
    monkeypatch.setattr(toolchain_module, "detect", lambda: report)
    code = cli.main(["--toolchain", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["driver"] == "595.99.02"


def test_bootstrap_dry_run_json(monkeypatch, capsys) -> None:
    monkeypatch.setattr(hardware, "snapshot", lambda: snapshot(gpu(0, "GPU-a")))
    code = cli.main(
        ["--bootstrap", "--model", "glm-maya-xs", "--dry-run", "--json"]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert [step["name"] for step in payload["steps"]] == [
        "repo",
        "probe",
        "setup",
        "config",
    ]


def test_start_refuses_when_a_server_already_answers(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        cli, "health", lambda host, port: {"status": "ok", "model": "already"}
    )
    code = cli.main(["--start"])
    assert code == 1
    assert "répond déjà" in capsys.readouterr().err

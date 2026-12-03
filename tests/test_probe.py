from __future__ import annotations

from pathlib import Path

from maya_studio.core import probe

CHECK_TEXT = """
=== Step 1: checking this PC ===
  NVIDIA GPUs:
    GPU 0 (Quadro RTX 5000, 16 GB) - can be used
    GPU 1 (Quadro RTX 6000, 24 GB) - can be used
  [ok] using GPU 1 (Quadro RTX 6000, 24 GB) + GPU 0 (Quadro RTX 5000, 16 GB)
  [ok] CUDA toolkit 13.1: /usr/local/cuda/bin/nvcc
  [ok] NVIDIA driver 595.99.02
  [ok] RAM: 750 GB, 700 GB available now
  [!]  systemd-oomd is running: it can end the session
This PC can run Maya. Run ./maya.sh without --check to set it up.
"""


def test_parse_check() -> None:
    result = probe.parse_check(CHECK_TEXT)
    assert result.ok
    assert result.verdict == "ok"
    assert [gpu["index"] for gpu in result.gpus] == [0, 1]
    assert result.gpus[1]["vram_gb"] == 24.0
    assert result.cuda == "13.1"
    assert result.nvcc == "/usr/local/cuda/bin/nvcc"
    assert result.driver == "595.99.02"
    assert result.ram_gb == 750.0
    assert any("systemd-oomd" in warning for warning in result.warnings)
    assert result.steps == [(1, "checking this PC")]


def test_parse_failure() -> None:
    result = probe.parse_check("This PC cannot run Maya: no NVIDIA GPU")
    assert not result.ok
    assert result.verdict == "cannot"


def test_run_check(tmp_path: Path) -> None:
    script = tmp_path / "maya.sh"
    script.write_text("#!/bin/sh\necho 'This PC can run Maya.'\n", encoding="utf-8")
    script.chmod(0o755)
    result = probe.run_check(tmp_path)
    assert result.ok
    assert "This PC can run Maya." in result.raw


def test_run_check_missing(tmp_path: Path) -> None:
    result = probe.run_check(tmp_path)
    assert not result.ok
    assert result.error

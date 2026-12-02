from __future__ import annotations

from pathlib import Path

from helpers import FakeRunner, NVIDIA_CSV
from maya_studio.core import hardware


def test_parse_nvidia_csv() -> None:
    gpus = hardware.parse_nvidia_csv(NVIDIA_CSV)
    assert len(gpus) == 3
    assert gpus[1].name == "Quadro RTX 6000"
    assert gpus[1].vram_mib == 24576
    assert gpus[1].cc == (7, 5)
    assert gpus[0].uuid == "GPU-aaaa"


def test_parse_name_with_comma() -> None:
    text = "0, GPU-a, 00000000:01:00.0, NVIDIA A100, 80GB, 81920, 0, 8.0, 595.1\n"
    gpus = hardware.parse_nvidia_csv(text)
    assert gpus[0].name == "NVIDIA A100, 80GB"
    assert gpus[0].vram_mib == 81920
    assert gpus[0].cc == (8, 0)


def test_detect_gpus() -> None:
    runner = FakeRunner(
        {
            "nvidia-smi": NVIDIA_CSV,
            "lspci": "01:00.0 VGA compatible controller: NVIDIA Corporation GA102\n",
        }
    )
    gpus, warnings = hardware.detect_gpus(runner)
    assert len(gpus) == 3
    assert warnings == []


def test_detect_gpus_phantom() -> None:
    lspci = "\n".join(
        f"{index:02x}:00.0 3D controller: NVIDIA Corporation GA100" for index in range(4)
    )
    gpus, warnings = hardware.detect_gpus(
        FakeRunner({"nvidia-smi": NVIDIA_CSV, "lspci": lspci})
    )
    assert len(gpus) == 3
    assert any("fantôme" in warning for warning in warnings)


def test_detect_gpus_without_nvidia() -> None:
    gpus, warnings = hardware.detect_gpus(FakeRunner({}))
    assert len(gpus) == 0
    assert warnings


def test_detect_ram(tmp_path: Path) -> None:
    (tmp_path / "meminfo").write_text(
        "MemTotal:       786432000 kB\nMemAvailable:   300000000 kB\n", encoding="utf-8"
    )
    ram = hardware.detect_ram(tmp_path)
    assert ram["total_gib"] == 750.0
    assert ram["available_gib"] == 286.1


def test_detect_cuda(tmp_path: Path, monkeypatch) -> None:
    nvcc = tmp_path / "cuda" / "bin" / "nvcc"
    nvcc.parent.mkdir(parents=True)
    nvcc.write_text("", encoding="utf-8")
    monkeypatch.setenv("CUDA_PATH", str(tmp_path / "cuda"))
    monkeypatch.setattr(hardware.shutil, "which", lambda name: None)
    runner = FakeRunner({str(nvcc): "Cuda compilation tools, release 13.1, V13.1.80"})
    info = hardware.detect_cuda(runner)
    assert info["found"] is True
    assert info["version"] == "13.1"
    assert info["nvcc"] == str(nvcc)


def test_detect_cuda_absent(monkeypatch) -> None:
    monkeypatch.setattr(hardware.shutil, "which", lambda name: None)
    monkeypatch.delenv("CUDA_PATH", raising=False)
    monkeypatch.setattr(Path, "exists", lambda self: False)
    info = hardware.detect_cuda(FakeRunner({}))
    assert info["found"] is False
    assert info["version"] is None


def test_snapshot() -> None:
    runner = FakeRunner({"nvidia-smi": NVIDIA_CSV})
    snap = hardware.snapshot(run=runner)
    assert snap["gpu_count"] == 3
    assert snap["driver"] == "595.99.02"
    assert snap["ram_gib"] > 0
    assert "warnings" in snap

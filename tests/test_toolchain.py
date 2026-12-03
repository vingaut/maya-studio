from __future__ import annotations

from helpers import FakeRunner
from maya_studio.core import toolchain


def test_parse_version() -> None:
    assert toolchain.parse_version("595.99.02") == (595, 99, 2)
    assert toolchain.parse_version("535") == (535, 0, 0)
    assert toolchain.parse_version(None) == (0, 0, 0)


def test_driver_supports() -> None:
    assert toolchain.driver_supports("595.99.02", "13.1")
    assert not toolchain.driver_supports("580.0", "13.1")
    assert toolchain.driver_supports("580.95.05", "13.0")
    assert not toolchain.driver_supports(None, "12.4")


def test_recommended_cuda() -> None:
    assert toolchain.recommended_cuda("595.99.02") == "13.1"
    assert toolchain.recommended_cuda("550.54.14") == "12.4"
    assert toolchain.recommended_cuda("535.54.03") == "12.2"
    assert toolchain.recommended_cuda(None) is None


def test_package_installed() -> None:
    assert toolchain.package_installed(
        "git", FakeRunner({"dpkg-query": "install ok installed"})
    )
    assert not toolchain.package_installed(
        "git", FakeRunner({"dpkg-query": "deinstall ok config-files"})
    )


def test_install_command() -> None:
    command = toolchain.install_command(["git", "cmake"])
    assert command[:3] == ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive"]
    assert command[3:6] == ["apt-get", "install", "-y"]
    assert command[-2:] == ["git", "cmake"]
    assert toolchain.install_command(["git"], use_pkexec=False)[0] == "sudo"


def test_detect_missing() -> None:
    runner = FakeRunner({"dpkg-query": (1, "", "no"), "nvidia-smi": ""})
    report = toolchain.detect(runner)
    assert report.missing
    assert report.driver is None
    assert not report.ok


def test_detect_with_driver(monkeypatch) -> None:
    monkeypatch.delenv("CUDA_PATH", raising=False)
    runner = FakeRunner(
        {
            "dpkg-query": "install ok installed",
            "nvidia-smi": "595.99.02\n",
        }
    )
    report = toolchain.detect(runner)
    assert report.missing == []
    assert report.driver == "595.99.02"
    assert report.recommended_cuda == "13.1"
    assert report.driver_ok is True
    assert any("CUDA toolkit absent" in warning for warning in report.warnings)

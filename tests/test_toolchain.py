from __future__ import annotations

from pathlib import Path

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


DRIVERS_TEXT = """
== /sys/devices/pci0000:3a/0000:3a:00.0/0000:3b:00.0 ==
modalias : pci:v000010DEd00001EB0sv00001028sd0000129Fbc03sc00i00
vendor   : NVIDIA Corporation
model    : TU104GL [Quadro RTX 5000]
driver   : nvidia-driver-620-server-open - distro non-free
driver   : nvidia-driver-595-open - distro non-free
driver   : nvidia-driver-620-open - distro non-free recommended
driver   : xserver-xorg-video-nouveau - distro free builtin
"""


def test_cuda_repo_slug() -> None:
    assert toolchain.cuda_repo_slug("26.04") == "ubuntu2604"
    assert toolchain.cuda_repo_slug("24.04") == "ubuntu2404"


def test_cuda_commands() -> None:
    commands = toolchain.cuda_commands("13.1", distro="26.04")
    assert commands[0][0] == "curl"
    assert "ubuntu2604" in commands[0][2]
    assert commands[1][:2] == ("pkexec", "dpkg")
    assert commands[-1][-1] == "cuda-toolkit-13-1"


def test_parse_ubuntu_drivers() -> None:
    parsed = toolchain.parse_ubuntu_drivers(DRIVERS_TEXT)
    assert parsed["recommended"] == "nvidia-driver-620-open"
    assert len(parsed["packages"]) == 4


def test_driver_plan() -> None:
    runner = FakeRunner(
        {"ubuntu-drivers": DRIVERS_TEXT, "nvidia-smi": "595.99.02\n"}
    )
    plan = toolchain.driver_plan(runner)
    assert plan.installed == "595.99.02"
    assert plan.recommended == "nvidia-driver-620-open"


def test_limits_command() -> None:
    command = toolchain.limits_command(Path("/tmp/x.conf"))
    assert command[0] == "pkexec"
    assert "install" in command
    assert command[-1].endswith("99-maya.conf")


def test_oomd_command() -> None:
    assert toolchain.oomd_stop_command() == [
        "pkexec",
        "systemctl",
        "stop",
        "systemd-oomd",
    ]


def test_plan_fixes() -> None:
    report = toolchain.ToolchainReport(
        packages={"cmake": False},
        missing=["cmake"],
        cuda={"found": False},
        driver="550.0",
        recommended_cuda="12.4",
        driver_ok=False,
        pkexec=True,
        warnings=[],
    )
    driver = toolchain.DriverPlan(
        installed="550.0", recommended="nvidia-driver-620-open", packages=[]
    )
    fixes = toolchain.plan_fixes(
        report,
        driver=driver,
        memlock={"unlimited": False},
        oomd="active",
        distro="26.04",
    )
    assert [fix.key for fix in fixes] == [
        "packages",
        "cuda",
        "driver",
        "memlock",
        "oomd",
    ]
    assert any(fix.requires_reboot for fix in fixes if fix.key == "driver")
    assert any(fix.requires_relogin for fix in fixes if fix.key == "memlock")


def test_plan_fixes_empty() -> None:
    report = toolchain.ToolchainReport(
        packages={},
        missing=[],
        cuda={"found": True, "version": "13.1"},
        driver="595.99.02",
        recommended_cuda="13.1",
        driver_ok=True,
        pkexec=True,
        warnings=[],
    )
    fixes = toolchain.plan_fixes(
        report,
        driver=toolchain.DriverPlan("595.99.02", None, []),
        memlock={"unlimited": True},
        oomd="inactive",
    )
    assert fixes == []


def test_apply_fix_stream(monkeypatch) -> None:
    calls = []

    def fake(command, on_line=None, timeout=0):
        calls.append(tuple(command))
        if on_line:
            on_line("ok")
        return 0, ["ok"]

    monkeypatch.setattr(toolchain, "run_stream", fake)
    fix = toolchain.Fix("x", "X", "", (("echo", "a"), ("echo", "b")))
    code, lines = toolchain.apply_fix(fix)
    assert code == 0
    assert len(calls) == 2
    assert "ok" in lines


def test_apply_fix_stops_on_failure(monkeypatch) -> None:
    calls = []

    def fake(command, on_line=None, timeout=0):
        calls.append(tuple(command))
        return (1, ["fail"]) if command[-1] == "b" else (0, ["ok"])

    monkeypatch.setattr(toolchain, "run_stream", fake)
    fix = toolchain.Fix("x", "X", "", (("echo", "a"), ("echo", "b"), ("echo", "c")))
    code, _lines = toolchain.apply_fix(fix)
    assert code == 1
    assert calls == [("echo", "a"), ("echo", "b")]

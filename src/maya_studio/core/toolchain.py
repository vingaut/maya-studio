"""Détection et installation de la toolchain (paquets, CUDA, driver)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Any

from . import hardware
from .exec import Runner, run

PACKAGES: tuple[str, ...] = (
    "git",
    "curl",
    "ca-certificates",
    "jq",
    "build-essential",
    "cmake",
    "ninja-build",
    "python3",
    "python3-venv",
    "python3-pip",
    "pciutils",
    "libsecret-tools",
)

#: Driver NVIDIA minimum par toolkit CUDA (documentation NVIDIA, table 3).
CUDA_MIN_DRIVER: dict[str, tuple[int, int, int]] = {
    "13.1": (590, 44, 1),
    "13.0": (580, 65, 6),
    "12.9": (575, 51, 3),
    "12.8": (570, 26, 0),
    "12.4": (550, 54, 14),
    "12.2": (535, 54, 3),
}


def parse_version(text: str | None) -> tuple[int, int, int]:
    if not text:
        return (0, 0, 0)
    parts: list[int] = []
    for piece in str(text).replace("-", ".").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if digits:
            parts.append(int(digits))
        if len(parts) == 3:
            break
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2])


def driver_supports(driver: str | None, cuda: str) -> bool:
    minimum = CUDA_MIN_DRIVER.get(cuda)
    if minimum is None or not driver:
        return False
    return parse_version(driver) >= minimum


def recommended_cuda(driver: str | None) -> str | None:
    if not driver:
        return None
    for cuda in sorted(CUDA_MIN_DRIVER, key=parse_version, reverse=True):
        if driver_supports(driver, cuda):
            return cuda
    return None


def package_installed(name: str, runner: Runner = run) -> bool:
    code, out, _ = runner(["dpkg-query", "-W", "-f=${Status}", name], None)
    return code == 0 and "install ok installed" in out


def detect_driver(runner: Runner = run) -> str | None:
    code, out, _ = runner(
        ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"], None
    )
    if code != 0 or not out.strip():
        return None
    return out.strip().splitlines()[0].strip() or None


@dataclass
class ToolchainReport:
    packages: dict[str, bool]
    missing: list[str]
    cuda: dict[str, Any]
    driver: str | None
    recommended_cuda: str | None
    driver_ok: bool
    pkexec: bool
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return (
            not self.missing
            and bool(self.driver)
            and bool(self.cuda.get("found"))
            and self.driver_ok
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "packages": self.packages,
            "missing": self.missing,
            "cuda": self.cuda,
            "driver": self.driver,
            "recommended_cuda": self.recommended_cuda,
            "driver_ok": self.driver_ok,
            "pkexec": self.pkexec,
            "warnings": self.warnings,
        }


def detect(runner: Runner = run) -> ToolchainReport:
    packages = {name: package_installed(name, runner) for name in PACKAGES}
    missing = [name for name, installed in packages.items() if not installed]
    cuda = hardware.detect_cuda(lambda cmd: runner(cmd, None))
    driver = detect_driver(runner)
    recommended = recommended_cuda(driver)
    driver_ok = bool(
        driver
        and (
            not cuda.get("version")
            or driver_supports(driver, str(cuda["version"]))
        )
    )
    pkexec = shutil.which("pkexec") is not None

    warnings: list[str] = []
    if missing:
        warnings.append("paquets manquants : " + ", ".join(missing))
    if not driver:
        warnings.append("driver NVIDIA absent")
    if driver and not cuda.get("found"):
        warnings.append("CUDA toolkit absent (nvcc introuvable)")
    if driver and cuda.get("version") and not driver_supports(driver, str(cuda["version"])):
        minimum = CUDA_MIN_DRIVER.get(str(cuda["version"]))
        wanted = ".".join(str(part) for part in minimum) if minimum else "?"
        warnings.append(
            f"driver {driver} trop ancien pour CUDA {cuda['version']} "
            f"(minimum {wanted}) : installer un driver plus récent ou un toolkit plus ancien"
        )
    if not pkexec:
        warnings.append("pkexec absent : l'installation des paquets sera manuelle")

    return ToolchainReport(
        packages=packages,
        missing=missing,
        cuda=cuda,
        driver=driver,
        recommended_cuda=recommended,
        driver_ok=driver_ok,
        pkexec=pkexec,
        warnings=warnings,
    )


def install_command(packages: list[str] | tuple[str, ...], use_pkexec: bool = True) -> list[str]:
    base = ["apt-get", "install", "-y", "--no-install-recommends", *packages]
    if use_pkexec:
        return ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive", *base]
    return ["sudo", "env", "DEBIAN_FRONTEND=noninteractive", *base]


def install(
    packages: list[str] | tuple[str, ...],
    runner: Runner = run,
    use_pkexec: bool = True,
    dry_run: bool = False,
) -> tuple[int, str, str]:
    command = install_command(packages, use_pkexec=use_pkexec)
    if dry_run:
        return 0, " ".join(command), ""
    return runner(command, None)

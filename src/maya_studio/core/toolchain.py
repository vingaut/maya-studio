"""Détection et installation de la toolchain (paquets, CUDA, driver, limits, oomd)."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from . import hardware
from .exec import Runner, run
from .process import Process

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

LIMITS_PATH = "/etc/security/limits.d/99-maya.conf"
LIMITS_TEXT = (
    "# Maya Studio — memlock pour l'Engram de DeepSeek\n"
    "*    soft    memlock    unlimited\n"
    "*    hard    memlock    unlimited\n"
)

CUDA_KEYRING = "/tmp/cuda-keyring_1.1-1_all.deb"


# --------------------------------------------------------------------------- versions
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


def os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"')
    except OSError:
        pass
    return values


def cuda_repo_slug(distro: str | None = None) -> str:
    version = distro or os_release().get("VERSION_ID", "")
    digits = "".join(ch for ch in version if ch.isdigit())[:4]
    return f"ubuntu{digits}" if digits else "ubuntu2404"


def cuda_toolkit_package(version: str) -> str:
    return "cuda-toolkit-" + version.replace(".", "-")


def cuda_commands(
    version: str, distro: str | None = None, keyring: str = CUDA_KEYRING
) -> list[tuple[str, ...]]:
    """Les commandes d'installation du toolkit, dépôt NVIDIA inclus."""
    slug = cuda_repo_slug(distro)
    url = (
        "https://developer.download.nvidia.com/compute/cuda/repos/"
        f"{slug}/x86_64/cuda-keyring_1.1-1_all.deb"
    )
    return [
        ("curl", "-fsSL", url, "-o", keyring),
        ("pkexec", "dpkg", "-i", keyring),
        ("pkexec", "apt-get", "update"),
        ("pkexec", "apt-get", "install", "-y", cuda_toolkit_package(version)),
    ]


# --------------------------------------------------------------------------- paquets / driver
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
class DriverPlan:
    installed: str | None
    recommended: str | None
    packages: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "installed": self.installed,
            "recommended": self.recommended,
            "packages": self.packages,
        }


def parse_ubuntu_drivers(text: str) -> dict[str, Any]:
    packages: list[dict[str, Any]] = []
    recommended = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.lower().startswith("driver"):
            continue
        _, _, rest = stripped.partition(":")
        rest = rest.strip()
        name = rest.split(" - ", 1)[0].strip()
        if not name:
            continue
        is_recommended = "recommended" in rest.lower()
        packages.append({"name": name, "recommended": is_recommended})
        if is_recommended and recommended is None:
            recommended = name
    return {"recommended": recommended, "packages": packages}


def driver_plan(runner: Runner = run) -> DriverPlan:
    code, out, _ = runner(["ubuntu-drivers", "devices"], None)
    parsed = (
        parse_ubuntu_drivers(out)
        if code == 0
        else {"recommended": None, "packages": []}
    )
    return DriverPlan(
        installed=detect_driver(runner),
        recommended=parsed["recommended"],
        packages=parsed["packages"],
    )


def driver_install_command(package: str) -> list[str]:
    return ["pkexec", "ubuntu-drivers", "install", package]


# --------------------------------------------------------------------------- limits / oomd
def limits_temp_file() -> Path:
    path = Path(tempfile.gettempdir()) / "maya-studio-99-limits.conf"
    path.write_text(LIMITS_TEXT, encoding="utf-8")
    path.chmod(0o600)
    return path


def limits_command(path: Path | None = None) -> list[str]:
    source = path or limits_temp_file()
    return ["pkexec", "install", "-m", "0644", str(source), LIMITS_PATH]


def oomd_stop_command() -> list[str]:
    return ["pkexec", "systemctl", "stop", "systemd-oomd"]


# --------------------------------------------------------------------------- rapport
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


# --------------------------------------------------------------------------- corrections
@dataclass(frozen=True)
class Fix:
    key: str
    title: str
    detail: str
    commands: tuple[tuple[str, ...], ...]
    requires_reboot: bool = False
    requires_relogin: bool = False
    optional: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "detail": self.detail,
            "commands": [list(command) for command in self.commands],
            "requires_reboot": self.requires_reboot,
            "requires_relogin": self.requires_relogin,
            "optional": self.optional,
        }


def plan_fixes(
    report: ToolchainReport,
    driver: DriverPlan | None = None,
    memlock: dict[str, Any] | None = None,
    oomd: str | None = None,
    distro: str | None = None,
) -> list[Fix]:
    fixes: list[Fix] = []

    if report.missing:
        fixes.append(
            Fix(
                "packages",
                "Paquets système",
                ", ".join(report.missing),
                (tuple(install_command(report.missing)),),
            )
        )

    cuda = report.cuda or {}
    if not cuda.get("found"):
        version = report.recommended_cuda or "13.1"
        fixes.append(
            Fix(
                "cuda",
                f"CUDA toolkit {version}",
                f"dépôt NVIDIA {cuda_repo_slug(distro)} + apt",
                tuple(cuda_commands(version, distro=distro)),
            )
        )

    driver = driver or driver_plan()
    if not report.driver or not report.driver_ok:
        if driver.recommended:
            fixes.append(
                Fix(
                    "driver",
                    f"Driver {driver.recommended}",
                    "ubuntu-drivers install",
                    (tuple(driver_install_command(driver.recommended)),),
                    requires_reboot=True,
                )
            )
        else:
            fixes.append(
                Fix(
                    "driver",
                    "Driver NVIDIA",
                    "aucun paquet recommandé par ubuntu-drivers",
                    (),
                    requires_reboot=True,
                )
            )

    memlock = memlock if memlock is not None else hardware.detect_memlock()
    if not memlock.get("unlimited"):
        fixes.append(
            Fix(
                "memlock",
                "memlock illimité",
                f"écrit {LIMITS_PATH}",
                (tuple(limits_command()),),
                requires_relogin=True,
            )
        )

    oomd = oomd if oomd is not None else hardware.detect_oomd()
    if oomd == "active":
        fixes.append(
            Fix(
                "oomd",
                "systemd-oomd actif",
                "peut tuer un chargement de 500 Go ; arrêt non persistant",
                (tuple(oomd_stop_command()),),
                optional=True,
            )
        )

    return fixes


def run_stream(
    command: Iterable[str],
    on_line: Callable[[str], None] | None = None,
    timeout: float = 3600.0,
) -> tuple[int, list[str]]:
    """Exécute une commande en streamant sa sortie (pkexec inclus)."""
    process = Process(command, on_line=on_line).start()
    try:
        code = process.wait(timeout=timeout)
    except BaseException:
        process.stop(timeout=10)
        raise
    return int(code or 0), process.lines


def apply_fix(
    fix: Fix,
    on_line: Callable[[str], None] | None = None,
    timeout: float = 3600.0,
) -> tuple[int, list[str]]:
    lines: list[str] = []
    for command in fix.commands:
        if on_line is not None:
            on_line("> " + " ".join(command))
        code, output = run_stream(command, on_line=on_line, timeout=timeout)
        lines.extend(output)
        if code != 0:
            return code, lines
    return 0, lines

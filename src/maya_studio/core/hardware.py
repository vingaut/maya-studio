"""Détection matérielle : GPU, RAM, disques, CUDA, driver, memlock, oomd.

Tout est relu à chaque démarrage. Les fonctions acceptent un `runner` injectable
(`(commande) -> (code, stdout, stderr)`) pour être testables sans GPU.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

from .gpus import Gpu, GpuSet, MIN_CC

Runner = Callable[[Sequence[str]], "tuple[int, str, str]"]

NVIDIA_QUERY = (
    "nvidia-smi",
    "--query-gpu=index,uuid,pci.bus_id,name,memory.total,memory.used,compute_cap,driver_version",
    "--format=csv,noheader,nounits",
)

_NETWORK_FS = {"nfs", "nfs4", "cifs", "smbfs", "fuse.sshfs", "sshfs", "squashfs", "iso9660"}


def run_command(cmd: Sequence[str], timeout: float = 15.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            [str(part) for part in cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except FileNotFoundError:
        return 127, "", "command not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:  # permission, etc.
        return 126, "", str(exc)


def _int(value: str | int | None) -> int:
    if value is None:
        return 0
    text = str(value).strip().strip("[]")
    if not text or text.upper() == "N/A":
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0


def parse_nvidia_csv(text: str) -> list[Gpu]:
    """Parse la sortie de `nvidia-smi --query-gpu=... --format=csv,noheader,nounits`."""
    gpus: list[Gpu] = []
    for row in csv.reader(io.StringIO(text), skipinitialspace=True):
        fields = [field.strip() for field in row]
        if len(fields) < 8:
            continue
        try:
            index = int(fields[0])
        except ValueError:
            continue
        # le nom peut contenir une virgule : on lit les extrémités, le nom est au milieu
        driver = fields[-1]
        compute_cap = fields[-2]
        used = _int(fields[-3])
        total = _int(fields[-4])
        name = ", ".join(fields[3:-4]) or fields[3]
        gpus.append(
            Gpu(
                index=index,
                uuid=fields[1],
                pci=fields[2],
                name=name,
                vram_mib=total,
                used_mib=used,
                compute_cap=compute_cap,
                driver=driver,
            )
        )
    return gpus


def detect_gpus(run: Runner = run_command) -> tuple[GpuSet, list[str]]:
    warnings: list[str] = []
    code, out, err = run(NVIDIA_QUERY)
    if code != 0 or not out.strip():
        detail = (err or out).strip().splitlines()
        warnings.append(
            "nvidia-smi n'a rien renvoyé"
            + (f" ({detail[-1]})" if detail else "")
            + " : pas de GPU NVIDIA ou driver absent"
        )
        return GpuSet(), warnings

    gpus = parse_nvidia_csv(out)
    if not gpus:
        warnings.append("nvidia-smi a répondu mais aucune carte n'a pu être lue")
        return GpuSet(), warnings

    expected = _lspci_nvidia_count(run)
    if expected is not None and expected > len(gpus):
        warnings.append(
            f"{expected} contrôleur(s) NVIDIA dans lspci, {len(gpus)} vu(s) par nvidia-smi : "
            "carte fantôme ou driver incomplet"
        )

    old = [g for g in gpus if not g.supports(MIN_CC)]
    if old:
        warnings.append(
            "carte(s) trop ancienne(s) pour Maya (CC < 6.0) : "
            + ", ".join(f"GPU {g.index} {g.name}" for g in old)
        )
    return GpuSet(gpus), warnings


def _lspci_nvidia_count(run: Runner) -> int | None:
    code, out, _ = run(["lspci", "-nn"])
    if code != 0 or not out.strip():
        return None
    count = 0
    for line in out.splitlines():
        low = line.lower()
        if "nvidia" in low and any(
            marker in low for marker in ("vga compatible", "3d controller", "display controller")
        ):
            count += 1
    return count


def detect_ram(proc: Path = Path("/proc")) -> dict[str, float]:
    values: dict[str, int] = {}
    try:
        for line in (proc / "meminfo").read_text(encoding="utf-8").splitlines():
            key, _, rest = line.partition(":")
            parts = rest.split()
            if parts:
                values[key.strip()] = int(parts[0])
    except OSError:
        return {"total_gib": 0.0, "available_gib": 0.0}
    to_gib = 1024 * 1024
    return {
        "total_gib": round(values.get("MemTotal", 0) / to_gib, 1),
        "available_gib": round(values.get("MemAvailable", 0) / to_gib, 1),
    }


def detect_disks(run: Runner = run_command) -> list[dict[str, Any]]:
    code, out, _ = run(["lsblk", "-J", "-b", "-o", "NAME,ROTA,SIZE,MOUNTPOINT,FSTYPE"])
    if code != 0 or not out.strip():
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []

    disks: list[dict[str, Any]] = []
    seen: set[str] = set()

    def walk(nodes: list[dict[str, Any]]) -> None:
        for node in nodes:
            mount = node.get("mountpoint")
            fstype = (node.get("fstype") or "").lower()
            if mount and mount not in seen and fstype not in _NETWORK_FS:
                seen.add(mount)
                free = 0
                try:
                    stats = os.statvfs(mount)
                    free = stats.f_bavail * stats.f_frsize
                except OSError:
                    pass
                disks.append(
                    {
                        "name": node.get("name", ""),
                        "mountpoint": mount,
                        "fstype": fstype,
                        "rota": bool(node.get("rota")),
                        "size_bytes": _int(node.get("size")),
                        "free_bytes": free,
                    }
                )
            walk(node.get("children") or [])

    walk(data.get("blockdevices") or [])
    disks.sort(key=lambda item: item["free_bytes"], reverse=True)
    return disks


def detect_cuda(run: Runner = run_command) -> dict[str, Any]:
    candidates: list[str] = []
    found = shutil.which("nvcc")
    if found:
        candidates.append(found)
    env_root = os.environ.get("CUDA_PATH")
    if env_root:
        candidates.append(str(Path(env_root) / "bin" / "nvcc"))
    candidates.extend(str(path) for path in sorted(Path("/usr/local").glob("cuda*/bin/nvcc")))
    candidates.append("/usr/local/cuda/bin/nvcc")

    seen: list[str] = []
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.append(candidate)
        if not Path(candidate).exists():
            continue
        code, out, err = run([candidate, "--version"])
        if code != 0:
            continue
        text = out or err
        match = re.search(r"release\s+(\d+\.\d+)", text)
        return {
            "found": True,
            "nvcc": candidate,
            "version": match.group(1) if match else None,
            "candidates": seen,
        }
    return {"found": False, "nvcc": None, "version": None, "candidates": seen}


def detect_memlock() -> dict[str, Any]:
    try:
        import resource
    except ImportError:  # pragma: no cover - non POSIX
        return {"soft": None, "hard": None, "unlimited": False}
    soft, hard = resource.getrlimit(resource.RLIMIT_MEMLOCK)
    infinity = resource.RLIM_INFINITY
    return {
        "soft": "unlimited" if soft == infinity else soft,
        "hard": "unlimited" if hard == infinity else hard,
        "unlimited": soft == infinity,
    }


def detect_oomd(run: Runner = run_command) -> str:
    code, out, _ = run(["systemctl", "is-active", "systemd-oomd"])
    text = out.strip().splitlines()
    if code != 0 and not text:
        return "unknown"
    return text[0] if text else "unknown"


def snapshot(run: Runner = run_command, proc: Path = Path("/proc")) -> dict[str, Any]:
    """Photo complète du matériel, sérialisable en JSON."""
    gpus, warnings = detect_gpus(run)
    ram = detect_ram(proc)
    cuda = detect_cuda(run)
    driver = next((g.driver for g in gpus if g.driver), None)
    return {
        "seen_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "gpus": gpus.as_list(),
        "gpu_count": len(gpus),
        "driver": driver,
        "cuda": cuda,
        "ram_gib": ram["total_gib"],
        "ram_available_gib": ram["available_gib"],
        "disks": detect_disks(run),
        "memlock": detect_memlock(),
        "oomd": detect_oomd(run),
        "python": {"version": sys.version.split()[0], "executable": sys.executable},
        "warnings": warnings,
    }

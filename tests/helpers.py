"""Fixtures partagées : GPU factices, snapshots, runner de commandes."""

from __future__ import annotations

from typing import Any, Sequence


def gpu(
    index: int,
    uuid: str,
    name: str = "Quadro RTX 6000",
    vram_mib: int = 24576,
    cc: str = "7.5",
    pci: str | None = None,
    used_mib: int = 0,
) -> dict[str, Any]:
    return {
        "index": index,
        "uuid": uuid,
        "pci": pci or f"00000000:{index:02X}:00.0",
        "name": name,
        "vram_mib": vram_mib,
        "used_mib": used_mib,
        "compute_cap": cc,
        "driver": "595.99.02",
    }


def snapshot(*gpus: dict[str, Any], warnings: list[str] | None = None, ram_gib: float = 750.0):
    return {
        "seen_at": "2026-12-02T23:00:00+01:00",
        "gpus": list(gpus),
        "gpu_count": len(gpus),
        "driver": "595.99.02" if gpus else None,
        "cuda": {
            "found": True,
            "nvcc": "/usr/local/cuda/bin/nvcc",
            "version": "13.1",
            "candidates": [],
        },
        "ram_gib": ram_gib,
        "ram_available_gib": ram_gib - 10,
        "disks": [],
        "memlock": {"soft": "unlimited", "hard": "unlimited", "unlimited": True},
        "oomd": "active",
        "python": {"version": "3.14.4", "executable": "/usr/bin/python3"},
        "warnings": list(warnings or []),
    }


NVIDIA_CSV = """0, GPU-aaaa, 00000000:3B:00.0, Quadro RTX 5000, 16384, 0, 7.5, 595.99.02
1, GPU-bbbb, 00000000:AF:00.0, Quadro RTX 6000, 24576, 100, 7.5, 595.99.02
2, GPU-cccc, 00000000:D8:00.0, Quadro RTX 6000, 24576, 0, 7.5, 595.99.02
"""


class FakeRunner:
    """Runner injectable : associe la première commande à une sortie."""

    def __init__(self, outputs: dict[str, str | tuple[int, str, str]] | None = None,
                 default: tuple[int, str, str] = (127, "", "not found")):
        self.outputs = dict(outputs or {})
        self.default = default
        self.calls: list[list[str]] = []

    def __call__(self, cmd: Sequence[str], cwd: Any = None) -> tuple[int, str, str]:
        command = [str(part) for part in cmd]
        self.calls.append(command)
        value = self.outputs.get(command[0])
        if value is None:
            return self.default
        if isinstance(value, tuple):
            return value
        return 0, value, ""

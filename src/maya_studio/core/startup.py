"""Vérification de démarrage : détecter, comparer, résoudre, enregistrer.

C'est le point d'entrée que l'interface appelle à chaque lancement. Le matériel n'est jamais
supposé : il est relu, comparé au dernier snapshot, et la sélection de GPU est résolue en index
courants à partir des UUID stockés.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from . import hardware
from .gpus import GpuDiff, GpuSet, Resolution
from .settings import Settings
from .state import State

SnapshotFn = Callable[[], dict[str, Any]]


@dataclass
class StartupReport:
    snapshot: dict[str, Any]
    resolution: Resolution
    diff: GpuDiff
    warnings: list[str] = field(default_factory=list)
    state_step: str = "NEW"
    saved: bool = False
    first_run: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "hardware": self.snapshot,
            "selection": self.resolution.as_dict(),
            "diff": {
                "added": [gpu.as_dict() for gpu in self.diff.added],
                "removed": [gpu.as_dict() for gpu in self.diff.removed],
                "moved": [
                    {"uuid": uuid, "from": old, "to": new}
                    for uuid, old, new in self.diff.moved
                ],
                "changed": list(self.diff.changed),
            },
            "warnings": self.warnings,
            "state_step": self.state_step,
            "saved": self.saved,
            "first_run": self.first_run,
        }

    def summary(self) -> list[str]:
        lines: list[str] = []
        gpus = self.snapshot.get("gpus") or []
        if gpus:
            lines.append(f"{len(gpus)} GPU détecté(s) :")
            for gpu in gpus:
                lines.append(
                    "  GPU {index} · {name} · {vram:.0f} Go · CC {cc} · {uuid}".format(
                        index=gpu.get("index"),
                        name=gpu.get("name", "?"),
                        vram=(gpu.get("vram_mib") or 0) / 1024,
                        cc=gpu.get("compute_cap", "?"),
                        uuid=gpu.get("uuid", "?"),
                    )
                )
        else:
            lines.append("Aucun GPU NVIDIA détecté.")

        if self.first_run:
            lines.append("  premier relevé matériel")
        else:
            for line in self.diff.summary():
                lines.append(f"  {line}")

        selection = self.resolution
        if selection.ok:
            lines.append(
                "Sélection ({mode}) : {uuids} → index {indices}".format(
                    mode=selection.mode,
                    uuids=", ".join(selection.selection),
                    indices=", ".join(str(i) for i in selection.indices) or "aucun",
                )
            )
        for warning in self.warnings:
            lines.append(f"  [!] {warning}")
        return lines


def startup_check(
    settings: Settings | None = None,
    state: State | None = None,
    snapshot_fn: SnapshotFn | None = None,
    save: bool = True,
) -> StartupReport:
    settings = settings or Settings.load()
    state = state or State.load()
    snapshot = (snapshot_fn or hardware.snapshot)()

    current = GpuSet.from_list(snapshot.get("gpus"))
    first_run = state.last_hardware() is None
    diff = current.diff(state.gpu_set())

    selection = settings.gpu_selection
    if _is_unset(selection) and state.selection():
        selection = state.selection()
    resolution = current.resolve(selection)

    warnings: list[str] = list(snapshot.get("warnings") or [])
    if not first_run and resolution.mode == "auto" and diff.added:
        warnings.append(
            "sélection auto : la ou les nouvelle(s) carte(s) sont incluses "
            "(épingler la sélection pour les contrôler)"
        )
    warnings.extend(resolution.warnings)
    if resolution.error:
        warnings.append(resolution.error)

    saved = False
    if save and resolution.ok:
        if resolution.mode == "auto":
            settings.set_gpu_selection("auto")
        else:
            # migration index → UUID incluse : on ne stocke plus jamais d'index
            settings.set_gpu_selection(list(resolution.selection))
        settings.save()
        state.set_hardware(snapshot, list(resolution.selection))
        saved = True

    if resolution.error:
        if state.step == "NEW":
            state.fail(resolution.error)
        else:
            state.regress("HARDWARE_CHECKED", resolution.error)
    elif state.step == "NEW":
        state.advance("HARDWARE_CHECKED")

    return StartupReport(
        snapshot=snapshot,
        resolution=resolution,
        diff=diff,
        warnings=warnings,
        state_step=state.step,
        saved=saved,
        first_run=first_run,
    )


def _is_unset(selection: Any) -> bool:
    return selection is None or selection == "" or selection == [] or selection == {}

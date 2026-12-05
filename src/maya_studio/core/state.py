"""État persistant du bootstrap (`state.json`).

`state.json` est un **journal + cache**, pas une vérité : le matériel est re-détecté à chaque
démarrage et comparé au dernier snapshot (voir `startup.py`).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .. import paths, util
from .gpus import GpuDiff, GpuSet

SCHEMA_VERSION = 2

STEPS: tuple[str, ...] = (
    "NEW",
    "HARDWARE_CHECKED",
    "REPO_READY",
    "TOOLCHAIN_READY",
    "NEEDS_REBOOT",
    "MODEL_READY",
    "BUILT",
    "READY",
)

_STEP_INDEX = {step: index for index, step in enumerate(STEPS)}


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def empty_state() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "step": "NEW",
        "completed": [],
        "updated_at": None,
        "hardware": None,
        "gpu_selection": None,
        "repo": {},
        "toolchain": {},
        "model": {},
        "server": {},
        "last_error": None,
    }


class StateError(Exception):
    pass


class State:
    def __init__(self, data: dict[str, Any], path: Path | None = None):
        self.data = data
        self.path = Path(path) if path else paths.state_file()

    @classmethod
    def load(cls, path: Path | None = None) -> "State":
        target = Path(path) if path else paths.state_file()
        raw = util.read_json(target, None)
        if not isinstance(raw, dict):
            return cls(empty_state(), target)
        state = cls(util.deep_merge(empty_state(), raw), target)
        state.migrate()
        return state

    def save(self) -> None:
        self.data["schema_version"] = SCHEMA_VERSION
        self.data["updated_at"] = now()
        util.write_json(self.path, self.data, mode=0o600)

    def migrate(self) -> bool:
        version = int(self.data.get("schema_version", 1) or 1)
        if version > SCHEMA_VERSION:
            raise StateError(
                f"état {version} plus récent que celui de ce Maya Studio ({SCHEMA_VERSION})"
            )
        changed = False
        if version < 2:
            self.data.setdefault("hardware", None)
            self.data.setdefault("gpu_selection", None)
            self.data["schema_version"] = 2
            changed = True
        return changed

    # ------------------------------------------------------------------ lecture
    @property
    def step(self) -> str:
        step = str(self.data.get("step", "NEW"))
        return step if step in _STEP_INDEX else "NEW"

    @property
    def completed(self) -> list[str]:
        values = self.data.get("completed") or []
        return [step for step in values if step in _STEP_INDEX]

    @property
    def ready(self) -> bool:
        return self.step == "READY"

    @property
    def needs_reboot(self) -> bool:
        return self.step == "NEEDS_REBOOT"

    @property
    def last_error(self) -> str | None:
        return self.data.get("last_error")

    def section(self, name: str) -> dict[str, Any]:
        value = self.data.get(name)
        return value if isinstance(value, dict) else {}

    def last_hardware(self) -> dict[str, Any] | None:
        value = self.data.get("hardware")
        return value if isinstance(value, dict) else None

    def gpu_set(self) -> GpuSet:
        hardware = self.last_hardware() or {}
        return GpuSet.from_list(hardware.get("gpus"))

    def selection(self) -> Any:
        return self.data.get("gpu_selection")

    # ------------------------------------------------------------------ écriture
    def advance(self, step: str, **sections: dict[str, Any]) -> None:
        if step not in _STEP_INDEX:
            raise StateError(f"étape inconnue : {step}")
        if _STEP_INDEX[step] < _STEP_INDEX[self.step]:
            raise StateError(f"régression interdite : {self.step} → {step} (utiliser regress)")
        for name, values in sections.items():
            self.set_section(name, **values)
        self.data["step"] = step
        completed = self.completed
        if step not in completed:
            completed.append(step)
        self.data["completed"] = completed
        self.save()

    def regress(self, step: str, reason: str) -> None:
        if step not in _STEP_INDEX:
            raise StateError(f"étape inconnue : {step}")
        self.data["step"] = step
        self.data["last_error"] = reason
        self.save()

    def ensure_step(self, step: str, **sections: dict[str, Any]) -> None:
        """Avance si nécessaire, met à jour les sections, ne régresse jamais (idempotent)."""
        if step not in _STEP_INDEX:
            raise StateError(f"étape inconnue : {step}")
        for name, values in sections.items():
            self.set_section(name, **values)
        if _STEP_INDEX[step] > _STEP_INDEX[self.step]:
            self.data["step"] = step
            completed = self.completed
            if step not in completed:
                completed.append(step)
            self.data["completed"] = completed
        self.save()

    def fail(self, message: str) -> None:
        self.data["last_error"] = message
        self.save()

    def clear_error(self) -> None:
        self.data["last_error"] = None
        self.save()

    def set_section(self, name: str, **values: Any) -> None:
        section = self.data.get(name)
        if not isinstance(section, dict):
            section = {}
            self.data[name] = section
        section.update(values)

    def set_hardware(self, snapshot: dict[str, Any], selection: Any = None) -> None:
        self.data["hardware"] = snapshot
        if selection is not None:
            self.data["gpu_selection"] = selection
        self.save()

    def diff_hardware(self, snapshot: dict[str, Any]) -> GpuDiff:
        previous = self.gpu_set()
        current = GpuSet.from_list(snapshot.get("gpus"))
        return current.diff(previous)

    def as_dict(self) -> dict[str, Any]:
        return dict(self.data)

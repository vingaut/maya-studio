"""Identité et sélection des GPU.

Un GPU est identifié par son **UUID** (stable), jamais par son index : `nvidia-smi` énumère les
cartes par bus PCI, donc ajouter ou retirer une carte décale les index. Une sélection stockée en
UUID reste valable après un réordonnancement ; elle est résolue en index à chaque démarrage.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence

# Maya compile à partir de Pascal (6.0) ; les moteurs DeepSeek demandent 7.0.
MIN_CC: tuple[int, int] = (6, 0)
RECOMMENDED_CC: tuple[int, int] = (7, 0)

AUTO = "auto"


def parse_cc(text: str | int | float | None) -> tuple[int, int]:
    """« 7.5 » → (7, 5) ; une valeur illisible → (0, 0)."""
    if text is None:
        return (0, 0)
    raw = str(text).strip()
    if not raw:
        return (0, 0)
    if "." in raw:
        major, _, minor = raw.partition(".")
        try:
            return (int(major), int(minor))
        except ValueError:
            return (0, 0)
    try:
        return (int(raw), 0)
    except ValueError:
        return (0, 0)


def format_cc(cc: tuple[int, int]) -> str:
    return f"{cc[0]}.{cc[1]}"


@dataclass(frozen=True)
class Gpu:
    index: int
    uuid: str
    pci: str = ""
    name: str = ""
    vram_mib: int = 0
    used_mib: int = 0
    compute_cap: str = "0.0"
    driver: str = ""

    @property
    def cc(self) -> tuple[int, int]:
        return parse_cc(self.compute_cap)

    @property
    def vram_gib(self) -> float:
        return self.vram_mib / 1024

    def supports(self, minimum: tuple[int, int] = MIN_CC) -> bool:
        return self.cc >= minimum

    @property
    def short(self) -> str:
        return f"GPU {self.index} · {self.name} · {self.vram_gib:.0f} Go · CC {self.compute_cap}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "uuid": self.uuid,
            "pci": self.pci,
            "name": self.name,
            "vram_mib": self.vram_mib,
            "used_mib": self.used_mib,
            "vram_gib": round(self.vram_gib, 1),
            "compute_cap": self.compute_cap,
            "driver": self.driver,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Gpu":
        return cls(
            index=int(data.get("index", 0)),
            uuid=str(data.get("uuid", "")),
            pci=str(data.get("pci", "")),
            name=str(data.get("name", "")),
            vram_mib=int(data.get("vram_mib", 0) or 0),
            used_mib=int(data.get("used_mib", 0) or 0),
            compute_cap=str(data.get("compute_cap", "0.0")),
            driver=str(data.get("driver", "")),
        )


@dataclass(frozen=True)
class Resolution:
    """Résultat de la résolution d'une sélection en index courants."""

    mode: str
    selection: tuple[str, ...]
    indices: tuple[int, ...]
    missing: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.selection)

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "uuids": list(self.selection),
            "indices": list(self.indices),
            "missing": list(self.missing),
            "added": list(self.added),
            "warnings": list(self.warnings),
            "error": self.error,
        }


@dataclass(frozen=True)
class GpuDiff:
    added: tuple[Gpu, ...] = ()
    removed: tuple[Gpu, ...] = ()
    moved: tuple[tuple[str, int, int], ...] = ()
    changed: tuple[dict[str, Any], ...] = ()

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.moved or self.changed)

    def summary(self) -> list[str]:
        lines: list[str] = []
        for gpu in self.added:
            lines.append(f"GPU ajouté : {gpu.name} ({gpu.vram_gib:.0f} Go, {gpu.uuid})")
        for gpu in self.removed:
            lines.append(f"GPU retiré : {gpu.name} ({gpu.vram_gib:.0f} Go, {gpu.uuid})")
        for uuid, old, new in self.moved:
            lines.append(f"GPU déplacé : {uuid} index {old} → {new}")
        for item in self.changed:
            lines.append(
                f"GPU modifié : {item['uuid']} {item['field']} {item['old']} → {item['new']}"
            )
        return lines


class GpuSet:
    """Un ensemble de GPU, trié par index, avec résolution de sélection par UUID."""

    def __init__(self, gpus: Iterable[Gpu] = ()):
        self._gpus: tuple[Gpu, ...] = tuple(sorted(gpus, key=lambda g: g.index))

    def __iter__(self):
        return iter(self._gpus)

    def __len__(self) -> int:
        return len(self._gpus)

    def __bool__(self) -> bool:
        return bool(self._gpus)

    @property
    def gpus(self) -> tuple[Gpu, ...]:
        return self._gpus

    @property
    def uuids(self) -> tuple[str, ...]:
        return tuple(g.uuid for g in self._gpus)

    def by_uuid(self, uuid: str) -> Gpu | None:
        return next((g for g in self._gpus if g.uuid == uuid), None)

    def by_index(self, index: int) -> Gpu | None:
        return next((g for g in self._gpus if g.index == index), None)

    def usable(self, minimum: tuple[int, int] = MIN_CC) -> list[Gpu]:
        return [g for g in self._gpus if g.supports(minimum)]

    def auto(
        self,
        minimum: tuple[int, int] = RECOMMENDED_CC,
        min_vram_mib: int = 0,
    ) -> list[str]:
        """Toutes les cartes utilisables, de la plus grosse à la plus petite (UUID)."""
        candidates = [g for g in self._gpus if g.supports(minimum) and g.vram_mib >= min_vram_mib]
        if not candidates:  # repli : au moins les cartes supportées par Maya
            candidates = self.usable()
        return [g.uuid for g in sorted(candidates, key=lambda g: (-g.vram_mib, g.index))]

    def resolve(self, selection: Any = AUTO) -> Resolution:
        """Résout une sélection (UUID, index hérités, « auto ») en index courants."""
        mode, wanted = _normalise_selection(selection)
        warnings: list[str] = []
        missing: list[str] = []
        resolved: list[str] = []

        if mode == AUTO:
            resolved = self.auto()
            if not resolved:
                return Resolution(
                    mode=AUTO,
                    selection=(),
                    indices=(),
                    error="aucun GPU utilisable détecté",
                )
            return Resolution(mode=AUTO, selection=tuple(resolved), indices=self._indices(resolved))

        if mode == "indices":
            warnings.append("sélection par index héritée de la v1 : convertie en UUID")
            for index in wanted:
                gpu = self.by_index(int(index))
                if gpu is None:
                    missing.append(f"index:{index}")
                elif gpu.uuid not in resolved:
                    resolved.append(gpu.uuid)
        else:
            for uuid in wanted:
                gpu = self.by_uuid(uuid)
                if gpu is None:
                    missing.append(uuid)
                elif uuid not in resolved:
                    resolved.append(uuid)

        if missing:
            warnings.append(
                f"{len(missing)} carte(s) de la sélection absente(s) : " + ", ".join(missing)
            )
        if not resolved:
            return Resolution(
                mode=mode,
                selection=(),
                indices=(),
                missing=tuple(missing),
                warnings=tuple(warnings),
                error="aucune carte de la sélection n'est présente",
            )

        added = tuple(
            g.uuid
            for g in self._gpus
            if g.uuid not in resolved and g.supports(RECOMMENDED_CC)
        )
        if added:
            warnings.append(f"{len(added)} carte(s) non sélectionnée(s) : " + ", ".join(added))

        return Resolution(
            mode=mode,
            selection=tuple(resolved),
            indices=self._indices(resolved),
            missing=tuple(missing),
            added=added,
            warnings=tuple(warnings),
        )

    def _indices(self, uuids: Sequence[str]) -> tuple[int, ...]:
        """Index dans l'ordre de la sélection (l'ordre compte pour le découpage des couches)."""
        indices: list[int] = []
        for uuid in uuids:
            gpu = self.by_uuid(uuid)
            if gpu is not None:
                indices.append(gpu.index)
        return tuple(indices)

    def diff(self, previous: "GpuSet") -> GpuDiff:
        """Ce qui a changé depuis `previous` (identité par UUID)."""
        old = {g.uuid: g for g in previous}
        new = {g.uuid: g for g in self._gpus}
        added = tuple(new[u] for u in new if u not in old)
        removed = tuple(old[u] for u in old if u not in new)
        moved = tuple(
            (u, old[u].index, new[u].index)
            for u in new
            if u in old and old[u].index != new[u].index
        )
        changed: list[dict[str, Any]] = []
        for uuid in new:
            if uuid not in old:
                continue
            before, after = old[uuid], new[uuid]
            for field in ("name", "vram_mib", "compute_cap", "pci"):
                if getattr(before, field) != getattr(after, field):
                    changed.append(
                        {
                            "uuid": uuid,
                            "field": field,
                            "old": getattr(before, field),
                            "new": getattr(after, field),
                        }
                    )
        return GpuDiff(added=added, removed=removed, moved=moved, changed=tuple(changed))

    def as_list(self) -> list[dict[str, Any]]:
        return [g.as_dict() for g in self._gpus]

    @classmethod
    def from_list(cls, data: Iterable[dict[str, Any]] | None) -> "GpuSet":
        return cls(Gpu.from_dict(item) for item in (data or ()))


def _normalise_selection(selection: Any) -> tuple[str, list[Any]]:
    """→ (mode, valeurs). Modes : auto, uuids, indices."""
    if selection is None:
        return AUTO, []
    if isinstance(selection, str):
        value = selection.strip()
        if not value or value.lower() == AUTO:
            return AUTO, []
        parts = [p.strip() for p in value.split(",") if p.strip()]
        if parts and all(p.lstrip("-").isdigit() for p in parts):
            return "indices", [int(p) for p in parts]
        return "uuids", parts
    if isinstance(selection, dict):
        mode = str(selection.get("mode", "uuids"))
        values = selection.get("uuids") or selection.get("indices") or []
        if mode == AUTO:
            return AUTO, []
        return ("indices" if mode == "indices" else "uuids"), list(values)
    values = list(selection)
    if not values:
        return AUTO, []
    if all(isinstance(v, int) and not isinstance(v, bool) for v in values):
        return "indices", values
    return "uuids", [str(v) for v in values]

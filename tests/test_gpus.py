from __future__ import annotations

from maya_studio.core.gpus import Gpu, GpuSet, parse_cc


def make(index: int, uuid: str, vram: int = 24576, cc: str = "7.5") -> Gpu:
    return Gpu(index=index, uuid=uuid, name=f"GPU {uuid}", vram_mib=vram, compute_cap=cc)


def test_parse_cc() -> None:
    assert parse_cc("7.5") == (7, 5)
    assert parse_cc("8") == (8, 0)
    assert parse_cc("N/A") == (0, 0)
    assert parse_cc(None) == (0, 0)


def test_auto_prefers_vram() -> None:
    gpus = GpuSet([make(0, "GPU-a", 16384), make(1, "GPU-b"), make(2, "GPU-c")])
    assert gpus.auto() == ["GPU-b", "GPU-c", "GPU-a"]


def test_auto_falls_back_to_usable() -> None:
    gpus = GpuSet([make(0, "GPU-p", 24576, "6.1")])
    assert gpus.auto() == ["GPU-p"]


def test_usable_excludes_old() -> None:
    gpus = GpuSet([make(0, "GPU-old", 24576, "5.0"), make(1, "GPU-new")])
    assert [gpu.uuid for gpu in gpus.usable()] == ["GPU-new"]


def test_resolve_shifted_indices() -> None:
    gpus = GpuSet([make(0, "GPU-b"), make(1, "GPU-c")])
    resolution = gpus.resolve(["GPU-b", "GPU-c"])
    assert resolution.ok
    assert resolution.indices == (0, 1)
    assert resolution.selection == ("GPU-b", "GPU-c")
    assert not resolution.missing


def test_resolve_missing_card() -> None:
    gpus = GpuSet([make(0, "GPU-b")])
    resolution = gpus.resolve(["GPU-b", "GPU-x"])
    assert resolution.ok
    assert resolution.selection == ("GPU-b",)
    assert resolution.missing == ("GPU-x",)
    assert any("absente" in warning for warning in resolution.warnings)


def test_resolve_reports_added() -> None:
    gpus = GpuSet([make(0, "GPU-b"), make(1, "GPU-c")])
    resolution = gpus.resolve(["GPU-b"])
    assert resolution.added == ("GPU-c",)


def test_resolve_legacy_indices() -> None:
    gpus = GpuSet([make(0, "GPU-a"), make(1, "GPU-b")])
    resolution = gpus.resolve([1])
    assert resolution.mode == "indices"
    assert resolution.selection == ("GPU-b",)
    assert resolution.indices == (1,)
    assert any("héritée" in warning for warning in resolution.warnings)


def test_resolve_auto_without_gpu() -> None:
    resolution = GpuSet().resolve("auto")
    assert not resolution.ok
    assert resolution.error


def test_resolve_comma_string() -> None:
    gpus = GpuSet([make(0, "GPU-a"), make(1, "GPU-b")])
    resolution = gpus.resolve("GPU-a,GPU-b")
    assert resolution.mode == "uuids"
    assert resolution.indices == (0, 1)


def test_diff_added_removed_moved() -> None:
    previous = GpuSet([make(0, "GPU-a"), make(1, "GPU-b")])
    current = GpuSet([make(0, "GPU-b"), make(1, "GPU-c")])
    diff = current.diff(previous)
    assert [gpu.uuid for gpu in diff.added] == ["GPU-c"]
    assert [gpu.uuid for gpu in diff.removed] == ["GPU-a"]
    assert diff.moved == (("GPU-b", 1, 0),)
    assert not diff.empty


def test_diff_empty() -> None:
    gpus = GpuSet([make(0, "GPU-a")])
    assert gpus.diff(GpuSet([make(0, "GPU-a")])).empty


def test_resolve_preserves_explicit_order() -> None:
    """L'ordre choisi dans l'interface devient l'ordre de --gpus (couches de Maya)."""
    gpus = GpuSet([make(0, "GPU-a"), make(1, "GPU-b"), make(2, "GPU-c")])
    resolution = gpus.resolve(["GPU-c", "GPU-a", "GPU-b"])
    assert resolution.ok
    assert resolution.selection == ("GPU-c", "GPU-a", "GPU-b")
    assert resolution.indices == (2, 0, 1)

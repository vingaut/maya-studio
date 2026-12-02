from __future__ import annotations

from helpers import gpu, snapshot
from maya_studio.core.settings import Settings
from maya_studio.core.startup import startup_check
from maya_studio.core.state import State


def test_first_run_auto() -> None:
    settings = Settings.load()
    state = State.load()
    snap = snapshot(gpu(0, "GPU-a", vram_mib=16384), gpu(1, "GPU-b"), gpu(2, "GPU-c"))
    report = startup_check(settings, state, snapshot_fn=lambda: snap)
    assert report.resolution.ok
    assert report.resolution.mode == "auto"
    assert report.resolution.indices == (1, 2, 0)
    assert report.state_step == "HARDWARE_CHECKED"
    assert report.first_run is True
    assert not any("GPU ajouté" in warning for warning in report.warnings)
    assert Settings.load().gpu_selection == "auto"
    assert len(State.load().gpu_set()) == 3


def test_added_gpu_is_reported() -> None:
    settings = Settings.load()
    state = State.load()
    startup_check(
        settings, state, snapshot_fn=lambda: snapshot(gpu(0, "GPU-a"), gpu(1, "GPU-b"))
    )
    second = snapshot(gpu(0, "GPU-a"), gpu(1, "GPU-b"), gpu(2, "GPU-c"))
    report = startup_check(Settings.load(), State.load(), snapshot_fn=lambda: second)
    assert [item.uuid for item in report.diff.added] == ["GPU-c"]
    assert any("GPU ajouté" in line for line in report.summary())


def test_explicit_selection_survives_shift() -> None:
    settings = Settings.load()
    settings.set_gpu_selection(["GPU-b", "GPU-c"])
    state = State.load()
    report = startup_check(
        settings, state, snapshot_fn=lambda: snapshot(gpu(0, "GPU-b"), gpu(1, "GPU-c"))
    )
    assert report.resolution.indices == (0, 1)
    assert Settings.load().gpu_selection == ["GPU-b", "GPU-c"]


def test_removed_gpu_is_dropped() -> None:
    settings = Settings.load()
    settings.set_gpu_selection(["GPU-a", "GPU-b"])
    state = State.load()
    report = startup_check(
        settings, state, snapshot_fn=lambda: snapshot(gpu(0, "GPU-b"))
    )
    assert report.resolution.ok
    assert report.resolution.selection == ("GPU-b",)
    assert report.resolution.missing == ("GPU-a",)
    assert Settings.load().gpu_selection == ["GPU-b"]


def test_legacy_indices_are_migrated() -> None:
    settings = Settings.load()
    settings.set_gpu_selection([1])
    state = State.load()
    report = startup_check(
        settings, state, snapshot_fn=lambda: snapshot(gpu(0, "GPU-a"), gpu(1, "GPU-b"))
    )
    assert report.resolution.mode == "indices"
    assert Settings.load().gpu_selection == ["GPU-b"]


def test_no_gpu() -> None:
    settings = Settings.load()
    state = State.load()
    report = startup_check(settings, state, snapshot_fn=lambda: snapshot())
    assert not report.resolution.ok
    assert State.load().last_error

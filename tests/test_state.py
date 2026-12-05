from __future__ import annotations

import os
import stat

import pytest

from helpers import gpu, snapshot
from maya_studio.core.state import State, StateError


def test_new_state() -> None:
    state = State.load()
    assert state.step == "NEW"
    assert state.completed == []


def test_advance_persists() -> None:
    state = State.load()
    state.advance("HARDWARE_CHECKED")
    state.advance("REPO_READY")
    reloaded = State.load()
    assert reloaded.step == "REPO_READY"
    assert reloaded.completed == ["HARDWARE_CHECKED", "REPO_READY"]


def test_advance_regression_refused() -> None:
    state = State.load()
    state.advance("REPO_READY")
    with pytest.raises(StateError):
        state.advance("HARDWARE_CHECKED")


def test_regress_records_error() -> None:
    state = State.load()
    state.advance("REPO_READY")
    state.regress("HARDWARE_CHECKED", "GPU retiré")
    assert state.step == "HARDWARE_CHECKED"
    assert state.last_error == "GPU retiré"


def test_fail_and_clear() -> None:
    state = State.load()
    state.fail("boom")
    assert State.load().last_error == "boom"
    state.clear_error()
    assert State.load().last_error is None


def test_hardware_roundtrip() -> None:
    state = State.load()
    snap = snapshot(gpu(0, "GPU-a"), gpu(1, "GPU-b"))
    state.set_hardware(snap, ["GPU-a", "GPU-b"])
    reloaded = State.load()
    assert len(reloaded.gpu_set()) == 2
    assert reloaded.selection() == ["GPU-a", "GPU-b"]


def test_diff_hardware() -> None:
    state = State.load()
    state.set_hardware(snapshot(gpu(0, "GPU-a")), ["GPU-a"])
    diff = state.diff_hardware(snapshot(gpu(0, "GPU-b"), gpu(1, "GPU-c")))
    assert [item.uuid for item in diff.added] == ["GPU-b", "GPU-c"]
    assert [item.uuid for item in diff.removed] == ["GPU-a"]


def test_permissions() -> None:
    state = State.load()
    state.save()
    assert stat.S_IMODE(os.stat(state.path).st_mode) == 0o600


def test_needs_reboot_step() -> None:
    state = State.load()
    state.regress("NEEDS_REBOOT", "driver installé")
    reloaded = State.load()
    assert reloaded.step == "NEEDS_REBOOT"
    assert reloaded.needs_reboot
    assert reloaded.last_error == "driver installé"

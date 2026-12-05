from __future__ import annotations

import pytest

from maya_studio.core import catalog
from maya_studio.core.compat import (
    UnmappedModel,
    engine_path,
    engine_supports_help,
    parse_flags,
    plan_for,
    setup_command,
    unknown_flags,
    validate_engine_flags,
)


def test_every_entry_is_mapped() -> None:
    for entry in catalog.all_entries():
        assert entry.manual_reason is None
        assert plan_for(entry.id).model


def test_unknown_model() -> None:
    with pytest.raises(UnmappedModel):
        plan_for("nope")


def test_qwen4_plan() -> None:
    plan = plan_for("qwen4-ud-q4_k_xl")
    assert plan.model == "qwen4-ud-q4_k_xl"
    assert plan.model_args() == ["--model", "qwen4-ud-q4_k_xl"]


def test_gguf_q8_plan() -> None:
    plan = plan_for("gguf-q8")
    assert plan.model == "DeepSeek-V4.1-Flash-1017"
    assert plan.model_args() == [
        "--model",
        "DeepSeek-V4.1-Flash-1017",
        "--ds4-quant",
        "gguf-q8",
    ]


def test_setup_command() -> None:
    command = setup_command(
        "gguf-q8", "/repo", "/models", context=131072, gpu_indices=[1, 2]
    )
    assert command[:2] == ["./maya.sh", "--setup"]
    assert command[command.index("--gpus") + 1] == "1,2"
    assert command[command.index("--context") + 1] == "131072"
    for flag in ("--download-model", "--no-start", "--yes", "--plain"):
        assert flag in command


def test_flags() -> None:
    text = "usage: maya [--pack P] [--tp N] [--reserve-mib N]"
    assert parse_flags(text) == {"--pack", "--tp", "--reserve-mib"}
    assert unknown_flags(text, ["--tp", "--nope"]) == {"--nope"}


def test_engines_without_help() -> None:
    assert not engine_supports_help("build/maya-hy4")
    assert not engine_supports_help("maya-ik2")
    assert engine_supports_help("build/maya-ds4")
    assert validate_engine_flags("maya-hy4", "", ["--anything"]) == (False, set())


def test_engine_path() -> None:
    assert engine_path("/repo", "maya-ds4").as_posix() == "/repo/build/maya-ds4"

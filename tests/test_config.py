from __future__ import annotations

import json
from pathlib import Path

from maya_studio.core import config


def test_family_from_installer() -> None:
    assert config.family({"installer": {"family": "qwen4moe"}}) == "qwen4moe"


def test_family_from_exe() -> None:
    assert config.family({"exe": "/repo/build/maya-ds4"}) == "deepseek"
    assert config.family({"exe": "/repo/build/maya-qwen4moe"}) == "qwen4moe"


def test_args_map() -> None:
    values = config.args_map(["--max-context", "4096", "--dspark", "on", "--threads", "8"])
    assert values == {"--max-context": "4096", "--dspark": "on", "--threads": "8"}


def test_set_arg_replaces_and_appends() -> None:
    cfg = {"args": ["--max-context", "4096", "--tp", "2"]}
    config.set_arg(cfg, "--tp", "4")
    assert config.get_arg(cfg, "--tp") == "4"
    config.set_arg(cfg, "--reserve-mib", "700")
    assert config.get_arg(cfg, "--reserve-mib") == "700"
    config.set_arg(cfg, "--dspark", True)
    assert config.get_arg(cfg, "--dspark") is True


def test_backup_restore(tmp_path: Path) -> None:
    path = tmp_path / "maya.json"
    path.write_text('{"args": []}\n', encoding="utf-8")
    backup = config.backup(path)
    path.write_text('{"args": ["--tp", "4"]}\n', encoding="utf-8")
    config.restore(backup, path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"args": []}


def test_diff() -> None:
    diff = config.diff('{"a": 1}\n', '{"a": 2}\n')
    assert "-{\"a\": 1}" in diff
    assert "+{\"a\": 2}" in diff


def test_qwen4_tunables_are_engine_flags() -> None:
    """Le mode manuel écrit des arguments du moteur, pas les drapeaux du setup."""
    flags = config.tunables("qwen4moe")
    assert "--max-context" in flags
    assert "--kv" in flags
    assert "--reserve-gb" in flags
    assert "--qwen4moe-kv" not in flags
    assert "--qwen4moe-mtp" not in flags

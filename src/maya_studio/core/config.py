"""Lecture/écriture des configs `maya-*.json` : famille, arguments, sauvegardes, diff."""

from __future__ import annotations

import difflib
import json
import time
from pathlib import Path
from typing import Any

from ..util import atomic_write_text, read_json

FAMILY_BY_EXE = {
    "maya": "glm",
    "maya-ds4": "deepseek",
    "maya-mm3": "minimax",
    "maya-hy4": "hy4",
    "maya-ik2": "ik2",
    "maya-ling": "ling",
    "maya-qwen4moe": "qwen4moe",
}

#: Libellé et paramètres réglables par moteur (onglet Calibration, mode manuel).
TUNING: dict[str, tuple[str, tuple[str, ...]]] = {
    "deepseek": (
        "DeepSeek V4.1",
        ("--max-context", "--tp", "--reserve-mib", "--threads", "--dspark", "--parallel"),
    ),
    "glm": ("GLM-5.3-Flash", ("--max-context", "--vram-reserve-mib", "--parallel")),
    "minimax": (
        "MiniMax M3.1",
        ("--max-context", "--reserve-gb", "--tp", "--cache-gb", "--kv-cache"),
    ),
    "hy4": ("Hy4-Flash", ("--max-context", "--reserve-gb", "--tp")),
    "ik2": ("Inkling 2", ("--max-context", "--gpus")),
    "ling": ("Ling-3.2-air", ("--max-context", "--gpus", "--offload")),
    "qwen": ("Qwen3.8", ("--max-context",)),
    # Qwen4 : les drapeaux du moteur (q4_main.cpp), pas ceux du setup (--qwen4moe-kv / -mtp).
    "qwen4moe": (
        "Qwen4-35B-A3B",
        (
            "--max-context",
            "--kv",
            "--reserve-gb",
            "--gpus",
            "--drafting",
            "--cpu-threads",
            "--prefill-chunk",
        ),
    ),
}


def load(path: Path | str) -> dict[str, Any]:
    data = read_json(Path(path), None)
    return data if isinstance(data, dict) else {}


def family(cfg: dict[str, Any]) -> str:
    installer = cfg.get("installer") or {}
    value = installer.get("family")
    if value:
        return str(value)
    exe = Path(str(cfg.get("exe", ""))).name
    return FAMILY_BY_EXE.get(exe, "glm")


def label(fam: str) -> str:
    return TUNING.get(fam, (fam, ()))[0]


def tunables(fam: str) -> tuple[str, ...]:
    return TUNING.get(fam, (fam, ()))[1]


def args_map(args: list[Any] | None) -> dict[str, Any]:
    values: dict[str, Any] = {}
    items = [str(item) for item in (args or [])]
    index = 0
    while index < len(items):
        item = items[index]
        if item.startswith("--"):
            if index + 1 < len(items) and not items[index + 1].startswith("--"):
                values[item] = items[index + 1]
                index += 2
            else:
                values[item] = True
                index += 1
        else:
            index += 1
    return values


def get_arg(cfg: dict[str, Any], flag: str, default: Any = None) -> Any:
    return args_map(cfg.get("args")).get(flag, default)


def set_arg(cfg: dict[str, Any], flag: str, value: Any) -> dict[str, Any]:
    items = [str(item) for item in (cfg.get("args") or [])]
    kept: list[str] = []
    index = 0
    while index < len(items):
        if items[index] == flag:
            index += 2 if index + 1 < len(items) and not items[index + 1].startswith("--") else 1
            continue
        kept.append(items[index])
        index += 1
    kept.append(flag)
    if value is not True and value is not None and str(value) != "":
        kept.append(str(value))
    cfg["args"] = kept
    return cfg


def backup(path: Path | str) -> Path:
    source = Path(path)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = source.with_name(f"{source.name}.bak-studio-{stamp}")
    target.write_text(source.read_text(encoding="utf-8-sig"), encoding="utf-8")
    return target


def save(path: Path | str, cfg: dict[str, Any], keep_backup: bool = True) -> Path:
    target = Path(path)
    if keep_backup and target.exists():
        backup(target)
    atomic_write_text(target, json.dumps(cfg, indent=1) + "\n", mode=0o644)
    return target


def restore(backup_path: Path | str, path: Path | str) -> None:
    atomic_write_text(
        Path(path),
        Path(backup_path).read_text(encoding="utf-8"),
        mode=0o644,
    )


def diff(before: str, after: str) -> str:
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile="avant",
            tofile="après",
        )
    )

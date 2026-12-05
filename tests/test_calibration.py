from __future__ import annotations

import json
from pathlib import Path

from maya_studio.core import calibration


def make_config(tmp_path: Path, family: str = "deepseek") -> Path:
    path = tmp_path / "maya-ds4.json"
    path.write_text(
        json.dumps(
            {
                "exe": "/repo/build/maya-ds4",
                "args": ["--max-context", "4096", "--tp", "2"],
                "installer": {"family": family},
                "host": "127.0.0.1",
                "port": 18081,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def bench_sequence(*values: float):
    items = iter(values)

    def fn(repo, config, on_line=None, timeout=0):
        return calibration.BenchResult(
            decode_tok_s=next(items), prefill={2: 100.0}, context=4096
        )

    return fn


def calibrate_changes(flag: str = "--reserve-mib", value: str = "512"):
    def fn(repo, config, on_line=None, timeout=0):
        cfg = json.loads(Path(config).read_text(encoding="utf-8"))
        cfg["args"] = list(cfg["args"]) + [flag, value]
        Path(config).write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
        return 0, "ok", ""

    return fn


def test_parse_bench() -> None:
    text = """
Project Maya v1.2.0 benchmark, 2026-12-05 10:00
GPUs: 1,2; RAM 750 GB; CPU Xeon
setup: maya-ds4.json, context 1048576, GPUs [1, 2], drafting: dspark
decode (writing the answer): median 26.7 (26.2–27.1) tokens/s over 3 answers of 256 tokens (greedy, thinking off)
prompt reading: 2K tokens, median 1234.5 tokens/s
prompt reading: 8K tokens, median 1100.0 tokens/s
wall time: quiet check 10 s, all 200 s
"""
    result = calibration.parse_bench(text)
    assert result.decode_tok_s == 26.7
    assert result.prefill == {2: 1234.5, 8: 1100.0}
    assert result.context == 1048576
    assert result.drafting == "dspark"


def test_manual_does_not_change(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    before = config.read_text(encoding="utf-8")
    result = calibration.calibrate(
        tmp_path,
        config,
        mode="manual",
        bench_fn=bench_sequence(10.0),
        calibrate_fn=calibrate_changes(),
    )
    assert result.before.decode_tok_s == 10.0
    assert not result.applied
    assert config.read_text(encoding="utf-8") == before


def test_assisted_pending_then_cancel(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    before = config.read_text(encoding="utf-8")
    result = calibration.calibrate(
        tmp_path,
        config,
        mode="assisted",
        bench_fn=bench_sequence(10.0),
        calibrate_fn=calibrate_changes(),
    )
    assert result.pending
    assert result.diff
    assert config.read_text(encoding="utf-8") != before
    calibration.cancel(result)
    assert config.read_text(encoding="utf-8") == before


def test_assisted_confirmed_and_improved(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    result = calibration.calibrate(
        tmp_path,
        config,
        mode="assisted",
        confirm=lambda diff: True,
        bench_fn=bench_sequence(10.0, 12.0),
        calibrate_fn=calibrate_changes(),
    )
    assert result.applied
    assert result.after.decode_tok_s == 12.0
    assert "--reserve-mib" in config.read_text(encoding="utf-8")


def test_assisted_refused_restores(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    before = config.read_text(encoding="utf-8")
    result = calibration.calibrate(
        tmp_path,
        config,
        mode="assisted",
        confirm=lambda diff: False,
        bench_fn=bench_sequence(10.0),
        calibrate_fn=calibrate_changes(),
    )
    assert result.rolled_back
    assert config.read_text(encoding="utf-8") == before


def test_auto_rolls_back_when_worse(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    before = config.read_text(encoding="utf-8")
    result = calibration.calibrate(
        tmp_path,
        config,
        mode="auto",
        bench_fn=bench_sequence(10.0, 9.0),
        calibrate_fn=calibrate_changes(),
    )
    assert result.rolled_back
    assert config.read_text(encoding="utf-8") == before


def test_auto_keeps_when_better(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    result = calibration.calibrate(
        tmp_path,
        config,
        mode="auto",
        bench_fn=bench_sequence(10.0, 12.0),
        calibrate_fn=calibrate_changes(),
    )
    assert result.applied
    assert "--reserve-mib" in config.read_text(encoding="utf-8")


def test_no_change_reports(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    before = config.read_text(encoding="utf-8")

    def no_change(repo, path, on_line=None, timeout=0):
        return 0, "rien à régler", ""

    result = calibration.calibrate(
        tmp_path,
        config,
        mode="auto",
        bench_fn=bench_sequence(10.0),
        calibrate_fn=no_change,
    )
    assert result.error and "aucun réglage" in result.error
    assert config.read_text(encoding="utf-8") == before


def test_verify_worse_restores(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    before = config.read_text(encoding="utf-8")
    backup = tmp_path / "backup.json"
    backup.write_text(before, encoding="utf-8")
    config.write_text(before.replace('"2"', '"4"'), encoding="utf-8")
    result = calibration.verify(
        tmp_path,
        config,
        calibration.BenchResult(decode_tok_s=10.0),
        backup,
        bench_fn=bench_sequence(9.0),
    )
    assert result.rolled_back
    assert config.read_text(encoding="utf-8") == before


def test_engine_info(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    info = calibration.engine_info(config)
    assert info["family"] == "deepseek"
    assert "--tp" in info["tunables"]

"""Mesure et calibration par moteur.

Trois modes :

- **manuel** : mesure la config telle quelle, ne touche à rien ;
- **assisté** : mesure, lance `maya.sh --calibrate`, montre le diff, attend validation ;
- **full auto** : mesure, calibre, re-mesure, garde si le décodage progresse d'au moins 2 %,
  sinon restaure la config.

Les moteurs sans calibration automatique (Hy4, Inkling 2, Qwen4) répondent « rien à régler » :
la mesure reste disponible, et le mode manuel permet d'éditer leurs paramètres.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import config as config_mod
from .exec import Runner, run
from .process import Process
from .server import health

MODES: tuple[str, ...] = ("manual", "assisted", "auto")
MODE_LABELS: dict[str, str] = {
    "manual": "Manuel (mesure seulement)",
    "assisted": "Assisté (propose, tu valides)",
    "auto": "Full auto (garde si meilleur)",
}

DECODE_RE = re.compile(r"decode \(writing the answer\): median ([\d.]+)[^\n]*?tokens/s")
PROMPT_RE = re.compile(r"prompt reading: (\d+)K tokens, median ([\d.]+)[^\n]*?tokens/s")
CONTEXT_RE = re.compile(r"context (\d+)")
DRAFT_RE = re.compile(r"drafting: ([^;\n]+)")


class CalibrationError(Exception):
    """Mesure ou calibration impossible."""


@dataclass
class BenchResult:
    decode_tok_s: float | None = None
    prefill: dict[int, float] = field(default_factory=dict)
    context: int | None = None
    drafting: str | None = None
    raw: str = ""
    path: Path | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "decode_tok_s": self.decode_tok_s,
            "prefill": {str(key): value for key, value in self.prefill.items()},
            "context": self.context,
            "drafting": self.drafting,
            "path": str(self.path) if self.path else None,
        }


@dataclass
class CalibrationResult:
    mode: str
    config: Path
    before: BenchResult | None = None
    after: BenchResult | None = None
    diff: str = ""
    applied: bool = False
    rolled_back: bool = False
    pending: bool = False
    backup: Path | None = None
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "config": str(self.config),
            "before": self.before.as_dict() if self.before else None,
            "after": self.after.as_dict() if self.after else None,
            "diff": self.diff,
            "applied": self.applied,
            "rolled_back": self.rolled_back,
            "pending": self.pending,
            "backup": str(self.backup) if self.backup else None,
            "error": self.error,
        }


def parse_bench(text: str) -> BenchResult:
    decode = DECODE_RE.search(text or "")
    prefill = {
        int(match.group(1)): float(match.group(2))
        for match in PROMPT_RE.finditer(text or "")
    }
    context = CONTEXT_RE.search(text or "")
    drafting = DRAFT_RE.search(text or "")
    return BenchResult(
        decode_tok_s=float(decode.group(1)) if decode else None,
        prefill=prefill,
        context=int(context.group(1)) if context else None,
        drafting=drafting.group(1).strip() if drafting else None,
        raw=text or "",
    )


def server_on_config(cfg: dict[str, Any]) -> bool:
    port = cfg.get("port")
    if not port:
        return False
    return health(str(cfg.get("host") or "127.0.0.1"), int(port)) is not None


def _stream(
    command: list[str],
    cwd: Path,
    on_line: Callable[[str], None] | None = None,
    timeout: float = 7200.0,
    runner: Runner = run,
) -> tuple[int, str, str]:
    if on_line is None:
        return runner(command, cwd, timeout=timeout)
    process = Process(command, cwd=cwd, on_line=on_line).start()
    try:
        code = process.wait(timeout=timeout)
    except BaseException:
        process.stop(timeout=10)
        raise
    return int(code or 0), "\n".join(process.lines), ""


def run_bench(
    repo: Path | str,
    config: Path | str,
    on_line: Callable[[str], None] | None = None,
    timeout: float = 3600.0,
    runner: Runner = run,
) -> BenchResult:
    repo = Path(repo)
    config = Path(config)
    cfg = config_mod.load(config)
    if server_on_config(cfg):
        raise CalibrationError(
            f"un serveur répond sur {cfg.get('host')}:{cfg.get('port')} : "
            "arrêtez-le avant de mesurer"
        )
    bench_file = repo / "maya-bench.txt"
    bench_file.unlink(missing_ok=True)
    command = [
        str(repo / "maya.sh"),
        "--bench",
        "--config",
        str(config),
        "--plain",
    ]
    code, out, err = _stream(command, repo, on_line, timeout, runner)
    text = (
        bench_file.read_text(encoding="utf-8", errors="replace")
        if bench_file.exists()
        else ""
    )
    result = parse_bench(text or out or err)
    result.path = bench_file if bench_file.exists() else None
    if code != 0 and result.decode_tok_s is None:
        raise CalibrationError(
            f"--bench a échoué (code {code}) : {(err or out).strip()[-500:]}"
        )
    return result


def run_calibrate(
    repo: Path | str,
    config: Path | str,
    on_line: Callable[[str], None] | None = None,
    timeout: float = 7200.0,
    runner: Runner = run,
) -> tuple[int, str, str]:
    repo = Path(repo)
    config = Path(config)
    cfg = config_mod.load(config)
    if server_on_config(cfg):
        raise CalibrationError(
            f"un serveur répond sur {cfg.get('host')}:{cfg.get('port')} : "
            "arrêtez-le avant de calibrer"
        )
    command = [
        str(repo / "maya.sh"),
        "--calibrate",
        "--config",
        str(config),
        "--no-start",
        "--plain",
    ]
    return _stream(command, repo, on_line, timeout, runner)


def _improved(before: BenchResult | None, after: BenchResult | None) -> bool:
    if after is None or after.decode_tok_s is None:
        return False
    if before is None or before.decode_tok_s is None:
        return True
    return after.decode_tok_s >= before.decode_tok_s * 1.02


def calibrate(
    repo: Path | str,
    config: Path | str,
    mode: str = "assisted",
    on_line: Callable[[str], None] | None = None,
    confirm: Callable[[str], bool] | None = None,
    bench_fn: Callable[..., BenchResult] = run_bench,
    calibrate_fn: Callable[..., tuple[int, str, str]] = run_calibrate,
    timeout_bench: float = 3600.0,
    timeout_calibrate: float = 7200.0,
) -> CalibrationResult:
    if mode not in MODES:
        raise CalibrationError(f"mode inconnu : {mode}")
    repo = Path(repo)
    config = Path(config)
    if not config.is_file():
        raise CalibrationError(f"config absente : {config}")

    before_text = config.read_text(encoding="utf-8-sig")
    before = bench_fn(repo, config, on_line=on_line, timeout=timeout_bench)
    if mode == "manual":
        return CalibrationResult(mode=mode, config=config, before=before)

    backup_path = config_mod.backup(config)
    try:
        code, out, err = calibrate_fn(
            repo, config, on_line=on_line, timeout=timeout_calibrate
        )
    except Exception as exc:  # noqa: BLE001 - interrompu ou erreur d'exécution
        config_mod.restore(backup_path, config)
        return CalibrationResult(
            mode=mode,
            config=config,
            before=before,
            backup=backup_path,
            rolled_back=True,
            error=f"calibration interrompue : {exc}",
        )

    after_text = config.read_text(encoding="utf-8-sig")
    diff_text = config_mod.diff(before_text, after_text)
    if code != 0:
        config_mod.restore(backup_path, config)
        return CalibrationResult(
            mode=mode,
            config=config,
            before=before,
            diff=diff_text,
            backup=backup_path,
            rolled_back=True,
            error=f"--calibrate a échoué (code {code})",
        )
    if not diff_text.strip():
        return CalibrationResult(
            mode=mode,
            config=config,
            before=before,
            backup=backup_path,
            error="aucun réglage modifié par la calibration",
        )
    if mode == "assisted" and confirm is None:
        return CalibrationResult(
            mode=mode,
            config=config,
            before=before,
            diff=diff_text,
            backup=backup_path,
            pending=True,
        )
    if mode == "assisted" and confirm is not None and not confirm(diff_text):
        config_mod.restore(backup_path, config)
        return CalibrationResult(
            mode=mode,
            config=config,
            before=before,
            diff=diff_text,
            backup=backup_path,
            rolled_back=True,
        )

    after = bench_fn(repo, config, on_line=on_line, timeout=timeout_bench)
    if not _improved(before, after):
        config_mod.restore(backup_path, config)
        return CalibrationResult(
            mode=mode,
            config=config,
            before=before,
            after=after,
            diff=diff_text,
            backup=backup_path,
            rolled_back=True,
            error="mesure après calibration non meilleure : réglages précédents restaurés",
        )
    return CalibrationResult(
        mode=mode,
        config=config,
        before=before,
        after=after,
        diff=diff_text,
        backup=backup_path,
        applied=True,
    )


def verify(
    repo: Path | str,
    config: Path | str,
    before: BenchResult | None,
    backup: Path | str,
    on_line: Callable[[str], None] | None = None,
    timeout: float = 3600.0,
    bench_fn: Callable[..., BenchResult] = run_bench,
) -> CalibrationResult:
    """Après validation assistée : re-mesure, garde si meilleur, sinon restaure."""
    config = Path(config)
    after = bench_fn(repo, config, on_line=on_line, timeout=timeout)
    if not _improved(before, after):
        config_mod.restore(backup, config)
        return CalibrationResult(
            mode="assisted",
            config=config,
            before=before,
            after=after,
            backup=Path(backup),
            rolled_back=True,
            error="mesure non meilleure : réglages précédents restaurés",
        )
    return CalibrationResult(
        mode="assisted",
        config=config,
        before=before,
        after=after,
        backup=Path(backup),
        applied=True,
    )


def cancel(result: CalibrationResult) -> CalibrationResult:
    """Annule une calibration assistée en attente (restaure la sauvegarde)."""
    if result.pending and result.backup:
        config_mod.restore(result.backup, result.config)
        result.pending = False
        result.rolled_back = True
    return result


def engine_info(config: Path | str) -> dict[str, Any]:
    cfg = config_mod.load(config)
    fam = config_mod.family(cfg)
    return {
        "family": fam,
        "label": config_mod.label(fam),
        "tunables": list(config_mod.tunables(fam)),
        "exe": cfg.get("exe"),
        "gpu": cfg.get("gpu"),
        "context": config_mod.get_arg(cfg, "--max-context"),
        "port": cfg.get("port"),
    }


def manual_values(config: Path | str) -> dict[str, Any]:
    cfg = config_mod.load(config)
    return {
        flag: config_mod.get_arg(cfg, flag, "")
        for flag in config_mod.tunables(config_mod.family(cfg))
    }


def manual_apply(
    config: Path | str, values: dict[str, Any]
) -> tuple[Path, str]:
    """Écrit les paramètres du mode manuel, avec sauvegarde. → (config, diff)."""
    config = Path(config)
    before = config.read_text(encoding="utf-8-sig")
    cfg = config_mod.load(config)
    for flag, value in values.items():
        config_mod.set_arg(cfg, flag, value)
    config_mod.save(config, cfg, keep_backup=True)
    after = config.read_text(encoding="utf-8-sig")
    return config, config_mod.diff(before, after)

"""Bootstrap headless : dépôt → sonde → setup → config → (démarrage).

Un seul appel `--setup` fait le build, le téléchargement, le pack et la config : c'est l'ordre de
`maya.py` (modèle d'abord, puis outils, build, téléchargement). Le bootstrap ne réimplémente rien,
il orchestre et journalise.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import compat, probe
from .exec import Runner, run
from .process import Process
from .repo import DEFAULT_URL, Repo, RepoError
from .server import Server, ServerSpec, chat_url, is_wildcard_host, lan_url
from .settings import Settings
from .startup import StartupReport
from .state import State

EventFn = Callable[["Step"], None]

#: Fichiers `maya-*.json` qui ne sont pas des configs.
CONFIG_EXCLUDE = (".bak", ".orig", ".prev", ".shared-settings")


@dataclass
class Step:
    name: str
    status: str = "planned"  # planned | running | done | skipped | failed
    detail: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"name": self.name, "status": self.status, "detail": self.detail}


@dataclass
class BootstrapOptions:
    catalog_id: str
    repo: Path
    models: Path
    context: int | None = None
    start: bool = False
    dry_run: bool = False
    tag: str | None = None
    url: str | None = None
    filter_blobs: bool = True
    extra: tuple[str, ...] = ()
    timeout: float = 3600.0
    health_timeout: float = 900.0


@dataclass
class BootstrapReport:
    steps: list[Step]
    ok: bool = False
    error: str | None = None
    config: Path | None = None
    dry_run: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "error": self.error,
            "config": str(self.config) if self.config else None,
            "dry_run": self.dry_run,
            "steps": [step.as_dict() for step in self.steps],
        }

    def summary(self) -> list[str]:
        icons = {
            "planned": "·",
            "running": "…",
            "done": "✓",
            "skipped": "-",
            "failed": "✗",
        }
        return [
            f"{icons.get(step.status, '?')} {step.name} : {step.detail}"
            for step in self.steps
        ]


def plan(options: BootstrapOptions, startup: StartupReport) -> list[Step]:
    setup = compat.setup_command(
        options.catalog_id,
        options.repo,
        options.models,
        options.context,
        startup.resolution.indices,
        options.extra,
    )
    steps = [
        Step("repo", detail=f"{options.repo} (adoption ou clone)"),
        Step("probe", detail="maya.sh --check --yes --plain"),
        Step("setup", detail=" ".join(setup)),
        Step("config", detail="config maya-*.json écrite par le setup"),
    ]
    if options.start:
        steps.append(Step("start", detail="maya.sh --config … puis /health"))
    return steps


def snapshot_configs(repo: Path) -> dict[Path, int]:
    return {
        path: path.stat().st_mtime_ns
        for path in Path(repo).glob("maya-*.json")
        if not any(token in path.name for token in CONFIG_EXCLUDE)
    }


def find_config(repo: Path, before: dict[Path, int] | None = None) -> Path | None:
    """La config écrite ou modifiée par le setup (pas une config antérieure)."""
    candidates: list[tuple[int, Path]] = []
    for path in Path(repo).glob("maya-*.json"):
        if any(token in path.name for token in CONFIG_EXCLUDE):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            mtime = path.stat().st_mtime_ns
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or "exe" not in data or "args" not in data:
            continue
        if before is not None and path in before and mtime <= before[path]:
            continue
        candidates.append((mtime, path))
    if not candidates:
        return None
    return max(candidates)[1]


def run(
    options: BootstrapOptions,
    settings: Settings,
    state: State,
    startup: StartupReport,
    on_event: EventFn | None = None,
    on_line: Callable[[str], None] | None = None,
    runner: Runner = run,
    process_factory: Callable[..., Process] = Process,
    server_factory: Callable[..., Server] = Server,
) -> BootstrapReport:
    steps = plan(options, startup)
    report = BootstrapReport(steps=steps, dry_run=options.dry_run)

    if options.dry_run:
        report.ok = True
        return report
    if not startup.resolution.ok:
        report.error = startup.resolution.error or "aucun GPU sélectionné"
        state.fail(report.error)
        return report

    by_name = {step.name: step for step in steps}

    def emit(name: str, status: str, detail: str | None = None) -> None:
        item = by_name[name]
        item.status = status
        if detail is not None:
            item.detail = detail
        if on_event is not None:
            on_event(item)

    # 1. dépôt -------------------------------------------------------------
    emit("repo", "running")
    repo = Repo(
        options.repo,
        url=options.url or str(settings.get("repo.url", DEFAULT_URL)),
        runner=runner,
    )
    try:
        status = repo.ensure(tag=options.tag, filter_blobs=options.filter_blobs)
    except RepoError as exc:
        emit("repo", "failed", str(exc))
        report.error = str(exc)
        state.fail(str(exc))
        return report
    state.ensure_step("REPO_READY", repo=status.as_dict())
    emit("repo", "done", f"{status.version} ({status.tag or status.commit})")

    # 2. sonde -------------------------------------------------------------
    emit("probe", "running")
    result = probe.run_check(repo.path, runner=runner)
    if not result.ok:
        message = result.error or f"sonde négative ({result.verdict})"
        emit("probe", "failed", message)
        report.error = message
        state.fail(message)
        return report
    state.ensure_step(
        "TOOLCHAIN_READY",
        toolchain={"cuda": result.cuda, "driver": result.driver},
    )
    emit(
        "probe",
        "done",
        f"{len(result.gpus)} GPU · CUDA {result.cuda or '?'} · driver {result.driver or '?'}",
    )

    # 3. setup (build + téléchargement + pack + config) --------------------
    emit("setup", "running")
    before = snapshot_configs(repo.path)
    command = compat.setup_command(
        options.catalog_id,
        repo.path,
        options.models,
        options.context,
        startup.resolution.indices,
        options.extra,
    )
    process = process_factory(command, cwd=repo.path, on_line=on_line)
    process.start()
    try:
        code = process.wait(timeout=options.timeout)
    except KeyboardInterrupt:
        process.stop(timeout=10)
        message = "setup interrompu (Ctrl+C)"
        emit("setup", "failed", message)
        report.error = message
        state.fail(message)
        return report
    except Exception as exc:  # noqa: BLE001 - timeout, etc.
        process.stop(timeout=10)
        message = f"setup interrompu : {exc}"
        emit("setup", "failed", message)
        report.error = message
        state.fail(message)
        return report
    if code != 0:
        tail = "\n".join(process.lines[-20:])
        message = f"setup échoué (code {code})"
        if tail:
            message += f"\n{tail}"
        emit("setup", "failed", message)
        report.error = message
        state.fail(message)
        return report
    state.ensure_step("MODEL_READY")
    emit("setup", "done", "build + téléchargement + config")

    # 4. config ------------------------------------------------------------
    emit("config", "running")
    config = find_config(repo.path, before)
    if config is None:
        message = "aucune config maya-*.json écrite par le setup"
        emit("config", "failed", message)
        report.error = message
        state.fail(message)
        return report
    state.ensure_step("BUILT", model={"config": str(config)})
    report.config = config
    emit("config", "done", str(config))

    # 5. démarrage ---------------------------------------------------------
    if options.start:
        emit("start", "running")
        spec = ServerSpec(
            repo=repo.path,
            config=config,
            gpus=tuple(startup.resolution.indices),
            host=settings.host,
            port=settings.port,
            api_key=settings.get("server.api_key"),
        )
        server = server_factory(spec)
        server.start()
        data = server.wait_ready(timeout=options.health_timeout)
        if data is None:
            server.stop(timeout=30)
            message = "le serveur n'a pas répondu sur /health"
            emit("start", "failed", message)
            report.error = message
            state.fail(message)
            return report
        url = chat_url(settings.host, settings.port)
        lan = lan_url(settings.port) if is_wildcard_host(settings.host) else ""
        state.ensure_step(
            "READY",
            server={
                "port": settings.port,
                "url": url,
                "lan_url": lan or None,
                "pid": server.process.pid if server.process else None,
            },
        )
        emit("start", "done", f"{url} (réseau : {lan})" if lan else url)

    report.ok = True
    return report

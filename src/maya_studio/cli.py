"""Point d'entrée CLI de Maya Studio."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__, paths
from .core import bootstrap, calibration, catalog, hardware, probe, toolchain, updater
from .core.diagnostics import build_report, export_zip
from .core.gpus import GpuDiff, GpuSet
from .core.repo import Repo, RepoError
from .core.secrets import import_cli_token
from .core.server import (
    Server,
    ServerSpec,
    chat_url,
    health,
    is_wildcard_host,
    lan_api_url,
    lan_url,
    stop_pid,
)
from .core.settings import Settings, SettingsError
from .core.startup import startup_check
from .core.state import State, StateError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="maya-studio",
        description="Bootstrap et interface de lancement pour Project Maya.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    # diagnostic
    parser.add_argument("--detect", action="store_true", help="détecte le matériel et la sélection de GPU")
    parser.add_argument("--startup", action="store_true", help="vérification de démarrage (détecte, compare, enregistre)")
    parser.add_argument("--status", action="store_true", help="état courant et changements matériels")
    parser.add_argument("--toolchain", action="store_true", help="paquets, CUDA et driver")
    parser.add_argument("--install-packages", action="store_true", help="installe les paquets manquants (apt)")
    parser.add_argument(
        "--fix",
        action="append",
        choices=["packages", "cuda", "driver", "memlock", "oomd"],
        help="applique une correction de toolchain (répétable ; voir --toolchain)",
    )
    parser.add_argument("--probe", action="store_true", help="exécute maya.sh --check et lit le verdict")
    parser.add_argument("--bench", action="store_true", help="mesure le modèle (maya.sh --bench)")
    parser.add_argument("--calibrate", action="store_true", help="mesure et calibre la config")
    parser.add_argument(
        "--mode",
        choices=["manual", "assisted", "auto"],
        default="assisted",
        help="mode de calibration (défaut : assisted)",
    )
    parser.add_argument("--report", nargs="?", const="maya-report.zip", metavar="ZIP", help="rapport de diagnostic expurgé")
    parser.add_argument("--check-updates", action="store_true", help="vérifie le dépôt et le Studio")
    parser.add_argument("--update-repo", action="store_true", help="met à jour le dépôt Maya")
    parser.add_argument("--update-studio", action="store_true", help="installe la mise à jour du Studio")
    parser.add_argument("--rollback-studio", action="store_true", help="revient à la version précédente du Studio")
    parser.add_argument("--to", help="version cible du rollback Studio")
    parser.add_argument("--manifest", default=updater.MANIFEST_URL, help="URL du manifeste de mise à jour")
    parser.add_argument("--require-signature", action="store_true", help="refuse un manifeste non signé")
    parser.add_argument("--catalog", action="store_true", help="liste les modèles du catalogue")

    # bootstrap
    parser.add_argument("--bootstrap", action="store_true", help="clone, sonde, setup, config, (démarrage)")
    parser.add_argument("--model", metavar="ID", help="id du catalogue pour --bootstrap")
    parser.add_argument("--context", type=int, help="contexte demandé au setup")
    parser.add_argument("--tag", help="tag Maya à cloner (défaut : le plus récent)")
    parser.add_argument("--dry-run", action="store_true", help="montre le plan sans rien exécuter")

    # serveur
    parser.add_argument("--start", action="store_true", help="démarre le serveur (avec --bootstrap : après le setup)")
    parser.add_argument("--stop", action="store_true", help="arrête le serveur enregistré")
    parser.add_argument("--health", action="store_true", help="interroge /health")
    parser.add_argument("--config", type=Path, help="config maya-*.json à démarrer")
    parser.add_argument("--host", help="hôte du serveur (défaut : préférences)")
    parser.add_argument(
        "--lan",
        action="store_true",
        help="écoute sur toutes les interfaces (0.0.0.0) : serveur visible sur le réseau local",
    )
    parser.add_argument("--api-key", help="clé API du serveur (conseillée avec --lan)")
    parser.add_argument("--port", type=int, help="port du serveur (défaut : préférences)")

    # secrets / UI
    parser.add_argument("--import-hf-token", action="store_true", help="importe le token de `hf auth login` (explicite)")
    parser.add_argument("--gui", action="store_true", help="lance l'interface graphique")
    parser.add_argument("--screenshot", metavar="PNG", type=Path, help="capture l'interface hors écran puis quitte")
    parser.add_argument("--json", action="store_true", help="sortie JSON")

    # overrides
    parser.add_argument("--gpus", metavar="SEL", help="« auto », UUID, ou index (hérité)")
    parser.add_argument("--repo", type=Path, help="chemin du dépôt Maya")
    parser.add_argument("--models", type=Path, help="dossier des modèles")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        settings = Settings.load()
        state = State.load()
    except (SettingsError, StateError) as exc:
        print(f"maya-studio: {exc}", file=sys.stderr)
        return 2

    if args.repo is not None:
        settings.set("paths.repo", str(args.repo))
    if args.models is not None:
        settings.set("paths.models", str(args.models))
    if args.gpus is not None:
        settings.set_gpu_selection(args.gpus)
    if args.host is not None:
        settings.set("server.host", args.host)
    elif args.lan:
        settings.set("server.host", "0.0.0.0")
    if args.port is not None:
        settings.set("server.port", args.port)
    if args.api_key is not None:
        settings.set("server.api_key", args.api_key or None)

    if args.import_hf_token:
        source = import_cli_token()
        if source is None:
            print("aucun token dans ~/.cache/huggingface/token", file=sys.stderr)
            return 1
        print(f"token importé ({source})")
        return 0

    if args.catalog:
        for entry in catalog.all_entries():
            suffix = "" if entry.installable else "  (manuel)"
            print(
                f"{entry.id:28} {entry.family:5} {entry.size_gb:7.1f} Go  "
                f"{entry.label}{suffix}"
            )
        return 0

    if args.toolchain:
        report = toolchain.detect()
        fixes = toolchain.plan_fixes(report)

        if args.fix:
            selected = [fix for fix in fixes if fix.key in args.fix]
            if not selected:
                print(
                    "aucune correction correspondante (voir --toolchain)",
                    file=sys.stderr,
                )
                return 0
            if args.dry_run:
                for fix in selected:
                    print(f"{fix.key} : {fix.title}")
                    for command in fix.commands:
                        print("  " + " ".join(command))
                return 0
            for fix in selected:
                print(f"== {fix.title} ==")
                code, _lines = toolchain.apply_fix(fix, on_line=print)
                if code != 0:
                    print(f"échec (code {code})", file=sys.stderr)
                    return 1
                if fix.requires_reboot:
                    state.regress(
                        "NEEDS_REBOOT",
                        "redémarrage requis après installation du driver",
                    )
                    print("Redémarrage requis.")
                elif fix.requires_relogin:
                    print("Reconnectez-vous pour que limits.d prenne effet.")
            report = toolchain.detect()
            if args.json:
                _print_json(report.as_dict())
            else:
                _print_toolchain(report)
            return 0 if report.ok else 1

        if args.install_packages:
            if not report.missing:
                print("toolchain complète : rien à installer")
                return 0
            code, out, err = toolchain.install(report.missing, dry_run=args.dry_run)
            if out:
                print(out)
            if err:
                print(err, file=sys.stderr)
            return 0 if code == 0 else 1
        if args.json:
            payload = report.as_dict()
            payload["fixes"] = [fix.as_dict() for fix in fixes]
            _print_json(payload)
        else:
            _print_toolchain(report)
            if fixes:
                print("\nCorrections proposées :")
                for fix in fixes:
                    tag = " (optionnel)" if fix.optional else ""
                    print(f"  {fix.key:9} {fix.title}{tag} — {fix.detail}")
                print(
                    "\nAppliquer : maya-studio --toolchain --fix <clé> [--dry-run]"
                )
        return 0 if report.ok else 1

    if args.check_updates:
        repo = Repo(settings.repo_path, url=str(settings.get("repo.url")))
        current_tag, latest_tag = updater.check_repo_update(repo)
        studio = None
        error = None
        try:
            studio = updater.check_studio_update(url=args.manifest)
        except updater.UpdateError as exc:
            error = str(exc)
        payload = {
            "studio": {
                "current": __version__,
                "update": studio.as_dict() if studio else None,
                "error": error,
                "install_kind": updater.install_kind(),
            },
            "repo": {"current": current_tag, "latest": latest_tag},
        }
        if args.json:
            _print_json(payload)
        else:
            _print_updates(payload)
        return 0

    if args.update_repo:
        repo = Repo(settings.repo_path, url=str(settings.get("repo.url")))
        try:
            old, new = updater.apply_repo_update(repo, args.tag)
        except RepoError as exc:
            print(f"maya-studio: {exc}", file=sys.stderr)
            return 1
        state.ensure_step("REPO_READY", repo=repo.status().as_dict())
        print(f"dépôt : {old} → {new}")
        print("le rebuild se fera au prochain démarrage")
        return 0

    if args.update_studio:
        kind = updater.install_kind()
        if kind == "deb":
            print(
                "installation système (.deb) : mettez à jour avec "
                "sudo dpkg -i <paquet>",
                file=sys.stderr,
            )
            return 2
        try:
            manifest = updater.fetch_manifest(args.manifest)
        except updater.UpdateError as exc:
            print(f"maya-studio: {exc}", file=sys.stderr)
            return 1
        if not updater.is_newer(manifest.version, __version__):
            print(f"à jour ({__version__})")
            return 0
        archive = (
            paths.cache_dir()
            / "updates"
            / f"maya-studio-{manifest.version}.tar.gz"
        )
        try:
            updater.download(
                manifest.url, archive, manifest.sha256, on_progress=_progress
            )
        except updater.UpdateError as exc:
            print(f"\nmaya-studio: {exc}", file=sys.stderr)
            return 1
        ok, message = updater.verify_signature(manifest, archive)
        if args.require_signature and not ok:
            print(f"maya-studio: signature refusée : {message}", file=sys.stderr)
            return 1
        try:
            target = updater.install_archive(archive, manifest.version)
        except updater.UpdateError as exc:
            print(f"maya-studio: {exc}", file=sys.stderr)
            return 1
        print(f"installé {manifest.version} dans {target}")
        print(f"relancez {updater.StudioInstall.default().bin_link}")
        return 0

    if args.rollback_studio:
        try:
            version = updater.rollback(version=args.to)
        except updater.UpdateError as exc:
            print(f"maya-studio: {exc}", file=sys.stderr)
            return 1
        print(f"Studio : retour à {version}")
        return 0

    if args.bench or args.calibrate:
        config = _pick_config(settings, args)
        if config is None:
            print(
                "maya-studio: aucune config maya-*.json (voir --repo ou --config)",
                file=sys.stderr,
            )
            return 2
        try:
            if args.bench:
                result = calibration.run_bench(
                    settings.repo_path,
                    config,
                    on_line=None if args.json else print,
                )
                if args.json:
                    _print_json(result.as_dict())
                else:
                    _print_bench(result)
                return 0
            result = calibration.calibrate(
                settings.repo_path,
                config,
                mode=args.mode,
                on_line=None if args.json else print,
                confirm=(lambda diff: args.yes) if args.mode == "assisted" else None,
            )
        except calibration.CalibrationError as exc:
            print(f"maya-studio: {exc}", file=sys.stderr)
            return 1
        if args.json:
            _print_json(result.as_dict())
        else:
            _print_calibration(result)
        return 0 if result.error is None else 1

    if args.probe:
        result = probe.run_check(settings.repo_path)
        if args.json:
            _print_json(result.as_dict())
        else:
            _print_probe(result)
        return 0 if result.ok else 1

    if args.bootstrap:
        if not args.model:
            print("maya-studio: --bootstrap exige --model <id> (voir --catalog)", file=sys.stderr)
            return 2
        startup = startup_check(settings, state)
        options = bootstrap.BootstrapOptions(
            catalog_id=args.model,
            repo=settings.repo_path,
            models=settings.models_path,
            context=args.context,
            start=args.start,
            dry_run=args.dry_run,
            tag=args.tag,
        )
        report = bootstrap.run(options, settings, state, startup)
        if args.json:
            _print_json(report.as_dict())
        else:
            for line in report.summary():
                print(line)
            if not report.ok:
                print(f"\néchec : {report.error}", file=sys.stderr)
        return 0 if report.ok else 1

    if args.stop:
        pid = (state.section("server") or {}).get("pid")
        if not pid:
            print("maya-studio: aucun serveur enregistré", file=sys.stderr)
            return 2
        stopped = stop_pid(int(pid))
        if stopped:
            state.set_section("server", pid=None)
            state.save()
        print("serveur arrêté" if stopped else "processus absent")
        return 0 if stopped else 1

    if args.health:
        data = health(settings.host, settings.port)
        if data is None:
            print("pas de réponse sur /health", file=sys.stderr)
            return 1
        if args.json:
            _print_json(data)
        else:
            print(
                f"{data.get('status')} · {data.get('model')} · version {data.get('version')}"
            )
        return 0 if data.get("status") == "ok" else 1

    if args.start:
        existing = health(settings.host, settings.port)
        if existing and existing.get("status") == "ok":
            print(
                f"un serveur répond déjà sur {settings.host}:{settings.port} "
                f"({existing.get('model')}) : arrêtez-le ou changez de port",
                file=sys.stderr,
            )
            return 1
        startup = startup_check(settings, state)
        config = args.config or bootstrap.find_config(settings.repo_path)
        if config is None:
            print("maya-studio: aucune config maya-*.json à démarrer", file=sys.stderr)
            return 2
        settings.set("server.host", settings.host)
        settings.set("server.port", settings.port)
        settings.save()
        spec = ServerSpec(
            repo=settings.repo_path,
            config=Path(config),
            gpus=tuple(startup.resolution.indices),
            host=settings.host,
            port=settings.port,
            api_key=settings.get("server.api_key"),
        )
        on_line = None if args.json else (lambda line: print(line, flush=True))
        server = Server(spec, on_line=on_line)
        server.start()
        if not args.json:
            print(f"Serveur lancé (PID {server.process.pid}) — attente de /health…")
        data = server.wait_ready(timeout=900)
        if data is None:
            print("échec : /health ne répond pas", file=sys.stderr)
            server.stop(timeout=30)
            return 1
        url = chat_url(settings.host, settings.port)
        if args.json:
            _print_json(data)
        else:
            print(f"Prêt : {url}")
            if is_wildcard_host(settings.host):
                lan = lan_url(settings.port)
                if lan:
                    print(f"Réseau local : {lan} (API : {lan_api_url(settings.port)})")
                else:
                    print("Réseau local : aucune adresse IPv4 détectée")
        state.ensure_step(
            "READY",
            server={
                "port": settings.port,
                "url": url,
                "pid": server.process.pid if server.process else None,
            },
        )
        try:
            return int(server.process.wait() or 0)
        except KeyboardInterrupt:
            server.stop()
            return 130

    if args.report is not None:
        report = build_report(settings, state)
        target = export_zip(args.report, report)
        print(target)
        return 0

    if args.detect:
        snapshot = hardware.snapshot()
        selection = GpuSet.from_list(snapshot.get("gpus")).resolve(settings.gpu_selection)
        payload = {
            "studio": {"version": __version__},
            "hardware": snapshot,
            "selection": selection.as_dict(),
        }
        if args.json:
            _print_json(payload)
        else:
            _print_detect(payload)
        return 0 if selection.ok else 1

    if args.startup:
        try:
            report = startup_check(settings, state)
        except (SettingsError, StateError) as exc:
            print(f"maya-studio: {exc}", file=sys.stderr)
            return 2
        if args.json:
            _print_json(report.as_dict())
        else:
            for line in report.summary():
                print(line)
            print(f"\nÉtat : {report.state_step}")
        return 0 if report.resolution.ok else 1

    if args.status:
        snapshot = hardware.snapshot()
        current = GpuSet.from_list(snapshot.get("gpus"))
        selection = current.resolve(settings.gpu_selection)
        diff = state.diff_hardware(snapshot)
        payload = {
            "studio": {"version": __version__},
            "state": {
                "step": state.step,
                "completed": state.completed,
                "last_error": state.last_error,
                "updated_at": state.data.get("updated_at"),
            },
            "settings": {
                "repo": str(settings.repo_path),
                "models": str(settings.models_path),
                "host": settings.host,
                "port": settings.port,
                "gpus": settings.gpu_selection,
            },
            "hardware": snapshot,
            "selection": selection.as_dict(),
            "diff": _diff_dict(diff),
            "has_snapshot": state.last_hardware() is not None,
        }
        if args.json:
            _print_json(payload)
        else:
            _print_status(payload)
        return 0 if selection.ok else 1

    if args.screenshot is not None:
        from .ui.app import run

        return run(settings=settings, state=state, screenshot=args.screenshot)

    if args.gui:
        from .ui.app import run

        return run(settings=settings, state=state)

    parser.print_help()
    return 0


# --------------------------------------------------------------------------- sorties
def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _diff_dict(diff: GpuDiff) -> dict[str, Any]:
    return {
        "added": [gpu.as_dict() for gpu in diff.added],
        "removed": [gpu.as_dict() for gpu in diff.removed],
        "moved": [
            {"uuid": uuid, "from": old, "to": new} for uuid, old, new in diff.moved
        ],
        "changed": list(diff.changed),
        "empty": diff.empty,
    }


def _print_detect(payload: dict[str, Any]) -> None:
    snapshot = payload["hardware"]
    gpus = snapshot.get("gpus") or []
    print(f"Maya Studio {payload['studio']['version']} — {len(gpus)} GPU")
    for gpu in gpus:
        print(
            "  GPU {index} · {name} · {vram:.0f} Go · CC {cc} · {uuid}".format(
                index=gpu.get("index"),
                name=gpu.get("name", "?"),
                vram=(gpu.get("vram_mib") or 0) / 1024,
                cc=gpu.get("compute_cap", "?"),
                uuid=gpu.get("uuid", "?"),
            )
        )
    cuda = (snapshot.get("cuda") or {}).get("version") or "absent"
    print(
        f"  CUDA {cuda} · driver {snapshot.get('driver') or 'absent'} · "
        f"RAM {snapshot.get('ram_gib', 0):.0f} Go"
    )
    selection = payload["selection"]
    if selection["error"]:
        print(f"  [!] sélection impossible : {selection['error']}")
    else:
        print(
            "  Sélection ({mode}) : index {indices} — {uuids}".format(
                mode=selection["mode"],
                indices=", ".join(str(index) for index in selection["indices"]),
                uuids=", ".join(selection["uuids"]),
            )
        )
    for warning in snapshot.get("warnings") or []:
        print(f"  [!] {warning}")
    for warning in selection.get("warnings") or []:
        print(f"  [!] {warning}")


def _print_status(payload: dict[str, Any]) -> None:
    state = payload["state"]
    settings = payload["settings"]
    snapshot = payload["hardware"]
    print(f"Maya Studio {payload['studio']['version']}")
    print(f"  état : {state['step']} (maj {state['updated_at'] or 'jamais'})")
    if state["last_error"]:
        print(f"  dernière erreur : {state['last_error']}")
    print(f"  dépôt : {settings['repo']}")
    print(f"  modèles : {settings['models']}")
    print(f"  serveur : {settings['host']}:{settings['port']}")
    print(
        f"  GPU : {len(snapshot.get('gpus') or [])} · CUDA "
        f"{(snapshot.get('cuda') or {}).get('version') or 'absent'} · RAM "
        f"{snapshot.get('ram_gib', 0):.0f} Go"
    )
    selection = payload["selection"]
    if selection["error"]:
        print(f"  [!] sélection impossible : {selection['error']}")
    else:
        print(
            "  sélection ({mode}) : index {indices}".format(
                mode=selection["mode"],
                indices=", ".join(str(index) for index in selection["indices"]),
            )
        )
    diff = payload["diff"]
    if not payload.get("has_snapshot"):
        print("  premier relevé (aucun snapshot précédent)")
    elif diff["empty"]:
        print("  aucun changement matériel depuis le dernier snapshot")
    else:
        for gpu in diff["added"]:
            print(f"  + GPU ajouté : {gpu['name']} ({gpu['uuid']})")
        for gpu in diff["removed"]:
            print(f"  - GPU retiré : {gpu['name']} ({gpu['uuid']})")
        for move in diff["moved"]:
            print(f"  ~ GPU déplacé : {move['uuid']} index {move['from']} → {move['to']}")
        for change in diff["changed"]:
            print(
                f"  ~ GPU modifié : {change['uuid']} {change['field']} "
                f"{change['old']} → {change['new']}"
            )
    for warning in payload["selection"].get("warnings") or []:
        print(f"  [!] {warning}")


def _pick_config(settings: Settings, args: Any) -> Path | None:
    if getattr(args, "config", None):
        return Path(args.config)
    return bootstrap.find_config(settings.repo_path)


def _print_bench(result: calibration.BenchResult) -> None:
    print(f"décodage : {result.decode_tok_s if result.decode_tok_s is not None else '?'} tokens/s")
    for size, value in sorted(result.prefill.items()):
        print(f"prompt {size}K : {value:.1f} tokens/s")
    print(
        f"contexte : {result.context or '?'} · drafting : {result.drafting or '—'}"
    )


def _print_calibration(result: calibration.CalibrationResult) -> None:
    print(f"mode : {result.mode} · config : {result.config}")
    if result.before:
        print(f"avant : {result.before.decode_tok_s} tokens/s")
    if result.after:
        print(f"après : {result.after.decode_tok_s} tokens/s")
    if result.pending:
        print("réglages proposés (relancez avec --yes pour appliquer) :")
        print(result.diff)
    elif result.applied:
        print("appliqué.")
        print(result.diff)
    elif result.rolled_back:
        print("restauré." + (f" {result.error}" if result.error else ""))
        print(result.diff)
    elif result.error:
        print(result.error)


def _progress(done: int, total: int) -> None:
    if total:
        print(
            f"\r  {done * 100 // total}% ({done / 1e6:.0f}/{total / 1e6:.0f} Mo)",
            end="",
            flush=True,
        )
    else:
        print(f"\r  {done / 1e6:.0f} Mo", end="", flush=True)


def _print_updates(payload: dict[str, Any]) -> None:
    studio = payload["studio"]
    print(f"Studio : {studio['current']} ({studio['install_kind']})")
    if studio["update"]:
        print(f"  mise à jour disponible : {studio['update']['version']}")
        notes = (studio["update"].get("notes") or "").strip()
        if notes:
            print("  " + notes[:300].replace("\n", "\n  "))
    elif studio["error"]:
        print(f"  [!] vérification impossible : {studio['error']}")
    else:
        print("  à jour")
    repo = payload["repo"]
    if repo["latest"]:
        print(
            f"Dépôt : {repo['current']} → {repo['latest']} "
            "(onglet Dépôt ou --update-repo)"
        )
    else:
        print(f"Dépôt : {repo['current']} (à jour)")


def _print_toolchain(report: toolchain.ToolchainReport) -> None:
    print("Toolchain : " + ("complète" if report.ok else "incomplète"))
    if report.missing:
        print("  paquets manquants : " + ", ".join(report.missing))
    cuda = report.cuda or {}
    print(f"  CUDA : {cuda.get('version') or 'absent'} ({cuda.get('nvcc') or '—'})")
    print(
        f"  driver : {report.driver or 'absent'} → CUDA recommandé "
        f"{report.recommended_cuda or '—'}"
    )
    print(f"  pkexec : {'oui' if report.pkexec else 'non'}")
    for warning in report.warnings:
        print(f"  [!] {warning}")


def _print_probe(result: probe.ProbeResult) -> None:
    print(f"Sonde : {'OK' if result.ok else 'échec'} ({result.verdict or '?'})")
    for gpu in result.gpus:
        print(
            f"  GPU {gpu['index']} · {gpu['name']} · {gpu['vram_gb']:.0f} Go"
        )
    print(
        f"  CUDA {result.cuda or '?'} · driver {result.driver or '?'} · "
        f"RAM {result.ram_gb or 0:.0f} Go"
    )
    for warning in result.warnings:
        print(f"  [!] {warning}")
    if result.error:
        print(f"  [!] {result.error}")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

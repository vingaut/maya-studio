"""Point d'entrée CLI de Maya Studio."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .core import hardware
from .core.diagnostics import build_report, export_zip
from .core.gpus import GpuDiff, GpuSet
from .core.settings import Settings, SettingsError
from .core.startup import startup_check
from .core.state import State, StateError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="maya-studio",
        description="Bootstrap et interface de lancement pour Project Maya.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--detect",
        action="store_true",
        help="détecte le matériel et la sélection de GPU (lecture seule, JSON avec --json)",
    )
    parser.add_argument(
        "--startup",
        action="store_true",
        help="vérification de démarrage : détecte, compare, résout et enregistre",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="état courant, sélection et changements matériels depuis le dernier snapshot",
    )
    parser.add_argument(
        "--report",
        nargs="?",
        const="maya-report.zip",
        metavar="ZIP",
        help="écrit un rapport de diagnostic expurgé (défaut : maya-report.zip)",
    )
    parser.add_argument("--gui", action="store_true", help="lance l'interface graphique")
    parser.add_argument(
        "--screenshot",
        metavar="PNG",
        type=Path,
        help="capture l'interface hors écran puis quitte (test)",
    )
    parser.add_argument("--json", action="store_true", help="sortie JSON")
    parser.add_argument(
        "--gpus",
        metavar="SEL",
        help="sélection : « auto », des UUID séparés par des virgules, ou des index (hérité)",
    )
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


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

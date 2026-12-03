"""Exécution de commandes avec sortie capturée.

`Runner` est injectable partout : les tests n'ont besoin ni de git, ni d'apt, ni de GPU.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable, Sequence

Runner = Callable[[Sequence[str], "Path | None"], tuple[int, str, str]]


def run(
    cmd: Sequence[str],
    cwd: Path | None = None,
    timeout: float = 300.0,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            [str(part) for part in cmd],
            cwd=str(cwd) if cwd else None,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except FileNotFoundError:
        return 127, "", "command not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:
        return 126, "", str(exc)

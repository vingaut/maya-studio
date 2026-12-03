"""Processus long en groupe : sortie en flux, arrêt propre.

`start_new_session=True` place le processus dans son propre groupe : `killpg` arrête aussi les
enfants (moteur, serveur), pas seulement `maya.sh`.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
from pathlib import Path
from typing import Callable, Sequence

LineHandler = Callable[[str], None]


class Process:
    def __init__(
        self,
        cmd: Sequence[str],
        cwd: Path | str | None = None,
        env: dict[str, str] | None = None,
        on_line: LineHandler | None = None,
    ):
        self.cmd = [str(part) for part in cmd]
        self.cwd = Path(cwd) if cwd else None
        self.env = env
        self.on_line = on_line
        self.lines: list[str] = []
        self._proc: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> "Process":
        if self._proc is not None:
            raise RuntimeError("processus déjà lancé")
        self._proc = subprocess.Popen(
            self.cmd,
            cwd=str(self.cwd) if self.cwd else None,
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,
        )
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()
        return self

    def _read(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for line in self._proc.stdout:
            text = line.rstrip("\n")
            self.lines.append(text)
            if self.on_line is not None:
                try:
                    self.on_line(text)
                except Exception:  # noqa: BLE001 - un callback ne doit pas tuer le lecteur
                    pass

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def wait(self, timeout: float | None = None) -> int | None:
        if self._proc is None:
            return None
        code = self._proc.wait(timeout=timeout)
        if self._thread is not None:
            self._thread.join(timeout=5)
        return code

    def stop(self, timeout: float = 90.0) -> bool:
        """SIGTERM au groupe, puis SIGKILL après `timeout` secondes."""
        if not self.is_running() or self._proc is None:
            return False
        try:
            os.killpg(os.getpgid(self._proc.pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            return False
        try:
            self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(self._proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            self._proc.wait(timeout=10)
        return True

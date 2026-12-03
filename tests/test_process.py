from __future__ import annotations

import sys
import time

from maya_studio.core.process import Process


def test_lines() -> None:
    process = Process(
        [sys.executable, "-c", "print('hello'); print('world')"]
    ).start()
    assert process.wait(10) == 0
    assert process.lines == ["hello", "world"]


def test_stop() -> None:
    process = Process([sys.executable, "-c", "import time; time.sleep(30)"]).start()
    time.sleep(0.2)
    assert process.is_running()
    assert process.stop(timeout=2)
    assert not process.is_running()


def test_stop_kills_a_process_that_ignores_sigterm() -> None:
    code = (
        "import signal, time; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "time.sleep(30)"
    )
    process = Process([sys.executable, "-c", code]).start()
    time.sleep(0.3)
    assert process.stop(timeout=1)
    assert not process.is_running()

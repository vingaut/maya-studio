"""Entrée de l'interface graphique."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any


def run(settings: Any = None, state: Any = None, screenshot: Any = None) -> int:
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "PySide6 n'est pas installé : .venv/bin/pip install -e '.[gui]'",
            file=sys.stderr,
        )
        return 1

    from ..core.settings import Settings
    from ..core.state import State
    from .context import AppContext
    from .main_window import MainWindow
    from .theme import apply_theme

    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)
    icon = Path(__file__).resolve().parent.parent / "resources" / "icon.png"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))

    context = AppContext(
        settings=settings or Settings.load(), state=state or State.load()
    )
    window = MainWindow(context)
    window.show()

    if screenshot is not None:
        tab = os.environ.get("MAYA_STUDIO_SCREENSHOT_TAB")
        if tab is not None:
            try:
                window.tabs.setCurrentIndex(int(tab))
            except ValueError:
                pass

        def _capture() -> None:
            if window.busy():
                QTimer.singleShot(400, _capture)
                return
            window.grab().save(str(screenshot))
            app.quit()

        QTimer.singleShot(2000, _capture)

    return app.exec()

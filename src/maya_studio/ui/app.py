"""Interface minimale PySide6 (P0).

Affiche le matériel détecté, la sélection résolue et les avertissements. L'assistant complet
arrive en P4 ; ce module sert surtout à valider le packaging et le démarrage.
"""

from __future__ import annotations

import sys
from typing import Any


def run(settings: Any = None, state: Any = None, screenshot: Any = None) -> int:
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import (
            QApplication,
            QHBoxLayout,
            QLabel,
            QMainWindow,
            QPushButton,
            QTableWidget,
            QTableWidgetItem,
            QVBoxLayout,
            QWidget,
        )
    except ImportError:
        print(
            "PySide6 n'est pas installé : .venv/bin/pip install -e '.[gui]'",
            file=sys.stderr,
        )
        return 1

    from ..core.settings import Settings
    from ..core.startup import startup_check
    from ..core.state import State

    settings = settings or Settings.load()
    state = state or State.load()
    app = QApplication.instance() or QApplication(sys.argv)

    class Window(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Maya Studio")
            self.resize(960, 580)

            central = QWidget()
            layout = QVBoxLayout(central)

            title = QLabel("Maya Studio")
            title.setStyleSheet("font-size: 22px; font-weight: 600;")
            self.status = QLabel("…")
            self.table = QTableWidget(0, 5)
            self.table.setHorizontalHeaderLabels(["Index", "Nom", "VRAM", "CC", "UUID"])
            self.table.setEditTriggers(QTableWidget.NoEditTriggers)
            self.table.setSelectionBehavior(QTableWidget.SelectRows)
            self.table.verticalHeader().setVisible(False)
            self.selection = QLabel("…")
            self.selection.setWordWrap(True)
            self.warnings = QLabel("")
            self.warnings.setWordWrap(True)

            buttons = QHBoxLayout()
            refresh = QPushButton("Re-détecter")
            refresh.clicked.connect(self.refresh)
            quit_button = QPushButton("Quitter")
            quit_button.clicked.connect(self.close)
            buttons.addWidget(refresh)
            buttons.addStretch(1)
            buttons.addWidget(quit_button)

            layout.addWidget(title)
            layout.addWidget(self.status)
            layout.addWidget(self.table, 1)
            layout.addWidget(self.selection)
            layout.addWidget(self.warnings)
            layout.addLayout(buttons)
            self.setCentralWidget(central)
            self.refresh()

        def refresh(self) -> None:
            report = startup_check(settings, state)
            snapshot = report.snapshot
            gpus = snapshot.get("gpus") or []

            self.table.setRowCount(len(gpus))
            for row, gpu in enumerate(gpus):
                values = [
                    str(gpu.get("index", "")),
                    str(gpu.get("name", "")),
                    f"{(gpu.get('vram_mib') or 0) / 1024:.0f} Go",
                    str(gpu.get("compute_cap", "")),
                    str(gpu.get("uuid", "")),
                ]
                for column, value in enumerate(values):
                    self.table.setItem(row, column, QTableWidgetItem(value))
            self.table.resizeColumnsToContents()

            cuda = (snapshot.get("cuda") or {}).get("version") or "absent"
            self.status.setText(
                f"État : {report.state_step} · {len(gpus)} GPU · CUDA {cuda} · "
                f"RAM {snapshot.get('ram_gib', 0):.0f} Go"
            )

            selection = report.resolution
            if selection.ok:
                self.selection.setText(
                    f"Sélection ({selection.mode}) : index "
                    f"{', '.join(str(index) for index in selection.indices)} — "
                    f"{', '.join(selection.selection)}"
                )
            else:
                self.selection.setText(f"Sélection impossible : {selection.error}")

            lines: list[str] = []
            if report.first_run:
                lines.append("• Premier relevé matériel.")
            else:
                lines.extend(f"• {line}" for line in report.diff.summary())
            lines.extend(f"• {warning}" for warning in report.warnings)
            self.warnings.setText("\n".join(lines) if lines else "Aucun changement matériel.")
            self.setWindowTitle(f"Maya Studio — {len(gpus)} GPU")

    window = Window()
    window.show()
    if screenshot is not None:
        def _capture() -> None:
            window.grab().save(str(screenshot))
            app.quit()

        QTimer.singleShot(900, _capture)
    return app.exec()

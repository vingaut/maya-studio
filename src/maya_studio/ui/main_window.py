"""Fenêtre principale : en-tête, onglets, workers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .context import AppContext
from .pages_calibration import CalibrationPage
from .pages_hardware import HardwarePage, RepoPage, ToolchainPage
from .pages_models import InstallPage, ModelPage
from .pages_server import ServerPage, SettingsPage
from .widgets import Worker

from ..core import catalog


class MainWindow(QMainWindow):
    def __init__(self, context: AppContext):
        super().__init__()
        self.context = context
        self._workers: list[Worker] = []

        self.setWindowTitle("Maya Studio")
        self.resize(1140, 780)

        self.tabs = QTabWidget()
        self.hardware = HardwarePage(self, context)
        self.repo = RepoPage(self, context)
        self.toolchain = ToolchainPage(self, context)
        self.model = ModelPage(self, context)
        self.install = InstallPage(self, context, self.model)
        self.calibration = CalibrationPage(self, context)
        self.server = ServerPage(self, context)
        self.settings_page = SettingsPage(self, context)

        for widget, label in [
            (self.hardware, "Matériel"),
            (self.repo, "Dépôt"),
            (self.toolchain, "Toolchain"),
            (self.model, "Modèle"),
            (self.install, "Installation"),
            (self.calibration, "Calibration"),
            (self.server, "Serveur"),
            (self.settings_page, "Réglages"),
        ]:
            self.tabs.addTab(widget, label)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Maya Studio")
        title.setObjectName("Title")
        header.addWidget(title)
        header.addSpacing(12)
        self.subtitle = QLabel("Project Maya · bootstrap et lancement")
        self.subtitle.setObjectName("Subtitle")
        header.addWidget(self.subtitle, 1)
        layout.addLayout(header)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(container)

        self.statusBar().showMessage("Prêt")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.run_async(
            context.refresh_startup,
            self._started,
            message="Détection du matériel…",
        )

    # ------------------------------------------------------------------ workers
    def run_async(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        message: str | None = None,
    ) -> Worker:
        worker = Worker(fn)
        self._workers.append(worker)
        if on_done is not None:
            worker.done.connect(on_done)
        if on_error is not None:
            worker.failed.connect(on_error)
        worker.done.connect(lambda *_: self._cleanup(worker))
        worker.failed.connect(lambda *_: self._cleanup(worker))
        if message:
            self.statusBar().showMessage(message)
        worker.start()
        return worker

    def _cleanup(self, worker: Worker) -> None:
        if worker in self._workers:
            self._workers.remove(worker)

    def busy(self) -> bool:
        return any(worker.isRunning() for worker in self._workers) or self.calibration.is_busy()

    def status(self, text: str) -> None:
        self.statusBar().showMessage(text)

    def open_calibration(
        self,
        config: Path | str | None = None,
        measure: bool = False,
        calibrate: bool = False,
    ) -> None:
        """Ouvre l'onglet Calibration sur une config, et lance la mesure ou la calibration.

        Appelé par l'onglet Serveur : les boutons « Mesurer » et « Calibrer… » y travaillent sur
        la config déjà choisie, sans obliger à la re-sélectionner.
        """
        index = self.tabs.indexOf(self.calibration)
        if index >= 0:
            self.tabs.setCurrentIndex(index)
        self.calibration.refresh_configs()
        if config is not None:
            self.calibration.select_config(config)
        if measure:
            self.calibration.measure_config(config)
        elif calibrate:
            self.calibration.calibrate_config(config)

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        if self.busy():
            from PySide6.QtWidgets import QMessageBox

            answer = QMessageBox.question(
                self,
                "Opération en cours",
                "Une opération est encore en cours. Quitter quand même ?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
        for worker in list(self._workers):
            worker.wait(1500)
        super().closeEvent(event)

    # ------------------------------------------------------------------ démarrage
    def _started(self, report: Any) -> None:
        self.hardware.update_report(report)
        self.model.refresh()
        self.calibration.refresh_configs()
        self.server.refresh_configs()
        if self.context.settings.get("app.check_updates_on_start", True):
            self.settings_page.check_updates()
        cuda = (report.snapshot.get("cuda") or {}).get("version") or "CUDA absent"
        self.subtitle.setText(
            f"{len(report.snapshot.get('gpus') or [])} GPU · {cuda} · "
            f"{len(catalog.all_entries())} modèles"
        )
        self.status(
            f"Prêt · sélection GPU {report.resolution.indices}"
            if report.resolution.ok
            else f"Attention : {report.resolution.error}"
        )

    def _tab_changed(self, index: int) -> None:
        widget = self.tabs.widget(index)
        if widget is self.server:
            self.server.refresh_configs()
            self.server.check_port()
        elif widget is self.model:
            self.model.refresh()
        elif widget is self.repo:
            self.repo.refresh()
        elif widget is self.calibration:
            self.calibration.refresh_configs()

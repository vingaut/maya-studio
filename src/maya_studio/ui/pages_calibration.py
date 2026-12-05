"""Onglet Calibration : mesure et réglage manuel / assisté / full auto."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core import calibration
from .widgets import button, confirm, show_warning

#: Moteurs sans calibration automatique (`maya.sh --calibrate`) : la mesure et le mode manuel restent.
NO_AUTO_CALIBRATION = frozenset({"hy4", "ik2", "qwen4moe"})


class CalibrationWorker(QThread):
    line = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, repo: Path, config: Path, mode: str):
        super().__init__()
        self.repo = repo
        self.config = config
        self.mode = mode

    def run(self) -> None:
        try:
            result = calibration.calibrate(
                self.repo,
                self.config,
                mode=self.mode,
                on_line=lambda line: self.line.emit(line),
            )
            self.done.emit(result)
        except Exception as exc:  # noqa: BLE001 - montré à l'utilisateur
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class VerifyWorker(QThread):
    line = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, repo: Path, config: Path, before: Any, backup: Any):
        super().__init__()
        self.repo = repo
        self.config = config
        self.before = before
        self.backup = backup

    def run(self) -> None:
        try:
            result = calibration.verify(
                self.repo,
                self.config,
                self.before,
                self.backup,
                on_line=lambda line: self.line.emit(line),
            )
            self.done.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class CalibrationPage(QWidget):
    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        self.worker: CalibrationWorker | None = None
        self.verify_worker: VerifyWorker | None = None
        self.repo = context.settings.repo_path

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        row = QHBoxLayout()
        row.addWidget(QLabel("Config :"))
        self.config = QComboBox()
        self.config.currentIndexChanged.connect(lambda *_: self._load_config())
        row.addWidget(self.config, 1)
        row.addWidget(button("Rafraîchir", self.refresh_configs))
        layout.addLayout(row)

        hint = QLabel(
            "Mesure : maya.sh --bench, 10 à 40 minutes selon le moteur. Arrêtez le serveur de "
            "la config avant de mesurer. Hy4, Inkling 2 et Qwen4 n'ont pas de calibration "
            "automatique : la mesure et le réglage manuel restent disponibles."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        layout.addWidget(hint)

        self.engine = QLabel("…")
        self.engine.setObjectName("Subtitle")
        layout.addWidget(self.engine)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode :"))
        self.mode = QComboBox()
        for key in calibration.MODES:
            self.mode.addItem(calibration.MODE_LABELS[key], key)
        mode_row.addWidget(self.mode)
        self.measure_button = button("Mesurer", self._measure)
        self.calibrate_button = button("Calibrer", self._calibrate, primary=True)
        mode_row.addWidget(self.measure_button)
        mode_row.addWidget(self.calibrate_button)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        params_label = QLabel("Réglage manuel")
        params_label.setObjectName("Section")
        layout.addWidget(params_label)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Paramètre", "Valeur"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)
        self.apply_button = button("Appliquer les paramètres", self._apply_manual)
        layout.addWidget(self.apply_button)

        diff_label = QLabel("Diff")
        diff_label.setObjectName("Section")
        layout.addWidget(diff_label)
        self.diff = QPlainTextEdit()
        self.diff.setReadOnly(True)
        self.diff.setMaximumBlockCount(2000)
        self.diff.setPlaceholderText("Le diff de la calibration apparaît ici.")
        layout.addWidget(self.diff, 1)

        log_label = QLabel("Journal")
        log_label.setObjectName("Section")
        layout.addWidget(log_label)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(4000)
        layout.addWidget(self.log, 1)

        self.status = QLabel("Prêt.")
        self.status.setObjectName("Muted")
        layout.addWidget(self.status)

        self.refresh_configs()

    def is_busy(self) -> bool:
        return bool(
            (self.worker and self.worker.isRunning())
            or (self.verify_worker and self.verify_worker.isRunning())
        )

    def refresh_configs(self) -> None:
        self.repo = self.context.settings.repo_path
        self.config.blockSignals(True)
        self.config.clear()
        for path in self.context.configs():
            self.config.addItem(path.name, str(path))
        self.config.blockSignals(False)
        if self.config.count() == 0:
            self.engine.setText("Aucune config maya-*.json installée.")
            self.table.setRowCount(0)
            for widget in (self.measure_button, self.calibrate_button, self.apply_button):
                widget.setEnabled(False)
            return
        for widget in (self.measure_button, self.calibrate_button, self.apply_button):
            widget.setEnabled(True)
        self._load_config()

    def select_config(self, path: Path | str) -> bool:
        """Sélectionne une config dans la liste (utilisé par l'onglet Serveur)."""
        target = str(Path(path))
        for index in range(self.config.count()):
            if self.config.itemData(index) == target:
                self.config.setCurrentIndex(index)
                return True
        return False

    def measure_config(self, path: Path | str | None = None) -> None:
        """Mesure la config donnée (ou celle de la liste) — même action que « Mesurer »."""
        if path is not None and not self.select_config(path):
            return
        self._measure()

    def calibrate_config(self, path: Path | str | None = None, mode: str | None = None) -> None:
        """Calibre la config donnée (ou celle de la liste), avec le mode demandé s'il est fourni."""
        if path is not None and not self.select_config(path):
            return
        if mode:
            index = self.mode.findData(mode)
            if index >= 0:
                self.mode.setCurrentIndex(index)
        self._calibrate()

    def _config(self) -> Path | None:
        value = self.config.currentData()
        return Path(value) if value else None

    def _load_config(self) -> None:
        config = self._config()
        if config is None:
            return
        try:
            info = calibration.engine_info(config)
            values = calibration.manual_values(config)
        except Exception as exc:  # noqa: BLE001
            self.engine.setText(f"Config illisible : {exc}")
            self.calibrate_button.setEnabled(False)
            self.mode.setEnabled(False)
            return
        auto = info["family"] not in NO_AUTO_CALIBRATION
        suffix = "" if auto else " · mesure seule (pas de calibration automatique)"
        self.engine.setText(f"{info['label']} · {info['exe'] or ''}{suffix}")
        self.calibrate_button.setEnabled(auto)
        self.mode.setEnabled(auto)
        self.calibrate_button.setToolTip(
            ""
            if auto
            else "Ce moteur n'a pas de calibration automatique : mesure et réglage manuel."
        )
        self.measure_button.setEnabled(True)
        self.apply_button.setEnabled(True)
        self.table.setRowCount(len(values))
        for row, (flag, value) in enumerate(values.items()):
            name = QTableWidgetItem(flag)
            name.setFlags(name.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, name)
            self.table.setItem(
                row, 1, QTableWidgetItem("" if value is True else str(value))
            )

    def _apply_manual(self) -> None:
        config = self._config()
        if config is None:
            return
        values: dict[str, str] = {}
        for row in range(self.table.rowCount()):
            flag_item = self.table.item(row, 0)
            value_item = self.table.item(row, 1)
            if flag_item is None:
                continue
            value = value_item.text().strip() if value_item else ""
            if value:
                values[flag_item.text()] = value
        try:
            _, diff = calibration.manual_apply(config, values)
        except Exception as exc:  # noqa: BLE001
            show_warning(self, "Réglage manuel", str(exc))
            return
        self.diff.setPlainText(diff)
        self.status.setText("Paramètres écrits (sauvegarde .bak-studio-…).")
        self._load_config()

    def _measure(self) -> None:
        self._run("manual", "Mesure")

    def _calibrate(self) -> None:
        if not self.calibrate_button.isEnabled():
            show_warning(
                self,
                "Calibration",
                "Ce moteur n'a pas de calibration automatique.\n\n"
                "La mesure et le réglage manuel restent disponibles.",
            )
            return
        mode = self.mode.currentData()
        label = calibration.MODE_LABELS.get(mode, mode)
        if not confirm(
            self,
            "Calibration",
            "La calibration prend 10 à 40 minutes selon le moteur, le PC sera occupé, "
            "et le serveur de cette config doit être arrêté.\n\n"
            f"Mode : {label}\n\nContinuer ?",
        ):
            return
        self._run(mode, "Calibration")

    def _run(self, mode: str, title: str) -> None:
        config = self._config()
        if config is None:
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.diff.clear()
        self.status.setText(f"{title} en cours…")
        self.worker = CalibrationWorker(self.repo, config, mode)
        self.worker.line.connect(self.log.appendPlainText)
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _done(self, result: Any) -> None:
        self.progress.setVisible(False)
        self.worker = None
        if result.diff:
            self.diff.setPlainText(result.diff)
        if result.pending:
            self.status.setText("Réglages proposés.")
            if confirm(self, "Calibration assistée", "Garder ces réglages ?"):
                self._verify(result)
            else:
                calibration.cancel(result)
                self.status.setText("Réglages annulés.")
                self._load_config()
            return
        if result.applied:
            before = result.before.decode_tok_s if result.before else None
            after = result.after.decode_tok_s if result.after else None
            self.status.setText(f"Appliqué — décodage {before} → {after} tokens/s")
        elif result.rolled_back:
            self.status.setText(
                "Restauré." + (f" {result.error}" if result.error else "")
            )
        elif result.error:
            self.status.setText(result.error)
        elif result.before:
            self.status.setText(f"Mesure : {result.before.decode_tok_s} tokens/s")
        self._load_config()

    def _verify(self, result: Any) -> None:
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.verify_worker = VerifyWorker(
            self.repo, result.config, result.before, result.backup
        )
        self.verify_worker.line.connect(self.log.appendPlainText)
        self.verify_worker.done.connect(self._verified)
        self.verify_worker.failed.connect(self._failed)
        self.verify_worker.start()

    def _verified(self, result: Any) -> None:
        self.progress.setVisible(False)
        self.verify_worker = None
        if result.applied:
            before = result.before.decode_tok_s if result.before else None
            after = result.after.decode_tok_s if result.after else None
            self.status.setText(f"Gardé — décodage {before} → {after} tokens/s")
        else:
            self.status.setText(
                "Restauré." + (f" {result.error}" if result.error else "")
            )
        self._load_config()

    def _failed(self, error: str) -> None:
        self.progress.setVisible(False)
        self.worker = None
        self.verify_worker = None
        self.status.setText(error)
        show_warning(self, "Calibration", error)

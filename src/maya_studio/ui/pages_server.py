"""Pages Serveur et Réglages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QProgressBar,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core import diagnostics, updater
from ..core.repo import Repo
from ..core.server import Server, ServerSpec, health, stop_pid
from .widgets import Badge, Card, LogView, button, confirm, show_info, show_warning


class ServerPage(QWidget):
    lineReceived = Signal(str)

    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        self.server: Server | None = None
        self.lineReceived.connect(self._append_line)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        row = QHBoxLayout()
        row.addWidget(QLabel("Config :"))
        self.config = QComboBox()
        row.addWidget(self.config, 1)
        row.addWidget(button("Rafraîchir", self.refresh_configs))
        layout.addLayout(row)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Hôte :"))
        self.host = QLineEdit(str(context.settings.host))
        row2.addWidget(self.host)
        row2.addWidget(QLabel("Port :"))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(context.settings.port)
        row2.addWidget(self.port)
        row2.addWidget(button("Santé", self._health))
        row2.addWidget(button("Ouvrir", self._open))
        row2.addStretch(1)
        layout.addLayout(row2)

        self.badge = Badge("arrêté", "muted")
        layout.addWidget(self.badge)
        self.url = QLabel("")
        self.url.setObjectName("Subtitle")
        layout.addWidget(self.url)

        row3 = QHBoxLayout()
        row3.addWidget(button("Démarrer", self._start, primary=True))
        row3.addWidget(button("Arrêter", self._stop))
        row3.addStretch(1)
        layout.addLayout(row3)

        self.log = LogView()
        layout.addWidget(self.log, 1)
        self.refresh_configs()

    def refresh_configs(self) -> None:
        self.config.clear()
        for path in self.context.configs():
            self.config.addItem(path.name, str(path))
        if self.config.count() == 0:
            self.config.addItem("(aucune config — lancez une installation)", None)

    def check_port(self) -> None:
        """Signale un serveur déjà présent sur le port (sans rien arrêter)."""
        if self.server and self.server.is_running():
            return
        host = self.host.text().strip() or "127.0.0.1"
        port = self.port.value()
        self.window.run_async(
            lambda: health(host, port),
            self._port_checked,
            message="Vérification du port…",
        )

    def _port_checked(self, data: Any) -> None:
        if data and data.get("status") == "ok":
            self.badge.set_state("warn", f"port {self.port.value()} déjà utilisé")
            self.window.status(
                f"Un serveur répond déjà sur {self.host.text()}:{self.port.value()} "
                "— choisissez un autre port avant de démarrer"
            )
        elif not (self.server and self.server.is_running()):
            self.badge.set_state("muted", "arrêté")

    def _spec(self) -> ServerSpec | None:
        config = self.config.currentData()
        if not config:
            return None
        return ServerSpec(
            repo=self.context.settings.repo_path,
            config=Path(config),
            gpus=self.context.gpu_indices,
            host=self.host.text().strip() or "127.0.0.1",
            port=self.port.value(),
            api_key=self.context.settings.get("server.api_key"),
        )

    def _start(self) -> None:
        if self.server and self.server.is_running():
            show_info(self, "Serveur", "Un serveur est déjà lancé par Maya Studio.")
            return
        spec = self._spec()
        if spec is None:
            show_warning(self, "Serveur", "Aucune config maya-*.json.")
            return
        existing = health(spec.host, spec.port)
        if existing and existing.get("status") == "ok":
            show_warning(
                self,
                "Port occupé",
                f"Un serveur répond déjà sur {spec.host}:{spec.port}.\n"
                f"Choisissez un autre port (par exemple {spec.port + 1}).",
            )
            return
        self.context.settings.set("server.host", spec.host)
        self.context.settings.set("server.port", spec.port)
        self.context.settings.save()
        self.server = Server(spec, on_line=self.lineReceived.emit)
        self.server.start()
        self.badge.set_state("warn", "démarrage…")
        self.window.run_async(
            lambda: self.server.wait_ready(900),
            self._ready,
            self._failed,
            message="Attente de /health…",
        )

    def _ready(self, data: Any) -> None:
        if data is None:
            self.badge.set_state("bad", "pas de réponse sur /health")
            return
        url = f"http://{self.host.text()}:{self.port.value()}"
        self.badge.set_state("ok", "prêt")
        self.url.setText(url)
        self.context.state.ensure_step(
            "READY",
            server={
                "port": self.port.value(),
                "url": url,
                "pid": self.server.process.pid
                if self.server and self.server.process
                else None,
            },
        )
        self.window.status(f"Serveur prêt : {url}")

    def _failed(self, error: str) -> None:
        self.badge.set_state("bad", "échec du démarrage")
        self.log.append_line(f"✗ {error}")
        self.window.status("Échec du démarrage")

    def _stop(self) -> None:
        if self.server and self.server.stop():
            self.badge.set_state("muted", "arrêté")
            self.url.setText("")
            self.window.status("Serveur arrêté")
            return
        pid = (self.context.state.section("server") or {}).get("pid")
        if pid and stop_pid(int(pid)):
            self.badge.set_state("muted", "arrêté")
            self.url.setText("")
            self.window.status("Serveur arrêté")
            return
        show_info(self, "Serveur", "Aucun serveur à arrêter.")

    def _health(self) -> None:
        data = health(self.host.text(), self.port.value())
        if data is None:
            self.badge.set_state("bad", "pas de réponse")
            show_warning(
                self,
                "Santé",
                f"Rien ne répond sur {self.host.text()}:{self.port.value()}.",
            )
            return
        self.badge.set_state("ok", "prêt")
        show_info(self, "Santé", json.dumps(data, indent=2, ensure_ascii=False)[:2000])

    def _open(self) -> None:
        url = self.url.text() or f"http://{self.host.text()}:{self.port.value()}"
        QDesktopServices.openUrl(QUrl(url))

    def _append_line(self, line: str) -> None:
        self.log.append_line(line)


class SettingsPage(QWidget):
    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        form = QFormLayout()
        self.repo_url = QLineEdit(str(context.settings.get("repo.url")))
        self.models = QLineEdit(str(context.settings.models_path))
        self.host = QLineEdit(context.settings.host)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(context.settings.port)
        self.updates = QCheckBox("Vérifier les mises à jour au démarrage")
        self.updates.setChecked(bool(context.settings.get("app.check_updates_on_start", True)))
        form.addRow("URL du dépôt", self.repo_url)
        form.addRow("Dossier des modèles", self.models)
        form.addRow("Hôte du serveur", self.host)
        form.addRow("Port du serveur", self.port)
        form.addRow("", self.updates)
        layout.addLayout(form)

        actions = QHBoxLayout()
        actions.addWidget(button("Enregistrer", self._save, primary=True))
        actions.addWidget(button("Exporter le rapport", self._report))
        actions.addStretch(1)
        layout.addLayout(actions)

        about = QLabel(
            f"<b>Maya Studio {__version__}</b> — lanceur pour "
            "<a href='https://github.com/mw00/project-maya'>Project Maya</a> (MIT).<br>"
            "Le moteur Qwen4 (<code>maya-qwen4moe</code>) est sous "
            "Project Maya Attribution License 1.0 : il doit être crédité dans l'interface, "
            "ce que cette fenêtre fait.<br>"
            "Les modèles ont leurs propres licences (certaines non commerciales)."
        )
        about.setWordWrap(True)
        about.setOpenExternalLinks(True)
        about.setObjectName("Muted")
        layout.addWidget(about)
        layout.addStretch(1)

    def _save(self) -> None:
        self.context.settings.set("repo.url", self.repo_url.text().strip())
        self.context.settings.set("paths.models", self.models.text().strip())
        self.context.settings.set("server.host", self.host.text().strip() or "127.0.0.1")
        self.context.settings.set("server.port", self.port.value())
        self.context.settings.set("app.check_updates_on_start", self.updates.isChecked())
        self.context.settings.save()
        self.window.status("Préférences enregistrées")
        show_info(self, "Réglages", "Préférences enregistrées.")

    def _report(self) -> None:
        target, _ = QFileDialog.getSaveFileName(
            self, "Rapport de diagnostic", "maya-report.zip", "ZIP (*.zip)"
        )
        if not target:
            return
        report = diagnostics.build_report(self.context.settings, self.context.state)
        path = diagnostics.export_zip(target, report)
        show_info(self, "Rapport", f"Écrit :\n{path}")
class SettingsPage(QWidget):
    progressChanged = Signal(int, int)

    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        self.manifest = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        form = QFormLayout()
        self.repo_url = QLineEdit(str(context.settings.get("repo.url")))
        self.models = QLineEdit(str(context.settings.models_path))
        self.host = QLineEdit(context.settings.host)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(context.settings.port)
        self.updates = QCheckBox("Vérifier les mises à jour au démarrage")
        self.updates.setChecked(bool(context.settings.get("app.check_updates_on_start", True)))
        form.addRow("URL du dépôt", self.repo_url)
        form.addRow("Dossier des modèles", self.models)
        form.addRow("Hôte du serveur", self.host)
        form.addRow("Port du serveur", self.port)
        form.addRow("", self.updates)
        layout.addLayout(form)

        updates = Card("Mises à jour")
        self.update_badge = Badge("non vérifié", "muted")
        updates.add(self.update_badge)
        self.update_notes = QLabel("")
        self.update_notes.setWordWrap(True)
        self.update_notes.setObjectName("Muted")
        updates.add(self.update_notes)
        row = QHBoxLayout()
        row.addWidget(button("Vérifier", self.check_updates))
        self.install_button = button(
            "Installer la mise à jour", self._install_update, primary=True
        )
        self.install_button.setEnabled(False)
        row.addWidget(self.install_button)
        row.addWidget(button("Revenir en arrière", self._rollback))
        row.addStretch(1)
        updates.add_layout(row)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        updates.add(self.progress)
        layout.addWidget(updates)
        self.progressChanged.connect(self._progress)

        actions = QHBoxLayout()
        actions.addWidget(button("Enregistrer", self._save, primary=True))
        actions.addWidget(button("Exporter le rapport", self._report))
        actions.addStretch(1)
        layout.addLayout(actions)

        about = QLabel(
            f"<b>Maya Studio {__version__}</b> — lanceur pour "
            "<a href='https://github.com/mw00/project-maya'>Project Maya</a> (MIT).<br>"
            "Le moteur Qwen4 (<code>maya-qwen4moe</code>) est sous "
            "Project Maya Attribution License 1.0 : il doit être crédité dans l'interface, "
            "ce que cette fenêtre fait.<br>"
            "Les modèles ont leurs propres licences (certaines non commerciales)."
        )
        about.setWordWrap(True)
        about.setOpenExternalLinks(True)
        about.setObjectName("Muted")
        layout.addWidget(about)
        layout.addStretch(1)

    # ------------------------------------------------------------------ mises à jour
    def check_updates(self) -> None:
        self.update_badge.set_state("muted", "vérification…")
        self.install_button.setEnabled(False)

        def work():
            repo = Repo(
                self.context.settings.repo_path,
                url=str(self.context.settings.get("repo.url")),
            )
            current, latest = updater.check_repo_update(repo)
            studio = None
            error = None
            try:
                studio = updater.check_studio_update()
            except updater.UpdateError as exc:
                error = str(exc)
            return {"studio": studio, "error": error, "repo": (current, latest)}

        self.window.run_async(
            work,
            self._checked,
            self._update_error,
            message="Vérification des mises à jour…",
        )

    def _checked(self, result: Any) -> None:
        self.manifest = result["studio"]
        kind = updater.install_kind()
        lines: list[str] = []
        if self.manifest:
            self.update_badge.set_state("warn", f"{self.manifest.version} disponible")
            if self.manifest.notes:
                lines.append(self.manifest.notes.strip())
            self.install_button.setEnabled(kind != "deb")
            if kind == "deb":
                lines.append(
                    "Installation système (.deb) : mettre à jour avec dpkg/apt."
                )
        elif result["error"]:
            self.update_badge.set_state("muted", "non vérifié")
            lines.append(result["error"])
            self.install_button.setEnabled(False)
        else:
            self.update_badge.set_state("ok", f"à jour ({__version__})")
            self.install_button.setEnabled(False)
        current, latest = result["repo"]
        if latest:
            lines.append(f"Dépôt : {current} → {latest} (onglet Dépôt).")
        self.update_notes.setText("\n".join(lines))

    def _update_error(self, error: str) -> None:
        self.update_badge.set_state("muted", "non vérifié")
        self.update_notes.setText(error)
        self.install_button.setEnabled(False)

    def _install_update(self) -> None:
        if not self.manifest:
            return
        if updater.install_kind() == "deb":
            show_info(
                self,
                "Mise à jour",
                "Installation système : utilisez sudo dpkg -i <paquet>.",
            )
            return
        if not confirm(
            self,
            "Mise à jour",
            f"Installer Maya Studio {self.manifest.version} ?\n\n"
            f"{self.manifest.notes}\n\nLe Studio devra être relancé.",
        ):
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 100)
        self.window.run_async(
            lambda: updater.update_studio(
                self.manifest, on_progress=self.progressChanged.emit
            ),
            self._installed,
            self._update_error,
            message="Téléchargement de la mise à jour…",
        )

    def _installed(self, path: Any) -> None:
        self.progress.setVisible(False)
        version = self.manifest.version if self.manifest else "?"
        self.update_badge.set_state("ok", f"installé {version}")
        show_info(
            self,
            "Mise à jour installée",
            f"Installé dans :\n{path}\n\nRelancez Maya Studio :\n"
            f"{updater.StudioInstall.default().bin_link}",
        )

    def _progress(self, done: int, total: int) -> None:
        self.progress.setValue(int(done * 100 / total) if total else 0)

    def _rollback(self) -> None:
        install = updater.StudioInstall.default()
        versions = sorted((path.name for path in install.versions()), reverse=True)
        if not versions:
            show_info(self, "Rollback", "Aucune version installée par le Studio.")
            return
        version, accepted = QInputDialog.getItem(
            self, "Revenir en arrière", "Version :", versions, 0, False
        )
        if not accepted or not version:
            return
        try:
            target = updater.rollback(version=version)
        except updater.UpdateError as exc:
            show_warning(self, "Rollback", str(exc))
            return
        show_info(self, "Rollback", f"Retour à {target}. Relancez Maya Studio.")

    # ------------------------------------------------------------------ réglages
    def _save(self) -> None:
        self.context.settings.set("repo.url", self.repo_url.text().strip())
        self.context.settings.set("paths.models", self.models.text().strip())
        self.context.settings.set("server.host", self.host.text().strip() or "127.0.0.1")
        self.context.settings.set("server.port", self.port.value())
        self.context.settings.set("app.check_updates_on_start", self.updates.isChecked())
        self.context.settings.save()
        self.window.status("Préférences enregistrées")
        show_info(self, "Réglages", "Préférences enregistrées.")

    def _report(self) -> None:
        target, _ = QFileDialog.getSaveFileName(
            self, "Rapport de diagnostic", "maya-report.zip", "ZIP (*.zip)"
        )
        if not target:
            return
        report = diagnostics.build_report(self.context.settings, self.context.state)
        path = diagnostics.export_zip(target, report)
        show_info(self, "Rapport", f"Écrit :\n{path}")

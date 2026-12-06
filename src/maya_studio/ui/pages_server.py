"""Pages Serveur et Réglages."""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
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
from ..core.server import (
    Server,
    ServerSpec,
    api_url,
    chat_url,
    health,
    is_wildcard_host,
    lan_addresses,
    lan_api_url,
    lan_url,
    stop_pid,
)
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
        self.config.currentIndexChanged.connect(lambda *_: self._update_buttons())
        row.addWidget(self.config, 1)
        row.addWidget(button("Rafraîchir", self.refresh_configs))
        layout.addLayout(row)

        self.gpus_label = QLabel("")
        self.gpus_label.setObjectName("Muted")
        layout.addWidget(self.gpus_label)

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
        row2.addWidget(button("Ouvrir le chat", self._open_chat, primary=True))
        row2.addWidget(button("Copier l'URL API", self._copy_api))
        row2.addStretch(1)
        layout.addLayout(row2)

        self.badge = Badge("arrêté", "muted")
        layout.addWidget(self.badge)
        self.url = QLabel("")
        self.url.setObjectName("Subtitle")
        layout.addWidget(self.url)
        self.api = QLabel("")
        self.api.setObjectName("Muted")
        layout.addWidget(self.api)
        self.host.textChanged.connect(self._host_changed)
        self.port.valueChanged.connect(lambda *_: self._update_urls())

        lan_row = QHBoxLayout()
        self.share = QCheckBox("Partager sur le réseau local (0.0.0.0)")
        self.share.setChecked(is_wildcard_host(context.settings.host))
        self.share.toggled.connect(self._share_toggled)
        lan_row.addWidget(self.share)
        self.lan = QLabel("")
        self.lan.setObjectName("Muted")
        self.lan.setWordWrap(True)
        lan_row.addWidget(self.lan, 1)
        lan_row.addWidget(button("Copier l'URL réseau", self._copy_lan))
        lan_row.addWidget(button("Copier l'API réseau", self._copy_lan_api))
        lan_row.addWidget(button("Tester le réseau", self._test_lan))
        layout.addLayout(lan_row)

        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Clé API :"))
        self.api_key = QLineEdit(str(context.settings.get("server.api_key") or ""))
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText(
            "facultatif — conseillée dès que le serveur est partagé"
        )
        key_row.addWidget(self.api_key, 1)
        self.show_key = QCheckBox("Afficher")
        self.show_key.toggled.connect(self._toggle_key)
        key_row.addWidget(self.show_key)
        key_row.addWidget(button("Générer", self._generate_key))
        key_row.addWidget(button("Copier", self._copy_key))
        layout.addLayout(key_row)
        self._update_urls()

        row3 = QHBoxLayout()
        row3.addWidget(button("Démarrer", self._start, primary=True))
        row3.addWidget(button("Arrêter", self._stop))
        row3.addStretch(1)
        layout.addLayout(row3)

        # Mesure et calibration de la config choisie, sans quitter l'onglet Serveur : les mêmes
        # boutons que l'onglet Calibration, avec la config déjà sélectionnée.
        cal_row = QHBoxLayout()
        cal_row.addWidget(QLabel("Calibration :"))
        self.measure_button = button("Mesurer", self._measure)
        self.calibrate_button = button("Calibrer…", self._calibrate)
        cal_row.addWidget(self.measure_button)
        cal_row.addWidget(self.calibrate_button)
        self.cal_hint = QLabel(
            "Mesure : maya.sh --bench. Arrêtez le serveur de cette config avant de mesurer."
        )
        self.cal_hint.setObjectName("Muted")
        cal_row.addWidget(self.cal_hint, 1)
        layout.addLayout(cal_row)

        self.log = LogView()
        layout.addWidget(self.log, 1)
        self.refresh_configs()

    def refresh_configs(self) -> None:
        self.config.blockSignals(True)
        self.config.clear()
        for path in self.context.configs():
            self.config.addItem(path.name, str(path))
        if self.config.count() == 0:
            self.config.addItem("(aucune config — lancez une installation)", None)
        self.config.blockSignals(False)
        self._update_buttons()
        self.refresh_gpus()

    def refresh_gpus(self) -> None:
        """Montre l'ordre des GPU qui sera passé à `--gpus` (l'ordre compte pour Maya)."""
        indices = self.context.gpu_indices
        if indices:
            self.gpus_label.setText(
                "GPU utilisés, dans l'ordre : " + " → ".join(str(index) for index in indices)
            )
        else:
            self.gpus_label.setText("GPU utilisés : sélection indisponible (onglet Matériel).")

    def _config_path(self) -> Path | None:
        value = self.config.currentData()
        return Path(value) if value else None

    def _update_buttons(self) -> None:
        has_config = self._config_path() is not None
        for widget in (self.measure_button, self.calibrate_button):
            widget.setEnabled(has_config)

    def _update_urls(self) -> None:
        """Chat local, API et adresse réseau (quand l'écoute est partagée)."""
        host = self.host.text().strip() or "127.0.0.1"
        port = self.port.value()
        self.url.setText(f"Chat (page web) : {chat_url(host, port)}")
        self.api.setText(f"API (clients OpenAI) : {api_url(host, port)}")
        if is_wildcard_host(host):
            addresses = lan_addresses()
            if addresses:
                urls = " · ".join(f"http://{ip}:{port}/" for ip in addresses)
                self.lan.setText(f"Réseau local : {urls}")
                self.lan.setToolTip(
                    f"Depuis un autre appareil : {urls}\n"
                    f"API : {lan_api_url(port, addresses[0])}\n"
                    f"Si rien ne répond : sudo ufw allow {port}/tcp"
                )
            else:
                self.lan.setText("Réseau local : aucune adresse IPv4 détectée.")
        else:
            self.lan.setText("Réseau local : désactivé (écoute sur 127.0.0.1).")

    def _host_changed(self) -> None:
        wildcard = is_wildcard_host(self.host.text())
        self.share.blockSignals(True)
        self.share.setChecked(wildcard)
        self.share.blockSignals(False)
        self._update_urls()

    def _share_toggled(self, checked: bool) -> None:
        if checked:
            if not is_wildcard_host(self.host.text()):
                self.host.setText("0.0.0.0")
        elif is_wildcard_host(self.host.text()):
            self.host.setText("127.0.0.1")
        self._update_urls()

    def _copy_lan(self) -> None:
        addresses = lan_addresses()
        if not addresses:
            show_warning(self, "Réseau local", "Aucune adresse IPv4 détectée.")
            return
        url = lan_url(self.port.value(), addresses[0])
        QGuiApplication.clipboard().setText(url)
        self.window.status(f"URL réseau copiée : {url}")

    def _copy_lan_api(self) -> None:
        addresses = lan_addresses()
        if not addresses:
            show_warning(self, "Réseau local", "Aucune adresse IPv4 détectée.")
            return
        api = lan_api_url(self.port.value(), addresses[0])
        QGuiApplication.clipboard().setText(api)
        self.window.status(f"URL API réseau copiée : {api}")

    def _test_lan(self) -> None:
        addresses = lan_addresses()
        if not addresses:
            show_warning(self, "Réseau local", "Aucune adresse IPv4 détectée.")
            return
        ip = addresses[0]
        port = self.port.value()
        self.window.run_async(
            lambda: health(ip, port),
            lambda data: self._lan_checked(data, ip, port),
            message=f"Test de http://{ip}:{port}/…",
        )

    def _lan_checked(self, data: Any, ip: str, port: int) -> None:
        if data and data.get("status") == "ok":
            show_info(
                self,
                "Réseau local",
                f"Le serveur répond sur http://{ip}:{port}/\n"
                f"API : http://{ip}:{port}/v1",
            )
            return
        show_warning(
            self,
            "Réseau local",
            f"Pas de réponse sur http://{ip}:{port}/.\n\n"
            "Vérifiez que le serveur est démarré avec « Partager sur le réseau local ».\n"
            f"Si ufw est actif : sudo ufw allow {port}/tcp",
        )

    def _toggle_key(self, checked: bool) -> None:
        self.api_key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)

    def _generate_key(self) -> None:
        self.api_key.setText(secrets.token_urlsafe(24))
        self.show_key.setChecked(True)
        self.context.settings.set("server.api_key", self.api_key.text().strip() or None)
        self.context.settings.save()

    def _copy_key(self) -> None:
        key = self.api_key.text().strip()
        if not key:
            show_warning(self, "Clé API", "Aucune clé à copier.")
            return
        QGuiApplication.clipboard().setText(key)
        self.window.status("Clé API copiée")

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
            api_key=self.api_key.text().strip() or None,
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
        if is_wildcard_host(spec.host) and not spec.api_key:
            if not confirm(
                self,
                "Partage sans clé API",
                "Le serveur sera joignable par tous les appareils du réseau local, "
                "sans clé API.\n\n"
                "N'importe qui sur ce réseau pourra utiliser le modèle.\n\n"
                "Continuer quand même ?",
            ):
                return
        self.context.settings.set("server.host", spec.host)
        self.context.settings.set("server.port", spec.port)
        self.context.settings.set("server.api_key", spec.api_key)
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
        url = chat_url(self.host.text(), self.port.value())
        api = api_url(self.host.text(), self.port.value())
        lan = (
            lan_url(self.port.value())
            if is_wildcard_host(self.host.text())
            else ""
        )
        self.badge.set_state("ok", "prêt")
        self._update_urls()
        self.context.state.ensure_step(
            "READY",
            server={
                "port": self.port.value(),
                "url": url,
                "api_url": api,
                "lan_url": lan or None,
                "pid": self.server.process.pid
                if self.server and self.server.process
                else None,
            },
        )
        message = f"Serveur prêt — chat : {url} · API : {api}"
        if lan:
            message += f" · réseau : {lan}"
        self.window.status(message)

    def _failed(self, error: str) -> None:
        self.badge.set_state("bad", "échec du démarrage")
        self.log.append_line(f"✗ {error}")
        self.window.status("Échec du démarrage")

    def _stop(self) -> None:
        if self.server and self.server.stop():
            self.badge.set_state("muted", "arrêté")
            self._update_urls()
            self.window.status("Serveur arrêté")
            return
        pid = (self.context.state.section("server") or {}).get("pid")
        if pid and stop_pid(int(pid)):
            self.badge.set_state("muted", "arrêté")
            self._update_urls()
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

    def _open_chat(self) -> None:
        """Ouvre la page de chat : la racine du serveur, jamais `/v1` (qui est l'API)."""
        QDesktopServices.openUrl(QUrl(chat_url(self.host.text(), self.port.value())))

    def _copy_api(self) -> None:
        api = api_url(self.host.text(), self.port.value())
        QGuiApplication.clipboard().setText(api)
        self.window.status(f"URL API copiée : {api}")

    def _measure(self) -> None:
        config = self._config_path()
        if config is None:
            show_warning(self, "Mesure", "Aucune config maya-*.json sélectionnée.")
            return
        self.window.open_calibration(config, measure=True)

    def _calibrate(self) -> None:
        config = self._config_path()
        if config is None:
            show_warning(self, "Calibration", "Aucune config maya-*.json sélectionnée.")
            return
        self.window.open_calibration(config, calibrate=True)

    def _append_line(self, line: str) -> None:
        self.log.append_line(line)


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

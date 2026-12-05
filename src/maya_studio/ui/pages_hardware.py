"""Pages Matériel, Dépôt et Toolchain."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core import toolchain
from ..core.repo import Repo
from .widgets import Badge, LogView, button, confirm, show_info, show_warning


class HardwarePage(QWidget):
    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        top = QHBoxLayout()
        self.summary = QLabel("Détection…")
        self.summary.setObjectName("Subtitle")
        top.addWidget(self.summary, 1)
        top.addWidget(button("Re-détecter", self.refresh))
        layout.addLayout(top)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Utiliser", "Index", "Nom", "VRAM", "CC", "UUID"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        row = QHBoxLayout()
        row.addWidget(QLabel("Sélection :"))
        self.mode = QComboBox()
        self.mode.addItems(
            ["Auto (toutes les cartes utilisables)", "Épinglée (cases à cocher)"]
        )
        self.mode.currentIndexChanged.connect(self._mode_changed)
        row.addWidget(self.mode, 1)
        layout.addLayout(row)

        self.warnings = QLabel("")
        self.warnings.setWordWrap(True)
        self.warnings.setObjectName("Muted")
        layout.addWidget(self.warnings)

        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setObjectName("Muted")
        layout.addWidget(self.details)

    def refresh(self) -> None:
        self.window.run_async(
            self.context.refresh_startup,
            self.update_report,
            message="Détection du matériel…",
        )

    def update_report(self, report: Any) -> None:
        snapshot = report.snapshot
        gpus = snapshot.get("gpus") or []
        selected = set(report.resolution.selection)
        pinned = report.resolution.mode != "auto"

        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(1 if pinned else 0)
        self.mode.blockSignals(False)

        self.table.setRowCount(len(gpus))
        for row, gpu in enumerate(gpus):
            check = QCheckBox()
            check.setChecked(gpu.get("uuid") in selected)
            check.setEnabled(pinned)
            check.stateChanged.connect(
                lambda state, uuid=gpu.get("uuid", ""): self._toggle(uuid, state)
            )
            self.table.setCellWidget(row, 0, check)
            values = [
                str(gpu.get("index", "")),
                str(gpu.get("name", "")),
                f"{(gpu.get('vram_mib') or 0) / 1024:.0f} Go",
                str(gpu.get("compute_cap", "")),
                str(gpu.get("uuid", "")),
            ]
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)

        cuda = (snapshot.get("cuda") or {}).get("version") or "absent"
        self.summary.setText(
            f"{len(gpus)} GPU · CUDA {cuda} · driver {snapshot.get('driver') or 'absent'} · "
            f"RAM {snapshot.get('ram_gib', 0):.0f} Go"
        )

        lines = [f"• {warning}" for warning in report.warnings]
        self.warnings.setText("\n".join(lines) if lines else "Aucun avertissement.")

        memlock = snapshot.get("memlock") or {}
        details = [
            f"memlock : {memlock.get('soft', '?')}",
            f"systemd-oomd : {snapshot.get('oomd', '?')}",
        ]
        disks = snapshot.get("disks") or []
        if disks:
            disk = disks[0]
            kind = "HDD" if disk.get("rota") else "SSD"
            details.append(
                f"disque : {disk.get('mountpoint')} "
                f"({(disk.get('free_bytes') or 0) / 1e12:.1f} To libres, {kind})"
            )
        self.details.setText(" · ".join(details))
        self.window.status(
            f"{len(gpus)} GPU détecté(s), sélection {report.resolution.indices}"
        )

    def _mode_changed(self, index: int) -> None:
        if index == 0:
            self.context.settings.set_gpu_selection("auto")
        else:
            selection = (
                list(self.context.startup.resolution.selection)
                if self.context.startup
                else []
            )
            if not selection:
                return
            self.context.settings.set_gpu_selection(selection)
        self.context.settings.save()
        self.refresh()

    def _toggle(self, uuid: str, state: int) -> None:
        current = self.context.settings.gpu_selection
        if not isinstance(current, list):
            current = (
                list(self.context.startup.resolution.selection)
                if self.context.startup
                else []
            )
        current = list(current)
        if bool(state) and uuid not in current:
            current.append(uuid)
        elif not state and uuid in current:
            current.remove(uuid)
        if not current:
            show_warning(self, "Sélection vide", "Gardez au moins une carte.")
            self.refresh()
            return
        self.context.settings.set_gpu_selection(current)
        self.context.settings.save()
        self.window.status("Sélection enregistrée")


class RepoPage(QWidget):
    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        row = QHBoxLayout()
        row.addWidget(QLabel("Dépôt :"))
        self.path = QLineEdit(str(context.settings.repo_path))
        row.addWidget(self.path, 1)
        row.addWidget(button("Parcourir…", self._browse))
        layout.addLayout(row)

        self.badge = Badge("…")
        layout.addWidget(self.badge)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setObjectName("Muted")
        layout.addWidget(self.info)

        actions = QHBoxLayout()
        for text, slot in [
            ("Vérifier", self.refresh),
            ("Adopter", self._adopt),
            ("Cloner", self._clone),
            ("Fetch", self._fetch),
            ("Mettre à jour", self._update),
            ("Rollback", self._rollback),
        ]:
            actions.addWidget(button(text, slot))
        actions.addStretch(1)
        layout.addLayout(actions)

        self.log = LogView()
        layout.addWidget(self.log, 1)
        self.refresh()

    def _repo(self) -> Repo:
        return Repo(self.path.text().strip(), url=str(self.context.settings.get("repo.url")))

    def refresh(self) -> None:
        repo = self._repo()
        self.window.run_async(
            repo.status, self._show, self._error, message="Lecture du dépôt…"
        )

    def _show(self, status: Any) -> None:
        if not status.exists:
            self.badge.set_state("muted", "absent")
        elif not status.is_repo:
            self.badge.set_state("bad", "pas un dépôt git")
        elif not status.is_maya:
            self.badge.set_state("bad", "pas Project Maya")
        elif status.dirty:
            self.badge.set_state("warn", "modifié")
        else:
            self.badge.set_state("ok", "prêt")
        self.info.setText(
            f"version {status.version or '?'} · tag {status.tag or '—'} · "
            f"commit {status.commit or '—'}\n"
            f"remote {status.remote or '—'} · "
            f"{'modifications locales' if status.dirty else 'propre'}"
        )

    def _action(self, label: str, fn) -> None:
        self.log.append_line(f"> {label}")
        self.window.run_async(fn, self._done, self._error, message=label)

    def _done(self, result: Any) -> None:
        self.log.append_line(f"✓ {result}")
        self.refresh()

    def _error(self, error: str) -> None:
        self.log.append_line(f"✗ {error}")
        show_warning(self, "Dépôt", error)

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Dossier du dépôt Maya")
        if folder:
            self.path.setText(folder)

    def _adopt(self) -> None:
        self._action("Adopter", self._repo().adopt)

    def _clone(self) -> None:
        repo = self._repo()
        if not confirm(
            self,
            "Cloner Project Maya",
            f"Cloner {repo.url}\nvers {repo.path} ?\n\n"
            "Le clone fait environ 82 Mo (--filter=blob:none).",
        ):
            return
        self._action("Cloner", lambda: repo.clone())

    def _fetch(self) -> None:
        self._action("Fetch", self._repo().fetch_tags)

    def _update(self) -> None:
        repo = self._repo()
        if not confirm(
            self,
            "Mettre à jour",
            f"Récupérer les tags puis basculer sur le plus récent ?\n\n{repo.path}",
        ):
            return
        self._action("Mettre à jour", lambda: repo.update())

    def _rollback(self) -> None:
        repo = self._repo()
        tags = repo.tags()
        if not tags:
            show_info(self, "Rollback", "Aucun tag dans le dépôt.")
            return
        tag, accepted = QInputDialog.getItem(
            self, "Rollback", "Revenir au tag :", tags, 0, False
        )
        if not accepted or not tag:
            return
        self._action(f"Rollback {tag}", lambda: repo.rollback(tag))


class ToolchainPage(QWidget):
    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        self.report = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        self.badge = Badge("…")
        layout.addWidget(self.badge)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("Subtitle")
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Paquet", "État"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.addWidget(button("Revérifier", self.refresh))
        actions.addWidget(button("Voir la commande", self._command))
        actions.addWidget(button("Installer les paquets", self._install))
        actions.addStretch(1)
        layout.addLayout(actions)

        self.log = LogView()
        layout.addWidget(self.log)
        self.refresh()

    def refresh(self) -> None:
        self.window.run_async(
            self.context.refresh_toolchain,
            self._show,
            self._error,
            message="Détection de la toolchain…",
        )

    def _show(self, report: Any) -> None:
        self.report = report
        self.badge.set_state("ok" if report.ok else "warn", "complète" if report.ok else "incomplète")
        cuda = report.cuda or {}
        self.summary.setText(
            f"CUDA {cuda.get('version') or 'absent'} · driver {report.driver or 'absent'} · "
            f"CUDA recommandé {report.recommended_cuda or '—'} · "
            f"pkexec {'oui' if report.pkexec else 'non'}"
        )
        self.table.setRowCount(len(toolchain.PACKAGES))
        for row, name in enumerate(toolchain.PACKAGES):
            installed = report.packages.get(name, False)
            self.table.setItem(row, 0, QTableWidgetItem(name))
            item = QTableWidgetItem("installé" if installed else "manquant")
            item.setForeground(QColor("#34d399" if installed else "#f87171"))
            self.table.setItem(row, 1, item)
        self.log.append_lines(report.warnings)

    def _error(self, error: str) -> None:
        self.log.append_line(f"✗ {error}")
        show_warning(self, "Toolchain", error)

    def _command(self) -> None:
        if not self.report:
            return
        if not self.report.missing:
            show_info(self, "Toolchain", "Tous les paquets sont installés.")
            return
        show_info(
            self,
            "Commande d'installation",
            " ".join(toolchain.install_command(self.report.missing)),
        )

    def _install(self) -> None:
        if not self.report or not self.report.missing:
            show_info(self, "Toolchain", "Rien à installer.")
            return
        command = " ".join(toolchain.install_command(self.report.missing))
        if not confirm(
            self,
            "Installer les paquets",
            f"Exécuter :\n\n{command}\n\nUn mot de passe administrateur sera demandé.",
        ):
            return
        self.window.run_async(
            lambda: toolchain.install(self.report.missing),
            self._installed,
            self._error,
            message="Installation des paquets…",
        )

    def _installed(self, result: Any) -> None:
        code, out, err = result
        self.log.append_lines((out or err or "").splitlines())
        self.window.status(f"apt terminé (code {code})")
        self.refresh()
class ToolchainPage(QWidget):
    lineReceived = Signal(str)

    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        self.report = None
        self.fixes_list = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        self.badge = Badge("…")
        layout.addWidget(self.badge)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setObjectName("Subtitle")
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Paquet", "État"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        fixes_label = QLabel("Corrections")
        fixes_label.setObjectName("Section")
        layout.addWidget(fixes_label)
        self.fixes = QTableWidget(0, 3)
        self.fixes.setHorizontalHeaderLabels(["Correction", "Détail", "Action"])
        self.fixes.verticalHeader().setVisible(False)
        self.fixes.setEditTriggers(QTableWidget.NoEditTriggers)
        self.fixes.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.fixes.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.fixes.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        layout.addWidget(self.fixes, 1)

        actions = QHBoxLayout()
        actions.addWidget(button("Revérifier", self.refresh))
        actions.addWidget(button("Voir les commandes", self._commands))
        actions.addStretch(1)
        layout.addLayout(actions)

        self.log = LogView()
        self.lineReceived.connect(self.log.append_line)
        layout.addWidget(self.log)
        self.refresh()

    def _detect(self):
        report = self.context.refresh_toolchain()
        return report, toolchain.plan_fixes(report)

    def refresh(self) -> None:
        self.window.run_async(
            self._detect,
            self._show,
            self._error,
            message="Détection de la toolchain…",
        )

    def _show(self, result) -> None:
        report, fixes = result
        self.report = report
        self.fixes_list = fixes
        self.badge.set_state(
            "ok" if report.ok else "warn", "complète" if report.ok else "incomplète"
        )
        cuda = report.cuda or {}
        self.summary.setText(
            f"CUDA {cuda.get('version') or 'absent'} · driver {report.driver or 'absent'} · "
            f"CUDA recommandé {report.recommended_cuda or '—'} · "
            f"pkexec {'oui' if report.pkexec else 'non'}"
        )
        self.table.setRowCount(len(toolchain.PACKAGES))
        for row, name in enumerate(toolchain.PACKAGES):
            installed = report.packages.get(name, False)
            self.table.setItem(row, 0, QTableWidgetItem(name))
            item = QTableWidgetItem("installé" if installed else "manquant")
            item.setForeground(QColor("#34d399" if installed else "#f87171"))
            self.table.setItem(row, 1, item)

        self.fixes.setRowCount(len(fixes))
        for row, fix in enumerate(fixes):
            self.fixes.setItem(row, 0, QTableWidgetItem(fix.title))
            detail = fix.detail
            if fix.requires_reboot:
                detail += " · redémarrage"
            if fix.requires_relogin:
                detail += " · reconnexion"
            if fix.optional:
                detail += " · optionnel"
            self.fixes.setItem(row, 1, QTableWidgetItem(detail))
            self.fixes.setCellWidget(row, 2, button("Appliquer", lambda f=fix: self._apply(f)))
        if not fixes:
            self.fixes.setRowCount(1)
            self.fixes.setSpan(0, 0, 1, 3)
            self.fixes.setItem(0, 0, QTableWidgetItem("Aucune correction nécessaire."))

        self.log.append_lines(report.warnings)

    def _error(self, error: str) -> None:
        self.log.append_line(f"✗ {error}")
        show_warning(self, "Toolchain", error)

    def _commands(self) -> None:
        if not self.report:
            return
        if not self.fixes_list:
            show_info(self, "Commandes", "Aucune correction nécessaire.")
            return
        text = "\n\n".join(
            f"{fix.key} :\n" + "\n".join(" ".join(command) for command in fix.commands)
            for fix in self.fixes_list
        )
        show_info(self, "Commandes", text[:3000])

    def _apply(self, fix) -> None:
        if not fix.commands:
            show_info(self, fix.title, "Aucune commande automatique : " + fix.detail)
            return
        commands = "\n".join(" ".join(command) for command in fix.commands)
        note = ""
        if fix.requires_reboot:
            note = "\n\nUn redémarrage sera nécessaire."
        if fix.requires_relogin:
            note = "\n\nUne reconnexion sera nécessaire."
        if not confirm(self, fix.title, f"Exécuter :\n\n{commands}{note}"):
            return
        self.window.run_async(
            lambda: toolchain.apply_fix(fix, on_line=self.lineReceived.emit),
            lambda result: self._applied(fix, result),
            self._error,
            message=f"{fix.title}…",
        )

    def _applied(self, fix, result) -> None:
        code, lines = result
        self.log.append_lines(lines[-100:])
        if code != 0:
            show_warning(self, fix.title, f"Échec (code {code}). Voir le journal.")
            return
        if fix.requires_reboot:
            self.context.state.regress("NEEDS_REBOOT", "redémarrage requis")
            show_warning(
                self,
                "Redémarrage",
                "Installation terminée. Redémarrez la machine, puis relancez Maya Studio.",
            )
        elif fix.requires_relogin:
            show_info(
                self,
                "Reconnexion",
                "limits.d prend effet à la prochaine session.",
            )
        self.refresh()

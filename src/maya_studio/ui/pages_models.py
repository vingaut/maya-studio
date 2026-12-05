"""Pages Modèle et Installation."""

from __future__ import annotations

import json
import shutil
import urllib.request
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core import bootstrap, catalog, compat, secrets
from .widgets import (
    Badge,
    Card,
    LogView,
    button,
    confirm,
    show_info,
    show_warning,
)


class ModelPage(QWidget):
    modelChanged = Signal(str)

    def __init__(self, window: Any, context: Any):
        super().__init__()
        self.window = window
        self.context = context
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Famille :"))
        self.family = QComboBox()
        self.family.addItem("Toutes", None)
        for key, label in catalog.FAMILIES.items():
            self.family.addItem(label, key)
        self.family.currentIndexChanged.connect(lambda *_: self.refresh())
        filters.addWidget(self.family)
        filters.addWidget(button("Qwen4", self._show_qwen4))
        filters.addWidget(QLabel("Recherche :"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Qwen4, DeepSeek, GGUF…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self.refresh())
        filters.addWidget(self.search, 1)
        self.fit = QCheckBox("Tient sur cette machine")
        self.fit.stateChanged.connect(lambda *_: self.refresh())
        filters.addWidget(self.fit)
        filters.addStretch(1)
        layout.addLayout(filters)

        self.count = QLabel("")
        self.count.setObjectName("Muted")
        layout.addWidget(self.count)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Modèle", "Famille", "Taille", "Note"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)

        self.details = QLabel("Sélectionnez un modèle.")
        self.details.setWordWrap(True)
        self.details.setObjectName("Muted")
        layout.addWidget(self.details)

        form = QHBoxLayout()
        form.addWidget(QLabel("Contexte :"))
        self.context_spin = QSpinBox()
        self.context_spin.setRange(0, 2_000_000)
        self.context_spin.setSingleStep(32768)
        self.context_spin.setSpecialValueText("auto")
        self.context_spin.setSuffix(" tokens")
        form.addWidget(self.context_spin)
        form.addWidget(QLabel("Modèles :"))
        self.models_dir = QLineEdit(str(context.settings.models_path))
        form.addWidget(self.models_dir, 1)
        form.addWidget(button("Parcourir…", self._browse_models))
        form.addWidget(button("Vérifier l'espace", self._check_space))
        form.addWidget(button("Installer ce modèle…", self._go_install, primary=True))
        layout.addLayout(form)

        token_card = Card("Token Hugging Face (facultatif)")
        token_row = QHBoxLayout()
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("hf_… — jamais stocké dans un fichier du dépôt")
        token_row.addWidget(self.token, 1)
        token_row.addWidget(button("Tester", self._test_token))
        token_row.addWidget(button("Enregistrer", self._save_token))
        token_row.addWidget(button("Importer hf auth", self._import_token))
        token_card.add_layout(token_row)
        self.token_status = Badge("aucun token enregistré", "muted")
        token_card.add(self.token_status)
        layout.addWidget(token_card)

        self.refresh()

    # ------------------------------------------------------------------ catalogue
    def _memory_gib(self) -> float:
        if not self.context.startup:
            return 0.0
        snapshot = self.context.startup.snapshot
        vram = sum(
            (gpu.get("vram_mib") or 0) for gpu in snapshot.get("gpus") or []
        ) / 1024
        return float(snapshot.get("ram_gib") or 0) + vram

    def _matches(self, entry: catalog.CatalogEntry, needle: str) -> bool:
        if not needle:
            return True
        haystack = " ".join(
            (
                entry.id,
                entry.label,
                entry.family,
                catalog.FAMILIES.get(entry.family, ""),
                entry.note,
                entry.repo,
            )
        ).lower()
        return all(word in haystack for word in needle.split())

    def refresh(self) -> None:
        family = self.family.currentData()
        memory = self._memory_gib()
        needle = self.search.text().strip().lower()
        entries = [
            entry
            for entry in catalog.all_entries()
            if (family is None or entry.family == family)
            and self._matches(entry, needle)
            and (not self.fit.isChecked() or catalog.fits(entry, memory))
        ]
        self.count.setText(
            f"{len(entries)} modèle(s) affiché(s) sur {len(catalog.all_entries())} au catalogue."
        )
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            values = [
                entry.label,
                catalog.FAMILIES.get(entry.family, entry.family),
                f"{entry.size_gb:.1f} Go",
                entry.note,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, entry.id)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        if entries:
            self.table.selectRow(0)
            self._update_details()
        else:
            self.details.setText("Aucun modèle ne correspond à ces filtres.")

    def selected(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        try:
            return catalog.by_id(item.data(Qt.UserRole))
        except KeyError:
            return None

    def context_value(self) -> int | None:
        value = self.context_spin.value()
        return value or None

    def _selection_changed(self) -> None:
        entry = self.selected()
        if entry is None:
            return
        self.modelChanged.emit(entry.id)
        self._update_details()

    def _update_details(self) -> None:
        entry = self.selected()
        if entry is None:
            return
        command = compat.setup_command(
            entry.id,
            self.context.settings.repo_path,
            self.models_dir.text().strip(),
            self.context_value(),
            self.context.gpu_indices,
        )
        self.details.setText(
            f"<b>{entry.label}</b> · {entry.size_gb:.1f} Go · {entry.repo or '—'}"
            f"<br><code>{' '.join(command)}</code>"
        )

    # ------------------------------------------------------------------ actions
    def _show_qwen4(self) -> None:
        """Filtre le catalogue sur Qwen4-35B-A3B (22 quants unsloth, du plus petit au Q8)."""
        index = self.family.findData("qwen4moe")
        if index >= 0:
            self.family.setCurrentIndex(index)
        self.search.clear()
        self.window.status(
            "Qwen4-35B-A3B : 22 quants unsloth (UD-IQ1_S à UD-Q8_K_XL), lus en place par "
            "maya-qwen4moe."
        )

    def _go_install(self) -> None:
        """Passe à l'onglet Installation avec le modèle choisi et vérifie le plan."""
        entry = self.selected()
        if entry is None:
            show_warning(self, "Installation", "Sélectionnez un modèle.")
            return
        self.modelChanged.emit(entry.id)
        install = getattr(self.window, "install", None)
        if install is not None:
            index = self.window.tabs.indexOf(install)
            if index >= 0:
                self.window.tabs.setCurrentIndex(index)
            install.prepare()
        self.window.status(f"Modèle prêt à installer : {entry.label}")

    def _browse_models(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Dossier des modèles")
        if folder:
            self.models_dir.setText(folder)
            self.context.settings.set("paths.models", folder)
            self.context.settings.save()

    def _check_space(self) -> None:
        entry = self.selected()
        if entry is None:
            show_warning(self, "Espace", "Sélectionnez un modèle.")
            return
        folder = Path(self.models_dir.text()).expanduser()
        probe = folder if folder.exists() else folder.parent
        try:
            free = shutil.disk_usage(probe).free / 1e9
        except OSError as exc:
            show_warning(self, "Espace", str(exc))
            return
        needed = entry.size_gb * 1.15 + 5
        message = (
            f"{entry.label}\n{entry.size_gb:.1f} Go à télécharger\n"
            f"{free:.0f} Go libres sur {probe}\n\n"
            + ("Assez d'espace." if free >= needed else f"Espace insuffisant : ~{needed:.0f} Go requis.")
        )
        show_info(self, "Espace disque", message)

    def _test_token(self) -> None:
        token = self.token.text().strip() or secrets.get_token()[0]
        if not token:
            show_warning(self, "Token", "Aucun token à tester.")
            return

        def whoami() -> dict:
            request = urllib.request.Request(
                "https://huggingface.co/api/whoami-v2",
                headers={"Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.loads(response.read().decode("utf-8"))

        self.window.run_async(
            whoami, self._token_ok, self._token_error, message="Test du token…"
        )

    def _token_ok(self, data: Any) -> None:
        name = data.get("name") or data.get("user") or "?"
        self.token_status.set_state("ok", f"token valide ({name})")

    def _token_error(self, error: str) -> None:
        self.token_status.set_state("bad", "token refusé ou réseau indisponible")
        self.window.status(error)

    def _save_token(self) -> None:
        value = self.token.text().strip()
        if not value:
            show_warning(self, "Token", "Le champ est vide.")
            return
        try:
            source = secrets.set_token(value)
        except OSError as exc:
            show_warning(self, "Token", str(exc))
            return
        self.token.clear()
        self.token_status.set_state("ok", f"enregistré ({source})")

    def _import_token(self) -> None:
        source = secrets.import_cli_token()
        if source is None:
            self.token_status.set_state("warn", "aucun token dans ~/.cache/huggingface/token")
        else:
            self.token_status.set_state("ok", f"importé depuis hf auth ({source})")


class BootstrapWorker(QThread):
    step = Signal(object)
    line = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, options, settings, state, startup):
        super().__init__()
        self.options = options
        self.settings = settings
        self.state = state
        self.startup = startup

    def run(self) -> None:
        try:
            report = bootstrap.run(
                self.options,
                self.settings,
                self.state,
                self.startup,
                on_event=lambda step: self.step.emit(step),
                on_line=lambda line: self.line.emit(line),
            )
            self.done.emit(report)
        except Exception as exc:  # noqa: BLE001 - montré dans l'interface
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class InstallPage(QWidget):
    def __init__(self, window: Any, context: Any, model_page: ModelPage):
        super().__init__()
        self.window = window
        self.context = context
        self.model_page = model_page
        self.worker = None
        self._items: dict[str, QListWidgetItem] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)

        self.title = QLabel("Choisissez un modèle dans l'onglet Modèle.")
        self.title.setObjectName("Section")
        layout.addWidget(self.title)
        self.plan = QLabel("")
        self.plan.setWordWrap(True)
        self.plan.setObjectName("Muted")
        layout.addWidget(self.plan)

        self.steps = QListWidget()
        layout.addWidget(self.steps, 1)

        actions = QHBoxLayout()
        actions.addWidget(button("Vérifier le plan", self._plan_clicked))
        actions.addWidget(button("Lancer l'installation", self._run, primary=True))
        actions.addStretch(1)
        layout.addLayout(actions)

        self.log = LogView()
        layout.addWidget(self.log)
        model_page.modelChanged.connect(self._model_changed)

    def _model_changed(self, model_id: str) -> None:
        self.title.setText(f"Modèle sélectionné : {model_id}")
        self.plan.setText("Cliquez sur « Vérifier le plan ».")
        self.steps.clear()
        self._items.clear()

    def _options(self, dry_run: bool):
        entry = self.model_page.selected()
        if entry is None:
            return None
        return bootstrap.BootstrapOptions(
            catalog_id=entry.id,
            repo=self.context.settings.repo_path,
            models=Path(self.model_page.models_dir.text().strip()),
            context=self.model_page.context_value(),
            dry_run=dry_run,
            start=False,
        )

    def _startup(self):
        return self.context.startup or self.context.refresh_startup()

    def _fill(self, report) -> None:
        self.steps.clear()
        self._items.clear()
        for step in report.steps:
            item = QListWidgetItem(f"{step.status:8} {step.name} — {step.detail}")
            self.steps.addItem(item)
            self._items[step.name] = item

    def prepare(self) -> None:
        """Vérifie le plan du modèle sélectionné (bouton « Installer ce modèle… »)."""
        self._plan_clicked()

    def _plan_clicked(self) -> None:
        options = self._options(True)
        if options is None:
            show_warning(self, "Installation", "Sélectionnez un modèle.")
            return
        report = bootstrap.run(
            options, self.context.settings, self.context.state, self._startup()
        )
        self._fill(report)
        self.plan.setText(
            "Plan prêt : l'installation est possible."
            if report.ok
            else f"Plan incomplet : {report.error}"
        )

    def _run(self) -> None:
        options = self._options(False)
        entry = self.model_page.selected()
        if options is None or entry is None:
            show_warning(self, "Installation", "Sélectionnez un modèle.")
            return
        if not confirm(
            self,
            "Lancer l'installation",
            f"Installer {entry.label} ?\n\n"
            f"≈ {entry.size_gb:.1f} Go à télécharger, build CUDA compris.\n"
            "Le serveur ne sera pas démarré à la fin.\n\n"
            "Cette opération peut durer plusieurs heures.",
        ):
            return
        self.worker = BootstrapWorker(
            options, self.context.settings, self.context.state, self._startup()
        )
        self.worker.step.connect(self._step)
        self.worker.line.connect(self.log.append_line)
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.start()
        self.plan.setText("Installation en cours…")
        self.window.status("Installation en cours…")

    def _step(self, step) -> None:
        item = self._items.get(step.name)
        if item is not None:
            item.setText(f"{step.status:8} {step.name} — {step.detail}")
        self.plan.setText(f"{step.name} : {step.detail}")

    def _done(self, report) -> None:
        self.plan.setText(
            "Installation terminée." if report.ok else f"Échec : {report.error}"
        )
        self.context.refresh_startup()
        self.window.status("Installation terminée" if report.ok else "Installation échouée")
        if report.ok and report.config:
            show_info(
                self,
                "Installation terminée",
                f"Config écrite :\n{report.config}\n\n"
                "Vous pouvez démarrer le serveur dans l'onglet Serveur.",
            )

    def _failed(self, error: str) -> None:
        self.plan.setText(f"Échec : {error}")
        self.window.status("Installation échouée")
        show_warning(self, "Installation", error)

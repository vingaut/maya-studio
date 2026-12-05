"""Petits composants Qt partagés."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class Worker(QThread):
    """Exécute une fonction hors du thread UI."""

    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as exc:  # noqa: BLE001 - l'erreur est montrée à l'utilisateur
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class Card(QFrame):
    def __init__(self, title: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setStyleSheet(
            "QFrame#Card { background: #1a1d23; border: 1px solid #262a31; border-radius: 10px; }"
        )
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(8)
        if title:
            label = QLabel(title)
            label.setObjectName("Section")
            self.body.addWidget(label)

    def add(self, widget: QWidget) -> QWidget:
        self.body.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:
        self.body.addLayout(layout)


class Badge(QLabel):
    COLORS = {
        "ok": "#34d399",
        "warn": "#fbbf24",
        "bad": "#f87171",
        "info": "#93c5fd",
        "muted": "#8b95a5",
    }

    def __init__(self, text: str = "", state: str = "muted"):
        super().__init__(text)
        self.set_state(state, text)

    def set_state(self, state: str, text: str | None = None) -> None:
        if text is not None:
            self.setText(text)
        self.setStyleSheet(
            f"color: {self.COLORS.get(state, self.COLORS['muted'])}; font-weight: 600;"
        )


class LogView(QPlainTextEdit):
    def __init__(self, max_lines: int = 3000):
        super().__init__()
        self.setReadOnly(True)
        self.setMaximumBlockCount(max_lines)
        self.setPlaceholderText("Journal…")

    def append_line(self, line: str) -> None:
        self.appendPlainText(line)

    def append_lines(self, lines: list[str]) -> None:
        for line in lines:
            self.appendPlainText(line)


def kv_row(label: str, value: QWidget | str) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    name = QLabel(label)
    name.setObjectName("Muted")
    name.setMinimumWidth(130)
    layout.addWidget(name)
    if isinstance(value, str):
        value = QLabel(value)
    layout.addWidget(value, 1)
    return row


def button(text: str, slot: Callable[[], None], primary: bool = False) -> QPushButton:
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("Primary")
    widget.clicked.connect(lambda *_: slot())
    return widget


def confirm(parent: QWidget, title: str, text: str) -> bool:
    answer = QMessageBox.question(
        parent,
        title,
        text,
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    return answer == QMessageBox.Yes


def show_info(parent: QWidget, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


def show_warning(parent: QWidget, title: str, text: str) -> None:
    QMessageBox.warning(parent, title, text)

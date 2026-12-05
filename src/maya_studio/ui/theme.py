"""Thème sombre et styles communs."""

from __future__ import annotations

DARK_QSS = """
QWidget {
    background: #16181d;
    color: #e6e8ec;
    font-size: 13px;
}
QMainWindow, QDialog { background: #16181d; }
QLabel#Title { font-size: 22px; font-weight: 700; color: #ffffff; }
QLabel#Subtitle { color: #9aa4b2; }
QLabel#Section { font-size: 15px; font-weight: 600; color: #cbd5e1; margin-top: 6px; }
QLabel#Muted { color: #8b95a5; }
QLabel#BadgeOk { color: #34d399; font-weight: 600; }
QLabel#BadgeWarn { color: #fbbf24; font-weight: 600; }
QLabel#BadgeBad { color: #f87171; font-weight: 600; }

QTabWidget::pane { border: 1px solid #262a31; border-radius: 8px; top: -1px; }
QTabBar::tab {
    background: #1d2027; color: #aab3c0;
    padding: 9px 16px; margin-right: 2px;
    border-top-left-radius: 8px; border-top-right-radius: 8px;
}
QTabBar::tab:selected { background: #2563eb; color: #ffffff; }
QTabBar::tab:hover:!selected { background: #242932; }

QPushButton {
    background: #242a33; border: 1px solid #333b47;
    padding: 7px 14px; border-radius: 7px;
}
QPushButton:hover { background: #2d3542; }
QPushButton:pressed { background: #1d232b; }
QPushButton:disabled { color: #5f6875; border-color: #262b33; }
QPushButton#Primary { background: #2563eb; border-color: #2563eb; color: #ffffff; font-weight: 600; }
QPushButton#Primary:hover { background: #1d4ed8; }
QPushButton#Danger { background: #7f1d1d; border-color: #991b1b; }
QPushButton#Danger:hover { background: #991b1b; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #1c2027; border: 1px solid #333b47;
    padding: 6px 8px; border-radius: 6px; selection-background-color: #2563eb;
}
QComboBox QAbstractItemView { background: #1c2027; selection-background-color: #2563eb; }

QTableWidget {
    background: #181b21; alternate-background-color: #1b1f26;
    gridline-color: #262a31; border: 1px solid #262a31; border-radius: 6px;
}
QHeaderView::section {
    background: #20252d; color: #cbd5e1; padding: 6px;
    border: none; border-bottom: 1px solid #2b313a;
}
QTableWidget::item:selected { background: #1e3a8a; color: #ffffff; }

QTextEdit, QPlainTextEdit {
    background: #0f1115; border: 1px solid #262a31; border-radius: 6px;
    font-family: "DejaVu Sans Mono", monospace; font-size: 12px; color: #cfd6e0;
}
QListWidget { background: #181b21; border: 1px solid #262a31; border-radius: 6px; }
QListWidget::item { padding: 5px; }
QGroupBox {
    border: 1px solid #262a31; border-radius: 8px; margin-top: 10px; padding-top: 8px;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #cbd5e1; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border: 1px solid #3a404a; border-radius: 4px; background: #1c2027;
}
QCheckBox::indicator:checked { background: #2563eb; border-color: #2563eb; }
QCheckBox::indicator:disabled { background: #1a1d22; border-color: #2a2f38; }
QScrollBar:vertical { background: #16181d; width: 10px; }
QScrollBar::handle:vertical { background: #333b47; border-radius: 5px; min-height: 30px; }
QStatusBar { color: #8b95a5; }
QProgressBar { background: #1c2027; border: 1px solid #333b47; border-radius: 6px; text-align: center; }
QProgressBar::chunk { background: #2563eb; border-radius: 5px; }
"""


def apply_theme(app) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS)

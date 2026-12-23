"""Shared palette, stylesheet and icon lookup."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon

INK = "#171614"
PANEL = "#22201D"
PANEL_ALT = "#2B2823"
BORDER = "#3C3730"
VELLUM = "#EDE3CE"
MUTED = "#A89C84"
GOLD = "#D4AF37"
GOLD_DIM = "#8D7433"
VERMILION = "#A83226"
VERMILION_BRIGHT = "#E05240"
LAPIS = "#3B5BA5"

STYLESHEET = f"""
QWidget {{
    background: {INK};
    color: {VELLUM};
    font-family: "Inter", "Segoe UI", "Helvetica Neue", sans-serif;
    font-size: 12px;
}}
QMainWindow, QDialog {{ background: {INK}; }}
QMenuBar, QMenu {{
    background: {PANEL};
    color: {VELLUM};
    border-bottom: 1px solid {BORDER};
}}
QMenuBar::item:selected, QMenu::item:selected {{ background: {GOLD_DIM}; }}
QToolBar {{
    background: {PANEL};
    border-bottom: 1px solid {BORDER};
    spacing: 6px;
    padding: 5px 8px;
}}
QToolButton, QPushButton {{
    background: {PANEL_ALT};
    color: {VELLUM};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 5px 10px;
}}
QToolButton:hover, QPushButton:hover {{ border-color: {GOLD_DIM}; background: #353029; }}
QToolButton:pressed, QPushButton:pressed {{ background: {GOLD_DIM}; }}
QToolButton:checked {{ border-color: {GOLD}; color: {GOLD}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{
    background: {PANEL_ALT};
    color: {VELLUM};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px 6px;
    selection-background-color: {GOLD_DIM};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {GOLD}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ color: {GOLD}; font-size: 18px; font-weight: 600; }}
QLabel#subtitle {{ color: {MUTED}; font-style: italic; }}
QHeaderView::section {{
    background: {PANEL};
    color: {GOLD};
    border: none;
    border-bottom: 1px solid {BORDER};
    border-right: 1px solid {BORDER};
    padding: 6px 8px;
    font-weight: 600;
}}
QTableView {{
    background: {PANEL};
    alternate-background-color: #26231F;
    gridline-color: {BORDER};
    border: 1px solid {BORDER};
    selection-background-color: {GOLD_DIM};
    selection-color: {VELLUM};
}}
QTableView::item {{ padding: 3px 6px; }}
QTreeWidget, QListWidget {{
    background: {PANEL};
    border: 1px solid {BORDER};
    outline: 0;
}}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: {GOLD_DIM}; }}
QSplitter::handle {{ background: {BORDER}; }}
QScrollBar:vertical {{ background: {INK}; width: 10px; }}
QScrollBar::handle:vertical {{ background: #4A443B; border-radius: 4px; }}
QScrollBar:horizontal {{ background: {INK}; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #4A443B; border-radius: 4px; }}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; color: {MUTED}; }}
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 5px;
    margin-top: 10px;
    padding: 8px;
    font-weight: 600;
    color: {GOLD};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QProgressBar {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 4px; text-align: center; }}
QProgressBar::chunk {{ background: {GOLD_DIM}; }}
QSlider::groove:horizontal {{ background: {PANEL_ALT}; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {GOLD}; width: 12px; margin: -4px 0; border-radius: 6px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {BORDER}; background: {PANEL_ALT}; border-radius: 3px; }}
QCheckBox::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; }}
"""


def asset_dir() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [
        here / "assets",
        here.parent / "assets" / "icons",
        here.parent.parent / "assets" / "icons",
        here.parent.parent / "assets",
    ]
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.glob("icon*")):
            return candidate
    return candidates[0]


def load_app_icon() -> QIcon:
    if QGuiApplication.instance() is None:
        return QIcon()
    from PySide6.QtCore import QSize
    directory = asset_dir()
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256, 512, 1024):
        p = directory / f"icon-{size}.png"
        if p.is_file():
            icon.addFile(str(p), QSize(size, size))
    if icon.isNull():
        for name in ("icon.png", "icon.svg"):
            p = directory / name
            if p.is_file():
                return QIcon(str(p))
    return icon

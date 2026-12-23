"""Shared palette, stylesheet and icon lookup."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon

# Old-school phosphor CRT palette: bright green on near-black.
INK = "#040904"
PANEL = "#0A140A"
PANEL_ALT = "#0F1F0F"
BORDER = "#1D3A1D"
TEXT = "#A8FF9A"
MUTED = "#5CA854"
ACCENT = "#39FF6A"
ACCENT_DIM = "#1F7A38"
ACCENT_BRIGHT = "#D2FFC4"
BEAT_LINE = "#143418"
SELECTION = "#1B662E"
SELECTION_TEXT = "#E2FFD8"
SCROLL_HANDLE = "#2D6A36"
ALERT = "#FFB347"  # amber CRT error text
FONT_MONO = '"Menlo", "Consolas", "DejaVu Sans Mono", monospace'

STYLESHEET = f"""
QWidget {{
    background: {INK};
    color: {TEXT};
    font-family: {FONT_MONO};
    font-size: 12px;
}}
QMainWindow, QDialog {{ background: {INK}; }}
QMenuBar, QMenu {{
    background: {PANEL};
    color: {TEXT};
    border-bottom: 1px solid {BORDER};
}}
QMenuBar::item:selected, QMenu::item:selected {{ background: {ACCENT_DIM}; color: {SELECTION_TEXT}; }}
QToolBar {{
    background: {PANEL};
    border-bottom: 1px solid {BORDER};
    spacing: 6px;
    padding: 5px 8px;
}}
QToolButton, QPushButton {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 3px;
    padding: 5px 10px;
}}
QToolButton:hover, QPushButton:hover {{ border-color: {ACCENT}; background: #163016; }}
QToolButton:pressed, QPushButton:pressed {{ background: {ACCENT_DIM}; color: {SELECTION_TEXT}; }}
QToolButton:checked {{ border-color: {ACCENT}; color: {ACCENT}; }}
QToolButton#sectionHeader {{
    background: transparent;
    border: none;
    color: {ACCENT};
    font-weight: 600;
    padding: 0 2px;
    margin: 0;
    text-align: left;
}}
QToolButton#sectionHeader:hover {{ color: {ACCENT_BRIGHT}; background: transparent; }}
QToolButton#sectionHeader:checked {{ color: {ACCENT}; }}
QToolButton#sectionAction {{
    background: transparent;
    border: none;
    color: {ACCENT};
    font-weight: 600;
    padding: 0 4px;
}}
QToolButton#sectionAction:hover {{ color: {ACCENT_BRIGHT}; background: transparent; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 3px;
    padding: 4px 6px;
    selection-background-color: {ACCENT_DIM};
    selection-color: {SELECTION_TEXT};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ color: {ACCENT}; font-size: 18px; font-weight: 600; }}
QLabel#subtitle {{ color: {MUTED}; font-style: italic; }}
QHeaderView::section {{
    background: {PANEL};
    color: {ACCENT};
    border: none;
    border-bottom: 1px solid {BORDER};
    border-right: 1px solid {BORDER};
    padding: 6px 8px;
    font-weight: 600;
}}
QTableView {{
    background: {PANEL};
    alternate-background-color: #0D1A0D;
    gridline-color: {BORDER};
    border: 1px solid {BORDER};
    selection-background-color: {SELECTION};
    selection-color: {SELECTION_TEXT};
}}
QTableView::item {{ padding: 3px 6px; }}
QTreeWidget, QListWidget {{
    background: {PANEL};
    border: 1px solid {BORDER};
    outline: 0;
}}
QTreeWidget::item:selected, QListWidget::item:selected {{
    background: {SELECTION};
    color: {SELECTION_TEXT};
}}
QSplitter::handle {{ background: {BORDER}; }}
QScrollBar:vertical {{ background: {INK}; width: 10px; }}
QScrollBar::handle:vertical {{ background: {SCROLL_HANDLE}; border-radius: 4px; }}
QScrollBar:horizontal {{ background: {INK}; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {SCROLL_HANDLE}; border-radius: 4px; }}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; color: {MUTED}; }}
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 4px;
    margin-top: 10px;
    padding: 8px;
    font-weight: 600;
    color: {ACCENT};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QProgressBar {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: 3px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT_DIM}; }}
QSlider::groove:horizontal {{ background: {PANEL_ALT}; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 12px; margin: -4px 0; border-radius: 6px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {BORDER}; background: {PANEL_ALT}; border-radius: 2px; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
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

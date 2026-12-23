"""Entry point for Liber Sonorum."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import APP_NAME, TAGLINE, __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="liber-sonorum", description=f"{APP_NAME} — {TAGLINE}")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--db", type=Path, default=None, help="Path to the SQLite catalog (default: platform data dir)")
    parser.add_argument("folders", nargs="*", help="Folders to add to the library on startup")
    args = parser.parse_args(argv)

    from PySide6.QtWidgets import QApplication
    from .db import Database
    from .theme import STYLESHEET, load_app_icon
    from .ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(load_app_icon())
    app.setStyleSheet(STYLESHEET)

    db = Database(args.db)
    for folder in args.folders:
        db.add_folder(folder)

    window = MainWindow(db)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

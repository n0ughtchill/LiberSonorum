"""Main application window for Liber Sonorum."""

from __future__ import annotations

import csv
import os
import queue
import re
import shutil
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (
    QAbstractTableModel, QEvent, QFileSystemWatcher, QMimeData, QModelIndex,
    Qt, QThread, QTimer, QUrl, Signal,
)
from PySide6.QtGui import QAction, QDrag, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QMainWindow, QMenuBar, QMessageBox,
    QProgressBar, QPushButton, QSizePolicy, QSlider, QSpacerItem, QSplitter,
    QTableView, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, LICENSE_NAME, TAGLINE, __version__
from ..analyzer import analyze_sample
from ..audio import PlaybackEngine
from ..db import Database
from ..models import Sample
from ..scanner import is_audio_file, scan_folders
from ..theme import ACCENT, MUTED, load_app_icon
from .detail import DetailDialog
from .waveform import WaveformWidget

COLUMNS = ["Name", "BPM", "Key", "Camelot", "Bars", "Time", "Tags", "Status"]
SORT_KEYS = ["filename", "bpm", "key", "camelot", "bars", "time", "tags", "status"]


class SampleTableModel(QAbstractTableModel):
    def __init__(self, samples: Optional[list[Sample]] = None, parent=None):
        super().__init__(parent)
        self.samples: list[Sample] = samples or []

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.samples)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.samples):
            return None
        s = self.samples[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return [
                s.filename, s.bpm_label, s.key_label, s.camelot_label,
                s.bars_label, s.time_label, s.tags_label, s.status.replace("_", " "),
            ][col]
        if role == Qt.ItemDataRole.ToolTipRole:
            return (
                f"{s.path}\nBPM: {s.bpm_label} (conf {s.bpm_confidence or 0:.0%})\n"
                f"Key: {s.key_label} (conf {s.key_confidence or 0:.0%})\n"
                f"Bars: {s.bars_label} · Time: {s.time_label}"
            )
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (1, 3, 4, 5):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ForegroundRole and s.status == "error":
            from PySide6.QtGui import QColor
            from ..theme import ALERT
            return ALERT
        return None

    def set_samples(self, samples: list[Sample]) -> None:
        self.beginResetModel()
        self.samples = samples
        self.endResetModel()

    def flags(self, index: QModelIndex):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return (
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsDragEnabled
        )

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction

    def mimeData(self, indexes: list[QModelIndex]) -> QMimeData:
        """Expose selected samples as file URLs for DAWs and other apps."""
        paths: list[str] = []
        seen: set[str] = set()
        for index in indexes:
            if index.column() != 0:
                continue
            sample = self.sample_at(index.row())
            if sample and sample.path not in seen and os.path.isfile(sample.path):
                seen.add(sample.path)
                paths.append(sample.path)
        data = QMimeData()
        if paths:
            data.setUrls([QUrl.fromLocalFile(p) for p in paths])
            data.setText("\n".join(paths))
        return data

    def sample_at(self, row: int) -> Optional[Sample]:
        if 0 <= row < len(self.samples):
            return self.samples[row]
        return None

    def row_for_id(self, sample_id: int) -> Optional[int]:
        for i, s in enumerate(self.samples):
            if s.id == sample_id:
                return i
        return None

    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder) -> None:
        key_name = SORT_KEYS[column] if column < len(SORT_KEYS) else "filename"
        columns = {
            "filename": lambda s: s.filename.lower(),
            "folder": lambda s: s.folder.lower(),
            "bpm": lambda s: (s.effective_bpm is not None, s.effective_bpm or 0.0),
            "key": lambda s: s.effective_key or "",
            "camelot": lambda s: s.effective_camelot or "",
            "bars": lambda s: s.bars_value if s.bars_value is not None else -1.0,
            "time": lambda s: s.duration if s.duration is not None else -1.0,
            "tags": lambda s: s.tags_label.lower(),
            "status": lambda s: s.status,
        }
        self.layoutAboutToBeChanged.emit()
        self.samples.sort(key=columns.get(key_name, columns["filename"]), reverse=order == Qt.SortOrder.DescendingOrder)
        self.layoutChanged.emit()


class AnalysisWorker(QThread):
    """Single background worker to avoid numba thread contention and DB locks."""

    sample_analyzed = Signal(int)

    def __init__(self, db: Database, parent=None):
        super().__init__(parent)
        self.db = db
        self._queue: queue.Queue[Optional[int]] = queue.Queue()
        self._stop = False

    def enqueue(self, sample_ids: list[int]) -> None:
        for sid in sample_ids:
            self._queue.put(sid)

    def pending(self) -> int:
        return self._queue.qsize()

    def stop(self) -> None:
        self._stop = True
        self._queue.put(None)
        self.wait(5000)

    def run(self) -> None:
        while not self._stop:
            try:
                sid = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if sid is None:
                break
            sample = self.db.get(sid)
            if sample is None:
                continue
            result = analyze_sample(sample)
            try:
                self.db.save_analysis(sid, result)
            except Exception:
                pass
            self.sample_analyzed.emit(sid)


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setMinimumWidth(370)
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        icon_label = QLabel()
        icon = load_app_icon()
        if not icon.isNull():
            icon_label.setPixmap(icon.pixmap(72, 72))
        header.addWidget(icon_label)
        title_box = QVBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        sub = QLabel(f"“{TAGLINE}”")
        sub.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        title_box.addWidget(QLabel(f"Version {__version__}"))
        header.addLayout(title_box)
        layout.addLayout(header)
        layout.addWidget(QLabel("Audio sample library manager with BPM, key, bars and beat-grid display."))
        layout.addWidget(QLabel(
            f"Licensed under {LICENSE_NAME} — free for non-commercial use, with attribution and share-alike."
        ))
        layout.addWidget(QLabel(f"<span style='color:{MUTED}'>Third-party notices: THIRD_PARTY_NOTICES.md</span>"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)


SECTION_MIME = "application/x-liber-sonorum-section"


class CollapsibleSection(QWidget):
    """Sidebar section whose header toggles its content and can be dragged to reorder."""

    expanded_changed = Signal()
    reorder_requested = Signal(str, str, bool)  # source key, target key, drop after target

    def __init__(self, key: str, title: str, content: QWidget,
                 expanded: bool = True, parent=None):
        super().__init__(parent)
        self.key = key
        self.content = content
        self._drag_start = None
        self.setAcceptDrops(True)

        self.header = QToolButton()
        self.header.setObjectName("sectionHeader")
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setAutoRaise(True)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setCursor(Qt.CursorShape.OpenHandCursor)
        self.header.clicked.connect(lambda _checked: self._apply_state(self.header.isChecked()))
        self.header.installEventFilter(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header_row = QGridLayout()
        self.header_row.setContentsMargins(0, 0, 0, 0)
        self.header_row.setSpacing(0)
        self.header_row.setColumnStretch(0, 1)
        self.header_row.addWidget(self.header, 0, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addLayout(self.header_row)
        layout.addWidget(content)
        self._apply_state(expanded)

    def _apply_state(self, expanded: bool) -> None:
        self.header.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )
        self.content.setVisible(expanded)
        # A collapsed section shrinks to just its header instead of keeping stretch space.
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Expanding if expanded else QSizePolicy.Policy.Fixed,
        )
        self.expanded_changed.emit()

    def is_expanded(self) -> bool:
        return self.header.isChecked()

    def set_expanded(self, expanded: bool) -> None:
        self.header.setChecked(expanded)
        self._apply_state(expanded)

    # ---- drag to reorder ----------------------------------------------

    def eventFilter(self, obj, event):
        if obj is self.header:
            kind = event.type()
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_start = event.position().toPoint()
            elif kind == QEvent.Type.MouseMove and self._drag_start is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    offset = event.position().toPoint() - self._drag_start
                    if offset.manhattanLength() >= QApplication.startDragDistance():
                        self._drag_start = None
                        self._start_drag()
            elif kind == QEvent.Type.MouseButtonRelease:
                self._drag_start = None
        return super().eventFilter(obj, event)

    def _start_drag(self) -> None:
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(SECTION_MIME, self.key.encode("utf-8"))
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(SECTION_MIME):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(SECTION_MIME):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not event.mimeData().hasFormat(SECTION_MIME):
            return super().dropEvent(event)
        source = bytes(event.mimeData().data(SECTION_MIME)).decode("utf-8")
        after = event.position().y() > self.height() / 2
        if source != self.key:
            self.reorder_requested.emit(source, self.key, after)
        event.acceptProposedAction()


class ProjectTree(QTreeWidget):
    """Project tree that accepts sample rows dragged out of the library table."""

    samples_dropped = Signal(object, list)  # project under the cursor (or None), file paths

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)

    @staticmethod
    def _has_files(event) -> bool:
        return event.mimeData().hasUrls()

    def dragEnterEvent(self, event):
        if self._has_files(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._has_files(event):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not self._has_files(event):
            return super().dropEvent(event)
        item = self.itemAt(event.position().toPoint())
        project_id = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if project_id is not None:
            project_id = int(project_id)
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.samples_dropped.emit(project_id, paths)
        event.acceptProposedAction()


class MainWindow(QMainWindow):
    def __init__(self, db: Database, playback: Optional[PlaybackEngine] = None, parent=None):
        super().__init__(parent)
        self.db = db
        self.playback = playback or PlaybackEngine()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(load_app_icon())
        self.resize(1280, 820)
        self.setAcceptDrops(True)

        self._selected: Optional[Sample] = None
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._schedule_rescan)
        self._rescan_timer = QTimer(self)
        self._rescan_timer.setSingleShot(True)
        self._rescan_timer.setInterval(700)
        self._rescan_timer.timeout.connect(self._rescan)
        self._playback_timer = QTimer(self)
        self._playback_timer.setInterval(33)
        self._playback_timer.timeout.connect(self._update_playhead)
        self._playback_timer.start()

        self.worker = AnalysisWorker(self.db, self)
        self.worker.sample_analyzed.connect(self._on_sample_analyzed)
        self.worker.start()

        self._active_folder: Optional[str] = None
        self._active_tag: Optional[str] = None
        # The checked project is the drop target; filtering is a separate, opt-in state.
        self._working_project: Optional[int] = None
        self._project_filter: Optional[int] = None
        self._build_ui()
        self._build_menus()
        self.detail_dialog = DetailDialog(self)
        self.detail_dialog.detail.grid_changed.connect(self._on_grid_changed)
        self.detail_dialog.detail.metadata_changed.connect(self._on_metadata_changed)
        self.detail_dialog.detail.redetect_requested.connect(self._queue_analysis)
        self._refresh_folders()
        self._refresh_projects()
        self._refresh()

        if self.db.folders():
            self._rescan()
        else:
            self._first_folder_timer = QTimer(self)
            self._first_folder_timer.setSingleShot(True)
            self._first_folder_timer.setInterval(150)
            self._first_folder_timer.timeout.connect(self._prompt_first_folder)
            self._first_folder_timer.start()

    # ---- UI construction ----------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(6, 6, 6, 6)

        main_split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(main_split)

        # Left sidebar: collapsible folders, tags and projects
        sidebar = QWidget()
        sidebar.setMinimumWidth(180)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(0)
        self._side_layout = side_layout
        self._sidebar_spacer = None

        self.folder_tree = QTreeWidget()
        self.folder_tree.setHeaderHidden(True)
        self.folder_tree.setRootIsDecorated(True)
        self.folder_tree.setExpandsOnDoubleClick(True)
        self.folder_tree.itemClicked.connect(self._on_folder_selected)
        self.folder_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.folder_tree.customContextMenuRequested.connect(self._folder_context_menu)
        self.folders_section = CollapsibleSection("folders", "FOLDERS", self.folder_tree)

        self.tag_list = QTreeWidget()
        self.tag_list.setHeaderHidden(True)
        self.tag_list.setRootIsDecorated(False)
        self.tag_list.itemClicked.connect(self._on_tag_selected)
        self.tags_section = CollapsibleSection("tags", "TAGS", self.tag_list)

        self.project_tree = ProjectTree()
        self.project_tree.setHeaderHidden(True)
        self.project_tree.setRootIsDecorated(True)
        # Checkbox lives in its own narrow column so names align with the folder tree.
        self.project_tree.setColumnCount(2)
        self.project_tree.header().setStretchLastSection(False)
        self.project_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.project_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.project_tree.setColumnWidth(1, 24)
        self.project_tree.setExpandsOnDoubleClick(True)
        self.project_tree.itemClicked.connect(self._on_project_selected)
        self.project_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.project_tree.customContextMenuRequested.connect(self._project_context_menu)
        self.project_tree.samples_dropped.connect(self._on_samples_dropped)
        self.projects_section = CollapsibleSection("projects", "PROJECTS", self.project_tree)
        self.new_project_btn = QToolButton()
        self.new_project_btn.setObjectName("sectionAction")
        self.new_project_btn.setText("+")
        self.new_project_btn.setToolTip("New project")
        self.new_project_btn.setAutoRaise(True)
        self.new_project_btn.clicked.connect(lambda: self._new_project())
        self.projects_section.header_row.addWidget(
            self.new_project_btn, 0, 0, Qt.AlignmentFlag.AlignRight
        )

        self._sections = {
            "folders": self.folders_section,
            "tags": self.tags_section,
            "projects": self.projects_section,
        }
        self._section_order = ["projects", "folders", "tags"]
        for section in self._sections.values():
            section.expanded_changed.connect(self._relayout_sidebar)
            section.reorder_requested.connect(self._move_section)
        self._relayout_sidebar()

        main_split.addWidget(sidebar)

        right = QSplitter(Qt.Orientation.Vertical)
        main_split.addWidget(right)

        # Sample table
        self.model = SampleTableModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setDragEnabled(True)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.table.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.table.setSortingEnabled(True)
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        for col, width in enumerate((300, 80, 100, 90, 70, 90, 220, 110)):
            self.table.setColumnWidth(col, width)
        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self.table.doubleClicked.connect(lambda _: self._toggle_play())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_context_menu)
        right.addWidget(self.table)

        # Bottom: waveform + transport
        bottom = QWidget()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(4)

        self.waveform = WaveformWidget()
        self.waveform.seek_requested.connect(self._on_seek)
        self.waveform.loop_changed.connect(self._on_loop_changed)
        bottom_layout.addWidget(self.waveform, 1)

        transport = QHBoxLayout()
        self.play_btn = QPushButton("▶ Play")
        self.play_btn.setFixedWidth(84)
        self.play_btn.clicked.connect(self._toggle_play)
        self.stop_btn = QPushButton("■ Stop")
        self.stop_btn.clicked.connect(self._stop_playback)
        self.loop_1bar_btn = QPushButton("Loop 1 bar")
        self.loop_1bar_btn.clicked.connect(lambda: self._set_bar_loop(1))
        self.loop_4bar_btn = QPushButton("Loop 4 bars")
        self.loop_4bar_btn.clicked.connect(lambda: self._set_bar_loop(4))
        self.clear_loop_btn = QPushButton("Clear loop")
        self.clear_loop_btn.clicked.connect(self._clear_loop)
        self.time_label = QLabel("00:00.0 / 00:00.0")
        self.time_label.setStyleSheet(f"color: {ACCENT};")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(90)
        self.vol_slider.valueChanged.connect(lambda v: self.playback.set_volume(v / 100.0))
        transport.addWidget(self.play_btn)
        transport.addWidget(self.stop_btn)
        transport.addWidget(self.loop_1bar_btn)
        transport.addWidget(self.loop_4bar_btn)
        transport.addWidget(self.clear_loop_btn)
        transport.addWidget(self.time_label)
        transport.addStretch()
        transport.addWidget(QLabel("Vol"))
        transport.addWidget(self.vol_slider)
        bottom_layout.addLayout(transport)

        right.addWidget(bottom)
        right.setStretchFactor(0, 3)
        right.setStretchFactor(1, 1)
        main_split.setSizes([220, 1060])
        right.setSizes([550, 190])

        # Toolbar: search only; library actions and export live in the File menu.
        tb = QToolBar("Library")
        tb.setMovable(False)
        tb.setFloatable(False)
        self.addToolBar(tb)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search name, folder, tags, notes… (Ctrl+F)")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(240)
        self.search_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.search_edit.textChanged.connect(self._refresh)
        tb.addWidget(self.search_edit)

        status = self.statusBar()
        self.status_label = QLabel("Ready")
        status.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(120)
        self.progress.setTextVisible(False)
        status.addPermanentWidget(self.progress)

    def _add_action(self, container, text: str, tip: str, callback, shortcut=None) -> QAction:
        action = QAction(text, self)
        action.setToolTip(tip)
        action.setStatusTip(tip)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        if hasattr(container, "addAction"):
            container.addAction(action)
        return action

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("File")
        file_menu.addAction(self._add_action(file_menu, "Add Folder…", "Add folder", self._add_folder, "Ctrl+O"))
        file_menu.addAction(self._add_action(file_menu, "Rescan", "Rescan", self._rescan, "F5"))
        file_menu.addAction(self._add_action(file_menu, "Auto-tag from filenames", "Auto-tag", self._auto_tag_all))
        file_menu.addAction(self._add_action(file_menu, "Re-analyze All", "Re-detect BPM and key for all files", self._reanalyze_all))
        file_menu.addSeparator()
        file_menu.addAction(self._add_action(file_menu, "Edit", "Edit BPM, key, grid, tags and notes for the selected sample", self._show_sample_details, "Ctrl+I"))
        file_menu.addSeparator()
        file_menu.addAction(self._add_action(file_menu, "Export CSV…", "Export visible list to CSV", self._export_csv))
        file_menu.addAction(self._add_action(file_menu, "Copy Selected As…", "Copy selected files named BPM_Key_Filename", self._copy_as))
        file_menu.addSeparator()
        file_menu.addAction(self._add_action(file_menu, "Quit", "Quit", self.close, "Ctrl+Q"))
        project_menu = bar.addMenu("Project")
        project_menu.addAction(self._add_action(project_menu, "New Project…", "Create a project", lambda: self._new_project(), "Ctrl+Shift+N"))
        project_menu.addAction(self._add_action(project_menu, "New Sub-project…", "Create a nested project", self._new_subproject))
        project_menu.addSeparator()
        project_menu.addAction(self._add_action(project_menu, "Add Selected Samples", "Add the selected rows to the active project", self._add_selected_to_project))
        project_menu.addAction(self._add_action(project_menu, "Remove Selected Samples", "Remove the selected rows from the active project", self._remove_selected_from_project))
        project_menu.addSeparator()
        project_menu.addAction(self._add_action(project_menu, "Rename Project…", "Rename the active project", self._rename_project))
        project_menu.addAction(self._add_action(project_menu, "Delete Project", "Delete the active project", self._delete_project))
        help_menu = bar.addMenu("Help")
        help_menu.addAction(self._add_action(help_menu, f"About {APP_NAME}", "About", self._show_about))

    # ---- sidebar sections ---------------------------------------------

    def _relayout_sidebar(self) -> None:
        """Keep collapsed sections flush at the bottom, expanded ones above in user order."""
        if not hasattr(self, "_sections"):
            return
        expanded = [k for k in self._section_order if self._sections[k].is_expanded()]
        collapsed = [k for k in self._section_order if not self._sections[k].is_expanded()]
        for key in self._section_order:
            self._side_layout.removeWidget(self._sections[key])
        if self._sidebar_spacer is not None:
            self._side_layout.removeItem(self._sidebar_spacer)
            self._sidebar_spacer = None
        # Expanded sections absorb free space; the spacer only grows when nothing is expanded,
        # which pins the collapsed headers to the bottom edge with no gaps between them.
        for key in expanded:
            self._side_layout.addWidget(self._sections[key], 100)
        if collapsed:
            self._sidebar_spacer = QSpacerItem(
                0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding
            )
            self._side_layout.addItem(self._sidebar_spacer)
            # With expanded sections present they absorb the space; alone, the spacer does.
            self._side_layout.setStretch(
                self._side_layout.count() - 1, 0 if expanded else 1
            )
        for key in collapsed:
            self._side_layout.addWidget(self._sections[key], 0)

    def _move_section(self, source: str, target: str, after: bool) -> None:
        if source == target or source not in self._section_order or target not in self._section_order:
            return
        self._section_order.remove(source)
        index = self._section_order.index(target)
        self._section_order.insert(index + (1 if after else 0), source)
        self._relayout_sidebar()

    # ---- library / folders --------------------------------------------

    def _prompt_first_folder(self) -> None:
        if not self.isVisible():
            return
        reply = QMessageBox.question(
            self, APP_NAME,
            "No folders are in the library yet.\n\nAdd a folder of audio samples to get started?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._add_folder()

    def _add_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Add Sample Folder")
        if path:
            self.add_folder(path)

    def add_folder(self, path: str) -> None:
        path = os.path.abspath(path)
        if path not in self.db.folders():
            self.db.add_folder(path)
        self._watch_folders()
        self._refresh_folders()
        self._rescan()

    def _remove_selected_folder(self) -> None:
        item = self.folder_tree.currentItem()
        if item is None:
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if not path:
            return
        reply = QMessageBox.question(
            self, "Remove Folder",
            f"Remove '{path}' and its samples from the library?\nFiles on disk are not deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.remove_folder(path)
            if self._active_folder and self._active_folder.startswith(path):
                self._active_folder = None
            self._watch_folders()
            self._refresh_folders()
            self._refresh()
            self.status_label.setText(f"Removed {os.path.basename(path)} from library")

    def _watch_folders(self) -> None:
        watched = set(self._watcher.directories())
        paths: list[str] = []
        for folder in self.db.folders():
            if not os.path.isdir(folder):
                continue
            paths.append(folder)
            for dirpath, dirnames, _files in os.walk(folder):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                paths.append(dirpath)
                if len(paths) > 2000:
                    break
            if len(paths) > 2000:
                break
        missing = watched - set(paths)
        if missing:
            self._watcher.removePaths(list(missing))
        for path in paths:
            if path not in watched:
                self._watcher.addPath(path)

    def _folder_context_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu
        item = self.folder_tree.itemAt(pos)
        if item is None:
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if not path:
            return
        menu = QMenu(self)
        remove = menu.addAction("Remove folder from library")
        chosen = menu.exec(self.folder_tree.viewport().mapToGlobal(pos))
        if chosen == remove:
            self._remove_selected_folder()

    def _table_context_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        sample = self.model.sample_at(index.row())
        if sample is None:
            return
        menu = QMenu(self)
        details = menu.addAction("Edit")
        redetect = menu.addAction("Re-detect BPM / key")
        project_menu = menu.addMenu("Add to Project")
        project_actions = {
            project_menu.addAction(label): pid
            for label, pid in self._project_choices().items()
        }
        new_project_action = project_menu.addAction("New Project…")
        remove_action = None
        if self._working_project is not None:
            remove_action = menu.addAction("Remove from Current Project")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == details:
            self._show_sample_details()
        elif chosen == redetect and sample.id is not None:
            self._queue_analysis(sample.id)
        elif chosen == new_project_action:
            self._new_project()
        elif remove_action is not None and chosen == remove_action and sample.id is not None:
            self.db.remove_from_project(self._working_project, [sample.id])
            self._refresh_projects()
            self._refresh()
        elif chosen in project_actions and sample.id is not None:
            self.db.add_to_project(project_actions[chosen], [sample.id])
            self._refresh_projects()
            self.status_label.setText("Added sample to project")

    def _show_sample_details(self) -> None:
        if self._selected is None:
            return
        self._sync_detail_dialog(self._selected)
        self.detail_dialog.show()
        self.detail_dialog.raise_()
        self.detail_dialog.activateWindow()

    def _sync_detail_dialog(self, sample: Optional[Sample]) -> None:
        self.detail_dialog.detail.set_sample(sample)

    def _refresh_folders(self) -> None:
        # Preserve which branches were expanded across rebuilds caused by analysis updates.
        expanded: set[str] = set()
        for i in range(self.folder_tree.topLevelItemCount()):
            stack = [self.folder_tree.topLevelItem(i)]
            while stack:
                node = stack.pop()
                if node.isExpanded():
                    path = node.data(0, Qt.ItemDataRole.UserRole)
                    if path:
                        expanded.add(path)
                for j in range(node.childCount()):
                    stack.append(node.child(j))

        samples = self.db.all_samples()
        direct_counts: dict[str, int] = {}
        for s in samples:
            direct_counts[s.folder] = direct_counts.get(s.folder, 0) + 1
        subtree_counts: dict[str, int] = {}
        for folder, count in direct_counts.items():
            path = folder
            while path:
                subtree_counts[path] = subtree_counts.get(path, 0) + count
                parent = os.path.dirname(path)
                if parent == path:
                    break
                path = parent

        roots = self.db.folders()
        trie: dict[str, dict] = {root: {} for root in roots}
        for folder in direct_counts:
            for root in roots:
                if folder == root or folder.startswith(root + os.sep):
                    rel = os.path.relpath(folder, root)
                    node = trie[root]
                    if rel != ".":
                        for part in rel.split(os.sep):
                            node = node.setdefault(part, {})
                    break

        self.folder_tree.blockSignals(True)
        self.folder_tree.clear()
        all_item = QTreeWidgetItem([f"All folders  ({len(samples)})"])
        all_item.setData(0, Qt.ItemDataRole.UserRole, None)
        all_item.setToolTip(0, "Show samples from all folders")
        self.folder_tree.addTopLevelItem(all_item)

        def add_branch(path: str, name: str, children: dict, parent: QTreeWidgetItem | None) -> QTreeWidgetItem:
            count = subtree_counts.get(path, 0)
            item = QTreeWidgetItem([f"{name}  ({count})"])
            item.setData(0, Qt.ItemDataRole.UserRole, path)
            item.setToolTip(0, path)
            if parent is None:
                self.folder_tree.addTopLevelItem(item)
            else:
                parent.addChild(item)
            for child_name in sorted(children, key=str.lower):
                add_branch(os.path.join(path, child_name), child_name, children[child_name], item)
            return item

        for root in roots:
            first_time = not expanded  # expand roots on initial build so subfolders are visible
            item = add_branch(root, os.path.basename(root) or root, trie[root], None)
            item.setExpanded(first_time or root in expanded)

        def restore_expanded(parent: QTreeWidgetItem) -> None:
            path = parent.data(0, Qt.ItemDataRole.UserRole)
            if path in expanded:
                parent.setExpanded(True)
            for j in range(parent.childCount()):
                restore_expanded(parent.child(j))

        for i in range(self.folder_tree.topLevelItemCount()):
            restore_expanded(self.folder_tree.topLevelItem(i))

        if self._active_folder:
            stack = [
                self.folder_tree.topLevelItem(i)
                for i in range(self.folder_tree.topLevelItemCount())
            ]
            while stack:
                node = stack.pop()
                path = node.data(0, Qt.ItemDataRole.UserRole)
                if path == self._active_folder:
                    self.folder_tree.setCurrentItem(node)
                    # Ensure every ancestor of the active folder is expanded
                    parent = node.parent()
                    while parent is not None:
                        parent.setExpanded(True)
                        parent = parent.parent()
                    break
                for j in range(node.childCount()):
                    stack.append(node.child(j))
        self.folder_tree.blockSignals(False)

        self._refresh_tags()

    def _refresh_tags(self) -> None:
        counts = self.db.tag_counts()
        if self._active_tag is not None and self._active_tag not in counts:
            self._active_tag = None

        self.tag_list.blockSignals(True)
        self.tag_list.clear()
        all_item = QTreeWidgetItem([f"All tags  ({len(self.db.all_samples())})"])
        all_item.setData(0, Qt.ItemDataRole.UserRole, None)
        self.tag_list.addTopLevelItem(all_item)
        selected = all_item
        for tag, count in counts.items():
            item = QTreeWidgetItem([f"{tag}  ({count})"])
            item.setData(0, Qt.ItemDataRole.UserRole, tag)
            item.setToolTip(0, f"{count} sample(s)")
            self.tag_list.addTopLevelItem(item)
            if tag == self._active_tag:
                selected = item
        self.tag_list.blockSignals(False)
        self._sync_tag_selection()

    def _sync_tag_selection(self) -> None:
        self.tag_list.blockSignals(True)
        selected = self.tag_list.topLevelItem(0)
        for i in range(1, self.tag_list.topLevelItemCount()):
            item = self.tag_list.topLevelItem(i)
            if item.data(0, Qt.ItemDataRole.UserRole) == self._active_tag:
                selected = item
                break
        if selected is not None:
            self.tag_list.setCurrentItem(selected)
        self.tag_list.blockSignals(False)

    def _on_folder_selected(self, item, _column) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        self._active_folder = data or None
        if self._project_filter is not None:
            # Clicking a folder views that folder only; the checked project stays the drop target.
            self._project_filter = None
            self._refresh_projects()
        self._refresh()

    def _on_tag_selected(self, item, _column) -> None:
        tag = item.data(0, Qt.ItemDataRole.UserRole)
        self._active_tag = None if not tag or self._active_tag == tag else tag
        self._sync_tag_selection()
        self._refresh()

    # ---- projects ------------------------------------------------------

    def _refresh_projects(self) -> None:
        projects = self.db.projects()
        by_id = {pid: (name, parent) for pid, name, parent in projects}
        if self._working_project not in by_id:
            self._working_project = None
        if self._project_filter not in by_id:
            self._project_filter = None
        focus = self._project_filter if self._project_filter is not None else self._working_project

        # Preserve expanded branches across rebuilds.
        expanded: set[int] = set()
        stack = [self.project_tree.topLevelItem(i) for i in range(self.project_tree.topLevelItemCount())]
        while stack:
            node = stack.pop()
            pid = node.data(0, Qt.ItemDataRole.UserRole)
            if pid is not None and node.isExpanded():
                expanded.add(int(pid))
            stack.extend(node.child(j) for j in range(node.childCount()))

        children: dict[Optional[int], list[int]] = {}
        for pid, _name, parent in projects:
            children.setdefault(parent, []).append(pid)
        items = self.db.project_items()
        counted: dict[int, int] = {}

        def subtree_count(pid: int) -> int:
            if pid not in counted:
                counted[pid] = len(items.get(pid, [])) + sum(
                    subtree_count(child) for child in children.get(pid, [])
                )
            return counted[pid]

        self.project_tree.blockSignals(True)
        self.project_tree.clear()
        selected_item: Optional[QTreeWidgetItem] = None

        def add_branch(pid: int, parent_item: Optional[QTreeWidgetItem]) -> QTreeWidgetItem:
            nonlocal selected_item
            item = QTreeWidgetItem([f"{by_id[pid][0]}  ({subtree_count(pid)})"])
            item.setData(0, Qt.ItemDataRole.UserRole, pid)
            item.setToolTip(
                0,
                "Checked project receives dragged samples · click again to filter the table",
            )
            # A check indicator without ItemIsUserCheckable: row clicks drive the state.
            item.setData(
                1, Qt.ItemDataRole.CheckStateRole,
                Qt.CheckState.Checked if pid == self._working_project else Qt.CheckState.Unchecked,
            )
            if parent_item is None:
                self.project_tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            for child in children.get(pid, []):
                add_branch(child, item)
            first_time = not expanded
            item.setExpanded(first_time or pid in expanded)
            if pid == focus:
                selected_item = item
            return item

        for pid in children.get(None, []):
            add_branch(pid, None)
        if selected_item is not None:
            parent = selected_item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()
            self.project_tree.setCurrentItem(selected_item)
        self.project_tree.blockSignals(False)

    def _sync_project_checks(self) -> None:
        """Show exactly one checked project: the current drop target."""
        self.project_tree.blockSignals(True)
        stack = [
            self.project_tree.topLevelItem(i)
            for i in range(self.project_tree.topLevelItemCount())
        ]
        while stack:
            node = stack.pop()
            pid = node.data(0, Qt.ItemDataRole.UserRole)
            if pid is not None:
                node.setCheckState(
                    1,
                    Qt.CheckState.Checked
                    if int(pid) == self._working_project
                    else Qt.CheckState.Unchecked,
                )
            stack.extend(node.child(j) for j in range(node.childCount()))
        self.project_tree.blockSignals(False)

    def _on_project_selected(self, item, _column) -> None:
        pid = item.data(0, Qt.ItemDataRole.UserRole)
        if pid is None:
            # "All projects" only clears the view filter; the working project stays checked.
            self._project_filter = None
            self._refresh()
            return
        pid = int(pid)
        if pid != self._working_project:
            # First click selects the working project without filtering.
            self._working_project = pid
            self._project_filter = None
        elif self._project_filter == pid:
            # Clicking back into the filtered project clears every filter.
            self._clear_filters()
        else:
            # Clicking back into the working project filters by it.
            self._active_folder = None
            self._active_tag = None
            self._set_search("")
            self._sync_folder_selection()
            self._sync_tag_selection()
            self._project_filter = pid
        self._sync_project_checks()
        self._refresh()

    def _set_search(self, text: str) -> None:
        self.search_edit.blockSignals(True)
        self.search_edit.setText(text)
        self.search_edit.blockSignals(False)

    def _clear_filters(self) -> None:
        self._project_filter = None
        self._active_folder = None
        self._active_tag = None
        self._set_search("")
        self._sync_folder_selection()
        self._sync_tag_selection()

    def _sync_folder_selection(self) -> None:
        """Highlight 'All folders' when no folder filter is active."""
        if self.folder_tree.topLevelItemCount():
            self.folder_tree.setCurrentItem(self.folder_tree.topLevelItem(0))

    def _project_choices(self) -> dict[str, int]:
        """Return display label -> project id, e.g. 'Drums / Breakbeat'."""
        projects = self.db.projects()
        by_id = {pid: (name, parent) for pid, name, parent in projects}

        def label(pid: int) -> str:
            parts = [by_id[pid][0]]
            parent = by_id[pid][1]
            while parent in by_id:
                parts.append(by_id[parent][0])
                parent = by_id[parent][1]
            return " / ".join(reversed(parts))

        return {label(pid): pid for pid in by_id}

    def _selected_sample_ids(self) -> list[int]:
        ids = []
        for index in self.table.selectionModel().selectedRows():
            sample = self.model.sample_at(index.row())
            if sample is not None and sample.id is not None:
                ids.append(sample.id)
        return ids

    def _new_project(self, parent_id: Optional[int] = None) -> None:
        title = "New Sub-project" if parent_id is not None else "New Project"
        name, ok = QInputDialog.getText(self, title, "Project name:")
        if not ok or not name.strip():
            return
        project_id = self.db.create_project(name, parent_id)
        if project_id is not None:
            self._working_project = project_id
        self._refresh_projects()
        self._refresh()

    def _new_subproject(self) -> None:
        if self._working_project is None:
            QMessageBox.information(self, "New Sub-project", "Select a project first.")
            return
        self._new_project(self._working_project)

    def _rename_project(self) -> None:
        if self._working_project is None:
            return
        current = next(
            (name for pid, name, _ in self.db.projects() if pid == self._working_project), ""
        )
        name, ok = QInputDialog.getText(self, "Rename Project", "Project name:", text=current)
        if ok and name.strip() and self.db.rename_project(self._working_project, name):
            self._refresh_projects()

    def _delete_project(self) -> None:
        if self._working_project is None:
            return
        project_id = self._working_project
        reply = QMessageBox.question(
            self, "Delete Project",
            "Delete this project and its sub-projects?\nSamples stay in the library.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_project(project_id)
            if self._working_project == project_id:
                self._working_project = None
            if self._project_filter == project_id:
                self._project_filter = None
            self._refresh_projects()
            self._refresh()

    def _add_selected_to_project(self) -> None:
        ids = self._selected_sample_ids()
        if not ids:
            return
        target = self._working_project
        choices = self._project_choices()
        if target is None:
            if not choices:
                self._new_project()
                target = self._working_project
            else:
                name, ok = QInputDialog.getItem(
                    self, "Add to Project", "Project:", list(choices), 0, False
                )
                if not ok:
                    return
                target = choices[name]
        if target is None:
            return
        added = self.db.add_to_project(target, ids)
        self._working_project = target
        self._refresh_projects()
        self.status_label.setText(f"Added {added} sample(s) to project")

    def _remove_selected_from_project(self) -> None:
        if self._working_project is None:
            return
        ids = self._selected_sample_ids()
        removed = self.db.remove_from_project(self._working_project, ids)
        self._refresh_projects()
        self._refresh()
        self.status_label.setText(f"Removed {removed} sample(s) from project")

    def _on_samples_dropped(self, project_id: Optional[int], paths: list[str]) -> None:
        target = self._working_project if self._working_project is not None else project_id
        if target is None:
            self.status_label.setText("Check a project first to drop samples into it")
            return
        ids = []
        for path in paths:
            sample = self.db.get_by_path(os.path.abspath(path))
            if sample is not None and sample.id is not None:
                ids.append(sample.id)
        added = self.db.add_to_project(target, ids)
        self._working_project = target
        self._refresh_projects()
        self.status_label.setText(f"Added {added} sample(s) to project")

    def _project_context_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu
        item = self.project_tree.itemAt(pos)
        pid = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if pid is not None:
            self._working_project = int(pid)
            self._sync_project_checks()
        menu = QMenu(self)
        new_action = menu.addAction("New Project…")
        sub_action = menu.addAction("New Sub-project…") if pid is not None else None
        add_action = menu.addAction("Add Selected Samples") if pid is not None else None
        remove_action = menu.addAction("Remove Selected Samples") if pid is not None else None
        menu.addSeparator()
        rename_action = menu.addAction("Rename…") if pid is not None else None
        delete_action = menu.addAction("Delete") if pid is not None else None
        chosen = menu.exec(self.project_tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == new_action:
            self._new_project()
        elif sub_action is not None and chosen == sub_action:
            self._new_project(int(pid))
        elif add_action is not None and chosen == add_action:
            self._add_selected_to_project()
        elif remove_action is not None and chosen == remove_action:
            self._remove_selected_from_project()
        elif rename_action is not None and chosen == rename_action:
            self._rename_project()
        elif delete_action is not None and chosen == delete_action:
            self._delete_project()

    def _schedule_rescan(self, _path: str = "") -> None:
        self._rescan_timer.start()

    def _rescan(self) -> None:
        if not self.db.folders():
            return
        changed, removed = scan_folders(self.db)
        self._watch_folders()
        self._refresh_folders()
        self._refresh()
        if changed:
            self.worker.enqueue(changed)
        self.status_label.setText(f"{len(self.db.all_samples())} samples · {len(changed)} updated · {removed} removed")
        self._update_progress()

    def _reanalyze_all(self) -> None:
        ids = [s.id for s in self.db.all_samples() if s.id is not None]
        if not ids:
            return
        for sid in ids:
            self.db.update_fields(sid, status="pending", analysis_version=0)
        self.worker.enqueue(ids)
        self._refresh()
        self._update_progress()

    def _auto_tag_all(self) -> None:
        updated = self.db.auto_tag_all()
        self._refresh_folders()
        self._refresh()
        if self._selected and self._selected.id is not None:
            self._sync_detail_dialog(self.db.get(self._selected.id))
        self.status_label.setText(f"Auto-tagged {updated} sample(s) from filenames")

    # ---- filtering / display ------------------------------------------

    def _current_filters(self) -> dict:
        return {
            "search": self.search_edit.text(),
            "folder": self._active_folder,
            "tags": [self._active_tag] if self._active_tag else [],
            "project": self._project_filter,
            "status": None,
            "sort_by": "filename",
            "sort_desc": False,
        }

    def _refresh(self, *_args) -> None:
        samples = self.db.query(**self._current_filters())
        self.model.set_samples(samples)
        self.status_label.setText(f"{len(samples)} shown / {len(self.db.all_samples())} in library")
        self._update_progress()

    def _on_selection_changed(self, *_args) -> None:
        rows = self.table.selectionModel().selectedRows()
        sample = self.model.sample_at(rows[0].row()) if rows else None
        self._selected = sample
        if sample is not None and sample.id is not None:
            sample = self.db.get(sample.id) or sample
            self._selected = sample
        self.waveform.set_sample(sample)
        self._sync_detail_dialog(sample)
        self.time_label.setText(f"00:00.0 / {sample.time_label if sample else '--:--'}")
        if sample and self.playback.path != sample.path:
            self.playback.pause()

    def _on_sample_analyzed(self, sample_id: int) -> None:
        row = self.model.row_for_id(sample_id)
        if row is not None:
            sample = self.db.get(sample_id)
            if sample:
                self.model.samples[row] = sample
                index = self.model.index(row, 0)
                self.model.dataChanged.emit(index, self.model.index(row, len(COLUMNS) - 1))
                if self._selected and self._selected.id == sample_id:
                    self._selected = sample
                    self.waveform.set_sample(sample)
                    self._sync_detail_dialog(sample)
        self._refresh_folders()
        self._update_progress()

    def _update_progress(self) -> None:
        pending = self.worker.pending()
        if pending:
            self.progress.setRange(0, 0)
            self.status_label.setText(f"Analyzing… {pending} queued")
        else:
            self.progress.setRange(0, 1)
            self.progress.setValue(1)

    def _queue_analysis(self, sample_id: int) -> None:
        if sample_id is None:
            return
        self.db.update_fields(sample_id, status="pending", analysis_version=0)
        self.worker.enqueue([sample_id])
        self._refresh()
        self._update_progress()

    # ---- metadata / grid editing --------------------------------------

    def _on_grid_changed(self, sample_id: int, changes: dict) -> None:
        self.db.update_fields(sample_id, **changes)
        sample = self.db.get(sample_id)
        if sample:
            self._selected = sample
            self.waveform.set_sample(sample)
            self._sync_detail_dialog(sample)
        row = self.model.row_for_id(sample_id)
        if row is not None and sample:
            self.model.samples[row] = sample
            self.model.dataChanged.emit(self.model.index(row, 0), self.model.index(row, len(COLUMNS) - 1))
        self._refresh_folders()
        self.status_label.setText("Grid and metadata updated")

    def _on_metadata_changed(self, sample_id: int, changes: dict) -> None:
        self._on_grid_changed(sample_id, changes)

    # ---- playback ------------------------------------------------------

    def _ensure_loaded(self) -> bool:
        if self._selected is None:
            return False
        if self.playback.path != self._selected.path:
            try:
                self.playback.load(self._selected.path)
                self.playback.set_volume(self.vol_slider.value() / 100.0)
            except Exception as exc:
                QMessageBox.warning(self, "Playback error", str(exc))
                self.status_label.setText(str(exc))
                return False
        return True

    def _toggle_play(self) -> None:
        if not self._ensure_loaded():
            return
        self.playback.toggle()
        self.play_btn.setText("❚❚ Pause" if self.playback.is_playing else "▶ Play")

    def _stop_playback(self) -> None:
        self.playback.stop()
        self.play_btn.setText("▶ Play")
        self.waveform.set_playhead(0.0)
        self.time_label.setText(f"00:00.0 / {self._selected.time_label if self._selected else '--:--'}")

    def _update_playhead(self) -> None:
        if not self.playback.is_playing:
            return
        t = self.playback.current_time()
        self.waveform.set_playhead(t)
        duration = self._selected.duration if self._selected else self.playback.duration
        self.time_label.setText(f"{self._fmt(t)} / {self._fmt(duration)}")
        if t >= (duration or 0) - 0.02:
            self.play_btn.setText("▶ Play")

    @staticmethod
    def _fmt(seconds: Optional[float]) -> str:
        from ..models import format_time
        return format_time(seconds, 1)

    def _on_seek(self, seconds: float) -> None:
        if self._ensure_loaded():
            self.playback.seek(seconds)
        self.waveform.set_playhead(seconds)
        self.time_label.setText(f"{self._fmt(seconds)} / {self._selected.time_label if self._selected else '--:--'}")

    def _on_loop_changed(self, start: float, end: float) -> None:
        if end <= start:
            self.playback.set_loop(None, None)
        else:
            self.playback.set_loop(start, end)
            self.status_label.setText(f"Loop {self._fmt(start)} – {self._fmt(end)}")

    def _set_bar_loop(self, bars: int) -> None:
        if self._selected is None or not self._selected.effective_bpm:
            return
        period = 60.0 / self._selected.effective_bpm * self._selected.effective_beats_per_bar
        start = self._selected.effective_bar_offset
        end = min(self._selected.duration or 0, start + bars * period)
        self.waveform.set_loop((start, end))
        self.playback.set_loop(start, end)
        self._ensure_loaded()
        self.status_label.setText(f"Loop: {bars} bar(s) from {self._fmt(start)}")

    def _clear_loop(self) -> None:
        self.waveform.set_loop(None)
        self.playback.set_loop(None, None)

    def _nudge(self, bars: bool, direction: int) -> None:
        if self._selected is None or not self._selected.effective_bpm:
            return
        period = 60.0 / self._selected.effective_bpm
        step = period * self._selected.effective_beats_per_bar if bars else period
        current = self.playback.current_time() if self.playback.path == self._selected.path else self.waveform._playhead
        target = max(0.0, min((self._selected.duration or 0), current + direction * step))
        self._on_seek(target)

    # ---- export / drop -------------------------------------------------

    def _export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "liber-sonorum.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["name", "folder", "path", "bpm", "key", "camelot", "bars", "time", "duration_s", "tags", "status"])
            writer.writeheader()
            for s in self.model.samples:
                writer.writerow(s.to_dict())
        self.status_label.setText(f"Exported {len(self.model.samples)} rows to {os.path.basename(path)}")

    def _copy_as(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        samples = [self.model.sample_at(r.row()) for r in rows]
        samples = [s for s in samples if s]
        if not samples:
            return
        dest = QFileDialog.getExistingDirectory(self, "Copy Selected Files To")
        if not dest:
            return
        copied = 0
        for s in samples:
            parts = []
            if s.effective_bpm:
                parts.append(f"{s.effective_bpm:.0f}")
            if s.effective_camelot:
                parts.append(s.effective_camelot)
            prefix = "_".join(parts)
            name = f"{prefix}_{s.filename}" if prefix else s.filename
            name = re.sub(r"[^\w.\- ]", "_", name)
            target = Path(dest) / name
            if target.exists():
                stem, ext = os.path.splitext(name)
                n = 2
                while (Path(dest) / f"{stem}_{n}{ext}").exists():
                    n += 1
                target = Path(dest) / f"{stem}_{n}{ext}"
            shutil.copy2(s.path, target)
            copied += 1
        self.status_label.setText(f"Copied {copied} file(s) to {dest}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        added = False
        for path in paths:
            if os.path.isdir(path):
                self.add_folder(path)
                added = True
            elif is_audio_file(path):
                self.add_folder(os.path.dirname(path))
                added = True
        if not added and paths:
            self.status_label.setText("Drop audio files or folders")
        event.acceptProposedAction()

    # ---- shortcuts / about --------------------------------------------

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not isinstance(self.focusWidget(), (QLineEdit, QTextEdit, QComboBox)):
            self._toggle_play()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Left:
            self._nudge(event.modifiers() & Qt.KeyboardModifier.ShiftModifier, -1)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Right:
            self._nudge(event.modifiers() & Qt.KeyboardModifier.ShiftModifier, 1)
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Find):
            self.search_edit.setFocus()
            event.accept()
            return
        super().keyPressEvent(event)

    def _show_about(self) -> None:
        AboutDialog(self).exec()

    def closeEvent(self, event):
        if hasattr(self, "_first_folder_timer"):
            self._first_folder_timer.stop()
        self.worker.stop()
        self.playback.close()
        super().closeEvent(event)

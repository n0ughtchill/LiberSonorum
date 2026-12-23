import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from liber_sonorum import APP_NAME, TAGLINE  # noqa: E402
from liber_sonorum.audio import PlaybackEngine  # noqa: E402
from liber_sonorum.db import Database  # noqa: E402
from liber_sonorum.ui.main_window import AboutDialog, MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_main_window_and_waveform(tmp_path, qapp):
    from tests.test_analyzer import make_loop
    db = Database(tmp_path / "library.db")
    db.add_folder(str(tmp_path))
    path = tmp_path / "test_120.wav"
    make_loop(path)
    from liber_sonorum.scanner import scan_folders
    scan_folders(db)
    from liber_sonorum.analyzer import analyze_file
    sample = db.all_samples()[0]
    db.save_analysis(sample.id, analyze_file(path))

    window = MainWindow(db, playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()
    assert window.windowTitle() == APP_NAME
    assert window.model.rowCount() == 1

    # Select the row and verify waveform paints; details live in an on-demand dialog
    window.table.selectRow(0)
    qapp.processEvents()
    assert not window.detail_dialog.isVisible()
    assert window.detail_dialog.detail.bpm_spin.value() == pytest.approx(120.0, abs=2.5)
    assert window.waveform.grab().width() > 0
    assert window.waveform.parent().layout().count() == 2  # waveform + transport only
    window.waveform.set_playhead(1.0)
    window.waveform._zoom_at(1.5, 100)
    assert window.waveform._zoom == pytest.approx(1.5)

    about = AboutDialog(window)
    from PySide6.QtWidgets import QLabel
    assert any(TAGLINE in label.text() for label in about.findChildren(QLabel))
    about.close()
    window.close()


def test_folder_tree_preserves_subfolders(tmp_path, qapp):
    from liber_sonorum.analyzer import analyze_file
    from liber_sonorum.scanner import scan_folders
    from tests.test_analyzer import make_loop

    root = tmp_path / "samples"
    (root / "kicks").mkdir(parents=True)
    (root / "loops" / "drums").mkdir(parents=True)
    make_loop(root / "kicks" / "kick_loop.wav", bars=1)
    make_loop(root / "loops" / "drums" / "break.wav", bars=2)
    make_loop(root / "top.wav", bars=1)

    db = Database(tmp_path / "tree.db")
    db.add_folder(str(root))
    scan_folders(db)
    for s in db.all_samples():
        db.save_analysis(s.id, analyze_file(s.path))

    window = MainWindow(db, playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()

    tree = window.folder_tree
    assert tree.topLevelItemCount() == 2  # "All folders" + root
    all_item = tree.topLevelItem(0)
    root_item = tree.topLevelItem(1)
    from PySide6.QtCore import Qt
    role = Qt.ItemDataRole.UserRole
    assert all_item.data(0, role) is None
    assert root_item.data(0, role) == str(root)
    assert root_item.isExpanded()
    assert root_item.childCount() == 2  # kicks, loops
    names = {root_item.child(i).text(0).split("  (")[0] for i in range(root_item.childCount())}
    assert names == {"kicks", "loops"}
    loops_item = next(root_item.child(i) for i in range(root_item.childCount()) if root_item.child(i).text(0).startswith("loops"))
    assert loops_item.childCount() == 1
    assert loops_item.child(0).text(0).startswith("drums")
    assert "(1)" in loops_item.child(0).text(0)
    assert "(3)" in root_item.text(0)  # subtree count

    # Selecting a nested folder filters the sample table to its subtree
    window._on_folder_selected(loops_item, 0)
    qapp.processEvents()
    assert window.model.rowCount() == 1
    assert window.model.samples[0].filename == "break.wav"

    # Rebuilding the tree (as happens after analysis) preserves expansion and selection
    window._refresh_folders()
    qapp.processEvents()
    root_item2 = tree.topLevelItem(1)
    assert root_item2.isExpanded()
    assert tree.currentItem().data(0, role) == str(root / "loops")

    window.close()


def test_tag_sidebar_populates_and_filters(tmp_path, qapp):
    from PySide6.QtCore import Qt
    import soundfile as sf
    import numpy as np
    from liber_sonorum.db import Database
    from liber_sonorum.ui.main_window import MainWindow
    from liber_sonorum.audio import PlaybackEngine
    from liber_sonorum.scanner import scan_folders

    for name in ("BD_01.wav", "HH_02.wav", "untitled.wav"):
        sf.write(tmp_path / name, np.zeros(100, dtype="float32"), 8000)
    db = Database(tmp_path / "tagsui.db")
    db.add_folder(str(tmp_path))
    scan_folders(db)

    window = MainWindow(db, playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()

    role = Qt.ItemDataRole.UserRole
    tag_list = window.tag_list
    entries = {
        tag_list.topLevelItem(i).data(0, role): tag_list.topLevelItem(i).text(0)
        for i in range(tag_list.topLevelItemCount())
    }
    assert entries[None].startswith("All tags  (3)")
    assert entries["Bass Drum"] == "Bass Drum  (1)"
    assert entries["High Hat"] == "High Hat  (1)"
    assert window._active_tag is None

    bass_item = next(tag_list.topLevelItem(i) for i in range(tag_list.topLevelItemCount())
                     if tag_list.topLevelItem(i).data(0, role) == "Bass Drum")
    window._on_tag_selected(bass_item, 0)
    qapp.processEvents()
    assert window._active_tag == "Bass Drum"
    assert window.model.rowCount() == 1
    assert window.model.samples[0].filename == "BD_01.wav"
    assert tag_list.currentItem().data(0, role) == "Bass Drum"

    # Clicking the active tag clears the filter
    window._on_tag_selected(bass_item, 0)
    qapp.processEvents()
    assert window._active_tag is None
    assert window.model.rowCount() == 3
    window.close()


def test_toolbar_only_search_and_export_in_file_menu(tmp_path, qapp):
    from PySide6.QtWidgets import QMenu, QToolBar
    from liber_sonorum.audio import PlaybackEngine
    from liber_sonorum.db import Database
    from liber_sonorum.ui.main_window import MainWindow

    window = MainWindow(Database(tmp_path / "menu.db"), playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()

    toolbars = window.findChildren(QToolBar)
    assert len(toolbars) == 1
    tb = toolbars[0]
    assert [a.text() for a in tb.actions()] == [""]  # only the search widget action
    assert window.search_edit in tb.findChildren(type(window.search_edit))
    assert not hasattr(window, "bpm_min")
    assert not hasattr(window, "key_filter")
    assert not hasattr(window, "tag_filter")

    menus = {m.title(): m for m in window.menuBar().findChildren(QMenu)}
    labels = [a.text() for a in menus["File"].actions()]
    assert any("Export CSV" in t for t in labels)
    assert any("Copy Selected As" in t for t in labels)
    assert any("Re-analyze" in t for t in labels)
    window.close()


def test_edit_dialog_layout_and_save(tmp_path, qapp):
    import soundfile as sf
    import numpy as np
    from PySide6.QtWidgets import QFormLayout, QMenu, QSpacerItem
    from liber_sonorum.audio import PlaybackEngine
    from liber_sonorum.db import Database
    from liber_sonorum.scanner import scan_folders
    from liber_sonorum.ui.main_window import MainWindow

    sf.write(tmp_path / "BD_120.wav", np.zeros(100, dtype="float32"), 8000)
    db = Database(tmp_path / "edit.db")
    db.add_folder(str(tmp_path))
    scan_folders(db)

    window = MainWindow(db, playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()
    window.table.selectRow(0)
    qapp.processEvents()
    sample = db.all_samples()[0]

    menus = {m.title(): m for m in window.menuBar().findChildren(QMenu)}
    assert "Edit" in [a.text() for a in menus["File"].actions()]
    assert "Sample Details…" not in [a.text() for a in menus["File"].actions()]

    dialog = window.detail_dialog
    assert dialog.windowTitle() == "Edit"
    detail = dialog.detail
    assert not hasattr(detail, "apply_btn")
    assert dialog.save_btn.text() == "Save"
    assert dialog.close_btn.text() == "Close"
    assert dialog.redetect_btn.text() == "Re-detect"

    # Notes sits in the same form layout as the other entry fields
    form = next(
        layout for layout in detail.findChildren(QFormLayout)
        if layout.labelForField(detail.notes_edit) is not None
    )
    assert form.labelForField(detail.notes_edit).text() == "Notes"
    assert form.labelForField(detail.tags_edit).text() == "Tags"

    # Re-detect, Save and Close share one right-aligned button row
    main_layout = dialog.layout()
    button_row = next(
        main_layout.itemAt(i).layout() for i in range(main_layout.count())
        if main_layout.itemAt(i).layout() is not None
        and main_layout.itemAt(i).layout().indexOf(dialog.save_btn) >= 0
    )
    assert [button_row.itemAt(i).widget() for i in range(button_row.count())
            if button_row.itemAt(i).widget() is not None] == [
        dialog.redetect_btn, dialog.save_btn, dialog.close_btn,
    ]
    assert isinstance(button_row.itemAt(0), QSpacerItem)

    detail.bpm_spin.setValue(126.5)
    dialog._save()
    qapp.processEvents()
    assert not dialog.isVisible()
    assert db.get(sample.id).manual_bpm == pytest.approx(126.5)
    window.close()


def test_table_columns_and_default_waveform_size(tmp_path, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHeaderView
    from liber_sonorum.audio import PlaybackEngine
    from liber_sonorum.db import Database
    from liber_sonorum.ui.main_window import MainWindow

    window = MainWindow(Database(tmp_path / "columns.db"), playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()
    qapp.processEvents()

    assert [window.model.headerData(c, Qt.Orientation.Horizontal)
            for c in range(window.model.columnCount())] == [
        "Name", "BPM", "Key", "Camelot", "Bars", "Time", "Tags", "Status",
    ]
    header = window.table.horizontalHeader()
    assert header.sectionsMovable()
    assert all(header.sectionResizeMode(c) == QHeaderView.ResizeMode.Interactive
               for c in range(header.count()))

    right = window.waveform.parent().parent()
    table_h, bottom_h = right.sizes()
    assert bottom_h < table_h
    assert window.waveform.height() < window.table.height()
    window.close()


def test_sidebar_sections_collapse_and_projects(tmp_path, qapp):
    import numpy as np
    import soundfile as sf
    from PySide6.QtCore import Qt
    from liber_sonorum.audio import PlaybackEngine
    from liber_sonorum.db import Database
    from liber_sonorum.scanner import scan_folders
    from liber_sonorum.ui.main_window import MainWindow

    for name in ("BD_120.wav", "HH_128.wav"):
        sf.write(tmp_path / name, np.zeros(100, dtype="float32"), 8000)
    db = Database(tmp_path / "projects_ui.db")
    db.add_folder(str(tmp_path))
    scan_folders(db)
    ids = [s.id for s in db.all_samples()]

    window = MainWindow(db, playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()

    # Folders and Tags sections collapse to their headers
    for section, content in (
        (window.folders_section, window.folder_tree),
        (window.tags_section, window.tag_list),
        (window.projects_section, window.project_tree),
    ):
        assert section.is_expanded()
        assert content.isVisible()
        section.set_expanded(False)
        qapp.processEvents()
        assert not section.is_expanded()
        assert not content.isVisible()
        section.set_expanded(True)
        qapp.processEvents()
        assert content.isVisible()

    # Projects appear as a tree, including sub-projects
    drums = db.create_project("Drums")
    breaks = db.create_project("Breaks", drums)
    db.add_to_project(drums, ids[:1])
    db.add_to_project(breaks, ids[1:])
    window._refresh_projects()
    qapp.processEvents()
    role = Qt.ItemDataRole.UserRole
    tree = window.project_tree
    assert tree.topLevelItemCount() == 2  # "All projects" + Drums
    all_item, drums_item = tree.topLevelItem(0), tree.topLevelItem(1)
    assert all_item.data(0, role) is None
    assert drums_item.data(0, role) == drums
    assert "(2)" in drums_item.text(0)  # subtree count includes Breaks
    assert drums_item.childCount() == 1
    assert drums_item.child(0).data(0, role) == breaks

    # Selecting a project filters the table, including nested project samples
    window._on_project_selected(drums_item, 0)
    qapp.processEvents()
    assert window._active_project == drums
    assert window.model.rowCount() == 2
    window._on_project_selected(drums_item.child(0), 0)
    qapp.processEvents()
    assert window.model.rowCount() == 1
    assert window.model.samples[0].id == ids[1]

    # Dropping dragged file URLs onto a project adds them
    window._on_samples_dropped(drums, [window.model.samples[0].path])
    assert db.project_items()[drums] == [ids[0], ids[1]]

    # Selecting "All projects" clears the filter (items are rebuilt by now, so re-fetch)
    window._on_project_selected(window.project_tree.topLevelItem(0), 0)
    qapp.processEvents()
    assert window._active_project is None
    assert window.model.rowCount() == 2
    window.close()


def test_drag_out_mime_data(tmp_path, qapp):
    import soundfile as sf
    import numpy as np
    from PySide6.QtCore import Qt
    from liber_sonorum.db import Database
    from liber_sonorum.ui.main_window import MainWindow
    from liber_sonorum.audio import PlaybackEngine

    a = tmp_path / "a.wav"
    b = tmp_path / "b.wav"
    for p in (a, b):
        sf.write(p, np.zeros(100, dtype="float32"), 8000)

    db = Database(tmp_path / "drag.db")
    db.add_folder(str(tmp_path))
    from liber_sonorum.scanner import scan_folders
    scan_folders(db)

    window = MainWindow(db, playback=PlaybackEngine())
    window.worker.stop()
    window.show()
    qapp.processEvents()
    assert window.table.dragEnabled()
    assert window.model.flags(window.model.index(0, 0)) & Qt.ItemFlag.ItemIsDragEnabled

    indexes = [window.model.index(r, c) for r in range(2) for c in range(3)]
    mime = window.model.mimeData(indexes)
    assert mime.hasUrls()
    assert {u.toLocalFile() for u in mime.urls()} == {str(a), str(b)}
    assert set(mime.text().splitlines()) == {str(a), str(b)}
    window.close()


def test_playback_engine_load_and_seek(tmp_path):
    import numpy as np
    import soundfile as sf
    path = tmp_path / "tone.wav"
    t = np.arange(8000) / 8000.0
    sf.write(path, (0.2 * np.sin(2 * np.pi * 440 * t)).astype("float32"), 8000)
    engine = PlaybackEngine()
    try:
        engine.load(path)
    except RuntimeError as exc:
        pytest.skip(f"PortAudio unavailable: {exc}")
    assert engine.duration == pytest.approx(1.0, abs=0.01)
    engine.seek(0.4)
    assert engine.current_time() == pytest.approx(0.4, abs=0.01)
    engine.set_loop(0.1, 0.5)
    assert engine.loop_range() == (0.1, 0.5)
    engine.close()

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

    # Select the row and verify detail + waveform update and paint
    index = window.model.index(0, 0)
    window.table.selectRow(0)
    qapp.processEvents()
    assert window.detail.bpm_spin.value() == pytest.approx(120.0, abs=2.5)
    assert window.waveform.grab().width() > 0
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
    assert tag_filter_items(window) == ["All tags", "Bass Drum", "High Hat"]

    bass_item = next(tag_list.topLevelItem(i) for i in range(tag_list.topLevelItemCount())
                     if tag_list.topLevelItem(i).data(0, role) == "Bass Drum")
    window._on_tag_selected(bass_item, 0)
    qapp.processEvents()
    assert window.tag_filter.currentText() == "Bass Drum"
    assert window.model.rowCount() == 1
    assert window.model.samples[0].filename == "BD_01.wav"
    assert tag_list.currentItem().data(0, role) == "Bass Drum"

    # Clicking the active tag clears the filter
    window._on_tag_selected(bass_item, 0)
    qapp.processEvents()
    assert window.tag_filter.currentText() == "All tags"
    assert window.model.rowCount() == 3
    window.close()


def tag_filter_items(window):
    return [window.tag_filter.itemText(i) for i in range(window.tag_filter.count())]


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

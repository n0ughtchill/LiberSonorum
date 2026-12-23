import os
import time

from liber_sonorum.db import Database
from liber_sonorum.models import ANALYSIS_VERSION
from liber_sonorum.scanner import scan_folders


def write_wav(path, duration=0.1, sr=8000):
    import soundfile as sf
    import numpy as np
    t = np.arange(int(duration * sr)) / sr
    sf.write(path, (0.2 * np.sin(2 * np.pi * 440 * t)).astype("float32"), sr)
    return os.stat(path)


def test_scan_upsert_and_query(tmp_path):
    db = Database(tmp_path / "library.db")
    db.add_folder(str(tmp_path))
    write_wav(tmp_path / "beat.wav")
    write_wav(tmp_path / "loop.flac")
    (tmp_path / "readme.txt").write_text("ignore me")

    changed, removed = scan_folders(db)
    assert len(changed) == 2
    assert removed == 0
    assert db.pending_ids() == changed
    assert len(db.all_samples()) == 2

    # Unchanged scan returns no new work
    changed2, removed2 = scan_folders(db)
    assert changed2 == []
    assert removed2 == 0

    sample = next(s for s in db.all_samples() if s.filename == "beat.wav")
    db.save_analysis(sample.id, {
        "duration": 8.0, "sample_rate": 22050, "channels": 1,
        "bpm": 120.0, "bpm_confidence": 0.9,
        "musical_key": "A minor", "camelot": "8A", "key_confidence": 0.8,
        "beats_per_bar": 4, "bar_offset": 0.0, "beat_times": [0.0, 0.5, 1.0],
        "waveform_peaks": b"\x00" * 16, "status": "analyzed",
        "analysis_version": ANALYSIS_VERSION, "analyzed_at": time.time(),
    })
    db.update_fields(sample.id, tags=["drums", "loop"], manual_bpm=128.0)
    found = db.query(search="beat", bpm_min=125, camelot="8A", tags=["drums"])
    assert len(found) == 1
    assert found[0].effective_bpm == 128.0
    assert found[0].bpm_label == "128.0"
    assert "drums" in db.all_tags()

    # Modifying a file queues re-analysis
    p = tmp_path / "beat.wav"
    stat = write_wav(p, duration=0.2)
    os.utime(p, (stat.st_atime, stat.st_mtime + 5))
    changed3, _ = scan_folders(db)
    assert changed3 == [sample.id]
    assert db.get(sample.id).status == "pending"
    # Manual override survives re-analysis
    assert db.get(sample.id).manual_bpm == 128.0

    # Removing a file removes its row
    p.unlink()
    changed4, removed4 = scan_folders(db)
    assert removed4 == 1
    assert len(db.all_samples()) == 1


def test_projects_store_and_query(tmp_path):
    db = Database(tmp_path / "projects.db")
    db.add_folder(str(tmp_path))
    write_wav(tmp_path / "kick.wav")
    write_wav(tmp_path / "break.wav")
    scan_folders(db)
    samples = {s.filename: s for s in db.all_samples()}
    kick, break_ = samples["kick.wav"], samples["break.wav"]

    assert db.create_project("   ") is None
    drums = db.create_project("Drums")
    breaks = db.create_project("Breaks", drums)
    assert db.create_project("Drums") == drums  # duplicate sibling name reuses the project
    assert {(pid, name) for pid, name, _ in db.projects()} == {
        (drums, "Drums"), (breaks, "Breaks"),
    }

    assert db.add_to_project(drums, [kick.id]) == 1
    assert db.add_to_project(drums, [kick.id]) == 0  # already present
    assert db.add_to_project(breaks, [break_.id, 9999]) == 1  # unknown ids are ignored
    assert db.add_to_project(breaks, []) == 0
    assert db.project_items() == {drums: [kick.id], breaks: [break_.id]}

    # Parent projects include nested sub-project samples
    assert {s.filename for s in db.query(project=drums)} == {"kick.wav", "break.wav"}
    assert [s.filename for s in db.query(project=breaks)] == ["break.wav"]
    assert db.query(project=drums, search="kick")[0].filename == "kick.wav"

    hats = db.create_project("Hats", drums)
    assert not db.rename_project(breaks, "Hats")  # clashes with a sibling under Drums
    assert db.rename_project(drums, "Percussion")
    assert db.remove_from_project(breaks, [break_.id]) == 1
    assert breaks not in db.project_items()  # empty projects have no item rows

    db.delete_project(drums)  # cascades to sub-projects and their items
    assert db.projects() == []
    assert db.project_items() == {}

    # Deleting a sample removes it from every project
    kit = db.create_project("Kit")
    db.add_to_project(kit, [kick.id])
    os.remove(kick.path)
    scan_folders(db)
    assert db.project_items() == {}  # the item row went with the sample
    assert [pid for pid, _, _ in db.projects()] == [kit]  # the project itself remains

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

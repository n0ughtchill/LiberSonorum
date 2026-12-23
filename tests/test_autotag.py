import pytest

from liber_sonorum.autotag import auto_tags_for_filename, merge_tags
from liber_sonorum.db import Database
from liber_sonorum.scanner import scan_folders


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("BD_909.wav", {"Bass Drum", "909"}),
        ("Kick_BD_01.wav", {"Bass Drum"}),
        ("HH_01.wav", {"High Hat"}),
        ("Closed_HH_02.wav", {"Closed High Hat"}),
        ("OH_Ride_03.wav", {"Open High Hat", "Ride"}),
        ("openHat04.wav", {"Open High Hat"}),
        ("SD_Snare_808.wav", {"Snare", "808"}),
        ("CP_Clap.wav", {"Clap"}),
        ("CR_01.wav", {"Crash"}),
        ("CH_808.wav", {"Closed High Hat", "808"}),
        ("FT_Floor_Tom.wav", {"Floor Tom"}),
        ("RS_Rimshot.wav", {"Rimshot"}),
        ("SH_Shaker.wav", {"Shaker"}),
        ("Acoustic_Loop_120.wav", {"Loop"}),
        ("Sub_Bass_C1.wav", {"Sub Bass"}),
        ("Random_Recording.wav", set()),
    ],
)
def test_auto_tags(filename, expected):
    assert set(auto_tags_for_filename(filename)) == expected


def test_merge_tags_preserves_user_tags():
    merged = merge_tags(["My Kit", "bass drum"], "BD_HH_01.wav")
    assert merged == ["My Kit", "bass drum", "High Hat"]


def test_scan_auto_tags_and_batch_retag(tmp_path):
    import soundfile as sf
    import numpy as np

    for name in ("BD_01.wav", "OH_02.wav", "untitled.wav"):
        sf.write(tmp_path / name, np.zeros(100, dtype="float32"), 8000)

    db = Database(tmp_path / "tags.db")
    db.add_folder(str(tmp_path))
    scan_folders(db)
    by_name = {s.filename: s for s in db.all_samples()}
    assert by_name["BD_01.wav"].tags == ["Bass Drum"]
    assert by_name["OH_02.wav"].tags == ["Open High Hat"]
    assert by_name["untitled.wav"].tags == []

    # Manual tags survive rescan
    db.update_fields(by_name["BD_01.wav"].id, tags=["Custom", "Bass Drum"])
    scan_folders(db)
    assert db.get(by_name["BD_01.wav"].id).tags == ["Custom", "Bass Drum"]

    # Renaming a file creates a new record with fresh auto tags
    (tmp_path / "BD_01.wav").rename(tmp_path / "HH_Closed_01.wav")
    scan_folders(db)
    tags_by_name = {s.filename: s.tags for s in db.all_samples()}
    assert tags_by_name["HH_Closed_01.wav"] == ["Closed High Hat"]
    assert tags_by_name["untitled.wav"] == []

    # Batch auto-tag restores tags on older/cleared records without touching custom tags
    db.update_fields(by_name["OH_02.wav"].id, tags=[])
    assert db.auto_tag_all() == 1
    assert db.get(by_name["OH_02.wav"].id).tags == ["Open High Hat"]
    assert tags_by_name["HH_Closed_01.wav"] == ["Closed High Hat"]
    assert db.auto_tag_all() == 0

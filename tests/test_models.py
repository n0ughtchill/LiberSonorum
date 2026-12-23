import pytest

from liber_sonorum.models import (
    Sample,
    bar_count,
    format_bars,
    format_time,
    key_to_camelot,
)


@pytest.mark.parametrize(
    "key,expected",
    [
        ("A minor", "8A"),
        ("C major", "8B"),
        ("C minor", "5A"),
        ("D# minor", "2A"),
        ("G# major", "4B"),
        ("F# minor", "11A"),
        ("B major", "1B"),
        ("E minor", "9A"),
        ("Ab minor", "1A"),
        ("Bb major", "6B"),
        ("unknown", None),
        (None, None),
    ],
)
def test_camelot(key, expected):
    assert key_to_camelot(key) == expected


def test_format_time():
    assert format_time(None) == "--:--"
    assert format_time(0) == "00:00.0"
    assert format_time(6.44) == "00:06.4"
    assert format_time(65.96) == "01:06.0"
    assert format_time(3661.2) == "1:01:01.2"
    assert format_time(6.44, precision=2) == "00:06.44"


def test_format_bars():
    assert format_bars(8.0, 120, 4) == "4.1"
    assert format_bars(6.0, 120, 4) == "3.1"
    assert format_bars(None, 120) == "--.--"
    assert format_bars(8.0, None) == "--.--"
    assert bar_count(8.0, 120, 4) == pytest.approx(4.0)
    assert bar_count(8.0, 120, 3) == pytest.approx(8.0 / 1.5)


def test_sample_overrides():
    s = Sample(
        path="/tmp/a.wav", folder="/tmp", filename="a.wav", size=1, mtime=0.0,
        duration=8.0, bpm=100.0, musical_key="A minor", beats_per_bar=4,
    )
    assert s.bpm_label == "100.0"
    assert s.camelot_label == "8A"
    assert s.bars_label == "3.2"
    s.manual_bpm = 120.0
    s.manual_key = "C major"
    assert s.bpm_label == "120.0"
    assert s.camelot_label == "8B"
    assert s.bars_label == "4.1"

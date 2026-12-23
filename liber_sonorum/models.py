"""Data model and musical formatting helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

ANALYSIS_VERSION = 1
WAVEFORM_BUCKETS = 2048

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Camelot wheel: number -> tonic pitch class for minor (A) and major (B).
# Derived from the circle of fifths with 8A = A minor / 8B = C major.
CAMELOT_MINOR_PC = {
    1: 8,   # G# minor
    2: 3,   # D# minor
    3: 10,  # A# minor
    4: 5,   # F minor
    5: 0,   # C minor
    6: 7,   # G minor
    7: 2,   # D minor
    8: 9,   # A minor
    9: 4,   # E minor
    10: 11,  # B minor
    11: 6,  # F# minor
    12: 1,  # C# minor
}
CAMELOT_MAJOR_PC = {n: (pc + 3) % 12 for n, pc in CAMELOT_MINOR_PC.items()}

KEY_NAMES = [
    f"{name} {mode}"
    for mode in ("major", "minor")
    for name in NOTE_NAMES
]


def key_to_camelot(key: Optional[str]) -> Optional[str]:
    """Return the Camelot code (e.g. '8A') for a key like 'A minor'."""
    if not key:
        return None
    parts = key.strip().lower().split()
    if len(parts) != 2:
        return None
    name, mode = parts
    aliases = {"db": "c#", "eb": "d#", "gb": "f#", "ab": "g#", "bb": "a#", "cb": "b"}
    name = aliases.get(name, name)
    try:
        pc = NOTE_NAMES.index(name.capitalize())
    except ValueError:
        return None
    mapping = CAMELOT_MINOR_PC if mode.startswith("min") else CAMELOT_MAJOR_PC
    for number, mapped_pc in mapping.items():
        if mapped_pc == pc:
            return f"{number}{'A' if mode.startswith('min') else 'B'}"
    return None


def format_time(seconds: Optional[float], precision: int = 1) -> str:
    """Format seconds as mm:ss.d (or hh:mm:ss.d when needed)."""
    if seconds is None or seconds < 0:
        return "--:--"
    total_tenths = int(round(seconds * (10 ** precision)))
    unit = 10 ** precision
    frac = total_tenths % unit
    total_sec = total_tenths // unit
    sec = total_sec % 60
    minutes = (total_sec // 60) % 60
    hours = total_sec // 3600
    tail = f".{frac:0{precision}d}" if precision else ""
    if hours:
        return f"{hours}:{minutes:02d}:{sec:02d}{tail}"
    return f"{minutes:02d}:{sec:02d}{tail}"


def format_bars(seconds: Optional[float], bpm: Optional[float], beats_per_bar: int = 4) -> str:
    """Format a duration as bars.beats, e.g. '12.3' or '12.3 bars'."""
    if seconds is None or not bpm or bpm <= 0:
        return "--.--"
    beats = seconds * bpm / 60.0
    total_bars = int(beats // beats_per_bar)
    beat_in_bar = beats - total_bars * beats_per_bar
    return f"{total_bars}.{int(beat_in_bar) + 1}"


def bar_count(seconds: Optional[float], bpm: Optional[float], beats_per_bar: int = 4) -> Optional[float]:
    if seconds is None or not bpm or bpm <= 0:
        return None
    return seconds * bpm / 60.0 / beats_per_bar


@dataclass
class Sample:
    """A single audio file and its cached analysis / user metadata."""

    path: str
    folder: str
    filename: str
    size: int
    mtime: float
    id: Optional[int] = None
    duration: Optional[float] = None
    sample_rate: Optional[int] = None
    channels: Optional[int] = None
    bpm: Optional[float] = None
    bpm_confidence: Optional[float] = None
    musical_key: Optional[str] = None
    camelot: Optional[str] = None
    key_confidence: Optional[float] = None
    beats_per_bar: int = 4
    bar_offset: float = 0.0
    beat_times: list[float] = field(default_factory=list)
    waveform_peaks: Optional[bytes] = None
    tags: list[str] = field(default_factory=list)
    notes: str = ""
    status: str = "pending"  # pending | analyzed | one_shot | error
    error: Optional[str] = None
    analyzed_at: Optional[float] = None
    analysis_version: int = ANALYSIS_VERSION
    manual_bpm: Optional[float] = None
    manual_key: Optional[str] = None
    manual_beats_per_bar: Optional[int] = None
    manual_bar_offset: Optional[float] = None

    @property
    def effective_bpm(self) -> Optional[float]:
        return self.manual_bpm if self.manual_bpm is not None else self.bpm

    @property
    def effective_key(self) -> Optional[str]:
        return self.manual_key if self.manual_key else self.musical_key

    @property
    def effective_camelot(self) -> Optional[str]:
        return key_to_camelot(self.effective_key)

    @property
    def effective_beats_per_bar(self) -> int:
        return self.manual_beats_per_bar or self.beats_per_bar or 4

    @property
    def effective_bar_offset(self) -> float:
        return self.manual_bar_offset if self.manual_bar_offset is not None else self.bar_offset

    @property
    def bpm_label(self) -> str:
        if not self.effective_bpm:
            return "--"
        return f"{self.effective_bpm:.1f}"

    @property
    def key_label(self) -> str:
        return self.effective_key or "--"

    @property
    def camelot_label(self) -> str:
        return self.effective_camelot or "--"

    @property
    def bars_label(self) -> str:
        return format_bars(self.duration, self.effective_bpm, self.effective_beats_per_bar)

    @property
    def time_label(self) -> str:
        return format_time(self.duration)

    @property
    def bars_value(self) -> Optional[float]:
        return bar_count(self.duration, self.effective_bpm, self.effective_beats_per_bar)

    @property
    def confidence(self) -> Optional[float]:
        values = [v for v in (self.bpm_confidence, self.key_confidence) if v is not None]
        return min(values) if values else None

    @property
    def confidence_label(self) -> str:
        c = self.confidence
        if c is None:
            return "--"
        if c >= 0.7:
            return "high"
        if c >= 0.4:
            return "med"
        return "low"

    @property
    def tags_label(self) -> str:
        return ", ".join(self.tags)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.filename,
            "folder": self.folder,
            "path": self.path,
            "bpm": self.effective_bpm,
            "key": self.effective_key,
            "camelot": self.effective_camelot,
            "bars": self.bars_label,
            "time": self.time_label,
            "duration_s": self.duration,
            "tags": "; ".join(self.tags),
            "status": self.status,
        }

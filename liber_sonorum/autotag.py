"""Automatic tags derived from sample filenames (drum abbreviations, categories, etc.)."""

from __future__ import annotations

import re
from pathlib import Path

# Multi-token phrases are checked before single tokens so "Open HH" becomes
# "Open High Hat" instead of "High Hat".
PHRASES: dict[tuple[str, ...], str] = {
    ("open", "hh"): "Open High Hat",
    ("hh", "open"): "Open High Hat",
    ("open", "hat"): "Open High Hat",
    ("hat", "open"): "Open High Hat",
    ("open", "hi", "hat"): "Open High Hat",
    ("open", "high", "hat"): "Open High Hat",
    ("ohh",): "Open High Hat",
    ("cl", "hh"): "Closed High Hat",
    ("hh", "cl"): "Closed High Hat",
    ("closed", "hh"): "Closed High Hat",
    ("hh", "closed"): "Closed High Hat",
    ("closed", "hat"): "Closed High Hat",
    ("hat", "closed"): "Closed High Hat",
    ("closed", "hi", "hat"): "Closed High Hat",
    ("chh",): "Closed High Hat",
    ("hi", "hat"): "High Hat",
    ("high", "hat"): "High Hat",
    ("bass", "drum"): "Bass Drum",
    ("bass", "kick"): "Bass Drum",
    ("rim", "shot"): "Rimshot",
    ("floor", "tom"): "Floor Tom",
    ("low", "tom"): "Low Tom",
    ("mid", "tom"): "Mid Tom",
    ("high", "tom"): "High Tom",
    ("one", "shot"): "One-shot",
    ("sub", "bass"): "Sub Bass",
}

# Single-token aliases (case-insensitive, trailing/leading digits stripped).
TOKEN_TAGS: dict[str, str] = {
    # Drums & percussion
    "bd": "Bass Drum",
    "bdk": "Bass Drum",
    "kick": "Bass Drum",
    "kck": "Bass Drum",
    "sd": "Snare",
    "snr": "Snare",
    "snare": "Snare",
    "hh": "High Hat",
    "hat": "High Hat",
    "oh": "Open High Hat",
    "ch": "Closed High Hat",
    "clhat": "Closed High Hat",
    "openhat": "Open High Hat",
    "cp": "Clap",
    "clap": "Clap",
    "cr": "Crash",
    "crash": "Crash",
    "rd": "Ride",
    "ride": "Ride",
    "rs": "Rimshot",
    "rim": "Rimshot",
    "rimshot": "Rimshot",
    "lt": "Low Tom",
    "mt": "Mid Tom",
    "ht": "High Tom",
    "ft": "Floor Tom",
    "tom": "Tom",
    "sh": "Shaker",
    "shaker": "Shaker",
    "cb": "Cowbell",
    "cowbell": "Cowbell",
    "tb": "Tambourine",
    "tamb": "Tambourine",
    "tambourine": "Tambourine",
    "cl": "Clave",
    "clave": "Clave",
    "pc": "Percussion",
    "perc": "Percussion",
    "percussion": "Percussion",
    "cy": "Cymbal",
    "cymbal": "Cymbal",
    "sn": "Snap",
    "snap": "Snap",
    "wb": "Woodblock",
    "woodblock": "Woodblock",
    "bongo": "Bongo",
    "conga": "Conga",
    # Categories & instruments
    "loop": "Loop",
    "os": "One-shot",
    "oneshot": "One-shot",
    "one_shot": "One-shot",
    "fx": "FX",
    "sfx": "FX",
    "riser": "Riser",
    "impact": "Impact",
    "sweep": "Sweep",
    "sub": "Sub Bass",
    "subbass": "Sub Bass",
    "bass": "Bass",
    "syn": "Synth",
    "synth": "Synth",
    "pad": "Pad",
    "lead": "Lead",
    "chord": "Chord",
    "chords": "Chord",
    "pluck": "Pluck",
    "arp": "Arp",
    "vox": "Vocal",
    "voc": "Vocal",
    "vocal": "Vocal",
    "gtr": "Guitar",
    "guitar": "Guitar",
    "keys": "Keys",
    "kbd": "Keys",
    "piano": "Piano",
    "str": "Strings",
    "strings": "Strings",
    "brass": "Brass",
    "horn": "Brass",
    "808": "808",
    "909": "909",
    "707": "707",
    "303": "303",
}

_MAX_PHRASE = max(len(p) for p in PHRASES)


def _tokens(filename: str) -> list[str]:
    stem = Path(filename).stem
    # Split camelCase boundaries (e.g. openHat -> open_Hat)
    stem = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", stem)
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", stem.lower()) if p]
    # Normalized tokens with numeric suffixes/prefixes removed for phrase matching
    return [re.sub(r"^\d+|\d+$", "", p) or p for p in parts]


def auto_tags_for_filename(filename: str) -> list[str]:
    """Return canonical tags recognized in a sample filename."""
    tokens = _tokens(filename)
    tags: list[str] = []

    def add(tag: str) -> None:
        if tag not in tags:
            tags.append(tag)

    # Phrases first (longest matching window)
    for length in range(_MAX_PHRASE, 1, -1):
        for i in range(len(tokens) - length + 1):
            phrase = tuple(tokens[i:i + length])
            if phrase in PHRASES:
                add(PHRASES[phrase])

    # Single tokens, including raw segments so "808" / "909" still match
    stem = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", Path(filename).stem)
    for raw in re.split(r"[^A-Za-z0-9]+", stem.lower()):
        if not raw:
            continue
        tag = TOKEN_TAGS.get(raw) or TOKEN_TAGS.get(re.sub(r"^\d+|\d+$", "", raw))
        if tag:
            add(tag)

    # Avoid redundant generic tags when a more specific one is present
    specific_hats = {"Open High Hat", "Closed High Hat"}
    if specific_hats & set(tags):
        tags = [t for t in tags if t != "High Hat"]
    specific_toms = {"Floor Tom", "Low Tom", "Mid Tom", "High Tom"}
    if specific_toms & set(tags):
        tags = [t for t in tags if t != "Tom"]
    if "Sub Bass" in tags:
        tags = [t for t in tags if t != "Bass"]
    return tags


def merge_tags(existing: list[str], filename: str) -> list[str]:
    """Merge auto-detected tags into user tags without removing existing ones."""
    result = list(existing)
    for tag in auto_tags_for_filename(filename):
        if tag.lower() not in {t.lower() for t in result}:
            result.append(tag)
    return result

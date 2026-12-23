"""Folder scanning and file discovery."""

from __future__ import annotations

import os
from pathlib import Path

from .db import Database

AUDIO_EXTENSIONS = {
    ".wav", ".wave", ".aif", ".aiff", ".aifc", ".flac", ".ogg", ".oga",
    ".opus", ".mp3", ".m4a", ".mp4", ".aac", ".wma", ".wv", ".caf",
}


def is_audio_file(path: str | os.PathLike) -> bool:
    return Path(path).suffix.lower() in AUDIO_EXTENSIONS


def scan_folders(db: Database, folders: list[str] | None = None) -> tuple[list[int], int]:
    """Sync DB with files on disk. Returns (new_or_changed_ids, removed_count)."""
    roots = folders if folders is not None else db.folders()
    found: dict[str, tuple[int, float]] = {}
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                if name.startswith("."):
                    continue
                path = os.path.abspath(os.path.join(dirpath, name))
                if not is_audio_file(path):
                    continue
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                found[path] = (stat.st_size, stat.st_mtime)

    changed_ids: list[int] = []
    for path, (size, mtime) in found.items():
        sample_id = db.upsert_file(path, size, mtime)
        if sample_id is not None:
            changed_ids.append(sample_id)
    removed = db.delete_missing(set(found.keys()))
    return changed_ids, removed

"""SQLite persistence for the sample catalog."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, Optional

from platformdirs import user_data_dir

from .autotag import auto_tags_for_filename, merge_tags
from .models import ANALYSIS_VERSION, Sample

SCHEMA = """
CREATE TABLE IF NOT EXISTS folders (
    path TEXT PRIMARY KEY,
    added_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE NOT NULL,
    folder TEXT NOT NULL,
    filename TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    duration REAL,
    sample_rate INTEGER,
    channels INTEGER,
    bpm REAL,
    bpm_confidence REAL,
    musical_key TEXT,
    camelot TEXT,
    key_confidence REAL,
    beats_per_bar INTEGER NOT NULL DEFAULT 4,
    bar_offset REAL NOT NULL DEFAULT 0.0,
    beat_times TEXT,
    waveform_peaks BLOB,
    tags TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT,
    analyzed_at REAL,
    analysis_version INTEGER NOT NULL DEFAULT 0,
    manual_bpm REAL,
    manual_key TEXT,
    manual_beats_per_bar INTEGER,
    manual_bar_offset REAL
);

CREATE INDEX IF NOT EXISTS idx_samples_folder ON samples(folder);
CREATE INDEX IF NOT EXISTS idx_samples_status ON samples(status);
CREATE INDEX IF NOT EXISTS idx_samples_bpm ON samples(bpm);
CREATE INDEX IF NOT EXISTS idx_samples_key ON samples(musical_key);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    parent_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS project_items (
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sample_id INTEGER NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (project_id, sample_id)
);

CREATE INDEX IF NOT EXISTS idx_project_items_sample ON project_items(sample_id);
CREATE INDEX IF NOT EXISTS idx_projects_parent ON projects(parent_id);
"""


def default_db_path() -> Path:
    return Path(user_data_dir("Liber Sonorum", appauthor=False)) / "library.db"


class Database:
    """Thread-safe-ish SQLite store; opens a short-lived connection per operation."""

    def __init__(self, path: Optional[os.PathLike | str] = None):
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---- folders -------------------------------------------------------

    def add_folder(self, path: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO folders (path, added_at) VALUES (?, ?)",
                (os.path.abspath(path), time.time()),
            )

    def remove_folder(self, path: str) -> None:
        path = os.path.abspath(path)
        with self.connect() as conn:
            conn.execute("DELETE FROM folders WHERE path = ?", (path,))
            rows = conn.execute(
                "SELECT id FROM samples WHERE path = ? OR path LIKE ?",
                (path, path.rstrip(os.sep) + os.sep + "%"),
            ).fetchall()
            ids = [r["id"] for r in rows]
            if ids:
                conn.executemany(
                    "DELETE FROM project_items WHERE sample_id = ?", [(i,) for i in ids]
                )
            conn.execute(
                "DELETE FROM samples WHERE path = ? OR path LIKE ?",
                (path, path.rstrip(os.sep) + os.sep + "%"),
            )

    def folders(self) -> list[str]:
        with self.connect() as conn:
            return [row["path"] for row in conn.execute("SELECT path FROM folders ORDER BY path")]

    # ---- projects ------------------------------------------------------

    def create_project(self, name: str, parent_id: Optional[int] = None) -> Optional[int]:
        """Create a project (or sub-project); returns its id, or None for an empty name."""
        name = name.strip()
        if not name:
            return None
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id FROM projects WHERE name = ? AND parent_id IS ?",
                (name, parent_id),
            ).fetchone()
            if existing:
                return int(existing["id"])
            cur = conn.execute(
                "INSERT INTO projects (name, parent_id, created_at) VALUES (?, ?, ?)",
                (name, parent_id, time.time()),
            )
            return int(cur.lastrowid)

    def projects(self) -> list[tuple[int, str, Optional[int]]]:
        with self.connect() as conn:
            return [
                (int(r["id"]), str(r["name"]), r["parent_id"])
                for r in conn.execute("SELECT id, name, parent_id FROM projects ORDER BY name COLLATE NOCASE")
            ]

    def project_items(self) -> dict[int, list[int]]:
        """Return {project_id: [sample_id, ...]} in insertion order."""
        result: dict[int, list[int]] = {}
        with self.connect() as conn:
            for r in conn.execute(
                "SELECT project_id, sample_id FROM project_items ORDER BY position, sample_id"
            ):
                result.setdefault(int(r["project_id"]), []).append(int(r["sample_id"]))
        return result

    def rename_project(self, project_id: int, name: str) -> bool:
        name = name.strip()
        if not name:
            return False
        with self.connect() as conn:
            row = conn.execute("SELECT parent_id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                return False
            clash = conn.execute(
                "SELECT id FROM projects WHERE name = ? AND parent_id IS ? AND id != ?",
                (name, row["parent_id"], project_id),
            ).fetchone()
            if clash:
                return False
            conn.execute("UPDATE projects SET name = ? WHERE id = ?", (name, project_id))
            return True

    def delete_project(self, project_id: int) -> None:
        with self.connect() as conn:
            ids = [project_id]
            stack = [project_id]
            while stack:
                current = stack.pop()
                for r in conn.execute("SELECT id FROM projects WHERE parent_id = ?", (current,)):
                    ids.append(int(r["id"]))
                    stack.append(int(r["id"]))
            placeholders = ",".join("?" for _ in ids)
            conn.execute(
                f"DELETE FROM project_items WHERE project_id IN ({placeholders})", ids
            )
            conn.execute(f"DELETE FROM projects WHERE id IN ({placeholders})", ids)

    def add_to_project(self, project_id: int, sample_ids: Iterable[int]) -> int:
        ids = list(dict.fromkeys(sample_ids))
        if not ids:
            return 0
        changed = 0
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(position), -1) FROM project_items WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            position = int(row[0]) + 1
            for sid in ids:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO project_items (project_id, sample_id, position) "
                    "SELECT ?, ?, ? WHERE EXISTS (SELECT 1 FROM samples WHERE id = ?)",
                    (project_id, sid, position, sid),
                )
                if cur.rowcount:
                    changed += 1
                    position += 1
        return changed

    def remove_from_project(self, project_id: int, sample_ids: Iterable[int]) -> int:
        ids = list(sample_ids)
        if not ids:
            return 0
        placeholders = ",".join("?" for _ in ids)
        with self.connect() as conn:
            cur = conn.execute(
                f"DELETE FROM project_items WHERE project_id = ? AND sample_id IN ({placeholders})",
                (project_id, *ids),
            )
            return cur.rowcount

    def project_descendants(self, project_id: int) -> list[int]:
        """Return the project id and all nested sub-project ids."""
        with self.connect() as conn:
            ids = [project_id]
            stack = [project_id]
            while stack:
                current = stack.pop()
                for r in conn.execute("SELECT id FROM projects WHERE parent_id = ?", (current,)):
                    ids.append(int(r["id"]))
                    stack.append(int(r["id"]))
            return ids

    # ---- samples -------------------------------------------------------

    @staticmethod
    def _row_to_sample(row: sqlite3.Row) -> Sample:
        data = dict(row)
        for json_field in ("tags", "beat_times"):
            value = data.get(json_field)
            if isinstance(value, str):
                try:
                    data[json_field] = json.loads(value)
                except json.JSONDecodeError:
                    data[json_field] = []
        if data.get("waveform_peaks") is not None:
            data["waveform_peaks"] = bytes(data["waveform_peaks"])
        valid = {f.name for f in Sample.__dataclass_fields__.values()}
        return Sample(**{k: v for k, v in data.items() if k in valid})

    def get(self, sample_id: int) -> Optional[Sample]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM samples WHERE id = ?", (sample_id,)).fetchone()
            return self._row_to_sample(row) if row else None

    def get_by_path(self, path: str) -> Optional[Sample]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM samples WHERE path = ?", (path,)).fetchone()
            return self._row_to_sample(row) if row else None

    def all_samples(self) -> list[Sample]:
        with self.connect() as conn:
            return [self._row_to_sample(r) for r in conn.execute("SELECT * FROM samples ORDER BY folder, filename")]

    def pending_ids(self) -> list[int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id FROM samples WHERE status = 'pending' OR analysis_version < ? ORDER BY id",
                (ANALYSIS_VERSION,),
            )
            return [r["id"] for r in rows]

    def upsert_file(self, path: str, size: int, mtime: float) -> Optional[int]:
        """Insert or update a file record. Returns its id, or None if unchanged."""
        folder = os.path.dirname(os.path.abspath(path))
        filename = os.path.basename(path)
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, size, mtime, analysis_version, status FROM samples WHERE path = ?",
                (path,),
            ).fetchone()
            if row:
                if row["size"] == size and abs(row["mtime"] - mtime) < 0.01:
                    return None
                conn.execute(
                    "UPDATE samples SET size = ?, mtime = ?, status = 'pending', "
                    "analysis_version = 0, error = NULL WHERE id = ?",
                    (size, mtime, row["id"]),
                )
                return row["id"]
            tags = auto_tags_for_filename(filename)
            cur = conn.execute(
                "INSERT INTO samples (path, folder, filename, size, mtime, tags, status) "
                "VALUES (?, ?, ?, ?, ?, ?, 'pending')",
                (path, folder, filename, size, mtime, json.dumps(tags)),
            )
            return int(cur.lastrowid)

    def delete_missing(self, existing_paths: set[str]) -> int:
        with self.connect() as conn:
            rows = conn.execute("SELECT id, path FROM samples").fetchall()
            missing = [r["id"] for r in rows if r["path"] not in existing_paths]
            if missing:
                conn.executemany(
                    "DELETE FROM project_items WHERE sample_id = ?", [(i,) for i in missing]
                )
                conn.executemany("DELETE FROM samples WHERE id = ?", [(i,) for i in missing])
            return len(missing)

    def save_analysis(self, sample_id: int, result: dict) -> None:
        fields = [
            "duration", "sample_rate", "channels", "bpm", "bpm_confidence",
            "musical_key", "camelot", "key_confidence", "beats_per_bar", "bar_offset",
            "waveform_peaks", "status", "error", "analyzed_at", "analysis_version",
        ]
        values = [result.get(f) for f in fields]
        if result.get("beat_times") is not None:
            values.append(json.dumps(result["beat_times"]))
            fields.append("beat_times")
        assignments = ", ".join(f"{f} = ?" for f in fields)
        with self.connect() as conn:
            conn.execute(f"UPDATE samples SET {assignments} WHERE id = ?", (*values, sample_id))

    def update_fields(self, sample_id: int, **fields) -> None:
        if not fields:
            return
        if "tags" in fields and isinstance(fields["tags"], list):
            fields["tags"] = json.dumps(fields["tags"])
        if "beat_times" in fields and isinstance(fields["beat_times"], list):
            fields["beat_times"] = json.dumps(fields["beat_times"])
        assignments = ", ".join(f"{f} = ?" for f in fields)
        with self.connect() as conn:
            conn.execute(f"UPDATE samples SET {assignments} WHERE id = ?", (*fields.values(), sample_id))

    def auto_tag_all(self) -> int:
        """Add filename-derived tags to existing samples; returns number updated."""
        changed = 0
        with self.connect() as conn:
            for row in conn.execute("SELECT id, filename, tags FROM samples"):
                try:
                    existing = json.loads(row["tags"] or "[]")
                except json.JSONDecodeError:
                    existing = []
                merged = merge_tags(existing, row["filename"])
                if merged != existing:
                    conn.execute(
                        "UPDATE samples SET tags = ? WHERE id = ?",
                        (json.dumps(merged), row["id"]),
                    )
                    changed += 1
        return changed

    def tag_counts(self) -> dict[str, int]:
        """Return {tag: number of samples} across the library."""
        counts: dict[str, int] = {}
        with self.connect() as conn:
            for row in conn.execute("SELECT tags FROM samples"):
                try:
                    tags = json.loads(row["tags"] or "[]")
                except json.JSONDecodeError:
                    continue
                for tag in dict.fromkeys(tags if isinstance(tags, list) else []):
                    if isinstance(tag, str) and tag:
                        counts[tag] = counts.get(tag, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0].lower()))

    def all_tags(self) -> list[str]:
        return list(self.tag_counts())

    def query(
        self,
        search: str = "",
        folder: Optional[str] = None,
        bpm_min: Optional[float] = None,
        bpm_max: Optional[float] = None,
        key: Optional[str] = None,
        camelot: Optional[str] = None,
        tags: Iterable[str] = (),
        status: Optional[str] = None,
        project: Optional[int] = None,
        sort_by: str = "filename",
        sort_desc: bool = False,
    ) -> list[Sample]:
        samples = self.all_samples()
        search_l = search.strip().lower()
        wanted_tags = {t.lower() for t in tags}
        result = []
        for s in samples:
            if search_l:
                haystack = " ".join([s.filename, s.folder, s.tags_label, s.effective_key or "", s.notes]).lower()
                if search_l not in haystack:
                    continue
            if folder and not (s.folder == folder or s.folder.startswith(folder.rstrip(os.sep) + os.sep)):
                continue
            bpm = s.effective_bpm
            if bpm_min is not None and (bpm is None or bpm < bpm_min):
                continue
            if bpm_max is not None and (bpm is None or bpm > bpm_max):
                continue
            if key and s.effective_key != key:
                continue
            if camelot and s.effective_camelot != camelot:
                continue
            if wanted_tags and not wanted_tags.issubset({t.lower() for t in s.tags}):
                continue
            if status and s.status != status:
                continue
            result.append(s)

        if project is not None:
            ids = self.project_descendants(project)
            placeholders = ",".join("?" for _ in ids)
            with self.connect() as conn:
                allowed = {
                    int(r["sample_id"])
                    for r in conn.execute(
                        f"SELECT sample_id FROM project_items WHERE project_id IN ({placeholders})",
                        ids,
                    )
                }
            result = [s for s in result if s.id in allowed]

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
        key_fn = columns.get(sort_by, columns["filename"])
        result.sort(key=key_fn, reverse=sort_desc)
        return result

# AGENTS.md — Liber Sonorum

## Setup

- Python 3.9+, managed in `.venv`:
  ```bash
  python3 -m venv .venv
  .venv/bin/python -m pip install -e ".[dev]"
  ```
- macOS with Apple's system Python: run `chflags -R nohidden .venv` once after creating the venv, otherwise Qt cannot see its platform plugins (they get `UF_HIDDEN`).
- Linux: `sudo apt-get install libportaudio2` for playback.
- No system ffmpeg required (`imageio-ffmpeg` bundles one).

## Commands

- Run: `.venv/bin/liber-sonorum [folder ...]` (or `.venv/bin/python -m liber_sonorum`)
- Test: `.venv/bin/python -m pytest -q`
- Single test: `.venv/bin/python -m pytest tests/test_analyzer.py -q`
- Rebuild icons: `.venv/bin/python scripts/build_icon.py` (uses cairosvg if libcairo is present, else PySide6 QtSvg; macOS `.icns` via `iconutil`)
- Install (editable): `.venv/bin/python -m pip install -e .`

## Architecture

- `liber_sonorum/__main__.py` — CLI entrypoint, QApplication setup, stylesheet
- `liber_sonorum/autotag.py` — filename token/phrase alias table → canonical tags (`BD`, `HH`, `OH`, etc.) and `merge_tags`
- `liber_sonorum/models.py` — `Sample` dataclass, Camelot mapping, bars/time formatters, `ANALYSIS_VERSION`
- `liber_sonorum/db.py` — SQLite WAL catalog (`folders`, `samples`, `projects`, `project_items`), query/filter/sort (including project-subtree filtering), manual override fields
- `liber_sonorum/scanner.py` — folder walk + `is_audio_file`, change detection by size/mtime
- `liber_sonorum/analyzer.py` — decoding (soundfile → ffmpeg fallback), HPSS/onset BPM + autocorrelation refinement, downbeat phase, CQT/Krumhansl key, waveform peaks, `grid_times()`
- `liber_sonorum/audio.py` — PortAudio `PlaybackEngine` with seek/loop/volume and playhead tracking
- `liber_sonorum/ui/main_window.py` — `MainWindow`, `SampleTableModel`, `AnalysisWorker` (single background QThread), `CollapsibleSection`, `ProjectTree` (accepts sample drags), `AboutDialog`
- `liber_sonorum/ui/waveform.py` — custom painted waveform with analytical beat/bar grid, ruler, loop, playhead, zoom/pan
- `liber_sonorum/ui/detail.py` — `DetailPanel` and `DetailDialog` (on-demand metadata / grid override editor)
- `liber_sonorum/theme.py` — palette, stylesheet, icon lookup
- `assets/` — source `icon.svg`, generated PNG/ICO/ICNS; `liber_sonorum/assets/` holds packaged PNGs

## Gotchas

- `librosa` is imported lazily inside `analyzer.py` so GUI startup stays fast; analysis runs in one serial `AnalysisWorker` thread to avoid numba thread contention and SQLite lock contention.
- SQLite connections are opened per operation with WAL + `busy_timeout`, so worker and UI threads can access the DB concurrently.
- Grid lines are computed analytically from effective BPM / beats-per-bar / bar-offset (`analyzer.grid_times`), not stored beat frames, so manual overrides redraw instantly.
- Manual overrides (`manual_*` columns) survive re-analysis; `status='pending'` or `analysis_version < ANALYSIS_VERSION` marks a sample for analysis.
- Filename auto-tags are assigned on row insert in `Database.upsert_file` and never overwrite existing tags; `Database.auto_tag_all()` merges them into older records.
- Clearing a `QTreeWidget` deletes its `QTreeWidgetItem` wrappers: never hold item references across a rebuild of the folders, tags or projects trees (re-fetch after refreshing).
- Qt test / headless runs need `QT_QPA_PLATFORM=offscreen` (set automatically in `tests/test_ui.py`). On macOS with Apple's Python, Qt plugin discovery also needs the `chflags -R nohidden .venv` fix above.
- License is CC BY-NC-SA 4.0; keep `LICENSE` and `THIRD_PARTY_NOTICES.md` accurate when adding dependencies.

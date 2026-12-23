<p align="center">
  <img src="assets/icons/icon-256.png" alt="Liber Sonorum" width="160" height="160">
</p>

<h1 align="center">Liber Sonorum</h1>

<p align="center"><em>ex nihilo</em> — "Book of Sounds, out of nothing."</p>

A cross-platform (macOS / Linux) desktop manager for audio sample libraries. It indexes folders of samples, detects **BPM**, **musical key** (plus Camelot code), **bars** and **time**, and displays a zoomable **waveform with a beat/bar grid** for auditioning and editing.

Licensed under **CC BY-NC-SA 4.0** — free for non-commercial use, with attribution and share-alike.

## Features

- **Automatic analysis** in a background thread: BPM, beat/bar grid, key + Camelot code, bar count, duration, waveform peaks, and confidence scores
- **Waveform + beat/bar grid**: thin beat lines, numbered bar lines, time ruler, playhead, zoom/pan, loop region selection
- **Playback audition**: play/pause, seek, bar-based loop buttons, volume, keyboard transport
- **Library management**: hierarchical folder tree mirroring the on-disk subfolder structure (with subtree counts), search + folder/tag sidebar filters, folder indexing + filesystem watching, sortable table with resizable and reorderable columns, inline tags and notes, manual BPM/key/beats-per-bar/bar-offset overrides with instant grid recomputation
- **Collapsible sidebar**: Folders, Tags and Projects sections fold down to their headers to make room for the sample table
- **Projects**: organize samples into nested project trees; a checkbox marks the project you are working on, samples dragged into the Projects window go there, and clicking that project again filters the table to its samples (including sub-projects)
- **DAW drag-out**: drag one or more rows out of the table into music software (Ableton, Logic, Reaper, Bitwig, etc.) as file URLs; original files are never moved
- **Automatic filename tags**: expands common abbreviations on import — e.g. `BD` → Bass Drum, `HH` → High Hat, `OH` → Open High Hat, `CH` → Closed High Hat, `SD` → Snare, `CP` → Clap, plus 80+ drum/category aliases; user edits are never overwritten
- **Export** (File menu): CSV metadata export and "Copy Selected As…" (`BPM_Key_Filename.ext`) for DAW workflows
- **Drag and drop** audio files or folders onto the window to add them
- **Offline & local**: SQLite catalog in the platform data directory; source audio is never modified
- **Old-school CRT look**: phosphor green on near-black with a monospace UI

## Setup

Requires Python 3.9+. On Linux you also need PortAudio:

```bash
# macOS (Apple Python users: see troubleshooting below)
python3 -m venv .venv
.venv/bin/python -m pip install -e .

# Debian / Ubuntu
sudo apt-get install libportaudio2
python3 -m venv .venv
.venv/bin/python -m pip install -e .

# Run
.venv/bin/liber-sonorum
# or add folders immediately
.venv/bin/liber-sonorum ~/Samples ~/Loops
```

No system `ffmpeg` is needed: `imageio-ffmpeg` provides a bundled binary for MP3/M4A/AAC/etc.; WAV, AIFF, FLAC and OGG are decoded by `libsndfile`.

## Using the library

1. On first launch, choose **File → Add Folder…** (or drop folders onto the window). The catalog scans and analyzes files in the background.
2. Click a row to see its waveform and bar/beat grid at the bottom; double-click to audition.
3. Open **File → Edit** (`Ctrl+I`, or right-click a row) to edit **BPM**, **Key**, **Beats/bar**, **Bar 1 offset**, tags and notes. Press **Save** to apply the overrides; the grid redraws instantly without re-decoding. **Re-detect** re-runs analysis from the audio (manual overrides stay intact).
4. Filter by search text, tag, folder or project, or click any folder in the left tree to show that folder and its subfolders; right-click a folder to remove it from the library (files on disk are untouched). Click a section header (Folders, Tags, Projects) to collapse it — collapsed sections drop to the bottom — and drag headers to rearrange them.
5. Drag one or more rows from the table directly into your DAW (arrangement, clip slot, or browser). The drag supplies `text/uri-list` file URLs plus plain-text paths, so most DAWs import the actual audio file.
6. To build a project, right-click the Projects tree (or use the **Project** menu) to create a project or sub-project. Clicking a project puts a check next to it and makes it the drop target: any sample row dragged into the Projects window (or **Add to Project** from a row's context menu) lands there. Click the checked project again to filter the table to its samples (including nested sub-projects), and once more to clear every filter (project, folder, tag and search). Clicking a folder filters by that folder and clears the project filter.
7. New files are auto-tagged from their filenames (see `liber_sonorum/autotag.py` for the full alias table — add your own abbreviations there). Use **File → Auto-tag from filenames** to add missing tags to older or untagged files; existing custom tags are preserved. Library actions (Add Folder, Rescan, Auto-tag, Re-analyze All) and export live in the **File** menu; the top bar holds only the search field.

### Waveform controls

| Gesture | Action |
|---|---|
| Click / drag | Seek playhead |
| Mouse wheel | Zoom in / out around cursor |
| Shift + drag / middle drag | Pan |
| Right drag / Alt + drag | Select loop region |
| Double-click | Clear loop |

### Keyboard shortcuts

| Key | Action |
|---|---|
| `Space` | Play / pause |
| `←` / `→` | Previous / next beat |
| `Shift + ←` / `Shift + →` | Previous / next bar |
| `Ctrl/Cmd + F` | Focus search |
| `Ctrl/Cmd + O` | Add folder |
| `F5` | Rescan folders |

## How analysis works

- Audio is decoded to mono 22.05 kHz float32 for analysis; `librosa` HPSS + onset strength + autocorrelation (with parabolic interpolation) estimates tempo and beat positions, then low-frequency transient salience picks the downbeat phase for the bar grid.
- CQT chroma weighted by RMS is correlated against Krumhansl–Schmuckler major/minor profiles to determine key, mapped to Camelot notation.
- Confidence scores and a `one_shot` classification flag short or percussive samples where BPM/key are unreliable. Manual overrides always take precedence.
- Results are cached in SQLite keyed by path, size, mtime, and analysis version; changing a file automatically queues re-analysis.

## Development

```bash
.venv/bin/python -m pytest -q        # unit + UI smoke tests
.venv/bin/python scripts/build_icon.py  # rebuild PNG/ICO/ICNS from assets/icon.svg
```

Data directory: `~/Library/Application Support/Liber Sonorum/library.db` (macOS) or `~/.local/share/liber-sonorum/library.db` (Linux). Override for testing with `--db PATH`.

## Troubleshooting

- **macOS "Could not find the Qt platform plugin 'cocoa'"**: Apple's system Python marks files inside `.venv` with the BSD `hidden` flag, and Qt ignores hidden files when scanning plugins. Clear it with `chflags -R nohidden .venv` and restart.
- **Linux playback error / PortAudio**: install `libportaudio2` (Debian/Ubuntu) or `portaudio` (Fedora/Arch).
- **BPM/key looks wrong on a one-shot or percussive loop**: expected — use **File → Edit** manual overrides and Save.

## License

`Liber Sonorum` artwork and code are released under **CC BY-NC-SA 4.0** (see `LICENSE`). Third-party dependency attributions are in `THIRD_PARTY_NOTICES.md`.

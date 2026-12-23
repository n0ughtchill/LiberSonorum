"""Audio decoding, BPM / beat-grid, key, and waveform analysis.

librosa is imported lazily inside worker threads to keep GUI startup fast.
"""

from __future__ import annotations

import os
import subprocess
import time
from typing import Optional

import numpy as np
import soundfile as sf

from .models import ANALYSIS_VERSION, WAVEFORM_BUCKETS, key_to_camelot

ANALYSIS_SR = 22050

# Krumhansl-Schmuckler key profiles, pitch classes C..B
KS_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _librosa():
    import librosa
    return librosa


def decode_audio(
    path: str | os.PathLike,
    target_sr: Optional[int] = None,
    mono: bool = True,
) -> tuple[np.ndarray, int]:
    """Decode any supported file to float32.

    Returns (audio, sr) where audio is shape (N,) if mono else (channels, N).
    """
    path = os.fspath(path)
    data: Optional[np.ndarray] = None
    sr: Optional[int] = None

    try:
        raw, sr = sf.read(path, dtype="float32", always_2d=True)
        data = raw.T  # (channels, N)
    except (sf.LibsndfileError, RuntimeError, OSError):
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            cmd = [ffmpeg, "-v", "error", "-i", path]
            if target_sr:
                cmd += ["-ar", str(target_sr)]
            cmd += ["-f", "f32le", "-acodec", "pcm_f32le", "pipe:1"]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.decode(errors="replace").strip())
            pcm = np.frombuffer(proc.stdout, dtype="<f4")
            if not pcm.size:
                raise RuntimeError("no decoded audio data")
            # Figure out channel count via ffprobe-free fallback: soundfile metadata if possible
            channels = 1
            try:
                channels = sf.info(path).channels
            except Exception:
                pass
            data = pcm.reshape(-1, channels).T
            sr = target_sr or 44100
        except Exception as exc:
            raise RuntimeError(f"Cannot decode {os.path.basename(path)}: {exc}") from exc

    if mono and data.shape[0] > 1:
        data = data.mean(axis=0, keepdims=True)
    if target_sr and sr != target_sr:
        data = _librosa().resample(data, orig_sr=sr, target_sr=target_sr, axis=-1)
        sr = target_sr
    data = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    return (data[0] if mono else data), sr


def compute_waveform_peaks(y: np.ndarray, buckets: int = WAVEFORM_BUCKETS) -> np.ndarray:
    """Return float32 array of shape (buckets, 2) with min/max per bucket."""
    peaks = np.zeros((buckets, 2), dtype=np.float32)
    if y.size == 0:
        return peaks
    edges = np.linspace(0, y.size, buckets + 1).astype(int)
    for i in range(buckets):
        seg = y[edges[i]:edges[i + 1]]
        if seg.size:
            peaks[i, 0] = float(seg.min())
            peaks[i, 1] = float(seg.max())
    return peaks


def _refine_tempo(onset_env: np.ndarray, bpm: float, sr: int, hop: int) -> float:
    """Parabolic interpolation of the onset autocorrelation near the detected tempo."""
    env = onset_env.astype(np.float64)
    env -= env.mean()
    zero = float(np.dot(env, env))
    if zero <= 1e-12:
        return bpm
    expected = (60.0 / bpm) * sr / hop
    center = int(round(expected))
    candidates = {}
    for lag in range(max(2, center - 3), min(env.size - 2, center + 4)):
        candidates[lag] = float(np.dot(env[:-lag], env[lag:])) / zero
    if not candidates:
        return bpm
    best = max(candidates, key=candidates.get)
    if best - 1 in candidates and best + 1 in candidates:
        a, b, c = candidates[best - 1], candidates[best], candidates[best + 1]
        denom = a - 2 * b + c
        delta = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
        delta = float(np.clip(delta, -0.5, 0.5))
    else:
        delta = 0.0
    refined = (best + delta) * hop / sr
    if refined <= 0:
        return bpm
    refined_bpm = 60.0 / refined
    while refined_bpm < 60:
        refined_bpm *= 2
    while refined_bpm > 200:
        refined_bpm /= 2
    return refined_bpm


def _autocorr_peak(onset_env: np.ndarray, bpm: float, sr: int, hop: int) -> float:
    """Correlation strength of the onset envelope at the detected beat period."""
    env = onset_env.astype(np.float64)
    if env.size < 8 or np.std(env) < 1e-9:
        return 0.0
    env = env - env.mean()
    zero = float(np.dot(env, env))
    if zero <= 1e-12:
        return 0.0
    period_frames = (60.0 / bpm) * sr / hop
    lag = int(round(period_frames))
    if lag < 1 or lag >= env.size:
        return 0.0
    scores = []
    for offset in (-1, 0, 1):
        l = lag + offset
        if 1 <= l < env.size:
            scores.append(float(np.dot(env[:-l], env[l:])) / zero)
    return max(scores) if scores else 0.0


def _bass_flux(y: np.ndarray, sr: int, hop: int = 512) -> np.ndarray:
    """Low-frequency positive spectral flux, used to locate downbeats."""
    lib = _librosa()
    stft = np.abs(lib.stft(y, n_fft=2048, hop_length=hop))
    freqs = lib.fft_frequencies(sr=sr, n_fft=2048)
    bass = stft[freqs <= 250.0, :]
    if bass.size == 0:
        return np.zeros(stft.shape[1], dtype=np.float32)
    flux = np.maximum(0.0, np.diff(bass, axis=1, prepend=bass[:, :1])).sum(axis=0)
    return flux.astype(np.float32)


def detect_beats(
    y: np.ndarray, sr: int, beats_per_bar: int = 4
) -> tuple[Optional[float], list[float], float]:
    """Return (bpm, beat_times, confidence)."""
    lib = _librosa()
    duration = len(y) / sr
    if duration < 0.05 or np.sqrt(np.mean(y ** 2)) < 1e-5:
        return None, [], 0.0

    hop = 512
    y_perc = lib.effects.hpss(y)[1]
    source = y_perc if np.sqrt(np.mean(y_perc ** 2)) > 1e-5 else y
    onset_env = lib.onset.onset_strength(y=source, sr=sr, hop_length=hop)
    if onset_env.size < 4 or np.max(onset_env) <= 0:
        return None, [], 0.0

    tempo, beat_frames = lib.beat.beat_track(
        onset_envelope=onset_env, sr=sr, hop_length=hop, trim=False
    )
    bpm = float(np.atleast_1d(tempo)[0])
    if not np.isfinite(bpm) or bpm <= 0:
        return None, [], 0.0
    while bpm < 60:
        bpm *= 2
    while bpm > 200:
        bpm /= 2
    bpm = _refine_tempo(onset_env, bpm, sr, hop)

    beat_times = [float(t) for t in lib.frames_to_time(beat_frames, sr=sr, hop_length=hop)]
    beat_times = [t for t in beat_times if 0 <= t <= duration]
    if not beat_times:
        beat_times = [0.0]

    corr = _autocorr_peak(onset_env, bpm, sr, hop)
    length_factor = min(1.0, len(beat_times) / max(4, beats_per_bar))
    confidence = float(np.clip(corr * 1.35 * length_factor, 0.0, 1.0))

    # Choose downbeat phase using bass-heavy transient salience.
    bass = _bass_flux(y, sr, hop)
    salience = lib.util.normalize(onset_env) + 2.0 * lib.util.normalize(bass)
    best_phase, best_score = 0, -np.inf
    for phase in range(min(beats_per_bar, len(beat_times))):
        frames = lib.time_to_frames(beat_times[phase::beats_per_bar], sr=sr, hop_length=hop)
        frames = np.clip(frames, 0, salience.size - 1)
        score = float(np.sum(salience[frames]))
        if phase == 0:
            score += 0.15  # gentle prior: loops usually begin on the downbeat
        if score > best_score:
            best_score, best_phase = score, phase
    beat_times = beat_times[best_phase:]

    return bpm, beat_times, confidence


def detect_key(y: np.ndarray, sr: int) -> tuple[Optional[str], float]:
    """Return (key_name, confidence) using chroma + Krumhansl-Schmuckler profiles."""
    lib = _librosa()
    duration = len(y) / sr
    if duration < 0.2 or np.sqrt(np.mean(y ** 2)) < 1e-5:
        return None, 0.0

    y_harm = lib.effects.harmonic(y) if duration > 0.4 else y
    if np.sqrt(np.mean(y_harm ** 2)) < 1e-5:
        y_harm = y
    chroma = lib.feature.chroma_cqt(y=y_harm, sr=sr)
    rms = lib.feature.rms(y=y_harm, frame_length=2048, hop_length=512)[0]
    n = min(chroma.shape[1], rms.size)
    if n == 0:
        return None, 0.0
    weights = rms[:n].astype(np.float64) + 1e-6
    profile = (chroma[:, :n].astype(np.float64) * weights).sum(axis=1)
    if profile.std() < 1e-9:
        return None, 0.0
    profile = (profile - profile.mean()) / profile.std()

    scores: list[tuple[float, str]] = []
    for mode, ks in (("major", KS_MAJOR), ("minor", KS_MINOR)):
        ref = (ks - ks.mean()) / ks.std()
        for tonic in range(12):
            corr = float(np.corrcoef(profile, np.roll(ref, tonic))[0, 1])
            scores.append((corr, f"{NOTE_NAMES[tonic]} {mode}"))
    scores.sort(reverse=True)
    top, key_name = scores[0]
    second = scores[1][0]
    separation = max(0.0, top - second)
    confidence = float(np.clip(((top + 1.0) / 2.0) * (0.45 + min(1.0, separation * 3.0)), 0.0, 1.0))
    return key_name, confidence


def analyze_file(path: str | os.PathLike, beats_per_bar: int = 4) -> dict:
    """Analyze an audio file and return a dict of fields for the database."""
    y, sr = decode_audio(path, target_sr=ANALYSIS_SR, mono=True)
    duration = len(y) / sr
    peaks = compute_waveform_peaks(y)
    bpm, beat_times, beat_conf = detect_beats(y, sr, beats_per_bar)
    key, key_conf = detect_key(y, sr)

    bar_duration = (60.0 / bpm) * beats_per_bar if bpm else 0.0
    is_loop = (
        bpm is not None
        and beat_conf >= 0.30
        and len(beat_times) >= 2
        and duration >= bar_duration * 0.75
    )
    bar_offset = beat_times[0] if beat_times else 0.0
    return {
        "duration": duration,
        "sample_rate": sr,
        "channels": 1,
        "bpm": bpm,
        "bpm_confidence": beat_conf,
        "musical_key": key,
        "camelot": key_to_camelot(key),
        "key_confidence": key_conf,
        "beats_per_bar": beats_per_bar,
        "bar_offset": bar_offset,
        "beat_times": beat_times,
        "waveform_peaks": peaks.tobytes(),
        "status": "analyzed" if is_loop else "one_shot",
        "error": None,
        "analyzed_at": time.time(),
        "analysis_version": ANALYSIS_VERSION,
    }


def analyze_sample(sample, force: bool = False) -> dict:
    """Analyze a Sample record, respecting manual overrides. Returns result dict."""
    try:
        result = analyze_file(sample.path, beats_per_bar=sample.effective_beats_per_bar)
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc),
            "analyzed_at": time.time(),
            "analysis_version": ANALYSIS_VERSION,
        }
    if sample.manual_bpm is not None:
        result["bar_offset"] = sample.manual_bar_offset if sample.manual_bar_offset is not None else result["bar_offset"]
    return result


def grid_times(duration: float, bpm: float, beats_per_bar: int = 4, bar_offset: float = 0.0) -> tuple[list[float], list[float]]:
    """Compute analytical beat and bar line times for a given grid."""
    if not bpm or bpm <= 0:
        return [], []
    period = 60.0 / bpm
    start = bar_offset
    while start > 0:
        start -= period * beats_per_bar
    beats, bars = [], []
    t = start
    i = 0
    while t <= duration + 1e-6:
        beats.append(t)
        if i % beats_per_bar == 0:
            bars.append(t)
        t += period
        i += 1
    return beats, bars

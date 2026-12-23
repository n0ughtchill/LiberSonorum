import numpy as np
import soundfile as sf

from liber_sonorum.analyzer import analyze_file, compute_waveform_peaks, detect_key, grid_times
from liber_sonorum.models import WAVEFORM_BUCKETS


def make_loop(path, bpm=120.0, root_pc=0, mode="major", bars=4, sr=22050):
    """Synthesize a diatonic chord pad with a strong beat/downbeat pulse."""
    beat = 60.0 / bpm
    duration = beat * 4 * bars
    n = int(duration * sr)
    t = np.arange(n, dtype=np.float32) / sr
    sig = np.zeros(n, dtype=np.float32)

    intervals = [0, 4, 7] if mode == "major" else [0, 3, 7]
    for semi in intervals:
        f0 = 130.81 * 2 ** ((root_pc + semi) / 12.0)
        for harmonic in range(1, 7):
            amp = 0.28 / (harmonic ** 1.15)
            sig += amp * np.sin(2 * np.pi * f0 * harmonic * t + 0.3 * harmonic)

    # Gentle beat-synced pad pump
    pump = 0.65 + 0.35 * np.cos(2 * np.pi * t / beat)
    sig *= pump.astype(np.float32)

    rng = np.random.default_rng(42)
    for i in range(4 * bars):
        start = int(round(i * beat * sr))
        # Kick / low tom on each beat, accented on downbeats
        length = min(int(0.14 * sr), n - start)
        kt = np.arange(length) / sr
        freq = 55 + 75 * np.exp(-kt * 40)
        phase = 2 * np.pi * np.cumsum(freq) / sr
        accent = 1.0 if i % 4 == 0 else 0.55
        sig[start:start + length] += accent * 0.9 * np.exp(-kt * 28) * np.sin(phase)
        # Short broadband transient at the beat
        click_len = min(int(0.012 * sr), n - start)
        sig[start:start + click_len] += accent * 0.28 * rng.uniform(-1, 1, click_len)

    sig = sig / max(1e-6, np.max(np.abs(sig))) * 0.85
    sf.write(path, sig, sr, subtype="FLOAT")
    return duration


def test_detect_bpm_and_downbeat(tmp_path):
    path = tmp_path / "loop_120.wav"
    duration = make_loop(path, bpm=120.0)
    result = analyze_file(path)
    assert result["status"] == "analyzed"
    assert result["bpm"] is not None
    assert abs(result["bpm"] - 120.0) < 2.5, result["bpm"]
    assert result["bpm_confidence"] > 0.3
    assert result["bar_offset"] < 0.05
    assert abs(result["duration"] - duration) < 0.001
    assert len(result["waveform_peaks"]) == WAVEFORM_BUCKETS * 2 * 4
    assert result["musical_key"] == "C major", result["musical_key"]
    assert result["camelot"] == "8B"
    assert result["key_confidence"] > 0.5


def test_detect_minor_key(tmp_path):
    path = tmp_path / "aminor_128.wav"
    make_loop(path, bpm=128.0, root_pc=9, mode="minor", bars=3)
    result = analyze_file(path)
    assert abs(result["bpm"] - 128.0) < 3.0, result["bpm"]
    assert result["musical_key"] == "A minor", result["musical_key"]
    assert result["camelot"] == "8A"


def test_one_shot_is_flagged(tmp_path):
    path = tmp_path / "kick.wav"
    sr = 22050
    t = np.arange(int(0.08 * sr)) / sr
    sf.write(path, (0.7 * np.exp(-t * 35) * np.sin(2 * np.pi * 80 * t)).astype("float32"), sr)
    result = analyze_file(path)
    assert result["status"] == "one_shot"
    assert result["duration"] == 0.08


def test_waveform_peaks_and_grid():
    y = np.array([0.0, 0.5, -0.8, 0.2], dtype=np.float32)
    peaks = compute_waveform_peaks(y, buckets=2)
    assert peaks.shape == (2, 2)
    assert peaks[0, 1] == 0.5
    assert peaks[1, 0] == -0.8

    beats, bars = grid_times(8.0, 120.0, 4, 0.0)
    assert len(bars) == 5  # bars at 0, 2, 4, 6, 8
    assert bars[:3] == [0.0, 2.0, 4.0]
    assert len(beats) == 17

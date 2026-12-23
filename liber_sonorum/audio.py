"""Low-latency PCM playback with accurate playhead and loop support."""

from __future__ import annotations

import threading
from typing import Optional

import numpy as np

from .analyzer import decode_audio

PLAYBACK_SR = 44100


class PlaybackEngine:
    """Plays decoded float32 audio via PortAudio (sounddevice)."""

    def __init__(self):
        self._data: Optional[np.ndarray] = None  # (frames, channels)
        self._sr = PLAYBACK_SR
        self._pos = 0
        self._playing = False
        self._loop: Optional[tuple[float, float]] = None
        self._volume = 1.0
        self._stream = None
        self._lock = threading.Lock()
        self._path: Optional[str] = None

    @property
    def path(self) -> Optional[str]:
        return self._path

    @property
    def duration(self) -> float:
        return len(self._data) / self._sr if self._data is not None else 0.0

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def volume(self) -> float:
        return self._volume

    def load(self, path: str) -> None:
        self.pause()
        data, sr = decode_audio(path, target_sr=PLAYBACK_SR, mono=False)
        with self._lock:
            self._data = np.ascontiguousarray(data.T, dtype=np.float32)
            self._sr = sr
            self._pos = 0
            self._loop = None
            self._path = path

    def clear(self) -> None:
        self.pause()
        with self._lock:
            self._data = None
            self._pos = 0
            self._path = None
            self._loop = None

    def _ensure_stream(self) -> None:
        if self._stream is not None:
            return
        try:
            import sounddevice as sd
        except OSError as exc:
            raise RuntimeError(
                "PortAudio could not be loaded. Install it with `brew install portaudio` "
                "(macOS) or `sudo apt install libportaudio2` (Linux)."
            ) from exc
        channels = self._data.shape[1] if self._data is not None else 2
        self._stream = sd.OutputStream(
            samplerate=self._sr,
            channels=channels,
            dtype="float32",
            callback=self._callback,
            blocksize=1024,
        )
        self._stream.start()

    def _callback(self, outdata, frames, time_info, status) -> None:
        with self._lock:
            if not self._playing or self._data is None or self._data.size == 0:
                outdata.fill(0)
                return
            data = self._data
            total = len(data)
            channels = data.shape[1]
            start = self._pos
            loop = self._loop
            if loop is not None:
                ls = max(0, int(loop[0] * self._sr))
                le = min(total, int(loop[1] * self._sr))
                if le <= ls:
                    loop = None
                elif start < ls or start >= le:
                    start = ls

            if loop is not None and start + frames > le:
                first_len = max(0, le - start)
                second_len = frames - first_len
                first = data[start:le]
                second = data[ls:ls + second_len]
                seg = np.zeros((frames, channels), dtype=np.float32)
                seg[:first_len] = first
                seg[first_len:first_len + len(second)] = second
                self._pos = ls + second_len
            elif start + frames > total:
                chunk = data[start:total]
                seg = np.zeros((frames, channels), dtype=np.float32)
                if len(chunk):
                    seg[:len(chunk)] = chunk
                self._pos = total
                self._playing = False
            else:
                seg = data[start:start + frames]
                self._pos = start + frames

            if seg.shape != outdata.shape:
                outdata.fill(0)
                return
            np.multiply(seg, self._volume, out=outdata)

    def play(self) -> None:
        if self._data is None:
            return
        if self._playing:
            return
        with self._lock:
            if self._pos >= len(self._data):
                self._pos = 0
            self._playing = True
        self._ensure_stream()

    def pause(self) -> None:
        with self._lock:
            self._playing = False

    def stop(self) -> None:
        with self._lock:
            self._playing = False
            self._pos = 0

    def toggle(self) -> bool:
        if self._playing:
            self.pause()
        else:
            self.play()
        return self._playing

    def seek(self, seconds: float) -> None:
        with self._lock:
            if self._data is None:
                return
            self._pos = int(max(0.0, min(seconds, self.duration)) * self._sr)

    def current_time(self) -> float:
        with self._lock:
            return self._pos / self._sr if self._data is not None else 0.0

    def set_loop(self, start: Optional[float], end: Optional[float]) -> None:
        with self._lock:
            if start is None or end is None or end <= start:
                self._loop = None
            else:
                self._loop = (start, end)

    def loop_range(self) -> Optional[tuple[float, float]]:
        return self._loop

    def set_volume(self, volume: float) -> None:
        with self._lock:
            self._volume = float(max(0.0, min(1.0, volume)))

    def close(self) -> None:
        self.pause()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

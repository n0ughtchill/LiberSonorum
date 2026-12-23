"""Waveform display with beat/bar grid, time ruler, loop region and playhead."""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget, QToolTip

from ..analyzer import grid_times
from ..models import WAVEFORM_BUCKETS, format_time
from ..theme import (
    ACCENT, ACCENT_BRIGHT, ACCENT_DIM, BORDER, BEAT_LINE, INK, MUTED,
)

RULER_H = 22
BAR_LABEL_H = 18
MIN_ZOOM = 1.0
MAX_ZOOM = 64.0


class WaveformWidget(QWidget):
    """Paints cached peak data with an analytical beat/bar grid."""

    seek_requested = Signal(float)
    loop_changed = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("waveform")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        self.setMinimumHeight(150)
        self.setMouseTracking(True)
        self.setToolTip(
            "Click/drag to seek · wheel to zoom · middle-drag or Shift+drag to pan · "
            "right-drag or Alt+drag to set loop"
        )
        self._peaks: Optional[np.ndarray] = None
        self._duration = 0.0
        self._bpm: Optional[float] = None
        self._beats_per_bar = 4
        self._bar_offset = 0.0
        self._playhead = 0.0
        self._loop: Optional[tuple[float, float]] = None
        self._zoom = 1.0
        self._view_start = 0.0
        self._drag_mode: Optional[str] = None
        self._drag_origin: Optional[QPointF] = None
        self._drag_view_start = 0.0
        self._loop_anchor: Optional[float] = None

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(800, 210)

    # ---- setters -------------------------------------------------------

    def clear(self) -> None:
        self._peaks = None
        self._duration = 0.0
        self._playhead = 0.0
        self._loop = None
        self._zoom = 1.0
        self._view_start = 0.0
        self.update()

    def set_sample(self, sample) -> None:
        if sample is None or sample.duration is None or sample.duration <= 0:
            self.clear()
            if sample is not None:
                self._bpm = sample.effective_bpm
                self._beats_per_bar = sample.effective_beats_per_bar
                self._bar_offset = sample.effective_bar_offset
            return
        peaks = None
        if sample.waveform_peaks:
            values = np.frombuffer(sample.waveform_peaks, dtype="<f4")
            if values.size >= 2 and values.size % 2 == 0:
                peaks = values.reshape(-1, 2).astype(np.float32)
        self.set_waveform(
            peaks,
            sample.duration,
            sample.effective_bpm,
            sample.effective_beats_per_bar,
            sample.effective_bar_offset,
        )

    def set_waveform(
        self,
        peaks: Optional[np.ndarray],
        duration: float,
        bpm: Optional[float],
        beats_per_bar: int,
        bar_offset: float,
    ) -> None:
        self._peaks = peaks
        self._duration = duration
        self._bpm = bpm
        self._beats_per_bar = beats_per_bar
        self._bar_offset = bar_offset
        self._zoom = 1.0
        self._view_start = 0.0
        self._playhead = 0.0
        self._loop = None
        self.update()

    def set_grid(self, bpm: Optional[float], beats_per_bar: int, bar_offset: float) -> None:
        self._bpm = bpm
        self._beats_per_bar = beats_per_bar
        self._bar_offset = bar_offset
        self.update()

    def set_playhead(self, seconds: float) -> None:
        self._playhead = max(0.0, min(seconds, self._duration))
        self.update()

    def set_loop(self, loop: Optional[tuple[float, float]]) -> None:
        self._loop = loop
        self.update()

    # ---- coordinate helpers -------------------------------------------

    @property
    def _span(self) -> float:
        return self._duration / self._zoom if self._duration > 0 else 1.0

    @property
    def _view_end(self) -> float:
        return min(self._duration, self._view_start + self._span)

    def _wave_rect(self) -> QRectF:
        return QRectF(0, RULER_H, self.width(), max(1, self.height() - RULER_H - BAR_LABEL_H))

    def _x_to_time(self, x: float) -> float:
        rect = self._wave_rect()
        frac = (x - rect.left()) / max(1.0, rect.width())
        return self._view_start + frac * self._span

    def _time_to_x(self, t: float) -> float:
        rect = self._wave_rect()
        return rect.left() + (t - self._view_start) / self._span * rect.width()

    def _clamp_view(self) -> None:
        self._zoom = max(MIN_ZOOM, min(MAX_ZOOM, self._zoom))
        self._view_start = max(0.0, min(self._view_start, max(0.0, self._duration - self._span)))

    def _zoom_at(self, factor: float, anchor_x: float) -> None:
        anchor_t = self._x_to_time(anchor_x)
        self._zoom *= factor
        self._clamp_view()
        rect = self._wave_rect()
        frac = (anchor_x - rect.left()) / max(1.0, rect.width())
        self._view_start = anchor_t - frac * self._span
        self._clamp_view()
        self.update()

    # ---- interaction ---------------------------------------------------

    def wheelEvent(self, event):
        if self._duration <= 0:
            return
        factor = 0.85 if event.angleDelta().y() > 0 else 1.18
        self._zoom_at(factor, event.position().x())
        event.accept()

    def mousePressEvent(self, event):
        if self._duration <= 0:
            return
        pos = event.position()
        self._drag_origin = pos
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and event.modifiers() & Qt.ShiftModifier):
            self._drag_mode = "pan"
            self._drag_view_start = self._view_start
        elif event.button() == Qt.RightButton or (event.button() == Qt.LeftButton and event.modifiers() & Qt.AltModifier):
            self._drag_mode = "loop"
            self._loop_anchor = self._x_to_time(pos.x())
            self.set_loop((self._loop_anchor, self._loop_anchor))
        elif event.button() == Qt.LeftButton:
            self._drag_mode = "seek"
            t = self._x_to_time(pos.x())
            self.set_playhead(t)
            self.seek_requested.emit(t)
        event.accept()

    def mouseMoveEvent(self, event):
        pos = event.position()
        t = self._x_to_time(pos.x())
        global_pos = self.mapToGlobal(pos.toPoint()) + QPoint(12, 12)
        QToolTip.showText(global_pos, f"{format_time(t, 2)} · bar {self._bar_at(t)}", self)
        if self._drag_mode == "seek":
            self.set_playhead(t)
            self.seek_requested.emit(t)
        elif self._drag_mode == "pan" and self._drag_origin is not None:
            rect = self._wave_rect()
            delta_t = (pos.x() - self._drag_origin.x()) / max(1.0, rect.width()) * self._span
            self._view_start = self._drag_view_start - delta_t
            self._clamp_view()
            self.update()
        elif self._drag_mode == "loop" and self._loop_anchor is not None:
            self.set_loop((min(self._loop_anchor, t), max(self._loop_anchor, t)))
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._drag_mode == "loop" and self._loop:
            start, end = self._loop
            if end - start < 0.02:
                self.set_loop(None)
                self.set_playhead(start)
                self.seek_requested.emit(start)
            else:
                self.loop_changed.emit(start, end)
        self._drag_mode = None
        self._drag_origin = None
        self._loop_anchor = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.set_loop(None)
        self.loop_changed.emit(0.0, 0.0)
        event.accept()

    def _bar_at(self, t: float) -> str:
        if not self._bpm or self._bpm <= 0:
            return "--"
        period = 60.0 / self._bpm * self._beats_per_bar
        n = int(math.floor((t - self._bar_offset) / period)) + 1
        return str(max(1, n))

    # ---- painting ------------------------------------------------------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, False)
        rect = self.rect()
        painter.fillRect(rect, QColor(INK))
        painter.setPen(QColor(BORDER))
        painter.drawLine(0, RULER_H, rect.width(), RULER_H)
        painter.drawLine(0, rect.height() - BAR_LABEL_H, rect.width(), rect.height() - BAR_LABEL_H)

        if self._duration <= 0 or self._peaks is None or len(self._peaks) == 0:
            painter.setPen(QColor(MUTED))
            painter.setFont(QFont("Menlo", 11))
            painter.drawText(rect, Qt.AlignCenter, "Select a sample to view its waveform and beat grid")
            return

        wave = self._wave_rect()
        mid_y = wave.center().y()
        max_amp = max(1e-4, float(np.max(np.abs(self._peaks))))

        # Ruler ticks
        tick_step = self._nice_step(self._span / max(2, rect.width() / 90))
        painter.setFont(QFont("Menlo", 9))
        fm = QFontMetrics(painter.font())
        t0 = math.floor(self._view_start / tick_step) * tick_step
        t = t0
        while t <= self._view_end + tick_step:
            if t >= self._view_start - tick_step:
                x = self._time_to_x(t)
                painter.setPen(QColor(BORDER))
                painter.drawLine(int(x), RULER_H - 5, int(x), RULER_H)
                label = format_time(max(0.0, t), 1 if tick_step < 1 else 0)
                painter.setPen(QColor(MUTED))
                painter.drawText(int(x) + 3, 13, label)
            t += tick_step

        # Loop shading
        if self._loop:
            x1 = self._time_to_x(self._loop[0])
            x2 = self._time_to_x(self._loop[1])
            painter.fillRect(QRectF(x1, wave.top(), max(0.0, x2 - x1), wave.height()), QColor(28, 88, 40, 90))
            painter.setPen(QColor(ACCENT))
            for x in (x1, x2):
                painter.drawLine(int(x), int(wave.top()), int(x), int(wave.bottom()))

        # Beat & bar grid
        if self._bpm and self._bpm > 0:
            period = 60.0 / self._bpm
            start_t = self._bar_offset
            while start_t > self._view_start:
                start_t -= period * self._beats_per_bar
            i = 0
            t = start_t
            while t <= self._view_end + period:
                if t >= self._view_start - period:
                    x = int(self._time_to_x(t))
                    is_bar = (i % self._beats_per_bar == 0)
                    if is_bar:
                        painter.setPen(QPen(QColor(ACCENT_DIM), 1))
                        painter.drawLine(x, RULER_H, x, int(wave.bottom()))
                        bar_num = int(round((t - self._bar_offset) / (period * self._beats_per_bar))) + 1
                        if bar_num >= 1:
                            painter.setPen(QColor(MUTED))
                            painter.drawText(x + 3, self.height() - 4, f"bar {bar_num}")
                    else:
                        painter.setPen(QPen(QColor(BEAT_LINE), 1))
                        painter.drawLine(x, RULER_H + 3, x, int(wave.bottom()) - 2)
                t += period
                i += 1
        else:
            painter.setPen(QColor(MUTED))
            painter.drawText(int(wave.left()) + 8, self.height() - 4, "No BPM — grid unavailable")

        # Waveform peaks
        buckets = len(self._peaks)
        scale = wave.height() * 0.46 / max_amp
        painter.setPen(QPen(QColor(ACCENT), 1))
        for x in range(int(wave.left()), int(wave.right())):
            t1 = self._view_start + (x - wave.left()) / wave.width() * self._span
            t2 = self._view_start + (x + 1 - wave.left()) / wave.width() * self._span
            b1 = max(0, min(buckets - 1, int(t1 / self._duration * buckets)))
            b2 = max(b1 + 1, min(buckets, int(t2 / self._duration * buckets) + 1))
            seg = self._peaks[b1:b2]
            lo = float(seg[:, 0].min())
            hi = float(seg[:, 1].max())
            y_top = mid_y - hi * scale
            y_bot = mid_y - lo * scale
            painter.drawLine(x, int(y_top), x, int(max(y_top + 1, y_bot)))
        painter.setPen(QColor(BEAT_LINE))
        painter.drawLine(0, int(mid_y), rect.width(), int(mid_y))

        # Playhead
        if self._view_start <= self._playhead <= self._view_end:
            px = int(self._time_to_x(self._playhead))
            painter.setPen(QPen(QColor(ACCENT_BRIGHT), 2))
            painter.drawLine(px, RULER_H, px, int(wave.bottom()))
            painter.setBrush(QColor(ACCENT_BRIGHT))
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(
                [QPointF(px - 5, 2), QPointF(px + 5, 2), QPointF(px, 10)]
            )
            label = format_time(self._playhead, 2)
            lw = fm.horizontalAdvance(label) + 8
            lx = max(2, min(px - lw // 2, rect.width() - lw - 2))
            painter.setPen(QColor(ACCENT_BRIGHT))
            painter.drawText(lx, 13, label)

        painter.end()

    @staticmethod
    def _nice_step(raw: float) -> float:
        if raw <= 0:
            return 1.0
        exp = math.floor(math.log10(raw))
        base = 10 ** exp
        frac = raw / base
        for mult in (1, 2, 5, 10):
            if frac <= mult:
                return mult * base
        return 10 * base

"""Detail / metadata editor for the selected sample."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from ..models import KEY_NAMES, Sample


class DetailPanel(QWidget):
    grid_changed = Signal(int, dict)
    metadata_changed = Signal(int, dict)
    redetect_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sample: Optional[Sample] = None
        self._updating = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        self.name_label = QLabel("No sample selected")
        self.name_label.setObjectName("title")
        self.path_label = QLabel("")
        self.path_label.setObjectName("subtitle")
        self.status_label = QLabel("")
        self.summary_label = QLabel("")
        layout.addWidget(self.name_label)
        layout.addWidget(self.path_label)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.status_label)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(5)

        self.bpm_spin = QDoubleSpinBox()
        self.bpm_spin.setRange(0.0, 300.0)
        self.bpm_spin.setDecimals(1)
        self.bpm_spin.setSpecialValueText("--")
        self.bpm_spin.setToolTip("Manual BPM override (0 uses detected BPM)")
        form.addRow("BPM", self.bpm_spin)

        self.key_combo = QComboBox()
        self.key_combo.addItem("-- (auto / unknown)")
        self.key_combo.addItems(KEY_NAMES)
        self.key_combo.setToolTip("Manual key override")
        form.addRow("Key", self.key_combo)

        self.bpb_combo = QComboBox()
        self.bpb_combo.addItems(["3", "4", "6"])
        form.addRow("Beats / bar", self.bpb_combo)

        self.offset_spin = QDoubleSpinBox()
        self.offset_spin.setRange(0.0, 600.0)
        self.offset_spin.setDecimals(3)
        self.offset_spin.setSuffix(" s")
        self.offset_spin.setToolTip("Time of the first downbeat (bar 1)")
        form.addRow("Bar 1 offset", self.offset_spin)

        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("comma-separated tags")
        form.addRow("Tags", self.tags_edit)

        self.notes_edit = QTextEdit()
        self.notes_edit.setFixedHeight(56)
        self.notes_edit.setPlaceholderText("Notes...")
        form.addRow("Notes", self.notes_edit)
        layout.addLayout(form)

    def set_sample(self, sample: Optional[Sample]) -> None:
        self._updating = True
        self._sample = sample
        if sample is None:
            self.name_label.setText("No sample selected")
            self.path_label.setText("")
            self.summary_label.setText("")
            self.status_label.setText("")
            self.bpm_spin.setValue(0.0)
            self.key_combo.setCurrentIndex(0)
            self.bpb_combo.setCurrentText("4")
            self.offset_spin.setValue(0.0)
            self.tags_edit.clear()
            self.notes_edit.clear()
            self._updating = False
            return

        self.name_label.setText(sample.filename)
        self.path_label.setText(sample.path)
        self.summary_label.setText(
            f"{sample.time_label}  ·  {sample.bars_label} bars  ·  "
            f"Camelot {sample.camelot_label}  ·  {format(sample.duration or 0, '.3f')} s"
        )
        status_text = sample.status.replace("_", " ").upper()
        if sample.error:
            status_text += f" — {sample.error}"
        elif sample.status == "one_shot":
            status_text += " (BPM/key unreliable on short samples)"
        self.status_label.setText(status_text)
        self.bpm_spin.setValue(sample.effective_bpm or 0.0)
        key_text = sample.effective_key or ""
        self.key_combo.setCurrentText(key_text if key_text in KEY_NAMES else "-- (auto / unknown)")
        self.bpb_combo.setCurrentText(str(sample.effective_beats_per_bar))
        self.offset_spin.setValue(sample.effective_bar_offset)
        self.tags_edit.setText(", ".join(sample.tags))
        self.notes_edit.setPlainText(sample.notes)
        self._updating = False

    def apply_changes(self) -> None:
        if self._sample is None or self._updating:
            return
        bpm = self.bpm_spin.value() or None
        key = self.key_combo.currentText()
        key = None if key.startswith("--") else key
        bpb = int(self.bpb_combo.currentText())
        offset = self.offset_spin.value()
        tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
        changes = {
            "manual_bpm": bpm,
            "manual_key": key,
            "manual_beats_per_bar": bpb,
            "manual_bar_offset": offset,
            "tags": tags,
            "notes": self.notes_edit.toPlainText().strip(),
        }
        self.grid_changed.emit(self._sample.id, changes)

    def request_redetect(self) -> None:
        if self._sample is not None:
            self.redetect_requested.emit(self._sample.id)


class DetailDialog(QDialog):
    """On-demand sample editor, kept out of the main window layout."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit")
        self.resize(460, 420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        self.detail = DetailPanel(self)
        layout.addWidget(self.detail)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.redetect_btn = QPushButton("Re-detect")
        self.redetect_btn.setToolTip("Re-run BPM and key analysis from the audio")
        self.save_btn = QPushButton("Save")
        self.save_btn.setToolTip("Save BPM, key, beats/bar, offset, tags and notes")
        self.close_btn = QPushButton("Close")
        buttons.addWidget(self.redetect_btn)
        buttons.addWidget(self.save_btn)
        buttons.addWidget(self.close_btn)
        layout.addLayout(buttons)

        self.redetect_btn.clicked.connect(self._redetect)
        self.save_btn.clicked.connect(self._save)
        self.close_btn.clicked.connect(self.close)

    def _save(self) -> None:
        self.detail.apply_changes()
        self.close()

    def _redetect(self) -> None:
        self.detail.request_redetect()
        self.close()

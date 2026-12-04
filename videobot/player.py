"""Embedded preview, persistent clip markers, and timed transcript navigation."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QColor, QPainter, QDesktopServices
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QDoubleSpinBox,
    QFileDialog,
    QComboBox,
    QCheckBox,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QWidget,
    QInputDialog,
    QDialogButtonBox,
    QTableWidget,
    QTableWidgetItem,
    QScrollArea,
)

from .library import playable
from .media_tools import timestamp, MODELS
from .runtime import configure_audio_backend


class Timeline(QSlider):
    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.markers = (0, 0)
        self.setAccessibleName("Playback timeline with In and Out markers")
        self.setMinimumHeight(26)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.maximum() <= 0:
            return
        painter = QPainter(self)
        painter.setPen(QColor("#bfabff"))
        for label, position in zip(("I", "O"), self.markers):
            x = 10 + int((self.width() - 20) * position / max(1, self.maximum()))
            painter.drawLine(x, 0, x, self.height())
            painter.drawText(max(0, min(x + 2, self.width() - 12)), 11, label)
        painter.end()


class MediaDialog(QDialog):
    def __init__(self, window, job, position=0):
        super().__init__(window)
        self.window, self.job = window, job
        self.setWindowTitle("VideoBot — Preview, clip and transcribe")
        self.resize(1000, 760)
        self.setMinimumSize(680, 560)
        self.pending_seek = int(position * 1000)
        self.loaded = False
        layout = QVBoxLayout(self)
        title = QLabel(job["candidate"]["title"])
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.video = QVideoWidget()
        self.video.setMinimumSize(240, 170)
        left_layout.addWidget(self.video, 1)
        configure_audio_backend()
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.timeline = Timeline()
        self.timeline.sliderMoved.connect(self.player.setPosition)
        left_layout.addWidget(self.timeline)
        controls = QHBoxLayout()
        self.play_button = self._btn("Play", self.toggle_play, controls)
        self.clock = QLabel("00:00:00.000")
        volume = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=80, maximumWidth=100)
        volume.valueChanged.connect(lambda value: self.audio.setVolume(value / 100))
        for w in (self.clock, QLabel("Volume"), volume):
            controls.addWidget(w)
        left_layout.addLayout(controls)
        markers = QHBoxLayout()
        self.mark_in, self.mark_out = QDoubleSpinBox(), QDoubleSpinBox()
        saved = window.store.setting("markers:" + job["id"], [0, 0])
        for label, spin, value in zip(("In", "Out"), (self.mark_in, self.mark_out), saved):
            spin.setDecimals(3)
            spin.setRange(0, 8640000)
            spin.setSuffix(" s")
            spin.setValue(value)
            self._btn(
                "Mark " + label, lambda _=False, control=spin: control.setValue(self.player.position() / 1000), markers
            )
            markers.addWidget(spin)
            spin.valueChanged.connect(self.markers_changed)
        left_layout.addLayout(markers)
        self.clip_button = self._btn("Export marked clip…", self.export_clip, left_layout)
        split.addWidget(left)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(QLabel("Local transcript · click a line to seek"))
        self.model = QComboBox()
        self.model.addItems(MODELS)
        self.model.setToolTip("Tiny: fastest. Base: balanced. Small: more accurate, slower. CPU only.")
        self.metal = QCheckBox("Use Apple Metal via whisper.cpp")
        self.metal.setToolTip(
            "Optional: install whisper-cpp and choose a local GGML model. CPU engine stays available."
        )
        self.metal_model = QLineEdit(window.store.setting("metal_model", ""))
        self.metal_model.setPlaceholderText("Local whisper.cpp .bin model")
        self.metal_model.setAccessibleName("Whisper.cpp model file")
        self.metal_model.editingFinished.connect(
            lambda: window.store.set_setting("metal_model", self.metal_model.text().strip())
        )
        self.allow_download = QCheckBox("Allow model download on first use")
        self.allow_download.setToolTip(
            "Downloads open Whisper weights from Hugging Face. Audio stays on this computer. Tiny ~75 MB; base ~145 MB; small ~485 MB."
        )
        self.metal.toggled.connect(lambda c: (self.model.setEnabled(not c), self.allow_download.setEnabled(not c)))

        def choose():
            path, _ = QFileDialog.getOpenFileName(self, "Local GGML model", "", "GGML model (*.bin)")
            if path:
                self.metal_model.setText(path)
                window.store.set_setting("metal_model", path)

        for w in (
            self.model,
            self.metal,
            self.metal_model,
            self._btn("Choose Metal model…", choose),
            self.allow_download,
        ):
            right_layout.addWidget(w)
        self.transcribe_button = self._btn("Transcribe locally", self.transcribe, right_layout)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Find words in this transcript…")
        self.filter.textChanged.connect(self.load_transcript)
        self.lines = QListWidget()
        self.lines.setWordWrap(True)
        self.lines.setSpacing(6)
        self.lines.itemClicked.connect(
            lambda item: self.player.setPosition(int(item.data(Qt.ItemDataRole.UserRole) * 1000))
        )
        right_layout.addWidget(self.filter)
        right_layout.addWidget(self.lines, 1)
        self.open_transcript = self._btn("Open TXT / VTT / JSON folder", self.open_sidecars, right_layout)
        self.edit_transcript = self._btn("Correct transcript…", self.correct_transcript, right_layout)
        self.excerpt_button = self._btn("Save named excerpt…", self.save_excerpt, left_layout)
        self.excerpts_button = self._btn("Export saved excerpts…", self.export_excerpts, left_layout)
        note = QLabel("Automatic transcripts can contain errors. Review them before publishing.")
        note.setWordWrap(True)
        right_layout.addWidget(note)
        transcript_scroll = QScrollArea()
        transcript_scroll.setWidgetResizable(True)
        transcript_scroll.setWidget(right)
        split.addWidget(transcript_scroll)
        split.setSizes([610, 330])
        layout.addWidget(split, 1)
        self.message = QLabel("Loading media…")
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        footer = QHBoxLayout()
        self.stop_button = self._btn("Stop background task", window.stop, footer)
        self._btn("Close preview", self.close, footer)
        layout.addLayout(footer)
        self.player.durationChanged.connect(self.duration_changed)
        self.player.positionChanged.connect(self.position_changed)
        self.player.playbackStateChanged.connect(
            lambda state: self.play_button.setText(
                "Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "Play"
            )
        )
        self.player.errorOccurred.connect(
            lambda error, message: self.message.setText("Playback unavailable: " + message)
        )
        self.player.mediaStatusChanged.connect(self.media_status)
        path = playable(job)
        if not path:
            raise ValueError("Media is missing; relink the bundle first.")
        self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._has_transcript = False
        self._has_excerpts = bool(self.window.store.setting("excerpts:" + self.job["id"], []))
        self.load_transcript()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync_task)
        self.timer.start(300)
        self.markers_changed()
        self.sync_task()

    @staticmethod
    def _btn(text, slot, parent_layout=None):
        btn = QPushButton(text)
        btn.clicked.connect(slot)
        if parent_layout is not None:
            parent_layout.addWidget(btn)
        return btn

    def _task(self, action, pause=False, **extra):
        if pause:
            self.player.pause()
        self.window.start_task({"action": action, "db": str(self.window.store.path), "job_id": self.job["id"], **extra})

    def keyPressEvent(self, event):
        if not isinstance(self.focusWidget(), (QLineEdit, QDoubleSpinBox)):
            actions = {
                Qt.Key.Key_Space: self.toggle_play,
                Qt.Key.Key_I: lambda: self.mark_in.setValue(self.player.position() / 1000),
                Qt.Key.Key_O: lambda: self.mark_out.setValue(self.player.position() / 1000),
                Qt.Key.Key_Left: lambda: self.player.setPosition(max(0, self.player.position() - 5000)),
                Qt.Key.Key_Right: lambda: self.player.setPosition(
                    min(self.player.duration(), self.player.position() + 5000)
                ),
            }
            if fn := actions.get(event.key()):
                fn()
                return
        super().keyPressEvent(event)

    def media_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and not self.loaded:
            self.loaded = True
            self.player.setPosition(self.pending_seek)
            self.message.setText("Ready. Mark a range to export a new clip; the original is preserved.")

    def duration_changed(self, duration):
        if duration <= 0:
            return
        self.timeline.setRange(0, duration)
        for spin in (self.mark_in, self.mark_out):
            spin.setMaximum(duration / 1000)
        if not self.mark_out.value():
            self.mark_out.setValue(duration / 1000)
        self.markers_changed()

    def position_changed(self, position):
        if not self.timeline.isSliderDown():
            self.timeline.setValue(position)
        self.clock.setText(timestamp(position / 1000))

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def markers_changed(self, *_):
        values = [self.mark_in.value(), self.mark_out.value()]
        self.timeline.markers = tuple(int(v * 1000) for v in values)
        self.timeline.update()
        self.window.store.set_setting("markers:" + self.job["id"], values)

    def sync_task(self):
        busy = bool(self.window.worker and self.window.worker.isRunning())
        if busy:
            self.message.setText(self.window.status.text())
        elif getattr(self, "was_busy", False):
            self.message.setText(self.window.status.text())
            self.load_transcript()
            self._has_excerpts = bool(self.window.store.setting("excerpts:" + self.job["id"], []))
        self.clip_button.setEnabled(not busy and self.loaded and self.mark_out.value() > self.mark_in.value())
        self.transcribe_button.setEnabled(not busy and self.loaded)
        self.stop_button.setEnabled(busy)
        self.edit_transcript.setEnabled(not busy and self._has_transcript)
        self.excerpt_button.setEnabled(not busy and self.mark_out.value() > self.mark_in.value())
        self.excerpts_button.setEnabled(not busy and self._has_excerpts)
        self.was_busy = busy

    def export_clip(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose destination for a new clip bundle", str(Path(self.job["output"]).parent)
        )
        if folder:
            self._task("clip", pause=True, start=self.mark_in.value(), end=self.mark_out.value(), destination=folder)

    def transcribe(self):
        self._task(
            "transcribe",
            pause=True,
            model=self.model.currentText(),
            allow_download=self.allow_download.isChecked(),
            backend="metal" if self.metal.isChecked() else "cpu",
            model_path=self.metal_model.text(),
        )

    def load_transcript(self, *_):
        self.lines.clear()
        transcript = self.window.store.transcript(self.job["id"])
        self._has_transcript = bool(transcript)
        self.open_transcript.setEnabled(self._has_transcript)
        if not transcript:
            return
        query = self.filter.text().strip().casefold()
        for segment in transcript["segments"]:
            if query in segment["text"].casefold():
                item = QListWidgetItem(timestamp(segment["start"]) + "  " + segment["text"])
                item.setData(Qt.ItemDataRole.UserRole, segment["start"])
                self.lines.addItem(item)

    def correct_transcript(self):
        active = self.window.store.transcript(self.job["id"])
        if not active:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Review transcript — original revision retained")
        dialog.resize(760, 500)
        layout = QVBoxLayout(dialog)
        table = QTableWidget(len(active["segments"]), 3)
        table.setHorizontalHeaderLabels(["Start", "End", "Reviewed text"])
        table.horizontalHeader().setStretchLastSection(True)
        for row, segment in enumerate(active["segments"]):
            for col, key in enumerate(("start", "end", "text")):
                item = QTableWidgetItem(str(segment[key]))
                if col < 2:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                table.setItem(row, col, item)
        layout.addWidget(table)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec():
            segments = [{**segment, "text": table.item(i, 2).text()} for i, segment in enumerate(active["segments"])]
            self._task("correct_transcript", revision=active["folder"], segments=segments)
        dialog.deleteLater()

    def save_excerpt(self):
        name, ok = QInputDialog.getText(self, "Save excerpt", "Excerpt name")
        if ok and name.strip():
            key = "excerpts:" + self.job["id"]
            excerpts = self.window.store.setting(key, [])
            excerpts.append({"name": name.strip()[:200], "start": self.mark_in.value(), "end": self.mark_out.value()})
            self.window.store.set_setting(key, excerpts)
            self._has_excerpts = bool(excerpts)
            self.message.setText(f"Saved {len(excerpts)} named excerpt(s).")

    def export_excerpts(self):
        excerpts = self.window.store.setting("excerpts:" + self.job["id"], [])
        if not excerpts:
            return
        folder = QFileDialog.getExistingDirectory(self, f"Export {len(excerpts)} saved excerpts")
        if folder:
            self._task("export_excerpts", pause=True, excerpts=excerpts, destination=folder)

    def open_sidecars(self):
        transcript = self.window.store.transcript(self.job["id"])
        if transcript:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.job["output"]) / transcript["folder"])))

    def done(self, result):
        self.timer.stop()
        self.player.stop()
        self.player.setSource(QUrl())
        super().done(result)


class TranscriptSearch(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("Search all library transcripts")
        self.resize(780, 500)
        layout = QVBoxLayout(self)
        query = QLineEdit(placeholderText="Search spoken words across completed library items…")
        self.results = QListWidget(wordWrap=True, spacing=6)
        note = QLabel("Up to 200 matches. Double-click a result to open its media at that timestamp.", wordWrap=True)
        word_search = QCheckBox("Indexed word / phrase search (whole words)")
        for w in (query, self.results, note, word_search):
            layout.addWidget(w)
        timer = QTimer(self, singleShot=True, interval=250)
        query.textChanged.connect(timer.start)
        word_search.toggled.connect(timer.start)

        def search():
            self.results.clear()
            for row in window.store.search_transcripts(query.text(), words=word_search.isChecked()):
                item = QListWidgetItem(f"{row['title']} · {timestamp(row['start'])}\n{row['text']}")
                item.setData(Qt.ItemDataRole.UserRole, (row["job_id"], row["start"]))
                self.results.addItem(item)

        timer.timeout.connect(search)

        def open_result(item):
            job_id, position = item.data(Qt.ItemDataRole.UserRole)
            if job := next((j for j in window.store.rows() if j["id"] == job_id), None):
                try:
                    window._exec_dialog(MediaDialog(window, job, position))
                except Exception as exc:
                    window._error(exc)

        self.results.itemDoubleClicked.connect(open_result)

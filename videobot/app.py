"""VideoBot desktop: inspect, select, queue, recover."""

import json
import shutil
import os
import time
import sys
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import Qt, QSignalBlocker, QTimer, QUrl, QDateTime
from shiboken6 import delete
from PySide6.QtGui import QDesktopServices, QImageReader, QPixmap, QIcon, QShortcut, QKeySequence
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QSystemTrayIcon,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .models import Candidate, Options
from .runtime import configure_tool_path, public_data, redact
from .library import export_library
from .storage import Store
from .table import StableTable
from .worker import TaskWorker


STYLE = """
QWidget { background:#0d1018; color:#e6ecf7; font-size:13px; }
QMainWindow, QScrollArea { background:#0d1018; border:0; }
QFrame#quickBar, QFrame#previewCard { background:#141926; border:1px solid #263047; border-radius:10px; }
QFrame#quickBar QLabel, QFrame#previewCard QLabel { background:transparent; }
QGroupBox { background:#141926; border:1px solid #263047; border-radius:10px; margin-top:12px; padding:14px 10px 10px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 6px; color:#b8c4db; }
QPushButton { background:#1e2638; color:#e6ecf7; border:1px solid #33405e; border-radius:7px; padding:7px 13px; font-weight:500; }
QPushButton:hover { background:#29344d; border-color:#4b5d85; }
QPushButton:pressed { background:#182030; }
QPushButton:disabled { color:#67728a; background:#141824; border-color:#222a3d; }
QPushButton#primary { background:#7c5cff; color:#ffffff; border-color:#967cff; font-weight:600; }
QPushButton#primary:hover { background:#8d71ff; border-color:#aa95ff; }
QPushButton#primary:disabled { background:#272140; color:#7f87a0; border-color:#352f52; }
QPushButton#accent { background:#1b3832; color:#9df2d5; border-color:#2d6a5c; font-weight:600; }
QPushButton#accent:hover { background:#234a41; border-color:#3d8a78; }
QPushButton#accent:disabled { background:#141d1c; color:#5a706b; border-color:#22302d; }
QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTableWidget,QTableView,QTreeView { background:#121723; color:#e6ecf7; border:1px solid #28334d; border-radius:7px; padding:6px 8px; selection-background-color:#4c3c82; }
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus { border-color:#7c5cff; }
QHeaderView::section { background:#182032; color:#b8c4db; padding:7px 8px; border:0; border-bottom:1px solid #263047; font-weight:600; }
QTableWidget::item,QTableView::item { padding:4px 6px; }
QProgressBar { background:#141926; border:1px solid #28334d; border-radius:6px; text-align:center; min-height:18px; }
QProgressBar::chunk { background:#7c5cff; border-radius:5px; }
QTabWidget::pane { border:1px solid #263047; border-radius:10px; background:#101420; top:-1px; }
QTabBar::tab { padding:9px 18px; margin-right:4px; background:#151b2a; color:#9aa7c0; border:1px solid #242e45; border-bottom:0; border-top-left-radius:8px; border-top-right-radius:8px; font-weight:500; }
QTabBar::tab:selected { background:#1d2438; color:#ffffff; border-color:#7c5cff; font-weight:600; }
QTabBar::tab:hover:!selected { background:#1a2234; color:#d7e0f2; }
QCheckBox::indicator { width:16px; height:16px; border:1px solid #6b7a99; border-radius:4px; background:#121723; }
QCheckBox::indicator:checked { background:#7c5cff; border:2px solid #c9bcff; }
QLabel#muted { color:#9aa7c0; }
QLabel#pill { background:#172033; color:#b9c7e2; border:1px solid #2b3854; border-radius:11px; padding:3px 10px; font-size:12px; }
QLabel#thumbBox { background:#0d1018; border:1px solid #263047; border-radius:7px; color:#7e8ba6; }
QScrollBar:vertical { background:transparent; width:8px; margin:2px; }
QScrollBar::handle:vertical { background:#2e3a56; border-radius:4px; min-height:24px; }
QScrollBar::handle:vertical:hover { background:#44557c; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""

LIGHT_STYLE = """
QWidget { background:#f4f6fb; color:#151e30; font-size:13px; }
QMainWindow, QScrollArea { background:#f4f6fb; border:0; }
QFrame#quickBar, QFrame#previewCard { background:#ffffff; border:1px solid #d5dceb; border-radius:10px; }
QFrame#quickBar QLabel, QFrame#previewCard QLabel { background:transparent; }
QGroupBox { background:#ffffff; border:1px solid #d5dceb; border-radius:10px; margin-top:12px; padding:14px 10px 10px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 6px; color:#4b5a78; }
QPushButton { background:#eef1f8; color:#151e30; border:1px solid #cbd4e6; border-radius:7px; padding:7px 13px; font-weight:500; }
QPushButton:hover { background:#e2e7f4; border-color:#aebbd6; }
QPushButton:disabled { color:#94a0b8; background:#f2f4f9; border-color:#e0e5f0; }
QPushButton#primary { background:#6344e8; color:#ffffff; border-color:#5335d4; font-weight:600; }
QPushButton#primary:hover { background:#7356f0; }
QPushButton#primary:disabled { background:#c6bcf0; color:#f4f2fc; border-color:#c6bcf0; }
QPushButton#accent { background:#e6f6f0; color:#0f6b50; border-color:#9fdac5; font-weight:600; }
QPushButton#accent:hover { background:#d4efe5; }
QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTableWidget,QTableView,QTreeView { background:#ffffff; color:#151e30; border:1px solid #cbd4e6; border-radius:7px; padding:6px 8px; selection-background-color:#d8d0fb; selection-color:#151e30; }
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus { border-color:#6344e8; }
QHeaderView::section { background:#eef1f8; color:#43516e; padding:7px 8px; border:0; border-bottom:1px solid #d5dceb; font-weight:600; }
QProgressBar { background:#eef1f8; border:1px solid #cbd4e6; border-radius:6px; text-align:center; min-height:18px; }
QProgressBar::chunk { background:#6344e8; border-radius:5px; }
QTabWidget::pane { border:1px solid #d5dceb; border-radius:10px; background:#ffffff; top:-1px; }
QTabBar::tab { padding:9px 18px; margin-right:4px; background:#e9edf6; color:#4e5c78; border:1px solid #d5dceb; border-bottom:0; border-top-left-radius:8px; border-top-right-radius:8px; font-weight:500; }
QTabBar::tab:selected { background:#ffffff; color:#151e30; border-color:#6344e8; font-weight:600; }
QLabel#muted { color:#5b6985; }
QLabel#pill { background:#eef1f8; color:#33415e; border:1px solid #cbd4e6; border-radius:11px; padding:3px 10px; font-size:12px; }
QLabel#thumbBox { background:#f0f3f9; border:1px solid #d5dceb; border-radius:7px; color:#6b7994; }
"""


class MainWindow(QMainWindow):
    def __init__(self, db_path=None):
        super().__init__()
        self.setWindowTitle(f"VideoBot {__version__}")
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "assets/videobot.svg")))
        self.resize(1240, 860)
        self.setMinimumSize(840, 620)
        self._store_closed = False
        self.store = Store(db_path)
        self.store.recover()
        self.worker = None
        self.action_buttons = {}
        self.candidates = []
        self.checked_rows = set()
        self.closing = False
        self._thumbnail_reply = None
        self.editing_job = None
        self.last_removed = []
        self.last_report = None
        self.failed_urls = []
        self.network = QNetworkAccessManager(self)
        QImageReader.setAllocationLimit(32)
        self._build()
        self._load_options(self.store.setting("options", Options().public_dict()))
        if self.store.setting("profiles") is None:
            archive = Options().public_dict()
            editing = {**archive, "container": "mp4", "editing_compatible": True}
            audio = {**archive, "audio_only": True}
            self.store.set_setting(
                "profiles", {"Source archive": archive, "Editing H.264": editing, "Audio MP3": audio}
            )
        self._refresh_profiles()
        self.refresh_jobs()
        self.theme.setCurrentText(self.store.setting("theme", "Dark"))
        self.apply_theme()
        self.tool_path.setText(self.store.setting("tool_path", ""))
        self.set_tool_path()
        self.scheduler = QTimer(self)
        self.scheduler.setInterval(5000)
        self.scheduler.timeout.connect(self.scheduler_tick)
        self.scheduler.start()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        for sequence, callback in (
            ("Ctrl+L", self.focus_urls),
            ("Ctrl+Return", self.inspect),
            ("Ctrl+F", self.focus_search),
            ("Escape", self.stop),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(callback)
        self.status.setText("Ready.")
        self.setAcceptDrops(True)
        size = self.store.setting("window_size", [1100, 760])
        area = self.screen().availableGeometry()
        self.resize(min(size[0], area.width() - 40), min(size[1], area.height() - 60))

    def button(self, text, action, primary=False, accent=False):
        button = QPushButton(text)
        button.clicked.connect(action)
        self.action_buttons.setdefault(getattr(action, "__name__", text), []).append(button)
        if primary:
            button.setObjectName("primary")
        elif accent:
            button.setObjectName("accent")
        return button

    def _build(self):
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("VideoBot")
        title.setStyleSheet("font-size:24px;font-weight:700;letter-spacing:-0.3px;")
        subtitle = QLabel("Workflow Studio")
        subtitle.setObjectName("muted")
        header.addWidget(title)
        header.addWidget(subtitle)
        header.addStretch()
        self.readiness = QLabel()
        self.readiness.setObjectName("pill")
        header.addWidget(self.readiness)
        header.addWidget(self.button("Check tools", self.show_diagnostics))
        header.addWidget(self.button("Settings", lambda: self.tabs.setCurrentIndex(3)))
        header.addWidget(
            self.button(
                "Help", lambda: QDesktopServices.openUrl(QUrl("https://github.com/ShadowfetchStudio/videobot#readme"))
            )
        )
        layout.addLayout(header)
        splitter = QSplitter()
        splitter.setOrientation(Qt.Orientation.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        discover = QWidget()
        d = QVBoxLayout(discover)
        d.setContentsMargins(14, 12, 14, 12)
        d.setSpacing(10)

        # Inline Quick-Workflow Bar: pick profile, folder, or open full settings without leaving Tab 1.
        quick_bar = QFrame()
        quick_bar.setObjectName("quickBar")
        qb = QHBoxLayout(quick_bar)
        qb.setContentsMargins(10, 8, 10, 8)
        qb.setSpacing(8)
        qb.addWidget(QLabel("Preset:"))
        self.quick_profile = QComboBox()
        self.quick_profile.setAccessibleName("Quick output profile")
        self.quick_profile.setPlaceholderText("Choose preset…")
        self.quick_profile.setMinimumWidth(145)
        self.quick_profile.activated.connect(self.apply_quick_profile)
        qb.addWidget(self.quick_profile)
        self.output_summary = QLabel()
        self.output_summary.setObjectName("muted")
        self.output_summary.setWordWrap(False)
        qb.addWidget(self.output_summary, 1)
        qb.addWidget(self.button("Folder…", self.browse_destination))
        qb.addWidget(self.button("All options…", lambda: self.tabs.setCurrentIndex(3)))
        d.addWidget(quick_bar)

        self.urls = QPlainTextEdit()
        self.urls.setPlaceholderText("Paste or drop video, playlist, channel, or gallery URLs — one per line")
        self.urls.setMaximumHeight(82)
        d.addWidget(self.urls)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.inspect_btn = self.button("Inspect URLs", self.inspect, True)
        toolbar.addWidget(self.inspect_btn)
        self.quick_dl_btn = self.button("Quick Download", self.quick_download, accent=True)
        self.quick_dl_btn.setToolTip("Inspect, queue, and download immediately using the active preset")
        toolbar.addWidget(self.quick_dl_btn)
        toolbar.addWidget(self.button("Paste", self.paste_urls))
        toolbar.addWidget(self.button("Import file", self.import_urls))
        self.retry_urls_btn = self.button("Review failed URLs", self.retry_inspection)
        toolbar.addWidget(self.retry_urls_btn)
        toolbar.addStretch()
        self.checked_count = QLabel()
        self.checked_count.setObjectName("muted")
        toolbar.addWidget(self.checked_count)
        toolbar.addWidget(self.button("All", lambda: self.select_all(True)))
        toolbar.addWidget(self.button("None", lambda: self.select_all(False)))
        d.addLayout(toolbar)
        self.preview = QTableWidget(0, 5)
        self.preview.setHorizontalHeaderLabels(["Save", "Title / source", "Duration", "Available formats", "Creator"])
        self.preview.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.preview.setColumnWidth(0, 55)
        self.preview.setColumnWidth(2, 75)
        self.preview.setColumnWidth(3, 145)
        self.preview.setColumnWidth(4, 120)
        self.preview.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview.itemSelectionChanged.connect(self.preview_selected)
        self.preview.itemChanged.connect(self.preview_item_changed)
        d.addWidget(self.preview, 1)

        preview_card = QFrame()
        preview_card.setObjectName("previewCard")
        detail = QHBoxLayout(preview_card)
        detail.setContentsMargins(10, 8, 10, 8)
        detail.setSpacing(12)
        self.thumb = QLabel("Thumbnail")
        self.thumb.setObjectName("thumbBox")
        self.thumb.setFixedSize(160, 90)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details = QLabel("Inspect URLs to preview & select items, or use Quick Download for one-step capture.")
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        detail.addWidget(self.thumb)
        detail.addWidget(self.details, 1)
        action_col = QVBoxLayout()
        action_col.setSpacing(6)
        self.download_btn = self.button("Download selected", self.download_selected, True)
        self.queue_btn = self.button("Queue for later", self.queue_selected)
        action_col.addWidget(self.download_btn)
        action_col.addWidget(self.queue_btn)
        action_col.addStretch()
        detail.addLayout(action_col)
        d.addWidget(preview_card)
        self.urls.textChanged.connect(self.update_actions)
        self.tabs.addTab(discover, "1  Add sources")
        queue = QWidget()
        q = QVBoxLayout(queue)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search title, source, project, tags or error…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh_jobs)
        self.status_filter = QComboBox()
        self.status_filter.addItems(["All active", "queued", "running", "failed", "cancelled", "completed", "Removed"])
        self.status_filter.currentTextChanged.connect(self.refresh_jobs)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.status_filter)
        q.addLayout(filters)
        self.queue_summary = QLabel()
        self.queue_summary.setWordWrap(True)
        q.addWidget(self.queue_summary)
        self.jobs = StableTable(7)
        self.jobs.setHorizontalHeaderLabels(
            ["Title", "Status", "Tries", "Output / error", "ID", "Priority", "Scheduled"]
        )
        self.jobs.selectionModel().selectionChanged.connect(self.update_actions)
        q.addWidget(self.jobs)
        controls = QHBoxLayout()
        self.run_btn = self.button("Run queue", self.run_queue, True)
        controls.addWidget(self.run_btn)
        controls.addWidget(self.button("Retry selected", self.retry_selected))
        controls.addWidget(self.button("Run selected", self.run_selected))
        controls.addWidget(self.button("Edit settings", self.edit_selected))
        controls.addWidget(self.button("Remove records", self.remove_selected))
        controls.addWidget(self.button("Undo remove", self.undo_remove))
        q.addLayout(controls)
        more = QHBoxLayout()
        more.addWidget(self.button("Priority / schedule", self.organize_selected))
        more.addWidget(self.button("Restore selected", self.restore_selected))
        self.auto_run = QCheckBox("Auto-run due jobs (app must stay open)")
        more.addWidget(self.auto_run)
        more.addWidget(self.button("Clean partials", self.clean_partials))
        more.addStretch()
        q.addLayout(more)
        self.tabs.addTab(queue, "2  Queue")
        library = QWidget()
        lib = QVBoxLayout(library)
        self.library_search = QLineEdit()
        self.library_search.setPlaceholderText("Find saved media by title, project or tags…")
        self.library_search.setClearButtonEnabled(True)
        self.library_search.textChanged.connect(self.refresh_jobs)
        lib.addWidget(self.library_search)
        self.library_summary = QLabel()
        self.library_summary.setWordWrap(True)
        lib.addWidget(self.library_summary)
        self.library = StableTable(5)
        self.library.setHorizontalHeaderLabels(["Title", "Project", "Tags", "Folder", "ID"])
        self.library.doubleClicked.connect(lambda *_: self.play_selected())
        self.library.selectionModel().selectionChanged.connect(self.update_actions)
        lib.addWidget(self.library)
        actions = QHBoxLayout()
        actions.addWidget(self.button("Preview / clip / transcribe", self.play_selected, True))
        actions.addWidget(self.button("Open folder", self.open_output))
        actions.addWidget(self.button("Verify files", self.verify_selected))
        actions.addWidget(self.button("Export JSON / CSV", self.export_manifest))
        lib.addLayout(actions)
        more_library = QHBoxLayout()
        more_library.addWidget(self.button("Copy path", self.copy_selected_path))
        more_library.addWidget(self.button("Copy JSON", self.copy_selected_json))
        more_library.addWidget(self.button("Relink moved media…", self.relink_selected))
        more_library.addWidget(self.button("Search all transcripts…", self.search_transcripts))
        more_library.addWidget(self.button("Export collection…", self.export_collection))
        lib.addLayout(more_library)
        self.tabs.addTab(library, "3  Library")
        left_layout.addWidget(self.tabs)
        self.status = QLabel("Ready")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setMaximumHeight(60)
        progress = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        progress.addWidget(self.progress)
        self.stop_btn = self.button("Stop / pause", self.stop)
        self.stop_btn.setEnabled(False)
        progress.addWidget(self.stop_btn)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1200)
        self.log.setMaximumHeight(110)
        self.log.setVisible(False)
        log_toggle = QCheckBox("Show activity log")
        log_toggle.setMinimumHeight(30)
        log_toggle.toggled.connect(self.log.setVisible)
        self.log_toggle = log_toggle
        splitter.addWidget(left)
        options_area = QScrollArea()
        options_area.setWidgetResizable(True)
        options_area.setMinimumWidth(400)
        options_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right = QWidget()
        r = QVBoxLayout(right)
        r.setContentsMargins(5, 5, 5, 5)
        profiles = QHBoxLayout()
        self.profile = QComboBox()
        self.profile.setAccessibleName("Output profile")
        self.profile.setPlaceholderText("Saved profiles")
        profiles.addWidget(self.profile, 1)
        profiles.addWidget(self.button("Load", self.load_profile))
        profiles.addWidget(self.button("Save", self.save_profile))
        profiles.addWidget(self.button("Delete", self.delete_profile))
        r.addLayout(profiles)
        group = QGroupBox("Output")
        form = QFormLayout(group)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.destination = QLineEdit()
        browse = QHBoxLayout()
        browse.addWidget(self.destination)
        browse.addWidget(self.button("…", self.browse_destination))
        form.addRow(QLabel("Destination folder"))
        form.addRow(browse)
        self.quality = QComboBox()
        self.quality.addItems(["best", "2160", "1440", "1080", "720", "480", "360", "worst"])
        form.addRow("Max resolution", self.quality)
        self.container = QComboBox()
        self.container.addItems(["native", "mp4", "webm"])
        form.addRow("Container", self.container)
        self.audio = QCheckBox("Audio only")
        self.audio.toggled.connect(lambda checked: self.quality.setEnabled(not checked))
        self.audio.toggled.connect(lambda checked: self.container.setEnabled(not checked))
        form.addRow(self.audio)
        self.audio_format = QComboBox()
        self.audio_format.addItems(["mp3", "m4a", "flac", "wav", "opus"])
        form.addRow("Audio format", self.audio_format)
        self.audio_bitrate = QComboBox()
        self.audio_bitrate.addItems(["64", "96", "128", "192", "256", "320"])
        form.addRow("Lossy bitrate (kbps)", self.audio_bitrate)
        self.project = QLineEdit()
        self.project.setMaxLength(120)
        form.addRow("Project", self.project)
        self.tags = QLineEdit()
        self.tags.setMaxLength(500)
        self.tags.setPlaceholderText("research, interview, reference")
        form.addRow("Tags", self.tags)
        self.editing = QCheckBox("Editing-compatible H.264/AAC")
        form.addRow(self.editing)
        note = QLabel(
            "Editing mode transcodes video: slower, with a new encoding. Each job gets its own folder and provenance manifest."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        form.addRow(note)
        self.subtitles = QLineEdit()
        self.subtitles.setPlaceholderText("en,es or all")
        form.addRow("Subtitle languages", self.subtitles)
        self.auto_subs = QCheckBox("Include automatic captions")
        form.addRow(self.auto_subs)
        self.thumbnail = QCheckBox("Save thumbnail")
        form.addRow(self.thumbnail)
        self.metadata = QCheckBox("Embed metadata")
        self.metadata.setChecked(True)
        form.addRow(self.metadata)
        self.segment = QCheckBox("Download a time range")
        form.addRow(self.segment)
        self.start_time = QDoubleSpinBox()
        self.end_time = QDoubleSpinBox()
        for widget in (self.start_time, self.end_time):
            widget.setRange(0, 864000)
            widget.setSuffix(" s")
        form.addRow("Start", self.start_time)
        form.addRow("End", self.end_time)
        self.accurate = QCheckBox("Accurate range (re-encode; full source transfer)")
        form.addRow(self.accurate)
        self.rights = QLineEdit()
        form.addRow("Rights notes", self.rights)
        r.addWidget(group)
        limits = QGroupBox("Limits")
        f = QFormLayout(limits)
        f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.pages = QSpinBox()
        self.pages.setRange(1, 10000)
        f.addRow("Page budget", self.pages)
        self.items = QSpinBox()
        self.items.setRange(1, 100000)
        f.addRow("Item budget", self.items)
        self.size = QDoubleSpinBox()
        self.size.setRange(0.01, 10000)
        self.size.setSuffix(" GiB")
        f.addRow("Maximum job size", self.size)
        self.reserve = QDoubleSpinBox()
        self.reserve.setRange(0, 10000)
        self.reserve.setSuffix(" GiB")
        f.addRow("Free-space reserve", self.reserve)
        self.retries = QSpinBox()
        self.retries.setRange(0, 10)
        f.addRow("Transfer retries", self.retries)
        self.delay = QDoubleSpinBox()
        self.delay.setRange(5, 3600)
        self.delay.setSuffix(" s")
        f.addRow("Success cooldown", self.delay)
        self.bandwidth = QSpinBox()
        self.bandwidth.setRange(0, 1000000)
        self.bandwidth.setSuffix(" KiB/s")
        self.bandwidth.setSpecialValueText("Unlimited")
        f.addRow("Bandwidth limit", self.bandwidth)
        r.addWidget(limits)
        auth = QGroupBox("Authentication · this session only")
        f = QFormLayout(auth)
        f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.cookie_browser = QComboBox()
        self.cookie_browser.addItems(["", "chrome", "chromium", "firefox", "edge", "brave", "safari"])
        f.addRow("Use browser cookies", self.cookie_browser)
        self.cookie_file = QLineEdit()
        row = QHBoxLayout()
        row.addWidget(self.cookie_file)
        row.addWidget(self.button("…", self.browse_cookies))
        f.addRow("Or cookie file", row)
        note = QLabel(
            "Choose an account only when needed. Cookies are not saved in profiles or exported manifests. Browser access may prompt for OS permission."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        r.addWidget(auth)
        self.apply_edit_btn = self.button("Apply changes to selected job", self.apply_job_edit, True)
        self.apply_edit_btn.setVisible(False)
        r.addStretch()
        options_area.setWidget(right)
        settings_page = QWidget()
        settings_layout = QHBoxLayout(settings_page)
        settings_layout.addWidget(options_area, 2)
        setup = QVBoxLayout()
        setup_note = QLabel(
            "Output settings apply to newly queued items. Use Queue → Edit settings to change an existing idle job."
        )
        setup_note.setWordWrap(True)
        setup.addWidget(setup_note)
        setup.addWidget(self.apply_edit_btn)
        self.cancel_edit_btn = self.button("Cancel job edit", self.cancel_job_edit)
        self.cancel_edit_btn.setVisible(False)
        setup.addWidget(self.cancel_edit_btn)
        setup.addWidget(self.button("Check dependencies", self.show_diagnostics, True))
        setup.addWidget(self.button("Export support report", self.export_support))
        setup.addWidget(self.button("Back up queue && profiles", self.backup_queue))
        setup.addWidget(self.button("Recovery / import bundles", self.recovery_center))
        setup.addWidget(self.button("Background queue…", self.background_settings))
        setup.addWidget(self.button("Watched sources…", self.watched_sources))
        self.tool_path = QLineEdit()
        self.tool_path.setAccessibleName("Media tools folder")
        self.tool_path.editingFinished.connect(self.apply_tools_path)
        self.tool_path.setPlaceholderText("Optional folder containing ffmpeg / ffprobe")
        setup.addWidget(QLabel("Media tools folder"))
        setup.addWidget(self.tool_path)
        setup.addWidget(self.button("Choose tools folder", self.choose_tools))
        self.theme = QComboBox()
        self.theme.addItems(["Dark", "Light", "System"])
        self.theme.currentTextChanged.connect(self.apply_theme)
        setup.addWidget(QLabel("Appearance"))
        setup.addWidget(self.theme)
        self.notifications = QCheckBox("Notify when a queue run finishes")
        self.notifications.setChecked(self.store.setting("notifications", True))
        setup.addWidget(self.notifications)
        setup.addWidget(
            self.button(
                "Check releases",
                lambda: QDesktopServices.openUrl(QUrl("https://github.com/ShadowfetchStudio/videobot/releases/latest")),
            )
        )
        setup.addStretch()
        setup.setContentsMargins(12, 12, 12, 12)
        setup_widget = QWidget()
        setup_widget.setLayout(setup)
        setup_scroll = QScrollArea()
        setup_scroll.setWidgetResizable(True)
        setup_scroll.setMinimumWidth(250)
        setup_scroll.setWidget(setup_widget)
        settings_layout.addWidget(setup_scroll, 1)
        self.tabs.addTab(settings_page, "4  Settings")
        self.tabs.currentChanged.connect(self.update_context)
        layout.addWidget(splitter, 1)
        layout.addWidget(self.status)
        layout.addLayout(progress)
        layout.addWidget(log_toggle)
        layout.addWidget(self.log)
        self.setCentralWidget(body)

    def options(self):
        return Options(
            destination=self.destination.text(),
            quality=self.quality.currentText(),
            container=self.container.currentText(),
            audio_only=self.audio.isChecked(),
            audio_format=self.audio_format.currentText(),
            audio_bitrate=int(self.audio_bitrate.currentText()),
            accurate_range=self.accurate.isChecked(),
            rate_limit=self.bandwidth.value() * 1024,
            project=self.project.text(),
            tags=self.tags.text(),
            subtitles=self.subtitles.text(),
            automatic_subtitles=self.auto_subs.isChecked(),
            thumbnail=self.thumbnail.isChecked(),
            embed_metadata=self.metadata.isChecked(),
            editing_compatible=self.editing.isChecked(),
            segment_start=self.start_time.value() if self.segment.isChecked() else None,
            segment_end=self.end_time.value() if self.segment.isChecked() else None,
            max_pages=self.pages.value(),
            max_items=self.items.value(),
            max_bytes=int(self.size.value() * 1024**3),
            min_free_bytes=int(self.reserve.value() * 1024**3),
            retries=self.retries.value(),
            cooldown=self.delay.value(),
            cookie_file=self.cookie_file.text(),
            cookie_browser=self.cookie_browser.currentText(),
            rights_notes=self.rights.text(),
        ).validate()

    def _load_options(self, data):
        o = Options(**{k: v for k, v in data.items() if k in Options.__dataclass_fields__})
        self.destination.setText(o.destination)
        self.quality.setCurrentText(o.quality)
        self.container.setCurrentText(o.container)
        self.audio.setChecked(o.audio_only)
        self.quality.setEnabled(not o.audio_only)
        self.container.setEnabled(not o.audio_only)
        self.audio_format.setCurrentText(o.audio_format)
        self.audio_bitrate.setCurrentText(str(o.audio_bitrate))
        self.accurate.setChecked(o.accurate_range)
        self.bandwidth.setValue(o.rate_limit // 1024)
        self.project.setText(o.project)
        self.tags.setText(o.tags)
        self.subtitles.setText(o.subtitles)
        self.auto_subs.setChecked(o.automatic_subtitles)
        self.thumbnail.setChecked(o.thumbnail)
        self.metadata.setChecked(o.embed_metadata)
        self.editing.setChecked(o.editing_compatible)
        self.segment.setChecked(o.segment_start is not None)
        self.start_time.setValue(o.segment_start or 0)
        self.end_time.setValue(o.segment_end or 0)
        self.pages.setValue(o.max_pages)
        self.items.setValue(o.max_items)
        self.size.setValue(o.max_bytes / 1024**3)
        self.reserve.setValue(o.min_free_bytes / 1024**3)
        self.retries.setValue(o.retries)
        self.delay.setValue(o.cooldown)
        self.rights.setText(o.rights_notes)
        self.update_context()

    def _error(self, exc):
        self.log.appendPlainText(redact(exc))
        QMessageBox.warning(self, "VideoBot", redact(exc))

    def browse_destination(self):
        path = QFileDialog.getExistingDirectory(self, "Save media to", self.destination.text())
        if path:
            self.destination.setText(path)
            self.update_context()

    def paste_urls(self):
        text = QApplication.clipboard().text().strip()
        if not text:
            self.status.setText("Clipboard does not contain any text.")
            return
        existing = self.urls.toPlainText().strip()
        self.urls.setPlainText((existing + "\n" + text) if existing else text)
        self.focus_urls()
        self.status.setText("Pasted URLs from clipboard.")

    def apply_quick_profile(self):
        name = self.quick_profile.currentText()
        data = self.store.setting("profiles", {}).get(name)
        if data:
            self._load_options(data)
            self.status.setText(f"Applied preset: {name}")

    def quick_download(self):
        if self.worker is not None:
            return
        try:
            urls = [line.strip() for line in self.urls.toPlainText().splitlines() if line.strip()]
            if not urls:
                raise ValueError("Paste at least one URL.")
            options = self.options()
            self.store.set_setting("options", options.public_dict())
            self.failed_urls = []
            self.tabs.setCurrentIndex(1)
            self.status.setText("Running Quick Download pipeline…")
            self.start_task(
                {
                    "action": "quick_download",
                    "db": str(self.store.path),
                    "urls": urls,
                    "options": options.public_dict(),
                    "auth": {"cookie_file": options.cookie_file, "cookie_browser": options.cookie_browser},
                }
            )
        except Exception as exc:
            self._error(exc)

    def copy_selected_path(self):
        ids = set(self.selected_ids())
        paths = [job["output"] for job in self.rows if job["id"] in ids and job["output"]]
        if not paths:
            self.status.setText("Select a completed item to copy its output folder path.")
            return
        QApplication.clipboard().setText("\n".join(paths))
        self.status.setText(f"Copied {len(paths)} output path(s) to clipboard.")

    def copy_selected_json(self):
        ids = set(self.selected_ids())
        items = [
            public_data(
                {
                    "job_id": job["id"],
                    "title": job["candidate"].get("title", ""),
                    "output": job["output"],
                    "manifest": str(Path(job["output"]) / "manifest.json") if job["output"] else "",
                    "project": job["options"].get("project", ""),
                    "tags": job["options"].get("tags", ""),
                }
            )
            for job in self.rows
            if job["id"] in ids and job["status"] == "completed"
        ]
        if not items:
            self.status.setText("Select completed items to copy their workflow JSON.")
            return
        payload = items[0] if len(items) == 1 else items
        QApplication.clipboard().setText(json.dumps(payload, indent=2, ensure_ascii=False))
        self.status.setText(f"Copied workflow JSON for {len(items)} item(s) to clipboard.")

    def browse_cookies(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a Netscape-format cookie file")
        if path:
            self.cookie_file.setText(path)
            self.cookie_browser.setCurrentIndex(0)

    def import_urls(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import URLs", filter="Text files (*.txt);;All files (*)")
        if path:
            try:
                if Path(path).stat().st_size > 1024 * 1024:
                    raise ValueError("URL file is too large (maximum 1 MiB).")
                self.urls.setPlainText(Path(path).read_text(encoding="utf-8"))
            except Exception as exc:
                self._error(exc)

    def start_task(self, request):
        if self.worker is not None:
            return
        self.progress.setRange(0, 0)
        self.stop_btn.setEnabled(True)
        self.run_btn.setEnabled(False)
        self.inspect_btn.setEnabled(False)
        self.worker = TaskWorker(request, self)
        self.worker.event.connect(self.on_event)
        self.worker.finished.connect(self.task_finished)
        self.worker.start()
        self.update_actions()

    def inspect(self):
        if self.worker is not None:
            return
        try:
            urls = [line.strip() for line in self.urls.toPlainText().splitlines() if line.strip()]
            if not urls:
                raise ValueError("Paste at least one URL.")
            options = self.options()
            self.store.set_setting("options", options.public_dict())
            self.failed_urls = []
            self.candidates = []
            self.checked_rows.clear()
            self.preview.setRowCount(0)
            if self._thumbnail_reply:
                reply, self._thumbnail_reply = self._thumbnail_reply, None
                reply.abort()
            self.thumb.setText("Thumbnail")
            self.details.setText("Select a result to preview it.")
            self.status.setText("Inspecting sources…")
            self.start_task({"action": "inspect", "urls": urls, "options": asdict(options)})
        except Exception as exc:
            self._error(exc)

    def add_candidate(self, data):
        candidate = Candidate(**data)
        self.candidates.append(candidate)
        row = self.preview.rowCount()
        self.preview.insertRow(row)
        check = QTableWidgetItem()
        check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        check.setCheckState(Qt.CheckState.Checked)
        self.preview.setItem(row, 0, check)
        formats = (
            ", ".join(sorted({f"{f.get('height') or 'audio'} {f.get('ext') or ''}" for f in candidate.formats}))
            or "Resolved at download"
        )
        values = [
            candidate.title or redact(candidate.url),
            f"{candidate.duration:.0f}s" if candidate.duration else "Unknown",
            formats,
            candidate.creator,
        ]
        for col, value in enumerate(values, 1):
            self.preview.setItem(row, col, QTableWidgetItem(value))

    def preview_item_changed(self, item):
        if item.column() != 0:
            return
        if item.checkState() == Qt.CheckState.Checked:
            self.checked_rows.add(item.row())
        else:
            self.checked_rows.discard(item.row())
        self.update_actions()

    def select_all(self, selected):
        self.checked_rows = set(range(self.preview.rowCount())) if selected else set()
        with QSignalBlocker(self.preview):
            for row in range(self.preview.rowCount()):
                self.preview.item(row, 0).setCheckState(Qt.CheckState.Checked if selected else Qt.CheckState.Unchecked)
        self.update_actions()

    def preview_selected(self):
        row = self.preview.currentRow()
        if not 0 <= row < len(self.candidates):
            return
        candidate = self.candidates[row]
        self.details.setText(f"{candidate.title}\n{redact(candidate.url)}")
        self.thumb.clear()
        self.thumb.setText("No thumbnail")
        previous = self._thumbnail_reply
        self._thumbnail_reply = None
        if previous:
            previous.abort()
        if not candidate.thumbnail.startswith(("https://", "http://")):
            return
        request = QNetworkRequest(QUrl(candidate.thumbnail))
        request.setTransferTimeout(8000)
        reply = self.network.get(request)
        self._thumbnail_reply = reply
        reply.downloadProgress.connect(
            lambda done, total: reply.abort() if done > 2 * 1024 * 1024 or total > 2 * 1024 * 1024 else None
        )

        def loaded():
            active = self._thumbnail_reply is reply
            if active:
                self._thumbnail_reply = None
            if active and self.preview.currentRow() == row:
                data = reply.readAll()
                pixmap = QPixmap()
                if len(data) <= 2 * 1024 * 1024 and pixmap.loadFromData(data):
                    self.thumb.setPixmap(
                        pixmap.scaled(
                            160, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                        )
                    )
            reply.deleteLater()

        reply.finished.connect(loaded)

    def queue_selected(self):
        self._submit_checked(download=False)

    def download_selected(self):
        self._submit_checked(download=True)

    def _submit_checked(self, download):
        if self.worker is not None:
            return
        try:
            options = self.options()
            checked_ids = set()
            added = 0
            checked = 0
            for row, candidate in enumerate(self.candidates):
                if self.preview.item(row, 0).checkState() == Qt.CheckState.Checked:
                    job_id, new = self.store.add(candidate, options)
                    checked_ids.add(job_id)
                    added += new
                    checked += 1
            if not checked_ids:
                return
            self.store.set_setting("options", options.public_dict())
            self.search.clear()
            self.status_filter.setCurrentText("All active")
            self.refresh_jobs()
            self.tabs.setCurrentIndex(1)
            if download:
                now = time.time()
                due = [
                    job["id"]
                    for job in self.rows
                    if job["id"] in checked_ids and job["status"] == "queued" and job["not_before"] <= now
                ]
                if due:
                    self.run_queue(due)
                else:
                    self.status.setText(
                        "No selected download is due. Check Queue for scheduled or failed jobs and Library for saved media."
                    )
            else:
                self.status.setText(f"Queued {added}. Already in queue or history: {checked - added}.")
        except Exception as exc:
            self.refresh_jobs()
            self._error(exc)

    def run_queue(self, ids=None):
        try:
            # Queued jobs already have validated output policies. Only current
            # session authentication applies when running them.
            options = Options(
                cookie_file=self.cookie_file.text(), cookie_browser=self.cookie_browser.currentText()
            ).validate()
            self.start_task(
                {
                    "action": "run",
                    "ids": ids if isinstance(ids, list) else None,
                    "db": str(self.store.path),
                    "auth": {"cookie_file": options.cookie_file, "cookie_browser": options.cookie_browser},
                }
            )
        except Exception as exc:
            self._error(exc)

    def selected_ids(self):
        table = self.library if self.tabs.currentIndex() == 2 else self.jobs
        return [
            table.item(row, 4).text()
            for row in sorted({i.row() for i in table.selectedIndexes()})
            if table.item(row, 4)
        ]

    def refresh_jobs(self):
        if not hasattr(self, "library"):
            return
        self.rows = self.store.rows()
        signature = (self.rows, self.status_filter.currentText(), self.search.text(), self.library_search.text())
        if signature == getattr(self, "_view_signature", None) and self.status_filter.currentText() != "Removed":
            self.update_actions()
            return
        self._view_signature = signature
        choice = self.status_filter.currentText()
        query = self.search.text().casefold()

        def matches(job, text):
            return (
                text
                in " ".join(
                    str(v)
                    for v in (
                        job["candidate"]["title"],
                        job["candidate"]["url"],
                        job["options"].get("project", ""),
                        job["options"].get("tags", ""),
                        job["error"],
                    )
                ).casefold()
            )

        source = self.store.rows(include_removed=True) if choice == "Removed" else self.rows
        visible = [
            job
            for job in source
            if matches(job, query)
            and (
                job["removed"]
                if choice == "Removed"
                else job["status"] == choice
                if choice != "All active"
                else job["status"] != "completed"
            )
        ]
        queue_values = []
        for row, job in enumerate(visible):
            scheduled = time.strftime("%b %d %H:%M", time.localtime(job["not_before"])) if job["not_before"] else "Now"
            values = [
                job["candidate"]["title"] or redact(job["candidate"]["url"]),
                job["status"],
                str(job["attempts"]),
                job["error"] or job["output"],
                job["id"],
                str(job["priority"]),
                scheduled,
            ]
            queue_values.append(values)
        self.jobs.replace_rows(queue_values)
        counts = {
            state: sum(r["status"] == state for r in self.rows)
            for state in ("queued", "running", "failed", "cancelled", "completed")
        }
        self.queue_summary.setText(
            " · ".join(f"{n} {state}" for state, n in counts.items())
            if self.rows
            else "Your queue is empty. Add sources, inspect them, then queue the items you want."
        )
        saved = [
            j for j in self.rows if j["status"] == "completed" and matches(j, self.library_search.text().casefold())
        ]
        library_values = []
        for row, job in enumerate(saved):
            values = [
                job["candidate"]["title"] or "Untitled",
                job["options"].get("project", ""),
                job["options"].get("tags", ""),
                job["output"],
                job["id"],
            ]
            library_values.append(values)
        self.library.replace_rows(library_values)
        self.update_actions()
        self.library_summary.setText(
            f"{len(saved)} saved item(s). {len(self.library.selectionModel().selectedRows())} selected. Double-click to preview, mark a clip or transcribe."
            if saved
            else "Your saved media will appear here after a download completes. Sources and checksums travel with every bundle."
        )

    def retry_selected(self):
        self.store.retry(self.selected_ids())
        self.refresh_jobs()

    def remove_selected(self):
        self.last_removed = self.selected_ids()
        self.store.remove(self.last_removed)
        self.refresh_jobs()

    def open_output(self):
        ids = set(self.selected_ids())
        for job in self.rows:
            if job["id"] in ids and job["output"] and Path(job["output"]).is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(job["output"]))
                return
        self.status.setText("Select a completed job with an existing output folder.")

    def export_manifest(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export library manifest", "videobot-library.json", "JSON (*.json);;CSV (*.csv)"
        )
        if not path:
            return
        try:
            count = export_library(self.store.rows(), path)
            self.status.setText(f"Exported {count} completed items.")
        except Exception as exc:
            self._error(exc)

    def on_event(self, event):
        kind = event["type"]
        if kind == "candidate":
            self.add_candidate(event["candidate"])
        elif kind == "discovery_error":
            self.failed_urls.append(event["url"])
            self.log.appendPlainText(f"Skipped {event['url']}: {event['message']}")
        elif kind == "diagnostics":
            self.last_report = event["report"]
            self.log.appendPlainText(json.dumps(self.last_report, indent=2))
            self.log_toggle.setChecked(True)
        elif kind == "verification":
            self.log.appendPlainText(f"{event['job_id']}: {'Verified' if event['ok'] else '; '.join(event['errors'])}")
            self.log_toggle.setChecked(True)
        elif kind == "relink":
            self.log.appendPlainText(
                f"{event['job_id']}: " + ("Relinked to " + event["output"] if event["ok"] else event["error"])
            )
            self.log_toggle.setChecked(True)
        elif kind == "log":
            self.log.appendPlainText(event.get("message", ""))
        elif kind == "progress":
            percent = event.get("percent")
            self.progress.setRange(0, 100 if percent is not None else 0)
            if percent is not None:
                self.progress.setValue(int(percent))
            speed = event.get("speed")
            eta = event.get("eta")
            self.status.setText(
                f"{event.get('phase', 'Downloading')} · {speed / 1024**2:.1f} MiB/s · ETA {eta:.0f}s"
                if speed and eta is not None
                else event.get("phase", "Downloading")
            )
        elif kind == "phase":
            self.status.setText(event.get("phase", "Working").capitalize())
        elif kind == "job":
            self.refresh_jobs()
        elif kind in ("result", "error"):
            status = event.get("status", "failed")
            self.progress.setRange(0, 100)
            self.progress.setValue(100 if status == "completed" else 0)
            summary = (
                f"{status.capitalize()}: {event.get('count', event.get('completed', 0))} item(s) completed/discovered"
            )
            if event.get("failed"):
                summary += f"; {event['failed']} failed"
            if self.worker and self.worker.request.get("action") == "doctor" and self.last_report:
                missing = [k for k in ("ffmpeg", "ffprobe") if not self.last_report["tools"].get(k)]
                summary = (
                    "Missing: " + ", ".join(missing) + ". Choose a tools folder in Settings."
                    if missing
                    else "Media tools found. Browser "
                    + ("ready." if self.last_report.get("chromium") else "unavailable; see Help for installation.")
                )
            self.status.setText(event.get("message") or summary)
            self.log.appendPlainText(self.status.text())
            self.refresh_jobs()

    def task_finished(self):
        finished = self.worker
        self.worker = None
        if finished:
            if finished.request.get("action") == "run" and self.notifications.isChecked() and self.tray.isVisible():
                self.tray.showMessage("VideoBot", self.status.text(), QSystemTrayIcon.MessageIcon.Information, 5000)
            finished.deleteLater()
        self.run_btn.setEnabled(True)
        self.inspect_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.refresh_jobs()
        if self.closing:
            QTimer.singleShot(0, self.close)

    def show_diagnostics(self):
        self.status.setText("Checking tools and browser in the background…")
        self.start_task({"action": "doctor"})

    def focus_urls(self):
        self.tabs.setCurrentIndex(0)
        self.urls.setFocus()

    def focus_search(self):
        if self.tabs.currentIndex() == 2:
            self.library_search.setFocus()
        else:
            self.tabs.setCurrentIndex(1)
            self.search.setFocus()

    def update_context(self, *_):
        if not hasattr(self, "output_summary"):
            return
        missing = [tool for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
        runtime = (
            "Deno"
            if shutil.which("deno")
            else "Node"
            if shutil.which("node")
            else "missing (needed for full YouTube support)"
        )
        if hasattr(self, "readiness"):
            self.readiness.setText(
                ("Tools ready" if not missing else "Missing: " + ", ".join(missing)) + " · " + runtime
            )
        self.update_actions()
        dest = self.destination.text()
        home = str(Path.home())
        short_dest = "~" + dest[len(home) :] if dest.startswith(home) else dest
        fmt = (
            f"{self.audio_format.currentText().upper()} {self.audio_bitrate.currentText()}k"
            if self.audio.isChecked()
            else f"{self.quality.currentText()} / {self.container.currentText()}"
        )
        self.output_summary.setText(f"{short_dest}  ·  {fmt}")
        self.output_summary.setToolTip(f"Save to: {dest} ({fmt})")

    def update_actions(self, *_):
        if not hasattr(self, "library") or not hasattr(self, "rows"):
            return
        self.library_summary.setText(
            f"{self.library.rowCount()} saved item(s). {len(self.library.selectionModel().selectedRows())} selected. Double-click to preview, mark a clip or transcribe."
        )
        busy = self.worker is not None
        ids = set(self.selected_ids())
        selected = [r for r in self.rows if r["id"] in ids]
        checked = len(self.checked_rows)
        self.checked_count.setText(f"{checked} of {self.preview.rowCount()} selected")
        self.retry_urls_btn.setVisible(bool(self.failed_urls))
        policies = {
            "run_queue": not busy and any(r["status"] == "queued" for r in self.rows),
            "run_selected": not busy and any(r["status"] == "queued" for r in selected),
            "retry_selected": any(r["status"] in ("failed", "cancelled") for r in selected),
            "edit_selected": len(selected) == 1 and selected[0]["status"] in ("queued", "failed", "cancelled"),
            "remove_selected": any(r["status"] != "running" for r in selected),
            "restore_selected": bool(ids) and self.status_filter.currentText() == "Removed",
            "undo_remove": bool(self.last_removed),
            "play_selected": any(r["status"] == "completed" for r in selected),
            "open_output": any(r["output"] for r in selected),
            "copy_selected_path": any(r["output"] for r in selected),
            "copy_selected_json": any(r["status"] == "completed" for r in selected),
            "verify_selected": not busy and any(r["status"] == "completed" for r in selected),
            "show_diagnostics": not busy,
            "relink_selected": not busy and any(r["status"] == "completed" for r in selected),
            "queue_selected": not busy and checked > 0,
            "download_selected": not busy and checked > 0,
            "inspect": not busy and bool(self.urls.toPlainText().strip()),
            "quick_download": not busy and bool(self.urls.toPlainText().strip()),
            "retry_inspection": not busy and bool(self.failed_urls),
            "organize_selected": any(r["status"] != "running" for r in selected),
        }
        for action, enabled in policies.items():
            for button in self.action_buttons.get(action, []):
                button.setEnabled(enabled)

    def apply_theme(self, *_):
        theme = self.theme.currentText()
        self.setStyleSheet(STYLE if theme == "Dark" else LIGHT_STYLE if theme == "Light" else "")
        if theme == "Light":
            from PySide6.QtGui import QPalette, QColor

            palette = self.style().standardPalette()
            palette.setColor(QPalette.ColorRole.Window, QColor("#f4f6fb"))
            palette.setColor(QPalette.ColorRole.WindowText, QColor("#151e30"))
            palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
            palette.setColor(QPalette.ColorRole.Text, QColor("#151e30"))
            palette.setColor(QPalette.ColorRole.ButtonText, QColor("#151e30"))
            self.setPalette(palette)
        else:
            self.setPalette(QApplication.palette())
        self.store.set_setting("theme", theme)

    def watched_sources(self):
        from .models import normalize_url

        dialog = QDialog(self)
        dialog.setWindowTitle("Watched sources — requires enabled background queue")
        form = QFormLayout(dialog)
        sources = QComboBox()
        watches = self.store.setting("watched_sources", [])
        sources.addItems([w["url"] for w in watches])
        form.addRow("Configured sources", sources)
        url = QLineEdit()
        url.setPlaceholderText("Public playlist, channel or page URL")
        form.addRow("New source", url)
        interval = QSpinBox()
        interval.setRange(15, 10080)
        interval.setValue(60)
        form.addRow("Check every (minutes)", interval)
        note = QLabel(
            "New media will be queued and downloaded using the current output settings. Up to 100 items per check; credentials are not saved. Existing items are deduplicated."
        )
        note.setWordWrap(True)
        form.addRow(note)

        def add():
            try:
                normalized = normalize_url(url.text())
                if len(watches) >= 25 or any(w["url"] == normalized for w in watches):
                    raise ValueError("Source already exists or the 25-source limit has been reached.")
                options = self.options()
                options.validate()
                watches.append({"url": normalized, "minutes": interval.value(), "options": options.public_dict()})
                self.store.set_setting("watched_sources", watches)
                sources.addItem(normalized)
                url.clear()
            except Exception as exc:
                self._error(exc)

        def remove():
            i = sources.currentIndex()
            if i >= 0:
                watches.pop(i)
                sources.removeItem(i)
                self.store.set_setting("watched_sources", watches)

        form.addRow(self.button("Add source with current output settings", add))
        form.addRow(self.button("Remove selected watch", remove))
        form.addRow(self.button("Close", dialog.accept))
        dialog.exec()
        dialog.deleteLater()

    def background_settings(self):
        from . import background

        choice, ok = QInputDialog.getItem(
            self,
            "Background queue",
            "Runs due jobs every minute while logged in, even with the window closed. Requires the app in Applications. Session cookies are unavailable.",
            ["Enable", "Disable"],
            0,
            False,
        )
        if ok:
            try:
                background.install(self.store.path) if choice == "Enable" else background.disable()
                self.status.setText("Background queue " + choice.lower() + "d.")
            except Exception as exc:
                self._error(exc)

    def export_collection(self):
        ids = self.selected_ids()
        if not ids:
            self.status.setText("Select completed items in Library first.")
            return
        destination, _ = QFileDialog.getSaveFileName(self, "New portable collection folder")
        if destination:
            self.start_task(
                {"action": "export_collection", "db": str(self.store.path), "ids": ids, "destination": destination}
            )

    def recovery_center(self):
        if self.worker and self.worker.isRunning():
            self.status.setText("Stop the current task before opening recovery.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Recovery center")
        layout = QVBoxLayout(dialog)
        label = QLabel(
            "Import verified bundles, including clips retained after interruption. Existing records and media are preserved. To reconnect an existing item, use Library → Relink moved media."
        )
        label.setWordWrap(True)
        layout.addWidget(label)

        def import_files():
            folder = QFileDialog.getExistingDirectory(dialog, "Bundle or collection folder")
            if folder:
                dialog.accept()
                self.start_task({"action": "import_bundles", "db": str(self.store.path), "root": folder})

        def restore():
            from .maintenance import restore_backup

            source, _ = QFileDialog.getOpenFileName(
                dialog, "Choose queue backup", "", "SQLite (*.sqlite3 *.db);;All files (*)"
            )
            if not source:
                return
            target, _ = QFileDialog.getSaveFileName(dialog, "Restore to a NEW database", "", "SQLite (*.sqlite3)")
            if not target:
                return
            try:
                restore_backup(source, target)
                restored = MainWindow(target)
                restored.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
                self._restored_windows = getattr(self, "_restored_windows", []) + [restored]
                restored.show()
                dialog.accept()
            except Exception as exc:
                self._error(exc)

        layout.addWidget(self.button("Import verified bundles…", import_files))
        layout.addWidget(self.button("Restore backup into a new window…", restore))
        layout.addWidget(self.button("Close", dialog.reject))
        dialog.exec()
        dialog.deleteLater()

    def apply_tools_path(self):
        folder = self.tool_path.text().strip()
        if folder and not Path(folder).expanduser().is_dir():
            self.status.setText("Tools folder does not exist. Choose an existing folder.")
            return
        self.tool_path.setText(str(Path(folder).expanduser()) if folder else "")
        self.set_tool_path()
        self.status.setText("Tools folder saved. Check dependencies to verify FFmpeg and ffprobe.")

    def choose_tools(self):
        path = QFileDialog.getExistingDirectory(self, "Folder containing FFmpeg and ffprobe")
        if path:
            self.tool_path.setText(path)
            self.set_tool_path()
            self.show_diagnostics()

    def set_tool_path(self):
        original = getattr(self, "original_path", os.environ.get("PATH", ""))
        self.original_path = original
        folder = self.tool_path.text().strip()
        os.environ["PATH"] = folder + os.pathsep + original if folder and Path(folder).is_dir() else original
        self.store.set_setting("tool_path", folder)
        self.update_context()

    def run_selected(self):
        ids = self.selected_ids()
        if ids:
            self.run_queue(ids)
        else:
            self.status.setText("Select one or more queued items first.")

    def scheduler_tick(self):
        if self._store_closed or self.closing or (self.worker and self.worker.isRunning()):
            return
        self.refresh_jobs()
        if self.auto_run.isChecked() and any(
            j["status"] == "queued" and j["not_before"] <= time.time() for j in self.store.rows()
        ):
            self.run_queue()

    def stop(self):
        self.auto_run.setChecked(False)
        if self.worker:
            self.worker.stop()
            self.stop_btn.setEnabled(False)
            self.status.setText("Stopping safely… unfinished jobs can be retried.")

    def edit_selected(self):
        ids = self.selected_ids()
        job = next((r for r in self.rows if r["id"] in ids), None)
        if len(ids) != 1 or not job or job["status"] not in ("queued", "failed", "cancelled"):
            self.status.setText("Select one queued, failed or cancelled job to edit.")
            return
        try:
            self.before_edit = self.options().public_dict()
        except ValueError:
            self.before_edit = self.store.setting("options", Options().public_dict())
        self.editing_job = job["id"]
        self._load_options(job["options"])
        self.apply_edit_btn.setVisible(True)
        self.cancel_edit_btn.setVisible(True)
        self.tabs.setCurrentIndex(3)
        self.status.setText("Editing " + (job["candidate"]["title"] or job["id"]) + ". Apply changes when ready.")

    def cancel_job_edit(self):
        self.editing_job = None
        self._load_options(self.before_edit)
        self.apply_edit_btn.setVisible(False)
        self.cancel_edit_btn.setVisible(False)
        self.tabs.setCurrentIndex(1)
        self.status.setText("Job edit cancelled; queued settings were preserved.")

    def apply_job_edit(self):
        try:
            self.store.edit(self.editing_job, self.options())
            self.editing_job = None
            self.apply_edit_btn.setVisible(False)
            self.cancel_edit_btn.setVisible(False)
            self.refresh_jobs()
            self.tabs.setCurrentIndex(1)
            self.status.setText("Job settings updated. Retry failed/cancelled items when ready.")
        except Exception as exc:
            self._error(exc)

    def organize_selected(self):
        ids = self.selected_ids()
        if not ids:
            self.status.setText("Select jobs to prioritize or schedule.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Priority and schedule")
        form = QFormLayout(dialog)
        priority = QSpinBox()
        priority.setRange(-100, 100)
        jobs = [j for j in self.rows if j["id"] in ids]
        priority.setValue(jobs[0]["priority"])
        change_priority = QCheckBox("Change priority")
        change_schedule = QCheckBox("Change earliest start")
        form.addRow(change_priority)
        form.addRow("Priority (higher runs first)", priority)
        date = QDateTimeEdit(
            QDateTime.fromSecsSinceEpoch(int(jobs[0]["not_before"]))
            if jobs[0]["not_before"]
            else QDateTime.currentDateTime()
        )
        form.addRow(change_schedule)
        priority.valueChanged.connect(lambda: change_priority.setChecked(True))
        date.dateTimeChanged.connect(lambda: change_schedule.setChecked(True))
        date.setCalendarPopup(True)
        date.setDisplayFormat("yyyy-MM-dd HH:mm")
        form.addRow("Earliest start (local time)", date)
        form.addRow(QLabel("Enable automatic run in Queue to start due jobs while VideoBot is open."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            self.store.organize(
                ids,
                priority.value() if change_priority.isChecked() else None,
                date.dateTime().toSecsSinceEpoch() if change_schedule.isChecked() else None,
            )
            self.refresh_jobs()

    def undo_remove(self):
        self.store.restore(self.last_removed)
        self.last_removed = []
        self.refresh_jobs()

    def restore_selected(self):
        self.store.restore(self.selected_ids())
        self.refresh_jobs()

    def play_selected(self):
        try:
            job = next((r for r in self.rows if r["id"] in self.selected_ids() and r["status"] == "completed"), None)
            if job:
                from .player import MediaDialog

                dialog = MediaDialog(self, job)
                dialog.exec()
                dialog.deleteLater()
            else:
                self.status.setText("Select a completed item with an existing media file.")
        except Exception as exc:
            self._error(exc)

    def relink_selected(self):
        ids = [j["id"] for j in self.rows if j["id"] in self.selected_ids() and j["status"] == "completed"]
        if not ids:
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose moved bundle or its new parent folder")
        if folder:
            self.start_task({"action": "relink", "db": str(self.store.path), "ids": ids, "root": folder})

    def search_transcripts(self):
        from .player import TranscriptSearch

        dialog = TranscriptSearch(self)
        dialog.exec()
        dialog.deleteLater()

    def verify_selected(self):
        jobs = [r for r in self.rows if r["id"] in self.selected_ids() and r["status"] == "completed"]
        if jobs:
            self.start_task({"action": "verify", "jobs": jobs})
        else:
            self.status.setText("Select completed items to verify.")

    def clean_partials(self):
        from .maintenance import staging

        try:
            ids = self.selected_ids()
            inventory = staging(self.store, ids)
            if not inventory:
                self.status.setText("No retained partial files for the selected jobs.")
                return
            details = "\n".join(f"{r['path']} ({r['bytes'] / 1024**2:.1f} MiB)" for r in inventory)
            if (
                QMessageBox.question(
                    self,
                    "Remove selected partial downloads?",
                    details + "\n\nCompleted media is retained. These jobs will download again from the beginning.",
                )
                == QMessageBox.StandardButton.Yes
            ):
                staging(self.store, ids, delete=True)
                self.status.setText("Removed selected idle jobs' partial downloads.")
        except Exception as exc:
            self._error(exc)

    def backup_queue(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Back up queue (contains private source links)", "videobot-backup.sqlite3", "Database (*.sqlite3)"
        )
        if path:
            try:
                self.store.backup(path)
                self.status.setText("Backed up queue and profiles. Media files are separate.")
            except Exception as exc:
                self._error(exc)

    def export_support(self):
        if not self.last_report:
            self.status.setText("Run Check dependencies first, then export the report.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export redacted diagnostics", "videobot-support.json", "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(
                    json.dumps(
                        public_data({"diagnostics": self.last_report, "activity": self.log.toPlainText()}), indent=2
                    ),
                    encoding="utf-8",
                )
            except Exception as exc:
                self._error(exc)

    def retry_inspection(self):
        if not self.failed_urls:
            self.status.setText("No failed URLs from the last inspection.")
            return
        self.urls.setPlainText("\n".join(self.failed_urls))
        self.status.setText("Failed links copied. Re-enter any signed query credentials before inspecting again.")

    def delete_profile(self):
        profiles = self.store.setting("profiles", {})
        profiles.pop(self.profile.currentText(), None)
        self.store.set_setting("profiles", profiles)
        self._refresh_profiles()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        data = event.mimeData()
        text = (
            "\n".join(u.toString() for u in data.urls() if u.scheme() in ("http", "https"))
            if data.hasUrls()
            else data.text()
        )
        if text.strip():
            self.urls.appendPlainText(text[: 1024 * 1024])
            self.focus_urls()
            event.acceptProposedAction()

    def _refresh_profiles(self):
        names = sorted(self.store.setting("profiles", {}))
        self.profile.clear()
        self.profile.addItems(names)
        self.profile.setCurrentIndex(-1)
        if hasattr(self, "quick_profile"):
            with QSignalBlocker(self.quick_profile):
                self.quick_profile.clear()
                self.quick_profile.addItems(names)
                self.quick_profile.setCurrentIndex(-1)

    def load_profile(self):
        data = self.store.setting("profiles", {}).get(self.profile.currentText())
        if data:
            self._load_options(data)

    def save_profile(self):
        try:
            options = self.options()
            name, ok = QInputDialog.getText(self, "Save profile", "Profile name")
            if ok and name.strip():
                profiles = self.store.setting("profiles", {})
                profiles[name.strip()] = options.public_dict()
                self.store.set_setting("profiles", profiles)
                self._refresh_profiles()
        except Exception as exc:
            self._error(exc)

    def closeEvent(self, event):
        if self._store_closed:
            event.accept()
            return
        if self.worker and self.worker.isRunning():
            self.closing = True
            self.stop()
            event.ignore()
            return
        previous = self._thumbnail_reply
        self._thumbnail_reply = None
        if previous:
            previous.abort()
        try:
            self.store.set_setting("options", self.options().public_dict())
        except ValueError:
            pass
        self.store.set_setting("window_size", [self.width(), self.height()])
        self.store.set_setting("notifications", self.notifications.isChecked())
        self.store.close()
        self._store_closed = True
        event.accept()


def main():
    configure_tool_path()
    if len(sys.argv) > 2 and sys.argv[1] == "--worker-task":
        from .cli import main as cli_main

        return cli_main(["_task", sys.argv[2]])
    if len(sys.argv) == 3 and sys.argv[1] == "--background-queue":
        from .background import run

        run(sys.argv[2])
        return 0
    smoke_image = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--smoke-ui" else None
    app = QApplication(sys.argv[:1] if smoke_image else sys.argv)
    app.setApplicationName("VideoBot")
    app.setOrganizationName("ShadowfetchStudio")
    window = MainWindow()
    window.show()
    if smoke_image:
        smoke_job = os.environ.get("VIDEOBOT_SMOKE_JOB")
        if smoke_job:
            from .player import MediaDialog

            job = next(j for j in window.store.rows() if j["id"] == smoke_job)
            preview = MediaDialog(window, job)
            preview.show()
            preview.player.play()

            def capture():
                ok = preview.player.duration() > 0 and preview.player.position() > 0
                preview.grab().save(smoke_image)
                preview.close()
                window.close()
                app.exit(0 if ok else 1)

            QTimer.singleShot(2000, capture)
        else:

            def capture():
                window.grab().save(smoke_image)
                window.close()

            QTimer.singleShot(300, capture)
    result = app.exec()
    # Destroy widgets while QApplication and the Python bindings are still alive.
    # Frozen Linux/Windows builds otherwise crash in PySide atexit cleanup.
    delete(window)
    return result


if __name__ == "__main__":
    sys.exit(main())

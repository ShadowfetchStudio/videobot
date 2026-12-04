"""VideoBot desktop: inspect, select, queue, recover."""

import json
import shutil
import os
import time
import sys
from dataclasses import asdict
from pathlib import Path

from collections import OrderedDict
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
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .engine import default_profiles
from .models import Candidate, Options
from .runtime import configure_tool_path, public_data, redact
from .library import export_library
from .storage import Store
from .table import StableTable
from .worker import TaskWorker


def _build_style(p):
    return f"""
QWidget {{ background:{p["bg"]}; color:{p["fg"]}; font-size:13px; }}
QMainWindow, QScrollArea {{ background:{p["bg"]}; border:0; }}
QFrame#quickBar, QFrame#previewCard {{ background:{p["card"]}; border:1px solid {p["border"]}; border-radius:10px; }}
QFrame#quickBar QLabel, QFrame#previewCard QLabel {{ background:transparent; }}
QGroupBox {{ background:{p["card"]}; border:1px solid {p["border"]}; border-radius:10px; margin-top:12px; padding:14px 10px 10px; font-weight:600; }}
QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 6px; color:{p["title"]}; }}
QPushButton {{ background:{p["btn"]}; color:{p["fg"]}; border:1px solid {p["btn_b"]}; border-radius:7px; padding:7px 13px; font-weight:500; }}
QPushButton:hover {{ background:{p["btn_h"]}; border-color:{p["btn_hb"]}; }}
QPushButton:pressed {{ background:{p["btn_p"]}; }}
QPushButton:disabled {{ color:{p["dis_fg"]}; background:{p["dis_bg"]}; border-color:{p["dis_b"]}; }}
QPushButton#primary {{ background:{p["pri"]}; color:#ffffff; border-color:{p["pri_b"]}; font-weight:600; }}
QPushButton#primary:hover {{ background:{p["pri_h"]}; border-color:{p["pri_hb"]}; }}
QPushButton#primary:disabled {{ background:{p["pri_d"]}; color:{p["pri_dfg"]}; border-color:{p["pri_db"]}; }}
QPushButton#accent {{ background:{p["acc"]}; color:{p["acc_fg"]}; border-color:{p["acc_b"]}; font-weight:600; }}
QPushButton#accent:hover {{ background:{p["acc_h"]}; border-color:{p["acc_hb"]}; }}
QPushButton#accent:disabled {{ background:{p["acc_d"]}; color:{p["acc_dfg"]}; border-color:{p["acc_db"]}; }}
QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTableWidget,QTableView,QTreeView {{ background:{p["inp"]}; color:{p["fg"]}; border:1px solid {p["inp_b"]}; border-radius:7px; padding:6px 8px; selection-background-color:{p["sel"]}; selection-color:{p["sel_fg"]}; }}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus {{ border-color:{p["pri"]}; }}
QHeaderView::section {{ background:{p["hdr"]}; color:{p["title"]}; padding:7px 8px; border:0; border-bottom:1px solid {p["border"]}; font-weight:600; }}
QTableWidget::item,QTableView::item {{ padding:4px 6px; }}
QProgressBar {{ background:{p["card"]}; border:1px solid {p["inp_b"]}; border-radius:6px; text-align:center; min-height:18px; }}
QProgressBar::chunk {{ background:{p["pri"]}; border-radius:5px; }}
QTabWidget::pane {{ border:1px solid {p["border"]}; border-radius:10px; background:{p["pane"]}; top:-1px; }}
QTabBar::tab {{ padding:9px 18px; margin-right:4px; background:{p["tab"]}; color:{p["muted"]}; border:1px solid {p["border"]}; border-bottom:0; border-top-left-radius:8px; border-top-right-radius:8px; font-weight:500; }}
QTabBar::tab:selected {{ background:{p["tab_s"]}; color:{p["tab_sfg"]}; border-color:{p["pri"]}; font-weight:600; }}
QTabBar::tab:hover:!selected {{ background:{p["tab_h"]}; color:{p["fg"]}; }}
QCheckBox::indicator {{ width:16px; height:16px; border:1px solid {p["chk_b"]}; border-radius:4px; background:{p["inp"]}; }}
QCheckBox::indicator:checked {{ background:{p["pri"]}; border:2px solid {p["chk_c"]}; }}
QLabel#muted {{ color:{p["muted"]}; }}
QLabel#pill {{ background:{p["pill"]}; color:{p["pill_fg"]}; border:1px solid {p["btn_b"]}; border-radius:11px; padding:3px 10px; font-size:12px; }}
QLabel#thumbBox {{ background:{p["thumb"]}; border:1px solid {p["border"]}; border-radius:7px; color:{p["muted"]}; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{p["scr"]}; border-radius:4px; min-height:24px; }}
QScrollBar::handle:vertical:hover {{ background:{p["scr_h"]}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
"""


_PALETTE_KEYS = (
    "bg fg card border title btn btn_b btn_h btn_hb btn_p dis_fg dis_bg dis_b "
    "pri pri_b pri_h pri_hb pri_d pri_dfg pri_db acc acc_fg acc_b acc_h acc_hb acc_d acc_dfg acc_db "
    "inp inp_b sel sel_fg hdr pane tab tab_s tab_sfg tab_h chk_b chk_c muted pill pill_fg thumb scr scr_h"
).split()


def _palette(vals):
    return _build_style(dict(zip(_PALETTE_KEYS, vals.split())))


STYLE = _palette(
    "#0d1018 #e6ecf7 #141926 #263047 #b8c4db #1e2638 #33405e #29344d #4b5d85 #182030 #67728a #141824 #222a3d "
    "#7c5cff #967cff #8d71ff #aa95ff #272140 #7f87a0 #352f52 #1b3832 #9df2d5 #2d6a5c #234a41 #3d8a78 #141d1c #5a706b #22302d "
    "#121723 #28334d #4c3c82 #ffffff #182032 #101420 #151b2a #1d2438 #ffffff #1a2234 #6b7a99 #c9bcff #9aa7c0 #172033 #b9c7e2 #0d1018 #2e3a56 #44557c"
)
LIGHT_STYLE = _palette(
    "#f4f6fb #151e30 #ffffff #d5dceb #4b5a78 #eef1f8 #cbd4e6 #e2e7f4 #aebbd6 #d7dfef #94a0b8 #f2f4f9 #e0e5f0 "
    "#6344e8 #5335d4 #7356f0 #6344e8 #c6bcf0 #f4f2fc #c6bcf0 #e6f6f0 #0f6b50 #9fdac5 #d4efe5 #7dcab0 #edf5f2 #8aaea1 #d7e8e2 "
    "#ffffff #cbd4e6 #d8d0fb #151e30 #eef1f8 #ffffff #e9edf6 #ffffff #151e30 #dfe6f5 #9aa8c4 #c6bcf0 #5b6985 #eef1f8 #33415e #f0f3f9 #c2cde2 #9aa8c4"
)


def _format_duration(seconds):
    if not seconds:
        return "Unknown"
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class MainWindow(QMainWindow):
    def __init__(self, db_path=None):
        super().__init__()
        self.setWindowTitle(f"VideoBot {__version__}")
        self.setWindowIcon(QIcon(str(Path(__file__).parent / "assets/videobot.svg")))
        self.setMinimumSize(840, 620)
        self._store_closed = self.closing = False
        self.store = Store(db_path)
        self.store.recover()
        self.worker = self._thumbnail_reply = self._tools_cache = self._jobs_fp = self.editing_job = (
            self.last_report
        ) = None
        self.action_buttons, self.candidates, self.checked_rows = {}, [], set()
        self._thumb_cache, self.last_removed, self.failed_urls = OrderedDict(), [], []
        self.network = QNetworkAccessManager(self)
        QImageReader.setAllocationLimit(32)
        self._build()
        self._load_options(self.store.setting("options", Options().public_dict()))
        if self.store.setting("profiles") is None:
            self.store.set_setting("profiles", default_profiles())
        self._refresh_profiles()
        self.refresh_jobs()
        self.theme.setCurrentText(self.store.setting("theme", "Dark"))
        self.apply_theme()
        self.tool_path.setText(self.store.setting("tool_path", ""))
        self.set_tool_path()
        self.scheduler = QTimer(self, interval=5000)
        self.scheduler.timeout.connect(self.scheduler_tick)
        self.scheduler.start()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        shortcuts = [
            ("Ctrl+L", self.focus_urls),
            ("Ctrl+Return", self.inspect),
            ("Ctrl+R", self.run_queue),
            ("Ctrl+F", self.focus_search),
            ("Escape", self.stop),
            *((f"Ctrl+{i + 1}", lambda idx=i: self.tabs.setCurrentIndex(idx)) for i in range(4)),
        ]
        for seq, cb in shortcuts:
            QShortcut(QKeySequence(seq), self).activated.connect(cb)
        self.status.setText("Ready.")
        self.setAcceptDrops(True)
        size = self.store.setting("window_size", [1100, 760])
        area = self.screen().availableGeometry()
        self.resize(min(size[0], area.width() - 40), min(size[1], area.height() - 60))

    def _combo(self, items):
        box = QComboBox()
        box.addItems(items)
        return box

    def _spin(self, lo, hi, *, dbl=False, suffix="", special=""):
        box = QDoubleSpinBox() if dbl else QSpinBox()
        box.setRange(lo, hi)
        if suffix:
            box.setSuffix(suffix)
        if special:
            box.setSpecialValueText(special)
        return box

    def _line(self, placeholder="", max_len=0):
        edit = QLineEdit()
        if placeholder:
            edit.setPlaceholderText(placeholder)
        if max_len:
            edit.setMaxLength(max_len)
        return edit

    def _hbox(self, *widgets, stretch=False):
        row = QHBoxLayout()
        for w in widgets:
            row.addWidget(w)
        if stretch:
            row.addStretch()
        return row

    def _label(self, text="", *, muted=False, wrap=False, plain=False, obj=""):
        lbl = QLabel(text)
        if muted or obj:
            lbl.setObjectName("muted" if muted else obj)
        if wrap:
            lbl.setWordWrap(True)
        if plain:
            lbl.setTextFormat(Qt.TextFormat.PlainText)
        return lbl

    def _scroll(self, widget, min_w=0, no_hbar=False):
        area = QScrollArea(widgetResizable=True)
        if min_w:
            area.setMinimumWidth(min_w)
        if no_hbar:
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(widget)
        return area

    def _form_group(self, title, rows):
        group = QGroupBox(title)
        form = QFormLayout(group)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for row in rows:
            if isinstance(row, tuple) and len(row) == 3:
                attr, lbl, w = row
                setattr(self, attr, w)
                form.addRow(lbl, w) if lbl else form.addRow(w)
            elif isinstance(row, tuple):
                form.addRow(*row)
            else:
                form.addRow(row)
        return group

    def _buttons(self, *items, stretch=False):
        return self._hbox(*(self.button(*x) if isinstance(x, tuple) else x for x in items), stretch=stretch)

    def _exec_dialog(self, dialog):
        res = dialog.exec()
        dialog.deleteLater()
        return res

    def _abort_thumb(self):
        if self._thumbnail_reply:
            reply, self._thumbnail_reply = self._thumbnail_reply, None
            reply.abort()

    def button(self, text, action, primary=False, accent=False):
        button = QPushButton(text)
        button.clicked.connect(action)
        self.action_buttons.setdefault(getattr(action, "__name__", text), []).append(button)
        if primary or accent:
            button.setObjectName("primary" if primary else "accent")
        return button

    def _search_table(self, placeholder, headers):
        search = self._line(placeholder)
        search.setClearButtonEnabled(True)
        search.textChanged.connect(self.refresh_jobs)
        summary = self._label(wrap=True)
        table = StableTable(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.selectionModel().selectionChanged.connect(self.update_actions)
        return search, summary, table

    def _build(self):
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)
        title = self._label("VideoBot")
        title.setStyleSheet("font-size:24px;font-weight:700;letter-spacing:-0.3px;")
        self.readiness = self._label(obj="pill")
        header = self._buttons(
            title,
            self._label("Workflow Studio", muted=True),
            stretch=True,
        )
        header.setSpacing(10)
        for item in (
            self.readiness,
            ("Check tools", self.show_diagnostics),
            ("Settings", lambda: self.tabs.setCurrentIndex(3)),
            ("Help", lambda: QDesktopServices.openUrl(QUrl("https://github.com/ShadowfetchStudio/videobot#readme"))),
        ):
            header.addWidget(self.button(*item) if isinstance(item, tuple) else item)
        layout.addLayout(header)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        discover = QWidget()
        d = QVBoxLayout(discover)
        d.setContentsMargins(14, 12, 14, 12)
        d.setSpacing(10)

        # Inline Quick-Workflow Bar: pick profile, folder, or open full settings without leaving Tab 1.
        quick_bar = QFrame(objectName="quickBar")
        qb = QHBoxLayout(quick_bar)
        qb.setContentsMargins(10, 8, 10, 8)
        qb.setSpacing(8)
        self.quick_profile = QComboBox(
            accessibleName="Quick output profile", placeholderText="Choose preset…", minimumWidth=145
        )
        self.quick_profile.activated.connect(self.apply_quick_profile)
        self.output_summary = self._label(muted=True)
        for w, s in (
            (QLabel("Preset:"), 0),
            (self.quick_profile, 0),
            (self.output_summary, 1),
            (self.button("Folder…", self.browse_destination), 0),
            (self.button("All options…", lambda: self.tabs.setCurrentIndex(3)), 0),
        ):
            qb.addWidget(w, s)
        d.addWidget(quick_bar)

        self.urls = QPlainTextEdit(
            placeholderText="Paste or drop video, playlist, channel, or gallery URLs — one per line", maximumHeight=82
        )
        d.addWidget(self.urls)
        self.inspect_btn = self.button("Inspect URLs", self.inspect, True)
        self.quick_dl_btn = self.button("Quick Download", self.quick_download, accent=True)
        self.quick_dl_btn.setToolTip("Inspect, queue, and download immediately using the active preset")
        self.retry_urls_btn = self.button("Review failed URLs", self.retry_inspection)
        self.checked_count = self._label(muted=True)
        toolbar = self._buttons(
            self.inspect_btn,
            self.quick_dl_btn,
            ("Paste", self.paste_urls),
            ("Import file", self.import_urls),
            ("Clear", self.urls.clear),
            self.retry_urls_btn,
            stretch=True,
        )
        toolbar.setSpacing(8)
        for w in (
            self.checked_count,
            self.button("All", lambda: self.select_all(True)),
            self.button("None", lambda: self.select_all(False)),
        ):
            toolbar.addWidget(w)
        d.addLayout(toolbar)
        self.preview = QTableWidget(0, 5)
        self.preview.setHorizontalHeaderLabels(["Save", "Title / source", "Duration", "Available formats", "Creator"])
        self.preview.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col, width in ((0, 55), (2, 75), (3, 145), (4, 120)):
            self.preview.setColumnWidth(col, width)
        self.preview.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview.itemSelectionChanged.connect(self.preview_selected)
        self.preview.itemChanged.connect(self.preview_item_changed)
        d.addWidget(self.preview, 1)

        preview_card = QFrame(objectName="previewCard")
        detail = QHBoxLayout(preview_card)
        detail.setContentsMargins(10, 8, 10, 8)
        detail.setSpacing(12)
        self.thumb = self._label("Thumbnail", obj="thumbBox")
        self.thumb.setFixedSize(160, 90)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details = self._label(
            "Inspect URLs to preview & select items, or use Quick Download for one-step capture.", wrap=True, plain=True
        )
        detail.addWidget(self.thumb)
        detail.addWidget(self.details, 1)
        action_col = QVBoxLayout(spacing=6)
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
        self.search, self.queue_summary, self.jobs = self._search_table(
            "Search title, source, project, tags or error…",
            ["Title", "Status", "Tries", "Output / error", "ID", "Priority", "Scheduled"],
        )
        self.status_filter = self._combo(
            ["All active", "queued", "running", "failed", "cancelled", "completed", "Removed"]
        )
        self.status_filter.currentTextChanged.connect(self.refresh_jobs)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.status_filter)
        q.addLayout(filters)
        q.addWidget(self.queue_summary)
        q.addWidget(self.jobs)
        self.run_btn = self.button("Run queue", self.run_queue, True)
        q.addLayout(
            self._buttons(
                self.run_btn,
                ("Retry selected", self.retry_selected),
                ("Run selected", self.run_selected),
                ("Edit settings", self.edit_selected),
                ("Remove records", self.remove_selected),
                ("Undo remove", self.undo_remove),
            )
        )
        self.auto_run = QCheckBox("Auto-run due jobs (app must stay open)")
        q.addLayout(
            self._buttons(
                ("Priority / schedule", self.organize_selected),
                ("Restore selected", self.restore_selected),
                self.auto_run,
                ("Clean partials", self.clean_partials),
                stretch=True,
            )
        )
        self.tabs.addTab(queue, "2  Queue")
        library = QWidget()
        lib = QVBoxLayout(library)
        self.library_search, self.library_summary, self.library = self._search_table(
            "Find saved media by title, project or tags…", ["Title", "Project", "Tags", "Folder", "ID"]
        )
        self.library.doubleClicked.connect(lambda *_: self.play_selected())
        for w in (self.library_search, self.library_summary, self.library):
            lib.addWidget(w)
        lib.addLayout(
            self._buttons(
                ("Preview / clip / transcribe", self.play_selected, True),
                ("Open folder", self.open_output),
                ("Verify files", self.verify_selected),
                ("Export JSON / CSV", self.export_manifest),
            )
        )
        lib.addLayout(
            self._buttons(
                ("Copy path", self.copy_selected_path),
                ("Copy JSON", self.copy_selected_json),
                ("Relink moved media…", self.relink_selected),
                ("Search all transcripts…", self.search_transcripts),
                ("Export collection…", self.export_collection),
            )
        )
        self.tabs.addTab(library, "3  Library")
        left_layout.addWidget(self.tabs)
        self.status = self._label("Ready", wrap=True, plain=True)
        self.status.setMaximumHeight(60)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.stop_btn = self.button("Stop / pause", self.stop)
        self.stop_btn.setEnabled(False)
        progress = self._hbox(self.progress, self.stop_btn)
        self.log = QPlainTextEdit(readOnly=True, maximumBlockCount=1200, visible=False)
        self.log.setMaximumHeight(110)
        self.log_toggle = QCheckBox("Show activity log")
        self.log_toggle.setMinimumHeight(30)
        self.log_toggle.toggled.connect(self.log.setVisible)
        right = QWidget()
        r = QVBoxLayout(right)
        r.setContentsMargins(5, 5, 5, 5)
        profiles = QHBoxLayout()
        self.profile = QComboBox(accessibleName="Output profile", placeholderText="Saved profiles")
        profiles.addWidget(self.profile, 1)
        for label, fn in (("Load", self.load_profile), ("Save", self.save_profile), ("Delete", self.delete_profile)):
            profiles.addWidget(self.button(label, fn))
        r.addLayout(profiles)
        self.destination = QLineEdit()
        self.audio = QCheckBox("Audio only")
        self.audio.toggled.connect(lambda c: (self.quality.setEnabled(not c), self.container.setEnabled(not c)))
        self.metadata = QCheckBox("Embed metadata")
        self.metadata.setChecked(True)
        r.addWidget(
            self._form_group(
                "Output",
                [
                    QLabel("Destination folder"),
                    self._hbox(self.destination, self.button("…", self.browse_destination)),
                    (
                        "quality",
                        "Max resolution",
                        self._combo(["best", "2160", "1440", "1080", "720", "480", "360", "worst"]),
                    ),
                    ("container", "Container", self._combo(["native", "mp4", "webm"])),
                    self.audio,
                    ("audio_format", "Audio format", self._combo(["mp3", "m4a", "flac", "wav", "opus"])),
                    ("audio_bitrate", "Lossy bitrate (kbps)", self._combo(["64", "96", "128", "192", "256", "320"])),
                    ("project", "Project", self._line(max_len=120)),
                    ("tags", "Tags", self._line("research, interview, reference", max_len=500)),
                    ("editing", "", QCheckBox("Editing-compatible H.264/AAC")),
                    self._label(
                        "Editing mode transcodes video: slower, with a new encoding. Each job gets its own folder and provenance manifest.",
                        muted=True,
                        wrap=True,
                    ),
                    ("subtitles", "Subtitle languages", self._line("en,es or all")),
                    ("auto_subs", "", QCheckBox("Include automatic captions")),
                    ("thumbnail", "", QCheckBox("Save thumbnail")),
                    self.metadata,
                    ("segment", "", QCheckBox("Download a time range")),
                    ("start_time", "Start", self._spin(0, 864000, dbl=True, suffix=" s")),
                    ("end_time", "End", self._spin(0, 864000, dbl=True, suffix=" s")),
                    ("accurate", "", QCheckBox("Accurate range (re-encode; full source transfer)")),
                    ("rights", "Rights notes", QLineEdit()),
                ],
            )
        )
        r.addWidget(
            self._form_group(
                "Limits",
                [
                    ("pages", "Page budget", self._spin(1, 10000)),
                    ("items", "Item budget", self._spin(1, 100000)),
                    ("size", "Maximum job size", self._spin(0.01, 10000, dbl=True, suffix=" GiB")),
                    ("reserve", "Free-space reserve", self._spin(0, 10000, dbl=True, suffix=" GiB")),
                    ("retries", "Transfer retries", self._spin(0, 10)),
                    ("delay", "Success cooldown", self._spin(5, 3600, dbl=True, suffix=" s")),
                    ("bandwidth", "Bandwidth limit", self._spin(0, 1000000, suffix=" KiB/s", special="Unlimited")),
                ],
            )
        )
        self.cookie_file = QLineEdit()
        r.addWidget(
            self._form_group(
                "Authentication · this session only",
                [
                    (
                        "cookie_browser",
                        "Use browser cookies",
                        self._combo(["", "chrome", "chromium", "firefox", "edge", "brave", "safari"]),
                    ),
                    ("Or cookie file", self._hbox(self.cookie_file, self.button("…", self.browse_cookies))),
                    self._label(
                        "Choose an account only when needed. Cookies are not saved in profiles or exported manifests. Browser access may prompt for OS permission.",
                        muted=True,
                        wrap=True,
                    ),
                ],
            )
        )
        self.apply_edit_btn = self.button("Apply changes to selected job", self.apply_job_edit, True)
        self.apply_edit_btn.setVisible(False)
        r.addStretch()
        settings_page = QWidget()
        settings_layout = QHBoxLayout(settings_page)
        settings_layout.addWidget(self._scroll(right, min_w=400, no_hbar=True), 2)
        setup_widget = QWidget()
        setup = QVBoxLayout(setup_widget)
        setup.setContentsMargins(12, 12, 12, 12)
        self.cancel_edit_btn = self.button("Cancel job edit", self.cancel_job_edit)
        self.cancel_edit_btn.setVisible(False)
        self.tool_path = self._line("Optional folder containing ffmpeg / ffprobe")
        self.tool_path.setAccessibleName("Media tools folder")
        self.tool_path.editingFinished.connect(self.apply_tools_path)
        self.theme = self._combo(["Dark", "Light", "System"])
        self.theme.currentTextChanged.connect(self.apply_theme)
        self.notifications = QCheckBox("Notify when a queue run finishes")
        self.notifications.setChecked(self.store.setting("notifications", True))
        setup_items = [
            self._label(
                "Output settings apply to newly queued items. Use Queue → Edit settings to change an existing idle job.",
                wrap=True,
            ),
            self.apply_edit_btn,
            self.cancel_edit_btn,
            ("Check dependencies", self.show_diagnostics, True),
            ("Export support report", self.export_support),
            ("Back up queue && profiles", self.backup_queue),
            ("Recovery / import bundles", self.recovery_center),
            ("Background queue…", self.background_settings),
            ("Watched sources…", self.watched_sources),
            QLabel("Media tools folder"),
            self.tool_path,
            ("Choose tools folder", self.choose_tools),
            QLabel("Appearance"),
            self.theme,
            self.notifications,
            (
                "Check releases",
                lambda: QDesktopServices.openUrl(QUrl("https://github.com/ShadowfetchStudio/videobot/releases/latest")),
            ),
        ]
        for item in setup_items:
            setup.addWidget(self.button(*item) if isinstance(item, tuple) else item)
        setup.addStretch()
        settings_layout.addWidget(self._scroll(setup_widget, min_w=250), 1)
        self.tabs.addTab(settings_page, "4  Settings")
        self.tabs.currentChanged.connect(self.update_context)
        layout.addWidget(left, 1)
        layout.addWidget(self.status)
        layout.addLayout(progress)
        layout.addWidget(self.log_toggle)
        layout.addWidget(self.log)
        self.setCentralWidget(body)

    _OPT_SPECS = [
        tuple(p.split(":"))
        for p in (
            "destination:destination:t project:project:t tags:tags:t subtitles:subtitles:t rights:rights_notes:t "
            "quality:quality:c container:container:c audio_format:audio_format:c "
            "audio:audio_only:b accurate:accurate_range:b auto_subs:automatic_subtitles:b "
            "thumbnail:thumbnail:b metadata:embed_metadata:b editing:editing_compatible:b "
            "pages:max_pages:v items:max_items:v retries:retries:v delay:cooldown:v"
        ).split()
    ]
    _OPT_GET = {"t": "text", "c": "currentText", "b": "isChecked", "v": "value"}
    _OPT_SET = {"t": "setText", "c": "setCurrentText", "b": "setChecked", "v": "setValue"}

    def options(self):
        kw = {opt: getattr(getattr(self, attr), self._OPT_GET[k])() for attr, opt, k in self._OPT_SPECS}
        kw.update(
            audio_bitrate=int(self.audio_bitrate.currentText()),
            rate_limit=self.bandwidth.value() * 1024,
            segment_start=self.start_time.value() if self.segment.isChecked() else None,
            segment_end=self.end_time.value() if self.segment.isChecked() else None,
            max_bytes=int(self.size.value() * 1024**3),
            min_free_bytes=int(self.reserve.value() * 1024**3),
            cookie_file=self.cookie_file.text(),
            cookie_browser=self.cookie_browser.currentText(),
        )
        return Options(**kw).validate()

    def _load_options(self, data):
        o = Options(**{k: v for k, v in data.items() if k in Options.__dataclass_fields__})
        for attr, opt, k in self._OPT_SPECS:
            getattr(getattr(self, attr), self._OPT_SET[k])(getattr(o, opt))
        self.quality.setEnabled(not o.audio_only)
        self.container.setEnabled(not o.audio_only)
        self.audio_bitrate.setCurrentText(str(o.audio_bitrate))
        self.bandwidth.setValue(o.rate_limit // 1024)
        self.segment.setChecked(o.segment_start is not None)
        self.start_time.setValue(o.segment_start or 0)
        self.end_time.setValue(o.segment_end or 0)
        self.size.setValue(o.max_bytes / 1024**3)
        self.reserve.setValue(o.min_free_bytes / 1024**3)
        self.update_context()

    def _error(self, exc):
        self.log.appendPlainText(redact(exc))
        QMessageBox.warning(self, "VideoBot", redact(exc))

    def browse_destination(self):
        if path := QFileDialog.getExistingDirectory(self, "Save media to", self.destination.text()):
            self.destination.setText(path)
            self.update_context()

    def paste_urls(self):
        if not (text := QApplication.clipboard().text().strip()):
            return self.status.setText("Clipboard does not contain any text.")
        existing = self.urls.toPlainText().strip()
        self.urls.setPlainText((existing + "\n" + text) if existing else text)
        self.focus_urls()
        self.status.setText("Pasted URLs from clipboard.")

    def _apply_profile(self, box, announce=False):
        name = box.currentText()
        data = self.store.setting("profiles", {}).get(name)
        if data:
            self._load_options(data)
            if announce:
                self.status.setText(f"Applied preset: {name}")

    def apply_quick_profile(self):
        self._apply_profile(self.quick_profile, announce=True)

    def _prepare_urls(self):
        urls = [line.strip() for line in self.urls.toPlainText().splitlines() if line.strip()]
        if not urls:
            raise ValueError("Paste at least one URL.")
        options = self.options()
        self.store.set_setting("options", options.public_dict())
        self.failed_urls = []
        return urls, options

    def quick_download(self):
        if self.worker is not None:
            return
        try:
            urls, options = self._prepare_urls()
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
        paths = [j["output"] for j in self.rows if j["id"] in ids and j["output"]]
        if not paths:
            return self.status.setText("Select a completed item to copy its output folder path.")
        QApplication.clipboard().setText("\n".join(paths))
        self.status.setText(f"Copied {len(paths)} output path(s) to clipboard.")

    def copy_selected_json(self):
        ids = set(self.selected_ids())
        items = [
            public_data(
                {
                    "job_id": j["id"],
                    "title": j["candidate"].get("title", ""),
                    "output": j["output"],
                    "manifest": str(Path(j["output"]) / "manifest.json") if j["output"] else "",
                    "project": j["options"].get("project", ""),
                    "tags": j["options"].get("tags", ""),
                }
            )
            for j in self.rows
            if j["id"] in ids and j["status"] == "completed"
        ]
        if not items:
            return self.status.setText("Select completed items to copy their workflow JSON.")
        QApplication.clipboard().setText(
            json.dumps(items[0] if len(items) == 1 else items, indent=2, ensure_ascii=False)
        )
        self.status.setText(f"Copied workflow JSON for {len(items)} item(s) to clipboard.")

    def browse_cookies(self):
        if path := QFileDialog.getOpenFileName(self, "Choose a Netscape-format cookie file")[0]:
            self.cookie_file.setText(path)
            self.cookie_browser.setCurrentIndex(0)

    def import_urls(self):
        if path := QFileDialog.getOpenFileName(self, "Import URLs", filter="Text files (*.txt);;All files (*)")[0]:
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
            urls, options = self._prepare_urls()
            self.candidates = []
            self.checked_rows.clear()
            self.preview.setRowCount(0)
            self._abort_thumb()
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
        with QSignalBlocker(self.preview):
            self.preview.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Checked)
            self.preview.setItem(row, 0, check)
            self.checked_rows.add(row)
            fmts = sorted(
                {
                    (int(f["height"]) if str(f.get("height") or "").isdigit() else 0, f.get("ext") or "")
                    for f in candidate.formats
                },
                key=lambda x: (-x[0], x[1]),
            )
            fmt_text = (
                ", ".join(f"{f'{h}p' if h else 'audio'} {ext}".strip() for h, ext in fmts) or "Resolved at download"
            )
            for col, val in enumerate(
                (
                    candidate.title or redact(candidate.url),
                    _format_duration(candidate.duration),
                    fmt_text,
                    candidate.creator,
                ),
                1,
            ):
                self.preview.setItem(row, col, QTableWidgetItem(val))
        if row == 0:
            self.preview.setCurrentCell(0, 1)
        self.update_actions()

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
        self._abort_thumb()
        if not candidate.thumbnail.startswith(("https://", "http://")):
            return
        if (cached := self._thumb_cache.get(candidate.thumbnail)) is not None:
            self._thumb_cache.move_to_end(candidate.thumbnail)
            return self.thumb.setPixmap(cached)
        req = QNetworkRequest(QUrl(candidate.thumbnail))
        req.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy
        )
        req.setTransferTimeout(8000)
        reply = self.network.get(req)
        self._thumbnail_reply = reply
        reply.downloadProgress.connect(lambda d, t: reply.abort() if max(d, t) > 2 * 1024**2 else None)

        def loaded():
            active = self._thumbnail_reply is reply
            if active:
                self._thumbnail_reply = None
            if active and self.preview.currentRow() == row:
                data, pixmap = reply.readAll(), QPixmap()
                if len(data) <= 2 * 1024**2 and pixmap.loadFromData(data):
                    scaled = pixmap.scaled(
                        160, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                    )
                    self._thumb_cache[candidate.thumbnail] = scaled
                    if len(self._thumb_cache) > 64:
                        self._thumb_cache.popitem(last=False)
                    self.thumb.setPixmap(scaled)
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
            checked_ids, added, checked = set(), 0, 0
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
                    j["id"]
                    for j in self.rows
                    if j["id"] in checked_ids and j["status"] == "queued" and j["not_before"] <= now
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
        choice = self.status_filter.currentText()
        fp = (self.store.jobs_fingerprint(), choice, self.search.text(), self.library_search.text())
        if fp == self._jobs_fp and hasattr(self, "rows") and choice != "Removed":
            return self.update_actions()
        self._jobs_fp = fp
        self.rows = self.store.rows()
        query = self.search.text().casefold()

        def matches(j, text):
            fields = (
                j["candidate"]["title"],
                j["candidate"]["url"],
                j["options"].get("project", ""),
                j["options"].get("tags", ""),
                j["error"],
            )
            return text in " ".join(str(v) for v in fields).casefold()

        source = self.store.rows(include_removed=True) if choice == "Removed" else self.rows
        visible = [
            j
            for j in source
            if matches(j, query)
            and (
                j["removed"]
                if choice == "Removed"
                else j["status"] == choice
                if choice != "All active"
                else j["status"] != "completed"
            )
        ]
        self.jobs.replace_rows(
            [
                [
                    j["candidate"]["title"] or redact(j["candidate"]["url"]),
                    j["status"],
                    str(j["attempts"]),
                    j["error"] or j["output"],
                    j["id"],
                    str(j["priority"]),
                    time.strftime("%b %d %H:%M", time.localtime(j["not_before"])) if j["not_before"] else "Now",
                ]
                for j in visible
            ]
        )
        counts = {
            s: sum(r["status"] == s for r in self.rows)
            for s in ("queued", "running", "failed", "cancelled", "completed")
        }
        self.queue_summary.setText(
            " · ".join(f"{n} {s}" for s, n in counts.items())
            if self.rows
            else "Your queue is empty. Add sources, inspect them, then queue the items you want."
        )
        saved = [
            j for j in self.rows if j["status"] == "completed" and matches(j, self.library_search.text().casefold())
        ]
        self.library.replace_rows(
            [
                [
                    j["candidate"]["title"] or "Untitled",
                    j["options"].get("project", ""),
                    j["options"].get("tags", ""),
                    j["output"],
                    j["id"],
                ]
                for j in saved
            ]
        )
        active_q = sum(counts[s] for s in ("queued", "running", "failed", "cancelled"))
        self.tabs.setTabText(1, f"2  Queue ({active_q})" if active_q else "2  Queue")
        self.tabs.setTabText(2, f"3  Library ({counts['completed']})" if counts["completed"] else "3  Library")
        self.update_actions()
        self.library_summary.setText(
            f"{len(saved)} saved item(s). {len(self.library.selectionModel().selectedRows())} selected. Double-click to preview, mark a clip or transcribe."
            if saved
            else "Your saved media will appear here after a download completes. Sources and checksums travel with every bundle."
        )

    def _store_action(self, method, ids):
        getattr(self.store, method)(ids)
        self.refresh_jobs()

    def retry_selected(self):
        self._store_action("retry", self.selected_ids())

    def remove_selected(self):
        self.last_removed = self.selected_ids()
        self._store_action("remove", self.last_removed)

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
        elif kind in ("diagnostics", "verification", "relink"):
            if kind == "diagnostics":
                self.last_report = event["report"]
                msg = json.dumps(self.last_report, indent=2)
            elif kind == "verification":
                msg = f"{event['job_id']}: {'Verified' if event['ok'] else '; '.join(event['errors'])}"
            else:
                msg = f"{event['job_id']}: " + ("Relinked to " + event["output"] if event["ok"] else event["error"])
            self.log.appendPlainText(msg)
            self.log_toggle.setChecked(True)
        elif kind == "log":
            self.log.appendPlainText(event.get("message", ""))
        elif kind == "progress":
            percent, speed, eta = event.get("percent"), event.get("speed"), event.get("eta")
            self.progress.setRange(0, 100 if percent is not None else 0)
            if percent is not None:
                self.progress.setValue(int(percent))
            phase = event.get("phase", "Downloading")
            self.status.setText(
                f"{phase} · {speed / 1024**2:.1f} MiB/s · ETA {eta:.0f}s" if speed and eta is not None else phase
            )
        elif kind == "phase":
            self.status.setText(event.get("phase", "Working").capitalize())
        elif kind in ("job", "queued"):
            self.refresh_jobs()
        elif kind in ("result", "error"):
            action = self.worker.request.get("action") if self.worker else ""
            if kind == "result" and action == "quick_download" and "completed" not in event:
                return
            status = event.get("status", "failed")
            self.progress.setRange(0, 100)
            self.progress.setValue(100 if status == "completed" else 0)
            summary = (
                f"{status.capitalize()}: {event.get('count', event.get('completed', 0))} item(s) completed/discovered"
            )
            if event.get("failed"):
                summary += f"; {event['failed']} failed"
            if action == "doctor" and self.last_report:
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
        self._tools_cache = None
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
        if self._tools_cache is None:
            missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
            rt = (
                "Deno"
                if shutil.which("deno")
                else "Node"
                if shutil.which("node")
                else "missing (needed for full YouTube support)"
            )
            self._tools_cache = ("Tools ready" if not missing else "Missing: " + ", ".join(missing)) + " · " + rt
        if hasattr(self, "readiness"):
            self.readiness.setText(self._tools_cache)
        self.update_actions()
        dest, home = self.destination.text(), str(Path.home())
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
        busy, ids, checked = self.worker is not None, set(self.selected_ids()), len(self.checked_rows)
        selected = [r for r in self.rows if r["id"] in ids]
        has_done = any(r["status"] == "completed" for r in selected)
        has_out = any(r["output"] for r in selected)
        has_urls = bool(self.urls.toPlainText().strip())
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
            "play_selected": has_done,
            "open_output": has_out,
            "copy_selected_path": has_out,
            "copy_selected_json": has_done,
            "verify_selected": not busy and has_done,
            "show_diagnostics": not busy,
            "relink_selected": not busy and has_done,
            "queue_selected": not busy and checked > 0,
            "download_selected": not busy and checked > 0,
            "inspect": not busy and has_urls,
            "quick_download": not busy and has_urls,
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

            p, r = self.style().standardPalette(), QPalette.ColorRole
            for role, c in (
                (r.Window, "#f4f6fb"),
                (r.WindowText, "#151e30"),
                (r.Base, "#ffffff"),
                (r.Text, "#151e30"),
                (r.ButtonText, "#151e30"),
            ):
                p.setColor(role, QColor(c))
            self.setPalette(p)
        else:
            self.setPalette(QApplication.palette())
        self.store.set_setting("theme", theme)

    def watched_sources(self):
        from .models import normalize_url

        dialog = QDialog(self)
        dialog.setWindowTitle("Watched sources — requires enabled background queue")
        form = QFormLayout(dialog)
        watches = self.store.setting("watched_sources", [])
        sources = self._combo([w["url"] for w in watches])
        url = self._line("Public playlist, channel or page URL")
        interval = self._spin(15, 10080)
        interval.setValue(60)
        for row in (
            ("Configured sources", sources),
            ("New source", url),
            ("Check every (minutes)", interval),
            (
                self._label(
                    "New media will be queued and downloaded using the current output settings. Up to 100 items per check; credentials are not saved. Existing items are deduplicated.",
                    wrap=True,
                ),
            ),
        ):
            form.addRow(*row)

        def add():
            try:
                normalized = normalize_url(url.text())
                if len(watches) >= 25 or any(w["url"] == normalized for w in watches):
                    raise ValueError("Source already exists or the 25-source limit has been reached.")
                watches.append(
                    {"url": normalized, "minutes": interval.value(), "options": self.options().public_dict()}
                )
                self.store.set_setting("watched_sources", watches)
                sources.addItem(normalized)
                url.clear()
            except Exception as exc:
                self._error(exc)

        def remove():
            if (i := sources.currentIndex()) >= 0:
                watches.pop(i)
                sources.removeItem(i)
                self.store.set_setting("watched_sources", watches)

        for lbl, fn in (
            ("Add source with current output settings", add),
            ("Remove selected watch", remove),
            ("Close", dialog.accept),
        ):
            form.addRow(self.button(lbl, fn))
        self._exec_dialog(dialog)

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
        if not (ids := self.selected_ids()):
            return self.status.setText("Select completed items in Library first.")
        if destination := QFileDialog.getSaveFileName(self, "New portable collection folder")[0]:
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
        layout.addWidget(
            self._label(
                "Import verified bundles, including clips retained after interruption. Existing records and media are preserved. To reconnect an existing item, use Library → Relink moved media.",
                wrap=True,
            )
        )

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
            target = (
                QFileDialog.getSaveFileName(dialog, "Restore to a NEW database", "", "SQLite (*.sqlite3)")[0]
                if source
                else ""
            )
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

        for lbl, fn in (
            ("Import verified bundles…", import_files),
            ("Restore backup into a new window…", restore),
            ("Close", dialog.reject),
        ):
            layout.addWidget(self.button(lbl, fn))
        self._exec_dialog(dialog)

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
        self._tools_cache = None
        original = getattr(self, "original_path", os.environ.get("PATH", ""))
        self.original_path = original
        folder = self.tool_path.text().strip()
        os.environ["PATH"] = folder + os.pathsep + original if folder and Path(folder).is_dir() else original
        self.store.set_setting("tool_path", folder)
        self.update_context()

    def run_selected(self):
        if ids := self.selected_ids():
            self.run_queue(ids)
        else:
            self.status.setText("Select one or more queued items first.")

    def scheduler_tick(self):
        if self._store_closed or self.closing or (self.worker and self.worker.isRunning()):
            return
        self.refresh_jobs()
        if self.auto_run.isChecked() and any(
            j["status"] == "queued" and j["not_before"] <= time.time() for j in self.rows
        ):
            self.run_queue()

    def stop(self):
        self.auto_run.setChecked(False)
        if self.worker:
            self.worker.stop()
            self.stop_btn.setEnabled(False)
            self.status.setText("Stopping safely… unfinished jobs can be retried.")

    def _set_edit_mode(self, job_id=None):
        self.editing_job = job_id
        for btn in (self.apply_edit_btn, self.cancel_edit_btn):
            btn.setVisible(job_id is not None)
        self.tabs.setCurrentIndex(3 if job_id is not None else 1)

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
        self._load_options(job["options"])
        self._set_edit_mode(job["id"])
        self.status.setText("Editing " + (job["candidate"]["title"] or job["id"]) + ". Apply changes when ready.")

    def cancel_job_edit(self):
        self._load_options(self.before_edit)
        self._set_edit_mode(None)
        self.status.setText("Job edit cancelled; queued settings were preserved.")

    def apply_job_edit(self):
        try:
            self.store.edit(self.editing_job, self.options())
            self._set_edit_mode(None)
            self.refresh_jobs()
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
        jobs = [j for j in self.rows if j["id"] in ids]
        priority = self._spin(-100, 100)
        priority.setValue(jobs[0]["priority"])
        change_priority, change_schedule = QCheckBox("Change priority"), QCheckBox("Change earliest start")
        date = QDateTimeEdit(
            QDateTime.fromSecsSinceEpoch(int(jobs[0]["not_before"]))
            if jobs[0]["not_before"]
            else QDateTime.currentDateTime()
        )
        date.setCalendarPopup(True)
        date.setDisplayFormat("yyyy-MM-dd HH:mm")
        priority.valueChanged.connect(lambda: change_priority.setChecked(True))
        date.dateTimeChanged.connect(lambda: change_schedule.setChecked(True))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        for row in (
            (change_priority,),
            ("Priority (higher runs first)", priority),
            (change_schedule,),
            ("Earliest start (local time)", date),
            (QLabel("Enable automatic run in Queue to start due jobs while VideoBot is open."),),
            (buttons,),
        ):
            form.addRow(*row)
        if self._exec_dialog(dialog):
            self.store.organize(
                ids,
                priority.value() if change_priority.isChecked() else None,
                date.dateTime().toSecsSinceEpoch() if change_schedule.isChecked() else None,
            )
            self.refresh_jobs()

    def undo_remove(self):
        ids, self.last_removed = self.last_removed, []
        self._store_action("restore", ids)

    def restore_selected(self):
        self._store_action("restore", self.selected_ids())

    def play_selected(self):
        try:
            job = next((r for r in self.rows if r["id"] in self.selected_ids() and r["status"] == "completed"), None)
            if job:
                from .player import MediaDialog

                self._exec_dialog(MediaDialog(self, job))
            else:
                self.status.setText("Select a completed item with an existing media file.")
        except Exception as exc:
            self._error(exc)

    def relink_selected(self):
        ids = [j["id"] for j in self.rows if j["id"] in self.selected_ids() and j["status"] == "completed"]
        if ids and (folder := QFileDialog.getExistingDirectory(self, "Choose moved bundle or its new parent folder")):
            self.start_task({"action": "relink", "db": str(self.store.path), "ids": ids, "root": folder})

    def search_transcripts(self):
        from .player import TranscriptSearch

        self._exec_dialog(TranscriptSearch(self))

    def verify_selected(self):
        if jobs := [r for r in self.rows if r["id"] in self.selected_ids() and r["status"] == "completed"]:
            self.start_task({"action": "verify", "jobs": jobs})
        else:
            self.status.setText("Select completed items to verify.")

    def clean_partials(self):
        from .maintenance import staging

        try:
            ids = self.selected_ids()
            inventory = staging(self.store, ids)
            if not inventory:
                return self.status.setText("No retained partial files for the selected jobs.")
            details = "\n".join(f"{r['path']} ({r['bytes'] / 1024**2:.1f} MiB)" for r in inventory)
            prompt = details + "\n\nCompleted media is retained. These jobs will download again from the beginning."
            if (
                QMessageBox.question(self, "Remove selected partial downloads?", prompt)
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
            return self.status.setText("Run Check dependencies first, then export the report.")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export redacted diagnostics", "videobot-support.json", "JSON (*.json)"
        )
        if path:
            try:
                payload = public_data({"diagnostics": self.last_report, "activity": self.log.toPlainText()})
                Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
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
        for box in (self.profile, getattr(self, "quick_profile", None)):
            if box is not None:
                with QSignalBlocker(box):
                    box.clear()
                    box.addItems(names)
                    box.setCurrentIndex(-1)

    def load_profile(self):
        self._apply_profile(self.profile)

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
            return event.accept()
        if self.worker and self.worker.isRunning():
            self.closing = True
            self.stop()
            return event.ignore()
        self._abort_thumb()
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

            preview = MediaDialog(window, next(j for j in window.store.rows() if j["id"] == smoke_job))
            preview.show()
            preview.player.play()
            QTimer.singleShot(
                2000,
                lambda: (
                    ok := preview.player.duration() > 0 and preview.player.position() > 0,
                    preview.grab().save(smoke_image),
                    preview.close(),
                    window.close(),
                    app.exit(0 if ok else 1),
                ),
            )
        else:
            QTimer.singleShot(300, lambda: (window.grab().save(smoke_image), window.close()))
    result = app.exec()
    # Destroy widgets while QApplication and the Python bindings are still alive.
    # Frozen Linux/Windows builds otherwise crash in PySide atexit cleanup.
    delete(window)
    return result


if __name__ == "__main__":
    sys.exit(main())

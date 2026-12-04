"""Workflow, stack CLI, security, and redesigned UI tests for VideoBot 2.5.0."""

import io
import json
from pathlib import Path

from PySide6.QtWidgets import QApplication

from videobot.app import MainWindow
from videobot.cli import main as cli_main
from videobot.models import Candidate, Options


def test_cli_profiles_list_and_show(tmp_path, capsys):
    db = str(tmp_path / "queue.sqlite3")
    assert cli_main(["--db", db, "profiles", "list"]) == 0
    names = json.loads(capsys.readouterr().out)
    assert {"Source archive", "Editing H.264", "Audio MP3"} <= set(names)

    assert cli_main(["--db", db, "profiles", "show", "Editing H.264"]) == 0
    profile = json.loads(capsys.readouterr().out)
    assert profile["editing_compatible"] is True
    assert profile["container"] == "mp4"
    assert "cookie_file" not in profile and "cookie_browser" not in profile


def test_cli_pipeline_end_to_end_with_exports_and_dedup(media_site, tmp_path, capsys):
    origin, _ = media_site
    db = str(tmp_path / "queue.sqlite3")
    dest = str(tmp_path / "library")
    out_json = str(tmp_path / "export.json")
    out_csv = str(tmp_path / "export.csv")
    url = origin + "/tiny.mp4"

    code = cli_main(
        [
            "--db",
            db,
            "pipeline",
            url,
            url,  # duplicate URL should deduplicate cleanly
            "--destination",
            dest,
            "--project",
            "stack-demo",
            "--tags",
            "workflow,test",
            "--export-json",
            out_json,
            "--export-csv",
            out_csv,
            "--json",
        ]
    )
    assert code == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "completed"
    assert summary["completed"] == 1
    assert summary["failed"] == 0
    assert len(summary["items"]) == 1
    item = summary["items"][0]
    assert item["project"] == "stack-demo"
    assert Path(item["output"]).is_dir()
    assert Path(item["manifest"]).is_file()
    assert Path(out_json).is_file()
    assert Path(out_csv).is_file()


def test_cli_pipeline_stdin_and_rejects_embedded_credentials(media_site, tmp_path, monkeypatch, capsys):
    origin, _ = media_site
    db = str(tmp_path / "queue.sqlite3")
    dest = str(tmp_path / "library")
    monkeypatch.setattr("sys.stdin", io.StringIO(origin + "/tiny.mp4\n"))
    code = cli_main(["--db", db, "pipeline", "--stdin", "--destination", dest, "--json"])
    assert code == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["completed"] == 1

    # Security check: embedded credentials in URL must be rejected.
    code = cli_main(["--db", db, "pipeline", "http://user:secret@127.0.0.1/tiny.mp4", "--json"])
    assert code == 1


def test_desktop_quick_profile_paste_and_library_copy(qtbot, tmp_path):
    win = MainWindow(tmp_path / "queue.sqlite3")
    qtbot.addWidget(win)
    # Switch preset from inline quick bar without opening Settings.
    idx = win.quick_profile.findText("Audio MP3")
    assert idx >= 0
    win.quick_profile.setCurrentIndex(idx)
    win.apply_quick_profile()
    assert win.audio.isChecked() is True
    assert "MP3" in win.output_summary.text()

    # Paste URLs from clipboard enables both Inspect URLs and Quick Download.
    QApplication.clipboard().setText("https://example.com/demo.mp4")
    win.paste_urls()
    assert "https://example.com/demo.mp4" in win.urls.toPlainText()
    assert win.inspect_btn.isEnabled()
    assert win.quick_dl_btn.isEnabled()

    # Light theme stylesheet applies cleanly.
    win.theme.setCurrentText("Light")
    assert "#f4f6fb" in win.styleSheet()

    # Completed library item supports Copy path and Copy JSON for stack handoff.
    out_dir = tmp_path / "VideoBot-demo"
    out_dir.mkdir()
    (out_dir / "manifest.json").write_text("{}", encoding="utf-8")
    opt = Options(destination=str(tmp_path), project="clip-stack", tags="demo")
    job_id, _ = win.store.add(Candidate("https://example.com/demo.mp4?token=secret", title="Demo Clip"), opt)
    win.store.claim("owner1", [job_id])
    win.store.finish(job_id, "owner1", "completed", output=str(out_dir))
    win.refresh_jobs()
    win.tabs.setCurrentIndex(2)
    win.library.selectRow(0)
    win.copy_selected_path()
    assert QApplication.clipboard().text() == str(out_dir)
    win.copy_selected_json()
    copied = json.loads(QApplication.clipboard().text())
    assert copied["job_id"] == job_id
    assert copied["project"] == "clip-stack"
    assert "secret" not in json.dumps(copied)
    win.close()

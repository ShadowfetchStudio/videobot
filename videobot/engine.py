"""Shared orchestration: the CLI and desktop execute the same durable jobs."""

import uuid

from .discovery import Discovery
from .downloader import Downloader
from .models import Candidate, Options
from .runtime import Cancelled, redact
from .storage import Store


def inspect_urls(urls, options, cancel, emit):
    discovery = Discovery(options, cancel, emit)
    items = discovery.inspect(urls)
    status = "partial" if items and discovery.errors else "failed" if discovery.errors else "completed"
    emit("result", status=status, count=len(items), failed=len(discovery.errors))
    return items


def run_queue(db_path, cancel, emit, owner=None, ids=None, auth=None):
    owner = owner or uuid.uuid4().hex
    store = Store(db_path)
    totals = {"completed": 0, "failed": 0, "cancelled": 0}
    try:
        store.recover()
        while not cancel.cancelled():
            job = store.claim(owner, ids)
            if not job:
                break
            options = Options(**job["options"])
            if auth:
                options.cookie_file = auth.get("cookie_file", "")
                options.cookie_browser = auth.get("cookie_browser", "")
            candidate = Candidate(**job["candidate"])
            emit("job", job_id=job["id"], status="running", title=candidate.title)

            def event(kind, **data):
                data.setdefault("job_id", job["id"])
                emit(kind, **data)

            try:
                output = Downloader(options, cancel, event).download(job["id"], candidate, revision=job["revision"])
                store.finish(job["id"], owner, "completed", output=output)
                totals["completed"] += 1
                emit("job", job_id=job["id"], status="completed", output=output)
                emit("phase", phase="cooldown", seconds=options.cooldown)
                try:
                    cancel.wait(options.cooldown)
                except Cancelled:
                    break
            except Cancelled:
                store.finish(job["id"], owner, "cancelled", error="Stopped; retry to resume supported downloads.")
                totals["cancelled"] += 1
                break
            except Exception as exc:
                if cancel.cancelled():
                    store.finish(job["id"], owner, "cancelled", error="Stopped.")
                    totals["cancelled"] += 1
                    break
                message = redact(exc)
                store.finish(job["id"], owner, "failed", error=message)
                totals["failed"] += 1
                emit("job", job_id=job["id"], status="failed", error=message)
                try:
                    cancel.wait(min(5, options.cooldown))
                except Cancelled:
                    break
        status = (
            "cancelled"
            if cancel.cancelled()
            else "partial"
            if totals["failed"] and totals["completed"]
            else "failed"
            if totals["failed"]
            else "completed"
        )
        emit("result", status=status, **totals)
        return status
    finally:
        store.close()


def default_profiles():
    archive = Options().public_dict()
    editing = {**archive, "container": "mp4", "editing_compatible": True}
    audio = {**archive, "audio_only": True}
    return {"Source archive": archive, "Editing H.264": editing, "Audio MP3": audio}


def resolve_profile(store, name):
    profiles = store.setting("profiles") or default_profiles()
    if name not in profiles:
        available = ", ".join(sorted(profiles))
        raise ValueError(f"Unknown profile '{name}'. Available profiles: {available}.")
    return {k: v for k, v in profiles[name].items() if k in Options.__dataclass_fields__}


def run_pipeline(
    db_path,
    urls,
    options,
    cancel,
    emit,
    *,
    auth=None,
    transcribe_model="",
    allow_download=False,
    export_json="",
    export_csv="",
):
    """Composable inspect -> queue -> download -> optional transcribe/export workflow."""
    from pathlib import Path
    from .library import export_library
    from .runtime import public_data

    if transcribe_model and transcribe_model not in ("tiny", "base", "small"):
        raise ValueError("Unsupported transcription model. Choose tiny, base, or small.")
    options.validate()
    store = Store(db_path)
    discovery_errors = []

    def inspect_event(kind, **data):
        if kind == "discovery_error":
            discovery_errors.append(data)
        emit(kind, **data)

    try:
        items = inspect_urls(urls, options, cancel, inspect_event)
        job_ids = []
        added_count = 0
        for candidate in items:
            job_id, added = store.add(candidate, options)
            if job_id not in job_ids:
                job_ids.append(job_id)
            added_count += int(bool(added))
            emit("queued", job_id=job_id, added=added)
    finally:
        store.close()

    run_status = "completed"
    if job_ids and not cancel.cancelled():
        run_status = run_queue(db_path, cancel, emit, ids=job_ids, auth=auth)

    store = Store(db_path)
    try:
        rows_by_id = {row["id"]: row for row in store.rows()}
        results = []
        transcribe_failed = 0
        for job_id in job_ids:
            row = rows_by_id.get(job_id)
            if not row:
                continue
            output_dir = row.get("output", "")
            manifest_path = str(Path(output_dir) / "manifest.json") if output_dir else ""
            transcript_info = None
            if transcribe_model and row["status"] == "completed" and not cancel.cancelled():
                try:
                    from .media_tools import transcribe

                    transcript_info = transcribe(store, job_id, transcribe_model, allow_download, cancel, emit)
                except Cancelled:
                    break
                except Exception as exc:
                    transcribe_failed += 1
                    emit("log", message=f"Transcription failed for {job_id}: {redact(exc)}", level="warning")
            results.append(
                {
                    "job_id": job_id,
                    "title": row["candidate"].get("title", ""),
                    "status": row["status"],
                    "output": output_dir,
                    "manifest": manifest_path if manifest_path and Path(manifest_path).is_file() else "",
                    "project": row["options"].get("project", ""),
                    "tags": row["options"].get("tags", ""),
                    "error": row.get("error", ""),
                    "transcript": transcript_info,
                }
            )

        exports = {}
        all_rows = store.rows()
        if export_json:
            export_library(all_rows, export_json)
            exports["json"] = str(Path(export_json).expanduser().resolve())
        if export_csv:
            export_library(all_rows, export_csv)
            exports["csv"] = str(Path(export_csv).expanduser().resolve())

        completed = sum(1 for item in results if item["status"] == "completed")
        failed = sum(1 for item in results if item["status"] == "failed") + len(discovery_errors) + transcribe_failed
        status = (
            "cancelled"
            if cancel.cancelled()
            else "partial"
            if failed and completed
            else "failed"
            if failed or run_status == "failed"
            else "completed"
        )
        summary = public_data(
            {
                "status": status,
                "discovered": len(items),
                "queued": added_count,
                "completed": completed,
                "failed": failed,
                "exports": exports,
                "items": results,
            }
        )
        emit("pipeline_result", **summary)
        return summary
    finally:
        store.close()

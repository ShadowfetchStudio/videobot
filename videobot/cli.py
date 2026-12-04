"""Headless commands and a private JSON event protocol used by the desktop."""

import argparse
import json
import sys
import uuid
from pathlib import Path

from .engine import default_profiles, inspect_urls, resolve_profile, run_pipeline, run_queue
from .models import Candidate, Options
from .runtime import Cancelled, Cancellation, configure_tool_path, diagnostics, emit_stdout, public_data, redact
from .storage import Store


def task(request):
    # Windowed frozen executables may have stdout/stderr set to None. The private
    # parent-owned event file keeps the protocol usable on Windows and macOS.
    if request.get("event_path") and sys.stdout is None:
        sys.stdout = open(request["event_path"], "a", buffering=1, encoding="utf-8")
        sys.stderr = sys.stdout
    cancel, action, r, db = Cancellation(request.get("cancel_path")), request["action"], request, request.get("db")
    try:
        if action in {
            "import_bundles",
            "export_collection",
            "correct_transcript",
            "export_excerpts",
            "clip",
            "transcribe",
            "relink",
        }:
            from .media_tools import completed, create_clip, relink, save_transcript, transcribe
            from .recovery import export_collection, import_bundles

            store = Store(db)
            try:
                if action == "import_bundles":
                    res = import_bundles(store, r["root"], cancel, emit_stdout)
                    failed = sum(not x["ok"] for x in res)
                    emit_stdout(
                        "result", status="partial" if failed else "completed", count=len(res) - failed, failed=failed
                    )
                elif action == "export_collection":
                    out = export_collection(store, r["ids"], r["destination"], cancel, emit_stdout)
                    emit_stdout("result", status="completed", message="Collection saved: " + out)
                elif action == "correct_transcript":
                    job = completed(store, r["job_id"])
                    active = store.transcript(job["id"])
                    if not active or active["folder"] != r["revision"]:
                        raise ValueError("Transcript changed; reopen the editor.")
                    args = (r["segments"], active["model"], active["language"], active["media_sha256"], cancel)
                    save_transcript(store, job, *args, machine_generated=False)
                    emit_stdout("result", status="completed", message="Reviewed transcript saved as a new revision.")
                elif action == "export_excerpts":
                    for item in r["excerpts"]:
                        cancel.check()
                        res = create_clip(
                            store,
                            r["job_id"],
                            item["start"],
                            item["end"],
                            r["destination"],
                            cancel,
                            emit_stdout,
                            name=item["name"],
                        )
                        emit_stdout("log", message=item["name"] + ": " + res["output"])
                    emit_stdout("result", status="completed", count=len(r["excerpts"]))
                elif action == "clip":
                    res = create_clip(
                        store, r["job_id"], float(r["start"]), float(r["end"]), r["destination"], cancel, emit_stdout
                    )
                    emit_stdout("result", status="completed", count=1, message="Clip saved: " + res["output"], **res)
                elif action == "transcribe":
                    if r.get("backend") == "metal":
                        from .media_tools import transcribe_cpp

                        res = transcribe_cpp(store, r["job_id"], r.get("model_path", ""), cancel, emit_stdout)
                    else:
                        res = transcribe(
                            store,
                            r["job_id"],
                            r.get("model", "tiny"),
                            r.get("allow_download", False),
                            cancel,
                            emit_stdout,
                        )
                    msg = f"Transcript saved: {res['segments']} segments. Review automatic text before publishing."
                    emit_stdout("result", status="completed", count=1, message=msg, **res)
                else:
                    res = relink(store, r["ids"], r["root"], cancel, emit_stdout)
                    failed = sum(not x["ok"] for x in res)
                    emit_stdout(
                        "result",
                        status="partial" if failed else "completed",
                        completed=len(res) - failed,
                        failed=failed,
                    )
                    return int(bool(failed))
                return 0
            finally:
                store.close()
        if action == "doctor":
            emit_stdout("diagnostics", report=diagnostics())
            emit_stdout("result", status="completed")
            return 0
        if action == "verify":
            from .library import verify

            failed = 0
            for job in r["jobs"]:
                res = verify(job, cancel)
                failed += not res["ok"]
                emit_stdout("verification", **res)
            emit_stdout(
                "result", status="failed" if failed else "completed", failed=failed, completed=len(r["jobs"]) - failed
            )
            return int(bool(failed))
        if action == "download":
            from .downloader import Downloader

            path, info = Downloader(Options(**r["options"]), cancel, emit_stdout)._ytdlp_inline(
                Candidate(**r["candidate"]), Path(r["work"])
            )
            public = {k: info.get(k) for k in ("title", "uploader", "extractor_key", "id", "chapters")}
            emit_stdout("transfer_complete", path=str(path), info=public)
            return 0
        if action == "inspect":
            inspect_urls(r["urls"], Options(**r["options"]), cancel, emit_stdout)
            return 0
        if action == "quick_download":
            s = run_pipeline(
                db,
                r["urls"],
                Options(**r["options"]),
                cancel,
                emit_stdout,
                auth=r.get("auth"),
                transcribe_model=r.get("transcribe_model", ""),
                allow_download=bool(r.get("allow_download", False)),
            )
            emit_stdout(
                "result", status=s["status"], completed=s["completed"], failed=s["failed"], count=s["completed"]
            )
            return 1 if s["status"] in ("failed", "partial") else 0
        if action != "run":
            raise ValueError("Unknown worker action")
        status = run_queue(db, cancel, emit_stdout, r.get("owner"), r.get("ids"), r.get("auth"))
        return 1 if status in ("failed", "partial") else 0
    except Cancelled:
        emit_stdout("result", status="cancelled")
        return 0
    except Exception as exc:
        emit_stdout("error", message=redact(exc))
        return 1


_PIPELINE_KEYS = (
    "destination quality container audio_only audio_format audio_bitrate editing_compatible "
    "subtitles project tags max_items max_pages cookie_file cookie_browser"
).split()


def _add_cookies(parser):
    parser.add_argument("--cookie-file", default="")
    parser.add_argument("--cookie-browser", default="")


def _add_output_args(parser, use_defaults=True):
    d = Options() if use_defaults else None
    parser.add_argument("--destination", default=d.destination if d else None)
    parser.add_argument("--quality", default="best" if d else None)
    parser.add_argument("--container", default="native" if d else None, choices=["native", "mp4", "webm"])
    parser.add_argument("--audio-only", action="store_true", default=False if d else None)
    parser.add_argument("--audio-format", default="mp3" if d else None, choices=["mp3", "m4a", "flac", "wav", "opus"])
    parser.add_argument("--audio-bitrate", type=int, default=192 if d else None)
    parser.add_argument("--editing-compatible", action="store_true", default=False if d else None)
    parser.add_argument("--subtitles", default="" if d else None)
    parser.add_argument("--project", default="" if d else None)
    parser.add_argument("--tags", default="" if d else None)
    parser.add_argument("--max-items", type=int, default=2000 if d else None)
    parser.add_argument("--max-pages", type=int, default=50 if d else None)
    _add_cookies(parser)


def main(argv=None):
    configure_tool_path()
    parser = argparse.ArgumentParser(description="VideoBot durable media queue")
    parser.add_argument("--db", help="Queue SQLite path (default: platform application-data directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check dependencies and tools")
    inspect = sub.add_parser("inspect", help="Discover selectable media without downloading")
    inspect.add_argument("urls", nargs="+")
    inspect.add_argument("--max-items", type=int, default=2000)
    inspect.add_argument("--max-pages", type=int, default=50)
    _add_cookies(inspect)
    add = sub.add_parser("add", help="Inspect URLs and queue their discovered media")
    add.add_argument("urls", nargs="+")
    _add_output_args(add, use_defaults=True)
    for flag in ("--accurate-range", "--automatic-subtitles", "--thumbnail"):
        add.add_argument(flag, action="store_true")
    for flag in ("--segment-start", "--segment-end"):
        add.add_argument(flag, type=float)
    add.add_argument("--no-metadata", dest="embed_metadata", action="store_false")
    add.add_argument("--rate-limit", type=int, default=0, help="Bytes per second; zero is unlimited")
    add.add_argument("--max-bytes", type=int, default=Options().max_bytes)
    add.add_argument("--min-free-bytes", type=int, default=Options().min_free_bytes)
    add.add_argument("--retries", type=int, default=3)
    add.add_argument("--cooldown", type=float, default=5)
    add.add_argument("--rights-notes", default=Options().rights_notes)
    sub.add_parser("list", help="List queue and history (redacted)").add_argument("--removed", action="store_true")
    for name in ("retry", "remove", "restore", "verify"):
        sub.add_parser(name).add_argument("ids", nargs="+")
    edit = sub.add_parser("edit", help="Update idle job settings with a JSON object; retains ID/history")
    edit.add_argument("id")
    edit.add_argument("settings", help="Path to JSON object of Options fields to change")
    organize = sub.add_parser("organize", help="Set priority and/or scheduled Unix timestamp")
    organize.add_argument("ids", nargs="+")
    organize.add_argument("--priority", type=int)
    organize.add_argument("--not-before", type=float)
    for name, arg, desc in (
        ("export", "path", None),
        ("backup", "path", None),
        ("search-transcripts", "query", "Find literal text in indexed transcript segments"),
        ("_task", "request", argparse.SUPPRESS),
    ):
        sub.add_parser(name, help=desc).add_argument(arg)
    run = sub.add_parser("run", help="Run eligible queued jobs; Ctrl-C stops the current run")
    run.add_argument("--ids", nargs="+", help="Run only selected job IDs")
    _add_cookies(run)
    cleanup = sub.add_parser("clean-partials", help="Inventory selected jobs' staging; --delete removes only partials")
    cleanup.add_argument("ids", nargs="+")
    cleanup.add_argument("--delete", action="store_true")
    restore_db = sub.add_parser("restore-backup", help="Restore backup to a new database, never overwriting a queue")
    restore_db.add_argument("source")
    restore_db.add_argument("target")
    clip = sub.add_parser("clip", help="Export a marked range from saved media into a new library bundle")
    clip.add_argument("job_id")
    clip.add_argument("start", type=float)
    clip.add_argument("end", type=float)
    clip.add_argument("destination")
    transcript = sub.add_parser("transcribe", help="Transcribe saved media locally on CPU")
    transcript.add_argument("job_id")
    transcript.add_argument("--model", choices=["tiny", "base", "small"], default="tiny")
    transcript.add_argument("--allow-download", action="store_true", help="Allow first-use speech model download")
    relink = sub.add_parser("relink", help="Verify and reconnect selected bundles under a new root")
    relink.add_argument("root")
    relink.add_argument("ids", nargs="+")
    profiles_cmd = sub.add_parser("profiles", help="List or inspect saved output profiles for workflows")
    profiles_cmd.add_argument("mode", nargs="?", default="list", choices=["list", "show"])
    profiles_cmd.add_argument("name", nargs="?", default="")
    pipe = sub.add_parser("pipeline", help="Run inspect -> queue -> download -> optional transcribe/export")
    pipe.add_argument("urls", nargs="*", help="URLs to process (or use --stdin / --from-file)")
    pipe.add_argument("--stdin", action="store_true", help="Read one URL per line from standard input")
    pipe.add_argument("--from-file", default="", help="Read one URL per line from a text file (max 1 MiB)")
    pipe.add_argument("--profile", default="", help="Apply a saved output profile (e.g. 'Editing H.264', 'Audio MP3')")
    _add_output_args(pipe, use_defaults=False)
    pipe.add_argument("--transcribe", choices=["tiny", "base", "small"], default="")
    pipe.add_argument("--allow-download", action="store_true", help="Allow first-use speech model download")
    pipe.add_argument("--export-json", default="", help="Write library manifest JSON after completion")
    pipe.add_argument("--export-csv", default="", help="Write library manifest CSV after completion")
    pipe.add_argument("--json", dest="json_only", action="store_true", help="Print only final redacted JSON summary")
    args = parser.parse_args(argv)
    if args.command == "_task":
        request_path = Path(args.request)
        request = json.loads(request_path.read_text(encoding="utf-8"))
        request_path.unlink()
        return task(request)
    if args.command in ("clip", "transcribe", "relink"):
        return task({**vars(args), "action": args.command})
    if args.command == "doctor":
        print(json.dumps(diagnostics(), indent=2))
        return 0
    if args.command == "restore-backup":
        from .maintenance import restore_backup

        try:
            print(restore_backup(args.source, args.target))
            return 0
        except Exception as exc:
            print(redact(exc), file=sys.stderr)
            return 1
    store = Store(args.db)
    try:
        if args.command == "search-transcripts":
            print(json.dumps(public_data(store.search_transcripts(args.query)), indent=2, ensure_ascii=False))
            return 0
        if args.command == "profiles":
            profiles = store.setting("profiles") or default_profiles()
            if args.mode == "show":
                if not args.name:
                    raise ValueError("Provide a profile name to show.")
                print(json.dumps(public_data(resolve_profile(store, args.name)), indent=2))
            else:
                print(json.dumps(sorted(profiles), indent=2))
            return 0
        if args.command == "pipeline":
            urls = list(args.urls or [])
            if args.from_file:
                fp = Path(args.from_file).expanduser()
                if fp.stat().st_size > 1024 * 1024:
                    raise ValueError("URL file is too large (maximum 1 MiB).")
                urls.extend(line.strip() for line in fp.read_text(encoding="utf-8").splitlines() if line.strip())
            if args.stdin:
                raw = sys.stdin.read(1024 * 1024 + 1)
                if len(raw) > 1024 * 1024:
                    raise ValueError("Standard input URL list exceeds 1 MiB.")
                urls.extend(line.strip() for line in raw.splitlines() if line.strip())
            if not urls:
                raise ValueError("Provide at least one URL via arguments, --from-file, or --stdin.")
            options = Options(**(resolve_profile(store, args.profile) if args.profile else {}))
            for key in _PIPELINE_KEYS:
                if (val := getattr(args, key, None)) is not None:
                    setattr(options, key, val)
            cancel = Cancellation()
            auth = {"cookie_file": args.cookie_file, "cookie_browser": args.cookie_browser}
            emit_fn = (lambda kind, **data: None) if args.json_only else emit_stdout
            store.close()
            store = None
            try:
                summary = run_pipeline(
                    args.db,
                    urls,
                    options,
                    cancel,
                    emit_fn,
                    auth=auth,
                    transcribe_model=args.transcribe,
                    allow_download=args.allow_download,
                    export_json=args.export_json,
                    export_csv=args.export_csv,
                )
            except KeyboardInterrupt:
                cancel.event.set()
                return 130
            if args.json_only:
                print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 1 if summary["status"] in ("failed", "partial") else 0
        if args.command == "clean-partials":
            from .maintenance import staging

            print(json.dumps(staging(store, args.ids, delete=args.delete), indent=2))
            return 0
        if args.command == "list":
            print(json.dumps(public_data(store.rows(include_removed=args.removed)), indent=2))
            return 0
        if args.command in ("retry", "remove", "restore"):
            getattr(store, args.command)(args.ids)
            return 0
        if args.command == "organize":
            store.organize(args.ids, args.priority, args.not_before)
            return 0
        if args.command == "edit":
            job = next((r for r in store.rows() if r["id"] == args.id), None)
            if job is None:
                raise ValueError("Job not found.")
            sp = Path(args.settings)
            if sp.stat().st_size > 1024 * 1024:
                raise ValueError("Settings file exceeds 1 MiB.")
            changes = json.loads(sp.read_text(encoding="utf-8"))
            if not isinstance(changes, dict):
                raise ValueError("Settings file must contain a JSON object.")
            changes = {k: v for k, v in changes.items() if k not in ("cookie_file", "cookie_browser")}
            store.edit(args.id, Options(**{**job["options"], **changes}))
            return 0
        if args.command == "backup":
            print(store.backup(args.path))
            return 0
        if args.command == "export":
            from .library import export_library

            print(export_library(store.rows(), args.path))
            return 0
        if args.command == "verify":
            from .library import verify

            jobs = [r for r in store.rows() if r["id"] in args.ids]
            if len(jobs) != len(set(args.ids)) or any(r["status"] != "completed" for r in jobs):
                raise ValueError("Select existing completed jobs to verify.")
            results = [verify(r, Cancellation()) for r in jobs]
            print(json.dumps(results, indent=2))
            return int(any(not r["ok"] for r in results))
        cancel = Cancellation()
        if args.command == "run":
            owner = uuid.uuid4().hex
            try:
                status = run_queue(
                    store.path,
                    cancel,
                    emit_stdout,
                    owner=owner,
                    ids=args.ids,
                    auth={"cookie_file": args.cookie_file, "cookie_browser": args.cookie_browser},
                )
                return 1 if status in ("failed", "partial") else 0
            except KeyboardInterrupt:
                cancel.event.set()
                store.interrupt_owner(owner)
                return 130
        options = Options()
        for key in Options.__dataclass_fields__:
            if hasattr(args, key):
                setattr(options, key, getattr(args, key))
        failed = []

        def event(kind, **data):
            if kind == "discovery_error":
                failed.append(data)
            emit_stdout(kind, **public_data(data))

        items = inspect_urls(args.urls, options, cancel, event)
        if args.command == "add":
            for candidate in items:
                job_id, added = store.add(candidate, options)
                emit_stdout("queued", job_id=job_id, added=added)
        return int(bool(failed))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(redact(exc), file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()


if __name__ == "__main__":
    sys.exit(main())

# Changelog

## 2.6.0 — Performance, Security & Codebase Consolidation (macOS Apple silicon only)

> **Platform policy:** Linux and Windows versions will no longer be updated going forward. All active development, CI, and packaged releases target **macOS on Apple silicon (arm64) only**.

- **Performance & Responsiveness:**
  - Cached native extractor lists and `is_native()` lookups, added `PRAGMA user_version` schema fast-path and `jobs_fingerprint()` change detection in SQLite, cached tool readiness probes, added an LRU thumbnail cache, tracked checked preview rows in O(1), and batched queue updates with `executemany`.
- **UI & Theme Polish:**
  - Modernized Dark and Light themes with explicit high-contrast styling and native Light palette alignment, improved quick-workflow preset switching, and live Queue/Library tab counters.
- **Security & Hardening:**
  - Enforced strict protocol whitelisting across FFmpeg/ffprobe invocations, symlink and size-bounded manifest/notes/transcript loading, strict job-ID validation, and session-only credential isolation.
- **Structural Code Consolidation (>5% LOC Reduction):**
  - Consolidated duplicated subprocess JSONL runners (`run_task_subprocess`), Playwright cookie loading (`playwright_cookies`), bounded manifest walking (`walk_manifests`), shared H.264/FFmpeg helpers, CLI output argument builders, and desktop form/dialog/palette builders — cutting over 5% of total Python LOC (`videobot/*.py`) with zero feature loss.
  - Updated the macOS packaging workflow to derive the DMG version dynamically from `videobot.__version__` and generate macOS-only `.dmg` checksums.

## 2.5.0 — Workflow Studio UI & Stack Pipeline

- **Streamlined Workflow Studio UI (zero capabilities removed):**
  - Added a compact inline Quick-Workflow bar on Tab 1 (`1 Add sources`) with live preset switching (`Source archive`, `Editing H.264`, `Audio MP3`, and custom saved profiles), shortened destination/format summary, one-click **Folder…**, and **All options…** jump to Settings.
  - Added one-step **Quick Download** (inspect → queue → download immediately) and **Paste** clipboard buttons alongside **Inspect URLs** and **Import file**.
  - Added Library **Copy path** and **Copy JSON** actions to hand off completed media bundles (`job_id`, `title`, `output`, `manifest`, `project`, `tags`, with query parameters redacted) directly into editors, shell scripts, or AI agent stacks.
  - Replaced redundant double-scrolling and stacked full-width header buttons with a clean header (`Tools ready` pill, `Check tools`, `Settings`, `Help`), a framed Preview & Action card kept above the fold, and modernized Dark & Light themes.
- **Composable Workflow & Stack CLI:**
  - Added `videobot pipeline` supporting URL arguments, `--stdin`, and `--from-file`, saved `--profile` selection, optional local `--transcribe tiny|base|small`, optional `--export-json` / `--export-csv`, URL deduplication, and single-document redacted `--json` output for shell/jq/agent pipelines.
  - Added `videobot profiles list` and `videobot profiles show <name>` for discovering saved presets from automation scripts.
- **Reliability & Testing:**
  - Fixed a transient `FileNotFoundError` race in `Downloader._ytdlp` when calculating workspace budget while HLS/fragmented downloads rename or delete `.part-Frag*` files.
  - Ensured loopback `NO_PROXY` hygiene in local test fixtures and added end-to-end pipeline, security (embedded-credential refusal), and desktop workflow UI tests (`tests/test_workflow_250.py`).

## 2.4.0 — Mac download workflow

- Start checked downloads directly from inspection or queue them for later. Scheduled items keep their start times.
- Show a live checked count, reveal failed-link review when needed and clear stale queue filters when adding items.
- Clear old preview details on inspection and keep submission disabled until the active worker finishes.

## 2.3.0 — Apple silicon research workspace

- Maintain macOS Apple silicon only; archive earlier platform guidance without deleting old releases.
- Fix filtered selection, Generic source identity collisions, audio-only ceilings, raw audio discovery, tools-path editing, schedule preservation and the clipped footer.
- Add verified bundle recovery, portable collections with saved excerpts, transcript corrections and indexed phrase search.
- Add optional whisper.cpp / Apple Metal transcription, background queue runs and bounded watched sources.
- Replace virtual table cells with paged native checkbox controls after reproducing the accessibility crash; repeated native filter/select/clear checks then passed.
- Package a native icon and exact source/runtime metadata; run Mac-only source and packaged checks with locked dependencies.

See [release notes and validation limits](docs/releases/2.3.0.md).

## 2.2.0 — Library playback and speech tools (source/development builds)

- Embedded Qt media player with scrubbing, volume, persistent visual In/Out markers and immutable-source clip export.
- Relink selected moved bundles with bounded discovery, duplicate detection, revision checks and file hashes.
- Local faster-whisper transcription with explicit model-download opt-in, CPU execution, versioned TXT/VTT/JSON sidecars and a persistent timestamp search index.
- Search across transcripts and open matching media at its timestamp; matching CLI commands and background cancellation.
- Add real decoder compatibility and media operation regressions; extend packaged smoke checks to player, clipping and local transcription.

## 2.1.0 — Daily workspace

- Separate Add, Queue, Library and Settings pages, search/filter, contextual controls, compact layout, themes, shortcuts and optional notifications.
- Edit idle jobs; priority, earliest-start scheduling, selected-only runs, soft removal/restore and undo.
- Project/tags, readable media names, default-player playback, background checksum checks, JSON/CSV credits, backup/restore and scoped partial cleanup.
- MP3/M4A/FLAC/WAV/Opus, bitrate selection, 1440p, accurate ranges and bandwidth controls; matching CLI options.
- Fix thumbnail reply lifetime, recovery ownership race, SQLite sidecar modes, nested signed-link export leakage, fault-isolated discovery, QuickTime identification, retry policy editing and UI-blocking diagnostics.
- Package dependency lock, refreshed capability/workflow audit and regression tests.


## 2.0.0 — November 26, 2026 (source and CI packages)

- Replace the gallery-only loop with native single/playlist/channel inspection and bounded generic discovery.
- Add preview/selection, SQLite queue/history, retry/recovery, profiles, URL imports and library manifests.
- Validate media streams, retain valid small clips, stage partial downloads and publish verified bundles atomically.
- Track exact final output paths, enforce resolution ceilings and correct WebM merge selection.
- Add process-supervised cancellation, coordinated window close, real progress and explicit outcome states.
- Add audio-only output, subtitles, metadata, thumbnails, time ranges and editing-compatible conversion.
- Repair relative/nested metadata extraction, pagination cycles, button handling, scope filtering and JavaScript escapes.
- Add session-only cookie configuration, redacted plain-text logs, disk budgets, bounded retries and diagnostics.
- Switch to PySide6 Essentials and collect third-party notices for desktop packages.
- Add local regression/integration fixtures, platform CI, packaging workflows and updated documentation.
- Fix native desktop shutdown ordering on Linux/Windows and test the real executable through GUI startup, browser inspection and native downloads.
- Redact entire authorization/cookie values, including multi-word Bearer credentials and multiple cookies.
- Find standard Homebrew/user tools when launched from macOS Finder; package acceptance uses a Finder-style PATH.
- Pin current GitHub Actions by commit and bound CI job time.

Current release validation limits are recorded in docs/releases/2.3.0.md; docs/RELEASE-AUDIT.md is historical. CI artifacts are separate from publishing a signed installer or a GitHub Release.

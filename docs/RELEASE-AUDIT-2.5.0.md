# VideoBot 2.5.0 — Apple Silicon Workflow & UI Release Audit

## Scope

- **Repository:** `ShadowfetchStudio/videobot` (`main` baseline `1007f13`, `v2.4.0`).
- **Target Platform:** macOS Apple Silicon (`arm64`), `/Applications/VideoBot.app` (`com.shadowfetchstudio.videobot`).
- **Objectives:** Streamline the desktop UI for effortless everyday use without removing any capabilities, and make VideoBot easy to compose inside scripts, automation workflows, and AI agent stacks.

## Component Coverage Matrix

| Component / Workflow | Reviewed | Tested | Status | Evidence |
|---|---|---|---|---|
| `videobot/engine.py` (`run_pipeline`, `default_profiles`, `resolve_profile`) | Yes | Yes | Verified | `tests/test_workflow_250.py` end-to-end against local HTTP `media_site` |
| `videobot/cli.py` (`pipeline`, `profiles`, `quick_download`) | Yes | Yes | Verified | `--stdin`, `--profile`, `--export-json`, `--export-csv`, `--json`, dedup & credential refusal |
| `videobot/app.py` (Workflow Studio UI, Quick-Workflow bar, Quick Download, Paste, Copy path/JSON, Dark/Light themes) | Yes | Yes | Verified | Visual before/after capture (`docs/images/desktop.png`) + `tests/test_workflow_250.py` + `tests/test_desktop.py` |
| `tests/conftest.py` (loopback `NO_PROXY` hygiene) | Yes | Yes | Verified | Resolved 17 false failures when host sets `HTTP_PROXY` without loopback bypass |
| Security & redaction (`normalize_url`, `public_data`, session-only cookies) | Yes | Yes | Verified | Embedded-credential URL rejected; query tokens redacted from copied JSON & CLI JSON; no cookies in profiles |
| Packaging, local install & Apple Silicon DMG (`v2.5.0`) | Yes | Yes | Verified | `VideoBot 2.5.0` (`arm64`), `CFBundleShortVersionString = 2.5.0`, `codesign --verify --deep --strict` PASS, `package_smoke.py` PASS, `hdiutil verify` VALID, published at `v2.5.0` |

## Release Receipt

| Field | Value |
|---|---|
| Merged PR | `ShadowfetchStudio/videobot#5` (`52e4ff9`), packaging version fix `047aa4a` |
| GitHub release | https://github.com/ShadowfetchStudio/videobot/releases/tag/v2.5.0 |
| Installed app | `/Applications/VideoBot.app` (`com.shadowfetchstudio.videobot`, `2.5.0`, `arm64`) |
| Executable SHA-256 | `6839c4987a62fbd7f1ea51347db3f71cf10c76b1942e17ff1c70fa92b489c2c7` |
| DMG asset | `VideoBot-2.5.0-macOS-arm64.dmg` (294 MiB) |
| DMG SHA-256 | `f0ca3939816d7749d466ef61148d3e00f835669023d5988030fb23e42c70e382` |
| `hdiutil verify` | VALID |
| `codesign --verify --deep --strict` | PASS (ad-hoc `-`) |
| Lint & test suite | `ruff check` PASS; `pytest` 80 passed, 1 skipped (including `test_workflow_250.py` & `test_hls_manifest_actual_download`) |
| Packaged smoke test | `scripts/package_smoke.py` PASS (`packaged_gui`, `packaged_player`, `packaged_clip`, `packaged_transcription`, `packaged_browser_inspection`, `packaged_native_download`) |
| Rollback backup | Pre-activation `VideoBot 2.4.0` bundle + verified SQLite backup (`PRAGMA integrity_check = ok`) stored locally outside Git |

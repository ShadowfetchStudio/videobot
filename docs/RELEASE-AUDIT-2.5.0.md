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
| Packaging, local install & Apple Silicon DMG (`v2.5.0`) | Pending | Pending | In progress | Updated after PyInstaller build, install, and GitHub release |

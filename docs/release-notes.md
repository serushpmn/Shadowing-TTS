# Release notes

## Bulk Repetition Mode — 2026-12-30

Adds line-based input and preview, 1–100 plays per line, automatic/manual repeat
pauses, independent line pauses, playback speed, current line/repetition,
overall progress, frozen pause countdown and browser-local paused resume.
Generation reuses the existing clip worker/cache; repetitions never synthesize
again. Settings persist in SQLite and saved audio remains usable offline.
Existing sentence studio and shadowing remain available. No database migration
or dependency was added. See [usage, tests and limitations](bulk-repetition.md).

Restart the running backend after updating so the extended API and built UI
are loaded together.

## Phase 6 release candidate — 2026-12-30

Production hardening for local Windows use. This is not a production-ready
release: see [test report and outstanding gates](phase6-report.md).

- One launcher per data root; fixed loopback app port; explicit duplicate/port,
  dependency, database and readiness errors. Built frontend remains served by
  FastAPI. No additional desktop packaging framework.
- Native process-tree ownership through Windows Job Objects, including venv
  redirectors; exact container ownership in optional Docker mode. Bounded API
  shutdown and cancellation state recovery. Existing engines remain independent.
- Failed sentence regeneration retains the previous valid clip for playback.
- Managed disk staging for assembled exports; incremental cache checksums;
  shared file-operation gate and disk-space preflights. Existing WAV/MP3,
  sentence editing, playback and project features are preserved.
- Actual request byte limits, safe stored-data errors, same-origin resource
  policy, download checks, Windows junction regression coverage.
- Recoverable Trash, Restore and explicit permanent deletion. Existing
  `deleted_at` storage is reused; no new database migration.
- Expanded backend/Windows tests, isolated deterministic Edge suite, real-engine
  temporary-data probe and all four live Edge suites in the live test command.
- Native dependency profile updated: Transformers 5.27.1, pip 26.3.1,
  setuptools 81.0.0. Two unique setuptools advisories remain due to Torch's
  version constraint. No clean engine-security claim is made.
- New installation, startup, troubleshooting, configuration, backup, limitations,
  packaging and QA documents.

Upgrade: stop the app, back up data, install requirements, run `npm.cmd ci` and
`npm.cmd run build`. Update the separate CPU environment via the documented
setup script. Existing source/data/audio remain stored. The adapter fingerprint
revision changes, so new generation refreshes older cached clips. Existing
recordings are not deleted. Review [known limitations](known-limitations.md).

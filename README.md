# EchoSpeak

### A private, local German shadowing and text-to-speech workspace

Phase 6 is a release candidate, not a production-readiness certification.
See the [QA and performance report](docs/phase6-report.md),
[installation guide](docs/installation.md) and [known limitations](docs/known-limitations.md).

EchoSpeak turns German text into reusable audio, sentence-by-sentence practice, and WAV or MP3 exports. It runs locally on Windows, keeps projects and recordings in SQLite, and is designed for repeatable language-shadowing sessions.

> **New:** Bulk Repetition turns each non-empty line into a repeatable practice unit with 1–100 repetitions, pause modes, playback speed, line gaps and resumable progress.

<p>
  <a href="#-quick-start"><img alt="Quick start" src="https://img.shields.io/badge/Quick_Start-Windows-2563eb?style=for-the-badge"></a>
  <a href="#highlights"><img alt="Features" src="https://img.shields.io/badge/Features-Explore-7c3aed?style=for-the-badge"></a>
  <a href="#-project-guide"><img alt="Documentation" src="https://img.shields.io/badge/Documentation-Read-059669?style=for-the-badge"></a>
</p>

![EchoSpeak](public/echo.svg)

---

## Why EchoSpeak?

EchoSpeak combines four things that are often separated across tools:

- **Text analysis** — analyze German passages into editable sentences.
- **Speech synthesis** — generate single recordings or an entire sentence project.
- **Flexible practice** — use sentence shadowing or repeat every line in bulk.
- **Local project management** — keep text, revisions, clips, recordings, settings, and exports together.

All project data stays on the local machine. No browser filesystem access or cloud account is required.

## Highlights

### Choose a local speech engine

The optional **Piper · Thorsten (German)** engine adds a native German voice
alongside Kokoro. Use **Engine** to switch, or **Settings → Default engine**
to save a preference. It supports the existing recording, sentence and bulk
flows with WAV/MP3. See [installation and research](docs/piper-engine.md).

### Bulk repetition

Choose **Bulk repetition** to practice each non-empty line independently.

| Option | What it controls |
| --- | --- |
| Repetitions | Repeat each line 1–100 times |
| Repeat pause | Use an automatic estimate or set 0–120 seconds manually |
| Line gap | Add an independent 0–120-second pause between lines |
| Playback speed | Adjust listening speed independently from synthesis speed |
| Resume | Return to a paused line, repetition and silent countdown after refresh |

Prepare audio once, then start, pause, resume, skip or stop without synthesizing
again. **Download MP3** saves the full practice sequence with repetitions,
pauses and playback speed (up to 30 minutes). The practice pause also runs
after the last repeat before the additional line gap. Saved projects and
paused positions can be reopened. See the
[Bulk Repetition guide](docs/bulk-repetition.md).

### For listening and practice

- Adjustable playback rate and silence gaps
- Selected sentence, from-here-to-end, sentence loop, and range loop modes
- Keyboard controls for play, pause, navigation, restart, and stop
- Continuous highlighting and optional follow-current-sentence behavior
- Replay counts, pause time, and session practice settings

### For editing and synthesis

- Exact source-text preservation
- Editable sentence boundaries with add, split, merge, save, and cancel
- Sentence-level clip regeneration
- Cached sentence audio reuse within each project
- Mixed voice and speed settings preserved during exports
- Missing or interrupted synthesis retries

### For projects and exports

- Searchable and sortable project library
- Immutable original text plus separately saved revisions
- Standalone recordings and project exports
- WAV and MP3 downloads
- Managed local storage with cleanup safeguards
- Recoverable deletion and SQLite-backed history

---

## Quick Start

### Recommended: Windows launcher

1. Install [Git](https://git-scm.com/), [Python 3.12](https://www.python.org/downloads/)
   and Node.js/npm. Read [Windows installation](docs/installation.md) for validation limits.
2. Clone the repository:

   ```powershell
   git clone https://github.com/serushpmn/Shadowing-TTS.git
   cd Shadowing-TTS
   ```

3. Install the application, build the production UI and set up the CPU engine:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   npm.cmd ci
   npm.cmd run build
   .\scripts\setup-cpu.ps1
   ```

4. Double-click **Start EchoSpeak.bat**, or run:

   ```powershell
   & '.\Start EchoSpeak.bat'
   ```

The launcher opens EchoSpeak in the default browser and keeps the local API running. Press **Ctrl+C** in the launcher window to stop it.

To add the optional German Piper voice, run
`.venv\Scripts\python.exe scripts/setup_piper.py`, then restart EchoSpeak.
It uses a separate Python 3.12 environment and preserves the Kokoro installation.

> For the simplest first run, use the project launcher rather than starting the frontend and backend separately.

### Development mode

From PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
npm.cmd ci
.\dev.ps1
```

Development URLs:

| Service | Address |
| --- | --- |
| React frontend | http://127.0.0.1:5173 |
| FastAPI backend | http://127.0.0.1:8000 |
| Local CPU speech service | http://127.0.0.1:7860 |

The API migrates SQLite automatically through the launcher. Do not expose these loopback ports to a local network.

---

## First Use

### Sentence Studio

1. Paste German text into EchoSpeak.
2. Select a language and voice.
3. Choose **Analyze Text** to create an editable project.
4. Generate the full recording or individual sentence clips.
5. Open **Shadowing** and choose a playback mode.
6. Adjust playback speed and pause time to match the practice pace.
7. Export the complete passage or selected sentences as WAV or MP3.

Original text remains available for reference. Sentence edits are separate saved revisions, and valid matching audio clips are reused instead of recreated.

### Bulk Repetition

1. Restart EchoSpeak after updating the repository.
2. Select **Bulk repetition** beside **Sentence studio**.
3. Paste one practice unit per line.
4. Review the detected lines and choose repetitions, pause mode, line gap and playback speed.
5. Choose **Prepare audio**, wait for generation to finish, then choose **Start**.
6. Use pause, resume, previous, next and stop while the sequence plays.

The first preparation creates reusable project audio; later repetitions use
the existing clips and never invoke the speech engine again.

---

## How It Works

```text
React / TypeScript UI
          |
          |  versioned HTTP API
          v
FastAPI + Pydantic
          |
          +--> SQLite projects, revisions, settings, and metadata
          |
          +--> Managed local WAV / MP3 storage
          |
          +--> Kokoro-compatible local speech service
```

The frontend never calls an arbitrary synthesis URL. The backend owns the API contract and routes speech requests through a dedicated local engine adapter.

## Technology

| Layer | Technology |
| --- | --- |
| Frontend | React 19, strict TypeScript, Vite, Tailwind CSS |
| Components | Radix primitives and Lucide icons |
| Backend | FastAPI, Pydantic, SQLAlchemy |
| Database | SQLite + Alembic migrations |
| Speech engine | Kokoro-compatible local HTTP service |
| Frontend tests | Vitest and Testing Library |
| Browser tests | Playwright |
| API checks | Pytest |

---

## Storage and Privacy

EchoSpeak uses SQLite and private managed files under `data/` by default. The managed location may be changed by setting `ECHO_DATA` in `.env`.

- Projects, revisions, settings, and file metadata are stored locally
- Synthesis requests stay on loopback
- Audio files are managed with opaque UUID names
- Cleanup does not remove historical clips still referenced by SQLite
- Untrusted backups should not contain `data/engine`, which may include executable files

Before moving or upgrading data:

1. Stop every EchoSpeak process.
2. Back up the complete `data/` directory.
3. Move the copy as a unit.
4. Set `ECHO_DATA` to the new location.
5. Start the API and verify the database migration.

---

## Configuration

Copy `.env.example` to `.env` only when overriding defaults.

```powershell
Copy-Item .env.example .env
```

Common settings:

| Setting | Purpose |
| --- | --- |
| `ECHO_DATA` | Managed database and audio directory |
| `ECHO_TIMEOUT` | Speech synthesis timeout, from 1 to 600 seconds |
| `ECHO_ENGINE_MODE` | `native` (default), `docker` or `external` |
| `ECHO_STARTUP_TIMEOUT` | Engine readiness deadline, 5–600 seconds |
| `ECHO_CPU_THREADS` | Native CPU inference thread cap, default 2 |

The default synthesis timeout is 120 seconds. Keep timeouts conservative on slower Windows machines.

---

## Optional Docker Engine

Docker Desktop with Linux containers can provide the optional Kokoro-compatible engine:

```powershell
docker compose config
docker compose up -d speech
Invoke-RestMethod http://127.0.0.1:7860/health/ready
```

Stop the service with:

```powershell
docker compose down
```

Docker is optional. The native Windows CPU setup is the preferred local-development path.

---

## Checks

Run the available test and quality checks from the repository root:

```powershell
.venv\Scripts\python -m pytest tests -q
.venv\Scripts\python -m ruff check backend tests
.venv\Scripts\python -m alembic check
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

For live browser verification:

```powershell
$env:ECHO_TEST_URL = "http://127.0.0.1:8000"
npm.cmd run test:live
```

Live verification requires Edge and a running EchoSpeak instance. The live suites share a CPU worker and should be run sequentially.

For isolated fixture browser tests, run `npm.cmd run test:e2e` after building.
For temporary-data real-engine QA and resource measurements, see
[testing instructions](docs/testing-strategy.md). Tests never establish listening quality.

---

## Project Guide

Detailed design and implementation documentation lives in [`docs/`](docs/):

- [Windows installation](docs/installation.md)
- [Startup and shutdown](docs/windows-startup.md)
- [Troubleshooting](docs/troubleshooting.md)
- [TTS configuration](docs/tts-configuration.md)
- [Data storage and backup](docs/data-backup.md)
- [Known limitations](docs/known-limitations.md)
- [Packaging and Tauri evaluation](docs/packaging.md)
- [Phase 6 test and performance report](docs/phase6-report.md)
- [Release notes](docs/release-notes.md)
- [Bulk Repetition Mode](docs/bulk-repetition.md)

- [Architecture](docs/architecture.md)
- [Product requirements](docs/product-requirements.md)
- [API specification](docs/api-specification.md)
- [Database schema](docs/database-schema.md)
- [UI and UX specification](docs/ui-ux-specification.md)
- [TTS provider design](docs/tts-provider-design.md)
- [Implementation roadmap](docs/implementation-roadmap.md)
- [Testing strategy](docs/testing-strategy.md)

---

## License

No license file is currently included. All rights are reserved unless a future license is added to this repository.

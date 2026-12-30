# EchoSpeak · Windows development

**Quick start** — Double-click **Start EchoSpeak.bat** in this folder after setup.
It opens http://127.0.0.1:8000 (or a free local port if busy) in your default browser. Keep the window open
and press Ctrl+C there to stop. Use either this launcher or dev.ps1 at a time.
The launcher uses the existing production build or builds it if missing.
After editing frontend files, run `npm.cmd run build` or use dev.ps1 for live updates.

Enter your own German text, choose a
voice, format and synthesis speed, then select **Generate audio**. Use the
player or **Download audio** after generation. Each submission stores the
original text and recording locally.

## Project library and settings

Open **Saved projects** to search and sort analyzed projects, create a
project from text, rename it or confirm deletion. The recordings section
lists standalone readings and project exports. Project deletion removes its
managed audio and all saved revisions. Downloads outside EchoSpeak stay intact.

**Analyze Text** or **Create project** commits the imported text. Unsubmitted
paste fields are not saved projects. Original text stays immutable. Sentence
edits autosave after 1.5 seconds of inactivity. Name, voice, rate, format,
export gap and practice changes save after 400 ms. Structural edits save
immediately. Wait for Saved before shutting down. Avoid editing one project
in multiple windows.

**Export audio** uses the saved clips in their current order. Choose WAV or
MP3 for the complete reading or selected sentence. Generate missing clips
first. Changing silence affects the export only. Mixed voice settings are
preserved. Exports are limited to 30 minutes and generated one at a time.

**Settings** controls defaults for startup, voice, language, recording and
practice. Save defaults and reload. Storage reports managed audio and live
database usage excluding engine files and backups. Paths are relative to the
configured ECHO_DATA directory (default ./data). To move storage, stop all
instances, back up and copy the data volume, then set ECHO_DATA in .env.
Cleanup only targets managed UUID-named files without database references.
It never clears historical clips still tracked by SQLite.

## German sentence editor

### Shadowing

Open a saved project, select a recorded sentence and choose **Start shadowing**.
Choose **Selected only**, **From here to end**, **Loop sentence** or **Loop range**.
Range endpoints are inclusive. Plays is the total number of listens per sentence,
including the first. Continuous single looping ignores the count. Pause inserts
0–10 seconds of practice time between listens, independent of speed. If a clip
is missing, playback stops there. Choose another row or return to the editor.

Space toggles play and pause, arrow keys move one sentence, R restarts and
Escape stops. Form fields retain their own keys and Space activates focused
buttons. Close with the X to bring the current selection back to the editor.
Scrolling the list suspends following until **Follow current sentence**.

Practice settings are stored in SQLite. Playback offsets are browser-local
for the current address and version. Reopening the same selected clip restores its saved time
without autoplay. Stop resets the current clip. New ports, changed projects
or replaced audio may reset the position. Playback never invokes inference.

Paste a passage and choose **Analyze Text** to create a saved sentence project.
**Generate audio** still creates a single recording from the input above.
**Generate sentences** records the edited list with the selected German voice.
Select a row to edit, listen or regenerate just that clip. Click in the
sentence field before splitting. Merge joins the exact adjacent strings.
Add inserts after the selected row. Save or cancel text edits before moving
on. Structural changes save immediately. Original German text stays available
above the list. **Saved projects** reopens analyzed texts across restarts.

The CPU worker stops at the first error. Retry the failed row or run the
batch again. Valid matching files are reused. After an interrupted server,
allow the configured engine timeout plus 65 seconds for recovery.
Run `node_modules/.bin/playwright.cmd test tests/editor.spec.ts` with
ECHO_TEST_URL set to the current launcher address for the live editor test.
Run the two live suites sequentially since they share one CPU worker.

From PowerShell in this directory with Python 3.15 and Node 26 (tested versions), run

```powershell
py -3 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
npm.cmd ci
.\dev.ps1
```

Open http://127.0.0.1:5173. Stop with Ctrl+C. The launcher migrates SQLite before starting the API on 127.0.0.1:8000. See api.log for startup errors. Alternatively run the migration and servers in separate terminals.

```powershell
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn backend.main:app --no-access-log --host 127.0.0.1
# second terminal
npm.cmd run dev
```

Copy .env.example to .env only to override defaults. Keep data local. Back up the entire data directory with the API stopped before upgrading. For a built UI run npm.cmd run build before starting the API and open port 8000 directly.

## Speech service

The Windows CPU profile uses a separate Python 3.12 environment under
data/engine. For a fresh install, install Git and Python 3.12 in addition
to the app prerequisites. Run `./scripts/setup-cpu.ps1` from PowerShell
where local scripts are permitted. Setup downloads Hangry Labs v1.0,
CPU-only PyTorch and both German packs. It uses the current user's model
cache. No user text is needed for setup. Do not copy data/engine from
untrusted backups because it contains executable files.

After setup, **Start EchoSpeak.bat** starts the local service when port
7860 is free. First startup may take a minute. Use **Refresh voices** if
the engine is still loading. The Windows profile runs with the model hub
offline and accepts local HTTP calls. Close the launcher when finished.
When using dev.ps1, start the speech service separately first.
The development server and the launcher should not share a running
workspace. Restart older processes after code updates.

The default synthesis timeout is 120 seconds. Set ECHO_TIMEOUT in .env
to a value up to 600 before startup for slower machines. Start with a
short passage. Never expose the local API to other users or networks.

### Optional external engine

With Docker Desktop using Linux containers, run docker compose config then docker compose up -d speech. Check Invoke-RestMethod http://127.0.0.1:7860/health/ready. Stop with docker compose down. The full image can require substantial disk and bandwidth. Do not expose this port on LAN. Native administration routes may be accessible to local programs. Verify the release digest and German inventory before relying on this image.

## Checks

```powershell
.venv/Scripts/python -m pytest tests -q
.venv/Scripts/ruff check backend tests
.venv/Scripts/python -m alembic check
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

For live verification, set ECHO_TEST_URL to the running EchoSpeak URL and
run `npm.cmd run test:live` with Edge installed. This writes two recordings.
The default URL is http://127.0.0.1:8000. Unit tests use isolated fixtures.

To refresh the contract after backend changes run the following from the root

```powershell
.venv/Scripts/python -c "from backend.main import app;import json,pathlib;pathlib.Path('openapi.json').write_text(json.dumps(app.openapi(),indent=2))"
npm.cmd run schema
```

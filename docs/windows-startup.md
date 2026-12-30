# Windows startup and shutdown

Use `Start EchoSpeak.bat` after installation. If `dist/index.html` is missing,
the batch file checks npm, installs locked frontend dependencies when absent,
and builds the UI. Rebuild explicitly after a source upgrade: an existing
`dist` folder is not automatically refreshed.

The Python launcher holds an OS byte lock in `ECHO_DATA/launcher.lock`, reserves
loopback port 8000, migrates SQLite and performs a quick integrity check. It
starts FastAPI with the built UI, checks API/UI responses, then starts or waits
for the selected speech service. Engine readiness has a configurable deadline.
The browser opens even after a speech startup failure so editing and saved
audio remain accessible. Use Refresh voices after repairing the engine.

Only one launcher per data folder is supported. A duplicate or occupied app
port reports an error instead of choosing another port. Never manually delete
a lock file while an instance is running; Windows releases the lock on exit.

Press Ctrl+C and wait for shutdown. The backend allows 15 seconds for requests
before task cancellation. Interrupted generation is marked failed; after a
crash, stale work is recovered on the next job/project request after the lease
expires (`ECHO_TIMEOUT + 65` seconds). Valid completed clips are retained.
Force-closing the console or ending a process in Task Manager bypasses graceful
cleanup; a pre-existing engine remains independently managed. A subsequent launch can reuse a
healthy pre-existing service and will not claim ownership of it.

The launcher owns its native process tree through a Windows kill-on-close Job
Object. This includes the virtual-environment redirector and real interpreter,
and also releases descendants if the launcher is forcibly terminated. In Docker mode
it stops only the exact container ID it started. It never uses `compose down`
or stops an already running external container. Docker Desktop itself is never
started or stopped by EchoSpeak.

Development remains available through `dev.ps1`: it checks the API port, starts
a locked API process, waits for health, then runs loopback Vite on port 5173.
Start the speech service separately for this mode. Its finalizer force-stops
only the captured API process; use the production launcher for daily use and
graceful release lifecycle checks.

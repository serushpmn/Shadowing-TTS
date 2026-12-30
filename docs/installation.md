# Windows installation

This is a source distribution for one local Windows user. It is not a signed
installer. Read [release status](phase6-report.md) before relying on it.

1. Install Git for Windows, Python 3.12 with the `py` launcher, and Node.js/npm.
   Use a local writable checkout, outside shared/synchronized storage. The
   application environment used in Phase 6 QA was Python 3.15.2; the native
   engine has its own Python environment. A clean Python 3.12 installation
   rehearsal remains a release gate.
2. Clone the repository and open PowerShell in its root:

   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   npm.cmd ci
   npm.cmd run build
   ```

3. Install the native CPU engine. Initial installation downloads dependencies
   and model weights and needs network access and free disk space:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\scripts\setup-cpu.ps1
   ```

4. Double-click `Start EchoSpeak.bat`. Wait for engine readiness and the browser.
   The production UI and API share http://127.0.0.1:8000. Vite is not needed
   for daily use. Keep the launcher console open.

Do not run the setup script while EchoSpeak is active. It provisions executable
engine code under `data/engine`, independently of `ECHO_DATA`. Model caches may
also live in the current Windows user's Hugging Face cache.

To install the optional Piper/Thorsten German alternative, run
`.venv\Scripts\python.exe scripts/setup_piper.py`, then restart the launcher.
It uses its own `data/piper/env312` environment and verified model downloads;
application and Kokoro packages are unchanged. See [Piper setup](piper-engine.md).

For upgrades, stop EchoSpeak, [back up](data-backup.md), update the checkout,
reinstall application requirements, run `npm.cmd ci` and `npm.cmd run build`,
then start the launcher. It checks/migrates the database before serving.
Do not downgrade a migrated database with an older checkout; restore a matching
code/data backup instead.

Docker is optional. See [TTS configuration](tts-configuration.md). Do not install
Tauri, Rust or another desktop wrapper to use this release.

# Optional German Piper engine

## Choice and research (2026-12-30)

Piper with Thorsten CC0 is the selected practical local alternative for this
PC: Intel i5-7200U (2 cores), 8 GB RAM and Intel HD Graphics 620. It uses a
German-only voice trained on the speaker's own German recordings. This is a
hardware-fit choice, not a proven universal quality ranking or a claim that
every passage sounds more fluent than Kokoro. Compare both engines with the
same passage and choose the voice you prefer.

| Candidate | Verified upstream facts | Decision for this PC |
|---|---|---|
| [Piper / Thorsten CC0](https://huggingface.co/Thorsten-Voice/Piper-Thorsten-CC0) | German male voice, neutral style, CC0 model, ONNX export ~63.5 MB. The author documents phonemization limitations and a single-listener comparison with the older Piper voice, not with Kokoro. | Installed and tested locally; no GPU or paid API required. |
| [Qwen3-TTS 0.6B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | Apache 2.0, German among ten languages, nine preset speakers; native speaker languages are Chinese, English, Japanese and Korean. Official example uses CUDA/BF16. | Possible future option for more capable hardware. Not installed or benchmarked here. |
| [Chatterbox Multilingual](https://github.com/resemble-ai/chatterbox) | MIT project; German is supported. Official examples use CUDA; reference-language mismatch can affect accent. | Not installed or benchmarked here. Adds a larger inference stack and reference-voice considerations. |

[Piper runtime](https://github.com/OHF-Voice/piper1-gpl) is GPL-3.0, separate
from the Thorsten model's CC0 dedication. Piper and its dependencies are
installed separately from the application and Kokoro environments. No hosted
speech service, trial, key, cloning upload or paid account is used.

## Install and choose

From the project directory, with Python 3.12 and the Windows `py` launcher:

```powershell
.venv\Scripts\python.exe scripts/setup_piper.py
```

The installer creates `data/piper/env312`, installs Piper 1.9.3 and a private
FastAPI/Uvicorn wrapper, and downloads only the model and its configuration
from pinned revision `f452178c9105bdcbd662c219756dc3a177b4f6d5`.
Both files are checked against fixed SHA-256 digests. The upstream model card
is retained beside them. Python 3.12 is intentional: ONNX Runtime has no wheel
for the application's current Python 3.15 environment. Initial installation
needs internet; ordinary speech generation stays local and offline.

Restart EchoSpeak and refresh the browser. Choose **Piper · Thorsten (German)**
in **Engine**, then select its Thorsten voice if necessary. Choose **Kokoro**
to return to Martin/Victoria. This selector applies to direct recording,
sentence generation and bulk preparation. Existing prepared audio keeps its
original engine/voice; changing the selector alone does not replace it.

To remember a preference, use **Settings → Default engine**, select its
**Default voice**, then **Save defaults**. Defaults apply on reload. An
unavailable preferred engine is reported rather than silently substituted.
Refresh voices preserves the currently selected engine. Existing settings
remain unchanged until the user saves them.

## Isolation and limits

- Provider ID `local` and Kokoro's adapter/configuration remain intact. New
  provider ID `piper` implements the same async port. No database migration or
  public request-schema change is required.
- The launcher starts Piper only after installation, on loopback port 7861.
  It owns only processes it starts; an existing external service is left alone.
  Piper startup failure does not stop Kokoro or saved-audio playback.
- `ECHO_PIPER_ENGINE` defaults to `http://127.0.0.1:7861`; only loopback URLs
  are accepted in trusted configuration. A custom address requires an external
  service. No browser control accepts URLs or filesystem paths.
- The private service exposes readiness, inventory and speech endpoints.
  Inventory follows the verified single-speaker German model. Unknown voice IDs
  are rejected. Revision includes model commit, Piper, ONNX Runtime and adapter.
  Model/config hashes are checked again at startup.
- WAV and MP3 use the existing application contract. Piper produces 22,050 Hz
  mono WAV; the existing storage/export pipeline decodes at 24 kHz. MP3 uses
  the existing FFmpeg encoder. Rate range is 0.5–2×, mapped to inverse Piper
  length scale. The configured cap remains at most 20,000 Unicode code points;
  existing request timeouts and audio limits still apply.
- The private service rejects browser origins, unexpected hosts, extra request
  fields and overlapping inference. Validation responses and wrapper logs do
  not echo source text. Streaming is explicitly unsupported.
- HTTP cancellation stops awaiting a response; it does not guarantee that an
  already running inference thread has stopped. A busy service fails explicitly,
  matching the existing HTTP engine limitation.

## Verification

Run the ordinary project tests plus:

```powershell
.venv\Scripts\python.exe scripts/check_piper_live.py
```

The live check uses temporary project data, starts an owned Piper service only
if necessary, and writes [piper-live-check.json](piper-live-check.json). It
exercises discovery, German generation, duplicate clip reuse across two batches,
bulk MP3 export and a direct MP3 recording at another synthesis rate. It does
not rank listening quality. Deterministic browser checks use simulated voices.

Checks passed 54 backend and 39 frontend tests, all six deterministic Edge
browser checks, the production build, ESLint and Ruff. Engine selection/defaults
also passed at a 360-pixel viewport, and existing bulk MP3/timing/editor/export
flows passed. Real Piper generation/export passed on this PC. The existing
TestClient deprecation warning remains. The first installation attempt used Python 3.15
and failed because ONNX Runtime had no compatible wheel; the separate Python
3.12 installation passed. The first new browser check used an overly strict
label-text locator; using the combobox's accessible name resolved that test
failure without changing the product.

After restart, the installed app on port 8000 also passed real Kokoro and Piper
line generation, bulk practice MP3 export, attachment download and decoding.
Both providers were ready, the pre-check settings remained identical, and test
projects were removed. A standalone smoke recording initially could not be
trashed through the existing project route because that route excludes `whole`
revisions. Only that identified test recording was cleaned up separately; no
deletion behavior was changed as part of this engine addition.

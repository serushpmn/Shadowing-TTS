# TTS configuration

Copy `.env.example` to `.env` only to override defaults. Settings are read on
process startup. Restart after changing them.

| Variable | Default and bounds |
|---|---|
| `ECHO_DATA` | `data`; private SQLite/audio root, local disk only |
| `ECHO_ENGINE` | `http://127.0.0.1:7860`; validated loopback destination |
| `ECHO_PIPER_ENGINE` | `http://127.0.0.1:7861`; optional Piper service, validated loopback destination |
| `ECHO_ENGINE_MODE` | `native`; alternatives `docker`, `external` |
| `ECHO_TIMEOUT` | 120 seconds, 1–600 per inference request |
| `ECHO_STARTUP_TIMEOUT` | 180 seconds, 5–600 for engine readiness |
| `ECHO_CPU_THREADS` | 2, 1–32; native OMP/MKL and Torch intra-op threads |
| `ECHO_OPEN_BROWSER` | `true`; set false for headless launcher checks |
| `ECHO_MAX_CHARS` | 20000, 1–20000 Unicode code points |

Native mode uses the provisioned `data/engine` installation relative to the
checkout, even when project data moves via `ECHO_DATA`. It disables Hugging Face
network downloads at runtime and serves the German Martin/Victoria model
families. It uses one Torch inter-op thread and rejects overlapping POSTs at
the deployment wrapper. HTTP timeouts cannot guarantee remote work stopped.
Voice availability is discovered; metadata is not evidence of pronunciation
or listening quality. Model weights changed under the same adapter revision
require force regeneration to avoid stale cached clips.

Phase 6 upgrades the native Transformers profile to 5.27.1, pip to 26.3.1 and
setuptools to 81.0.0. Two unique setuptools advisories remain because the fixed
versions conflict with Torch 2.11's declared constraint; see the release report.
The adapter revision changes to invalidate earlier clip fingerprints. Existing
audio stays playable; new generation does not reuse older profile fingerprints.

Docker mode requires an already running Docker Desktop, Compose and a locally
provisioned image:

```powershell
docker info
docker compose config
docker compose pull speech
docker compose up -d speech
Invoke-RestMethod http://127.0.0.1:7860/health/ready
```

Set `ECHO_ENGINE_MODE=docker`. Compose publishes only loopback 7860, sets a
2-CPU/4-GiB limit, limits process count and requests German CPU families. Those
limits are configuration, not measured hardware requirements. The existing
image tag is not digest-pinned; Docker execution and image compatibility remain
unverified on the Phase 6 host. The Compose healthcheck assumes `python` exists
inside that image. Validate it before Docker distribution.

External mode starts/stops no engine. Use it for an independently managed local
provider. Managed native/Docker modes require the default address. No API accepts
an arbitrary inference URL from the browser.

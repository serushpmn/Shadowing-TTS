# Phase 6 implementation and QA report

Date: 2026-12-30. Status: **release candidate; not production-ready**.

## Implementation

Preserved React/strict TypeScript/Vite, FastAPI/Pydantic, SQLite/Alembic and the
async HTTP provider boundary. The production frontend is served by FastAPI;
there is no extra frontend server to supervise. Tauri was evaluated and deferred
in [packaging.md](packaging.md).

The launcher now checks data ownership, port availability, migrations, database
integrity, API/UI readiness and selected speech deployment. It retains native
process-tree ownership through a Windows kill-on-close Job Object and tracks
only an exact Docker container it starts. Existing services are never claimed.
Speech startup failures leave editing/saved playback available. Production
shutdown allows 15 seconds before cancelling active API tasks. Cancelled
generation records INTERRUPTED; expired crash leases recover on subsequent use.

Exports assemble PCM through managed files rather than a full Python bytearray.
File publishing, export, purge and cleanup share a gate. Cache checksums stream
from disk. Disk-space preflights supplement explicit mid-operation errors.
Actual request-body bytes are bounded before JSON parsing. Stored-data errors
are redacted; asset downloads validate ownership, deletion state and file size.

Deletion now uses recoverable Trash, with restore and explicit permanent purge.
The existing deleted_at field suffices; no migration was added. OpenAPI and
TypeScript contracts were regenerated. Documentation now distinguishes
implemented behavior from historical plans.

## Checks and evidence

| Check | Result |
|---|---|
| Initial backend baseline | 12 passed, 1 deprecation warning |
| Expanded backend/API/storage/Windows regression | 28 passed; 1 existing TestClient deprecation warning |
| Frontend Vitest | 5 passed in 2 files |
| ESLint and Ruff | Passed |
| Production TypeScript/Vite build | Passed |
| Isolated deterministic Edge E2E | 2 passed; simulated provider, actual browser decoding/downloads |
| Real-engine Edge E2E after Transformers upgrade | 4 passed in about 1.5 minutes |
| Migration/backup fixture | Populated 0001→head, Alembic drift check, integrity/FK checks and stopped-copy restore passed |
| Launcher lifecycle | Startup smoke, duplicate lock/release, simulated interrupt cleanup and native Job Object descendant termination tests |
| Dependency consistency | Application and native engine pip check passed after remediation |
| npm audit | 0 reported vulnerabilities |
| Application requirements pip-audit | No known vulnerabilities in the pinned requirements |
| Native engine pip-audit | 3 entries across 1 package; 2 unique advisories; 1 package skipped |

Live suites exercised both German voices, standalone WAV/MP3 generation,
sentence segmentation/editing, independent sentence audio, cache reuse, repeat,
pause/navigation shortcuts, project reopen, persistence, search and exports.
The isolated suite additionally exercises Trash/restore, settings changes,
narrow layout and local security rejection. Backend tests cover cancellation,
missing audio, corrupt database preservation, invalid stored data, actual body
limits, Windows junctions and file-operation conflicts. These checks do not
replace a pronunciation/listening assessment or manual screen-reader testing.

Initial checks exposed a Windows lock-read error and overly strict browser test
locators; both were fixed before rerunning. The first resource probe measured
only the venv redirector; its CPU/RSS figures were discarded and the probe now
includes descendants. The initial engine audit reported 27 entries in pip,
setuptools and Transformers. An attempted fixed setuptools upgrade conflicted
with Torch; the final environment passes pip check at setuptools 81.0.0, with
remaining findings retained below rather than suppressed.

## Actual resource measurements

Raw evidence: [phase6-measurements.json](phase6-measurements.json). Windows 11
build 26300, Intel Core i5-7200U (2 cores/4 logical CPUs), about 7.9 GiB usable
RAM. API Python 3.15.2; engine Python 3.12.10, CPU Torch 2.11.0, Transformers
5.27.1. Native inference uses two intra-op and one inter-op threads.

This is a short developer-machine probe with cached model files and concurrent
development activity. It is not a controlled comparison, cold-machine benchmark,
p95 estimate, minimum hardware requirement or long-running soak. Resource
samples aggregate the native process tree at 100 ms; transient peaks may be
missed. API RSS includes the in-process measurement harness. API startup timing excludes imports/migrations; engine readiness is
process start through health readiness with already provisioned weights.

| Measurement | Observed |
|---|---|
| Native engine readiness | 31.153 s |
| API server start to readiness, excluding migration/import | 0.053 s |
| Victoria, 78 code points, first / second generation | 13.157 / 10.607 s |
| Victoria output duration / real-time factors | 5.975 s / 2.202 and 1.775 |
| Martin, same prompt, first / second generation | 17.743 / 7.165 s |
| Martin output duration / real-time factors | 5.225 s / 3.396 and 1.371 |
| Engine CPU time across generation interval | 67.625 CPU-seconds over 48.678 wall-seconds |
| Approximate engine CPU utilization | 138.9% of one logical CPU; about 34.7% of 4 logical CPUs |
| Sampled peak engine process-tree RSS | 1,437,650,944 bytes (about 1.34 GiB) |
| Sampled peak API RSS | 121,311,232 bytes (about 115.7 MiB) |
| Analyze 20,000 code points into 290 sentences | 0.212 s |
| Re-read that project 100 times through HTTP | 1.665 s total |
| Staging files after generation probe | 0 |
| Temporary data after generation/reopen probe | 2,249,392 bytes |

The probe closes owned services after testing and uses a temporary database;
normal project data was not used. No before/after memory claim is made for
export staging: the eliminated buffering is established by implementation and
assembly regression tests, not a comparative memory experiment.

Failed regeneration now retains the previous ready sentence clip while the job
reports failure. A real SQLite/file/provider regression verifies it remains
available after a forced regeneration times out.

## Security/dependency findings

[Application audit](phase6-python-audit.json) scans pinned requirements;
[engine audit](phase6-engine-audit.json) scans the installed engine package list.
These are advisory-database checks, not source audits or supply-chain proofs.

Remaining setuptools 81.0.0 findings are PYSEC-2026-3447 / CVE-2026-59890
(duplicated aliases in the audit result; fixed in 83.0.0), and
GHSA-xmj3-9gf7-h52w (fixed in 84.1.0). Torch 2.11.0+cpu declares setuptools<82,
so installing either fixed version produces a dependency conflict. Do not ignore
that conflict or label the engine clean. A compatible upstream Torch/tooling
upgrade needs separate validation. The CPU-tagged Torch wheel was skipped by
pip-audit because its exact distribution version was not found on PyPI.

Native transitive dependency/model downloads remain incompletely hash-locked.
Docker image provenance/digest and container security have not been verified.
Loopback isolation and trusted local model sources reduce exposure but do not
resolve these release gates.

## Unexecuted gates and known issues

- Clean Windows installation/upgrade on the documented Python 3.12 app baseline,
  including a real backup-medium restore.
- Docker Desktop/Compose execution, image healthcheck compatibility, digest
  verification, owned-container lifecycle and offline restart. Docker is absent
  from PATH on this machine; branch behavior is partly covered by doubles only.
- Multi-hour soak, full 500-sentence inference, maximum-duration export resource
  profile, power-loss and real disk-exhaustion tests. Large text analysis/reopen
  was measured; full 20,000-character synthesis was not.
- Independent German listening review, pronunciation/truncation assessment,
  screen-reader/zoom checks and additional browser engines.
- Engine setuptools advisories, skipped Torch wheel, full dependency/model
  provenance and redistribution/license notices.

Legacy live practice tests still depend on editor-created clips. In-memory
individual audio validation remains bounded but may use substantial memory.
Permanent purge can partially remove files before a filesystem error; the
tombstone remains retryable. Resume offsets are browser-local. More detail is
in [known-limitations.md](known-limitations.md).

## Windows use and release decision

Follow [installation.md](installation.md), then start `Start EchoSpeak.bat`.
Use native mode for the validated local path; keep the console open and stop
with Ctrl+C. Back up stopped data before upgrades. See [startup](windows-startup.md),
[troubleshooting](troubleshooting.md), [configuration](tts-configuration.md) and
[backup](data-backup.md).

Core regression and live native functionality have evidence, but unresolved
engine advisories and installation/distribution gates prevent production-ready
sign-off. No installer was published and no release was deployed.

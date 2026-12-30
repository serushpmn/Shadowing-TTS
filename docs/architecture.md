# Architecture and operating boundaries

## Bulk repetition extension

Line import and bulk preference validation extend the existing project/API
services. `lines-1` revisions retain independent line units; ordinary `de-1`
segmentation remains the default. Generation and audio storage use the existing
sequential clip pipeline and project-local cache, without duplication for plays.
An optional transport policy supplies per-line automatic/manual repeat gaps and
a separate inter-line gap. Resume snapshots preserve the current repetition and
remaining silence, restoring paused. The normal shadowing transport retains its
previous policy. See [feature architecture and tests](bulk-repetition.md).

## Phase 6 implemented hardening

The production launcher reserves loopback port 8000 and an OS lock per data
root. FastAPI serves the production frontend; there is no separate production
Vite server. Native Windows inference runs in a kill-on-close Job Object,
including the venv redirector and its descendant interpreter. Existing healthy
engines are reused without ownership. Docker mode tracks an exact started
container ID; external mode manages no engine lifecycle.

Generation remains durable SQLite metadata plus sequential background work.
Cancelled tasks record INTERRUPTED; expired crash leases recover on subsequent
requests. A shared file gate coordinates publishers, exports, cleanup and purge.
Export decodes into managed disk staging and streams WAV/MP3 publication; no
whole-project PCM bytearray is retained. Individual generation/audio validation
buffers remain bounded but in memory. Request body limits count actual received
bytes before JSON parsing. Database and stored-model validation failures return
safe storage messages.

Delete now tombstones projects using the existing deleted_at field. Trash can
restore or permanently purge them; assets of tombstoned projects are not served.
No schema migration was needed. Cleanup preserves registered history/trash.

The descriptions below include historical phase behavior and proposed future
contracts. This section and [known limitations](known-limitations.md) describe
the current release behavior; cancellation APIs, immutable take timelines and
the isolated container topology below are still proposals.

## Local topology

Phase 5 assembles exports in a bounded worker thread. Verify project
ownership, checksums and revision before decoding to 24 kHz mono PCM.
Insert 24 zero samples per millisecond at internal boundaries. Encode once
and verify the active clip IDs again before publishing. The export request
waits for the worker. Identical asset order, gap and format reuse a verified
export. Only one export per API process runs at a time.

Project deletion commits the SQLite cascade before unlinking owned files.
Interrupted deletions may leave unreferenced files. Explicit storage cleanup
uses an immediate transaction, refuses active jobs and skips registered
assets, links, unexpected filenames and unrelated directories. The existing
TTS and playback controllers retain their previous responsibilities.

Phase 4 uses a React dialog and a browser-only Transport controller.
It reads the editor snapshot and existing asset URLs. One HTMLAudioElement
owns the current listen. Detaching it invalidates stale events. The ended
event triggers the next practice interval, measured with performance.now().
Only the progress component polls media time. Playback and practice gaps
are independent of synthesis speed. Saved preferences and offsets are
browser-local. No database or API change is required for this phase.

Phase 3 keeps whole-text generation available. The editor uses revision
snapshots and sequential batches with a heartbeat renewed per sentence.
Generation hashes the exact text, language, provider ID, adapter revision,
voice, rate, format and clip profile. Reuse requires a matching project,
file size and SHA-256 checksum. The current native revision identifies the
adapter profile, not replacement model files. Force regeneration after
changing weights under the same profile. A failed batch stops at the
first failing row. Retry selected or generate again to reuse completed
clips. Browser polling resumes when the project is reopened.

Phase 2 adds an optional native Windows CPU service, started by the launcher
when provisioned. The same HTTP port can instead point to a separately
started service. Use one EchoSpeak instance per data volume. A SQLite write
transaction admits one job and rejects concurrent submissions with 429.
FastAPI performs synthesis after the response. A stale job is marked failed
on the next status check or submission after the configured timeout plus 65 s.
Inference can continue remotely after HTTP timeout. Whole-text submissions
store one project, one unsplit revision and a validated original-format
recording, with frame count measured after 24 kHz mono decoding.
No resumable queue, timeline or automatic retry in this phase.

Phase 1 Windows development runs Vite and FastAPI on the host. Compose publishes only the speech service on 127.0.0.1:7860 for the host adapter. This temporary development topology differs from the intended isolated deployment below. The release tag still needs digest validation. See [Windows setup](../README.md).

Browser → loopback FastAPI (built React assets and /api/v1) → application services → repositories → SQLite. A single worker in the API process claims durable jobs, calls an isolated speech service through the [provider port](tts-provider-design.md) and runs FFmpeg against managed files. The browser only sees application IDs. Use one API process with blocking work off the event loop. This trades parallel throughput for predictable memory and restart recovery.

Compose runs Linux containers. Publish only 127.0.0.1:8000. Keep inference on a dedicated internal network with no published port, no project volume and its own model cache. Prefer a digest-pinned full image for offline use. Tiny requires provisioning assets with network access before offline operation. Run migrations once before accepting writes. Vite development uses a loopback proxy with the same API paths.

**Windows feasibility** is conditional. Use [Docker Desktop with WSL 2](https://docs.docker.com/desktop/features/wsl/) and Linux named volumes for SQLite locking and audio. Start with CPU. Optional [NVIDIA passthrough](https://docs.docker.com/desktop/features/gpu/) requires compatible hardware, WSL kernel and drivers. Docker CLI was unavailable on PATH during planning. Confirm architecture, virtualization, disk, model availability, CPU time and memory on the target machine before committing to performance. Do not require GPU for the baseline.

## Segmentation

Keep initial input immutable. Represent each working revision as ordered nonblank strings including surrounding whitespace. Concatenation must equal the working text exactly. Pass arrays across the wire to avoid UTF-16 versus code point index mismatches. Split on grapheme boundaries only. Strip outer whitespace only in the synthesis copy.

Use a locale strategy registry with Unicode punctuation and paragraph fallback. German rules protect decimal numbers, dates, initials, URLs and contextual abbreviations (Dr., z. B., usw.). Group ellipses and closing quotes with the preceding clause. Attach separating whitespace to the preceding sentence. Preview ambiguous boundaries, allow manual split/merge and never resegment on save. Example “Dr. Weiß zahlt 3,50 €. Danke!” yields two utterances. Reject oversized utterances with the sentence ID and a split suggestion.

## Audio pipeline

1. Snapshot revision, settings and provider identity. Resolve each requested sentence by a project-local fingerprint of exact synthesis text, language, voice, provider revision, rate and preprocessing/audio profile versions. Reordering and gap changes reuse valid clips. Validate cached files before reuse.
2. Bound response size and decoded duration. Decode only approved formats, resample to mono signed 16-bit PCM WAV at 24 kHz. Preserve natural edge pauses. Fail on empty, corrupt or silent output. Write a file per clip.
3. For a full take concatenate PCM frames in order, inserting 24 × gapMs zero frames between neighbors only. Record half-open speech intervals in frames. At 500 ms, two 24,000-frame clips start at 0 and 36,000 and end at 60,000 total. Configured silence is additional to recorded pauses.
4. Save timeline and WAV atomically from the reader's perspective. Export from the clips with the requested gap. Encode MP3 once at 128 kbps using a verified FFmpeg build. Never time highlights from compressed offsets. A single-sentence take has no added gap.
5. Use HTMLAudioElement for linear WAV playback with indexed seeking. For repeats or custom gaps schedule individual decoded clips on the Web Audio clock with a bounded lookahead. Cancel queued sources on seek, rate change or mode switch, resuming from the current source frame. Keep one transport owner. See [interaction rules](ui-ux-specification.md).

## Jobs and storage

Persist queued → running → succeeded or failed. Stages are validating, synthesizing, assembling and exporting as applicable. A queued cancellation is immediate. Running → cancelling → cancelled stops new calls, closes HTTP and terminates subprocesses. Remote computation may continue. Recheck cancellation transactionally before publish. On restart fail abandoned running jobs as INTERRUPTED, finalize cancellations and retain queued jobs. A retry creates a new job sharing valid clips. Polling survives page reload. No long database transactions during I/O.

Use a private data volume with db/echo.sqlite3, projects/{projectUUID}/audio/{assetUUID}.{wav|mp3} and per-job staging on the same filesystem. Create exclusive files, flush, atomically rename then commit references. A crash can leave orphans. Reconcile at exclusive startup, flag missing assets and remove verified unreferenced staging and files. Retain history until project deletion. Confirm deletion, tombstone first, reject new access, cancel work, drain file readers, unlink project files then cascade rows. Retry pending cleanup after restart. Back up the entire stopped volume and verify restores against checksums.

## Trust model

Trusted single-user host. No LAN exposure, telemetry or external text processing. Local files are plaintext. Other local processes with user permissions remain a risk. Validate Host and Origin, disable cross-origin sharing, require JSON and a same-origin session CSRF token for writes, reject foreign origins. Use restrictive self-only CSP with explicit local media allowances. Render input as text. Never log text, credentials, raw upstream bodies or local paths.

Only operator-configured destinations, redirects disabled. Run containers unprivileged with bounded resources. Use fixed argv without a shell, local file/pipe protocols only, no stdin interaction, timeouts and byte caps. Resolve server-generated paths under the private root and reject links, traversal and reparse points. Limit request bodies to 1 MiB, queue to 10 active jobs and output to 30 minutes per take. Check free space before work and handle mid-write exhaustion. Validate these controls before release.

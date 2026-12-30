# EchoSpeak HTTP v1

## Bulk repetition extension

POST /projects/analyze accepts optional splitMode (`sentences`, the unchanged
default, or `lines`). Lines mode ignores whitespace-only LF/CRLF/CR lines and
preserves each retained line verbatim, storing the full original input. Projects
keep the existing maximum of 20,000 code points and 500 units. GET /projects adds
inputMode to summaries (`sentences` or `lines`).

PATCH /projects/{pid} accepts optional bulk:
{repetitions:1–100,pauseMode:"automatic"|"manual",manualPauseSeconds:0–120,
linePauseSeconds:0–120,playbackRate:0.5–1.5}. Subfields have documented defaults
in OpenAPI. Values are strict and finite. Bulk settings are independent of
ordinary practice settings. Existing generation, asset and session routes are
reused. See [bulk behavior and validation](bulk-repetition.md).

## Phase 6 changes

DELETE /projects/{pid} moves a project into Trash and retains files. GET /trash
returns {items:[{id,title,deletedAt}]}. POST /projects/{pid}/restore accepts {}
and returns {restored:true}. DELETE /trash/{pid} accepts {} and permanently
purges files/rows, returning {purged:true}; a file failure retains the tombstone
for retry. Asset GET returns 404 for trashed projects. These remain session/CSRF
protected writes. Cleanup preserves trash. Actual write-body bytes are capped
at 1 MiB before decoding. Storage failures return safe messages.

OpenAPI and generated TypeScript remain the implemented wire contract. The
later Resources table includes planned routes and should not be read as a list
of available endpoints.

## Phase 5 implemented routes

GET /projects returns analyzed project summaries with creation/update
times, counts and recording state. PATCH /projects/{pid} accepts title,
voice, practice and silenceMs independently. DELETE /projects/{pid}
returns a count of pending file removals. GET /recordings lists exports
and standalone readings. POST /projects/{pid}/exports accepts version,
format, gapMs and optional sentenceId and returns assetId for download.
Optional `bulk` settings export a line project's complete practice sequence
with repetitions, tempo, practice pauses and additive line gaps. Do not combine
`bulk` with `sentenceId`; `gapMs` is required but bulk timing controls its gaps.
Exports over 30 minutes fail with `EXPORT_LIMIT` (422). Existing prepared clips
are reused without inference. See [bulk repetition](bulk-repetition.md).
GET and PUT /settings read or replace local defaults. GET /storage reports
relative locations and bytes. POST /storage/cleanup returns removed count.
Use JSON, the session cookie and CSRF header for every write.

## Phase 3 sentence projects

All paths below are under /api/v1. Use the existing session and CSRF header for writes.
The generated OpenAPI and TypeScript schemas describe the implemented payloads.

| Route | Contract |
|---|---|
| POST /projects/analyze | {text} creates a German project and returns Document (201) |
| GET /projects | {items} of analyzed project IDs and titles in recent edit order |
| GET /projects/{pid}/sentences | Document with immutable originalText, version, lastSettings, activeJob and ordered sentences. Each row has a stable id, source when available, position, timestamps and nullable audio |
| PATCH /projects/{pid}/sentences/{sid} | {version,action,text?,position?} returns updated Document. edit replaces text, add inserts text after sid, delete removes sid, split takes a Unicode code point offset, merge appends the next row, move takes a zero-based final position |
| POST /projects/{pid}/generations | {version,providerId,voiceId,synthesisRate,format,sentenceIds?,force?} returns Status (202). Omit IDs or use null for all. Force bypasses reuse for the requested set |
| GET /jobs/{job_id} | Poll completed, total, state and error. Use the sentences route for per-row status. GET /assets/{assetId} streams individual clips |

409 indicates conflicting versions or editing during generation, 422 invalid
operations and 429 a busy worker. Each accepted batch creates a fresh job.
Sentence writes use the version in the body instead of the planned ETag contract.

## Phase 2 implemented surface

The local studio uses GET /session, /health, /providers, /providers/{key}/health,
/providers/{key}/languages and /providers/{key}/voices?language=de-DE.
POST /generations accepts {text, language, providerId, voiceId, synthesisRate, format}
and requires the session cookie, X-CSRF-Token and a UUID Idempotency-Key.
It creates a whole-text project snapshot and returns HTTP 202 and Location.
GET /jobs/{job_id} returns {id, projectId, state, stage, completed, total, assetId,
error, code, durationMs}. The last four fields are nullable. Error is a safe string.
GET /assets/{asset_id} supports byte ranges and ?download=true.
The project-scoped endpoints and editing contracts below describe later phases.

Base /api/v1. UTF-8 JSON, camelCase, UUID resource IDs, opaque provider/voice IDs, RFC 3339 UTC. Pydantic rejects extra fields and nonfinite numbers. Generate strict TypeScript contracts from OpenAPI. Lists use {items, nextCursor} with nullable cursor, query limit 1–100 (default 30) and opaque cursor. Sort history newest first with ID tie-break. Discovery lists are unpaged {items}.

## Resources

| Method and path | Request → success |
|---|---|
| GET /session | Same-origin session cookie and {csrfToken} for X-CSRF-Token on writes |
| GET /health | {state,storageReady}, 503 if persistence unavailable |
| GET /providers | Items {id,label,state,capabilities} per [port](tts-provider-design.md). Application exports remain available independently |
| GET /providers/{id}/languages | Items {tag,label} |
| GET /providers/{id}/voices?language=de-DE | Items {id,label,language} |
| POST /segmentations | {text,language} → {sentences:string[],splitterVersion} preview |
| POST /projects | {title,text,language} → 201 Project with initial segmentation |
| GET /projects | Page of {id,title,updatedAt,version} |
| GET /projects/{p} | Project plus ETag containing quoted version |
| PATCH /projects/{p} | Any of {title,preferences,revision:{language,sentences:string[]}} → Project. Replace whole supplied sections. Changing locale clears incompatible voice |
| DELETE /projects/{p} | 202 {id,state:"deleting"}. GET returns 410 with cleanup state while pending, 404 after removal |
| GET /projects/{p}/revisions/{r} | Revision including ordered sentence objects |
| POST /projects/{p}/generations | Generation → 202 Job and Location |
| GET /projects/{p}/jobs | Page of Job including failed attempts |
| GET /jobs/{id} | Job, poll every second while active and back off in background |
| POST /jobs/{id}/cancel | {} → 202 Job, already cancelled returns 200, completed conflict 409 |
| GET /projects/{p}/takes | Page of {id,revisionId,createdAt,scope,voiceLabel,durationFrames} |
| GET /takes/{id} | Take with immutable timeline |
| POST /takes/{id}/exports | {format:"wav" or "mp3",gapMs} → 202 Job. For a single sentence use zero |
| GET /assets/{id} | audio/wav or audio/mpeg, Content-Length, Accept-Ranges bytes, 200 or 206, invalid range 416. Use ?download=true for attachment with generated filename |

PATCH and DELETE require If-Match (428 absent, 412 stale). Return updated ETag after changes. Job creation requires Idempotency-Key UUID. Replay same payload returns original job, different payload under same key returns 409. Retry with a new key. Only allow IDs reachable in the live project. Never accept paths.

## Shapes

- Project = {id,title,originalText,version,updatedAt,revision,preferences}. Revision = {id,number,language,sentences:[{id,ordinal,text}]}. On edit use the submitted array verbatim. Restore by previewing originalText and saving a new revision.
- Preferences = {providerId,voiceId,synthesisRate,playbackRate,gapMs,plays,loop,resumeTakeId,resumeFrame}. IDs initially null, rates 1, gap 500 ms, plays 1, loop false and frame 0. Playback 0.5–2, gap 0–10000 integer ms, plays 1–10 total. Title 1–120 characters. See [input limits](product-requirements.md).
- Generation = {revisionId,sentenceId,providerId,voiceId,synthesisRate,gapMs}. Null sentenceId selects the entire revision. Resolve language from revision. Validate against fresh discovery. Never mix revisions.
- Job = {id,projectId,kind,state,stage,completed,total,createdAt,result,error}. Kind generation or export. States and stages follow [lifecycle](architecture.md). Count validated clips including reuse, or one export. Assembly can still fail after all clips. Result null until success then {takeId} or {assetId}. Error nullable.
- Take = {id,revisionId,createdAt,providerId,voiceId,voiceLabel,synthesisRate,gapMs,masterId,sampleRate,durationFrames,items:[{sentenceId,clipId,startFrame,endFrame}]}. Serve the matching revision even when the editor has advanced.

## Failure contract

HTTP errors wrap Error in {error}. Example for an unavailable voice

`{"error":{"code":"VOICE_UNAVAILABLE","message":"Choose another voice.","retryable":false,"field":"voiceId","requestId":"req-42"}}`

Error includes code, safe message, retryable, requestId and optional field or sentenceId. Map origin/token to 403, missing resource 404, stale catalog 409, size 413, validation 422, queue full 429 with Retry-After, bad provider response 502, offline 503, timeout 504 and storage full 507. Accepted jobs communicate failures in Job.error over HTTP 200. Additional codes AUDIO_INVALID, ENCODE_FAILED and INTERRUPTED. Retry transient connection failures once before receiving bytes. Avoid automatic resubmission after uncertain completion.

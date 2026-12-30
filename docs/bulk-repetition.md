# Bulk Repetition Mode

## Use

Restart EchoSpeak after updating the application, then select **Bulk repetition**
beside **Sentence studio**. Select a German voice using the existing speech
controls above the bulk workspace.

1. Paste text into the large bulk input. Each non-empty LF, CRLF or CR line is
   one audio unit, even if it contains several sentences. Whitespace-only lines
   are ignored; retained line text, Unicode and order are preserved. The complete
   original input, including empty lines and line endings, is saved separately.
2. Set repetitions, pause mode, between-line pause and playback speed. Review
   **Detected lines** before preparing audio.
3. Choose **Prepare audio**. Settings and source are saved in SQLite. Generation
   uses the existing sequential clip worker and cache. Matching audio is reused;
   repetition never invokes the speech engine. Identical lines within a project
   can share one validated file.
4. Choose **Start** when preparation completes. Playback does not start
   automatically after generation or a refresh.
5. Choose **Download MP3** to save the complete practice sequence, including
   every repetition, practice pause, additional line gap and playback speed.
   Export reuses prepared clips and works with the speech engine offline.
   The maximum exported duration is 30 minutes; longer setups report an error
   so repetitions, pauses or line count can be reduced.

**Pause** freezes audio or the remaining silent practice time. **Resume** uses
the remaining position/time, without starting a new repetition. Previous/Next
and clicking a detected line reset that line to repetition 1 and cancel the
old playback/gap. Navigation continues playing only if playback was active.
**Stop** cancels playback/timers and resets to line 1, repetition 1. **Start
again** restarts a completed sequence. **Edit setup** stops the session so its
settings can be changed.

Playback controls support native keyboard activation. Within the playback
controls, Left/Right select lines and Escape stops. Space activates the focused
play/pause button. There is one audio owner; switching back to Sentence studio
disposes bulk playback and saves its position.

Saved bulk projects are available in the bulk dropdown. The last project ID
and `#bulk` view are remembered by the browser. The ordinary project library
also supports renaming, Trash and deletion of bulk projects. Changing the raw
input and preparing again creates a new project, retaining the previous source.

## Settings and sequence

| Setting | Range/default |
|---|---|
| Repetitions per line | 1–100, default 3 |
| Pause mode | Automatic by default; Manual is available |
| Manual repeat pause | 0–120 seconds, default 5 |
| Pause between lines | 0–120 seconds, default 0 |
| Playback speed | 0.5×–1.5×, default 1×; independent of synthesis speed |
| Input | Existing configured character limit (at most 20,000 Unicode code points), at most 500 retained lines |

For 3 plays, 5-second repeat pauses and a 1-second line pause:

```text
Line 1 → 5 s → Line 1 → 5 s → Line 1 → 6 s → Line 2 → …
```

The between-line pause adds to the practice pause after the last repetition.
For example, a 5-second practice pause and 1-second line gap give 6 seconds
before the next line, including when there are only two plays per line.
There is no silent interval after the final playback of the entire session.
All lines use the same repetition count.

Automatic pause is a transparent heuristic, not a speech-quality or learning
claim. In seconds:

```text
min(120, max(2, audioDuration / playbackRate, words / 2.5, characters / 14) + 0.5)
```

Round to 0.1 seconds. The resulting range is 2.5–120 seconds. Words and characters
use trimmed text for this estimate only; the stored source is not trimmed.
The player uses actual media duration after playback; the preview uses the
stored sample-derived clip duration. The pause does not change while counting
down, and pausing preserves its remaining duration.

The progress bar measures completed repetitions plus the current audio
fraction. It excludes silent time from the percentage. A separate countdown
shows remaining silence. Phase, current line and repetition are announced as
contextual status updates; the ticking counter is not a competing live region.

## Storage and architecture

- `backend/bulk.py` owns strict Pydantic preference validation.
- `POST /api/v1/projects/analyze` accepts optional `splitMode: "lines"`.
  The default remains `"sentences"`, preserving existing callers.
- Bulk revisions use `splitter_version=lines-1`. Manual edits retain that
  version. The library lists both ordinary and bulk projects and exposes
  `inputMode` on summaries.
- `PATCH /api/v1/projects/{id}` accepts `bulk` preferences. They live in existing
  `preferences.options.bulk` JSON; `inputMode` identifies line imports. No new
  database migration or table is needed. Ordinary practice bounds are unchanged.
- `POST /api/v1/projects/{id}/exports` accepts optional `bulk` settings for a
  complete practice export of a line project. The browser requests MP3; the
  API also supports WAV. Assembly uses bounded temporary PCM, decodes each
  line once, applies tempo without changing pitch, and reuses it for repeats.
  Sample counts and silence determine duration; encoder padding may add a small
  amount to decoded MP3 duration. Export cache keys include practice settings.
- `BulkRepetition.tsx` provides the workspace and preparation/reopen lifecycle.
  `bulk.ts` provides line detection, validation, pause estimates and transport
  construction. `bulk.css` extends the existing colors, typography and controls.
- `Transport` has optional repeat/line pause policies and an optional sequence
  snapshot. Ordinary shadowing uses its previous defaults. Timer epochs and
  media identity checks invalidate stale callbacks after navigation/disposal.
- Browser snapshots store line ID/index, asset ID, repetition, media position
  and remaining silence. A refresh restores a paused state. Changed settings,
  project revision or the current clip's identity invalidate incompatible resume
  data. Only one HTMLAudioElement is retained at a time; the session does not
  allocate one player per repetition.
  The pause policy version invalidates older saved positions when updating to
  additive line gaps; combined practice/line pauses can resume up to 240 seconds.

Ready saved clips can be played and repetition/pause settings adjusted while
the engine is offline. Applying a different voice, changing source or filling
missing audio requires an available engine. The UI identifies prepared audio
explicitly; selecting a new voice above does not silently replace saved clips.

## Verification report

The 2026-12-30 MP3 and pause update passed 47 project backend tests, 36 frontend
tests, all 5 deterministic Edge browser checks, the production build, ESLint
and Ruff. Browser checks use simulated clips and include a decoded MP3 download
and the pause after repetition two. Exact sample-count tests cover WAV assembly
at 0.5×, 1× and 1.5×, with MP3 padding tolerance. A separate real Kokoro/Victoria
check produced a 55.248-second decoded practice MP3 (55.2 seconds expected plus
encoder padding) without extra inference. The live report is in
`bulk-live-check.json`; listening quality was not assessed. An initial unscoped
pytest invocation collected downloaded dependency tests and failed collection;
the project suite was run successfully with `pytest tests -q`. The existing
TestClient deprecation warning remains.

After rebuilding and restarting the installed app, an HTTP smoke check on
port 8000 also generated real speech, saved two-repeat settings at 0.8×,
exported MP3 and downloaded/decoded the attachment (10.248 seconds). The
temporary project and its files were removed after the check.

Original bulk implementation verification:

| Check | Result |
|---|---|
| Backend regression/API tests | 44 passed; existing TestClient deprecation warning remains |
| Frontend Vitest | 32 passed across 4 files |
| Edge deterministic browser suites | 4 passed, including 2 bulk flows and existing editor/export/trash regression |
| TypeScript/Vite production build | Passed |
| ESLint / Ruff | Passed |
| OpenAPI snapshot and generated TypeScript | Regenerated and checked against FastAPI |
| Real existing Kokoro check | Passed with Victoria; see bulk-live-check.json |

Backend tests cover lossless line import, multi-sentence units, blank/invalid
input, 500-line/20,000-character limits, preference validation, revision tags,
cross-process persistence and provider reuse. The real-engine check created
three units containing two unique texts: two inference calls produced two WAV
assets, and a second generation batch added no inference calls. It used temporary
project data and did not stop/restart the running user's services.

Fake-clock tests cover repeat ordering, manual/automatic pauses, playback-rate
effects, gap pause/resume, audio pause/resume, previous/next, Stop, stale callbacks,
refresh during a gap, changed settings/assets/revisions, 100 repetitions across
500 units, duplicate Play and session completion. React tests cover validation,
preparation, persistence, offline playback/settings updates and visible generation
failure. Browser tests use actual media decoding with simulated short WAV clips:
they exercise a frozen 5-second gap through refresh/resume, navigation, Stop,
workspace switching, no extra generation requests and a 360-pixel layout.

Launcher regression tests previously collided with an app using port 8000.
Their internal test invocation now requests ephemeral ports; the normal launcher
still binds only loopback port 8000. A test-only use of a Playwright locator
option in Testing Library was also caught by TypeScript and corrected before the
successful production build.

Modified/new files are `backend/bulk.py`, `backend/editor.py`,
`backend/library.py`, `src/BulkRepetition.tsx`, `src/bulk.ts`, `src/bulk.css`,
`src/transport.ts`, `src/Studio.tsx`, `src/Editor.tsx`, `src/Library.tsx`,
`openapi.json`, `src/schema.ts`, `tests/test_bulk.py`, `src/bulk.test.ts`,
`src/BulkRepetition.test.tsx`, `tests/bulk.spec.ts`, `playwright.config.ts`,
`scripts/check_bulk_live.py`, `backend/launch.py`, `tests/test_hardening.py`,
`docs/bulk-live-check.json`, and the affected README/API/architecture/storage/
testing/release documents.

## Troubleshooting an outdated running backend

If **Prepare audio** reports “Check the submitted fields.” after an update,
restart EchoSpeak and refresh the browser. A backend started before bulk support
was added rejects the `splitMode` and `bulk` fields even when the browser shows
the newer bulk workspace. Wait for the speech engine to finish starting before
preparing new audio.

On 2026-12-30 this mismatch was confirmed in the running API schema and resolved
by rebuilding the UI and restarting EchoSpeak. The restarted API passed line
import and bulk settings persistence checks; the temporary check project was
removed. Verification also passed 16 backend bulk tests, 32 frontend tests, the
production build and both deterministic Edge bulk flows. The real Kokoro check
passed with Victoria: three lines shared two WAV assets, and preparing twice
kept inference calls at two. See `bulk-live-check.json`. Browser flows used
simulated audio; the real-engine check did not assess listening quality.

## Limits

- Unsaved source/settings are not guaranteed across refresh before preparation.
  Saved settings/source are in SQLite; resume position is browser-local and can
  be lost if storage is blocked/cleared. The UI reports unavailable browser storage.
- Browser scheduling can be delayed by background-tab throttling, system load
  or media loading. Silence uses a monotonic wall clock and freezes on Pause;
  this is not a sample-accurate background audio sequencer.
- Settings change through Edit setup and prepare; edits reset session progress.
  Source changes create another project rather than destroying the prior one.
- Refreshing/leaving during preparation does not cancel the accepted backend
  generation job. Reopening follows active work and reuses completed clips.
- Playback scheduling was tested in Edge, not every browser. No multi-hour
  soak, screen-reader certification or new German listening study was performed.
  Existing release/security limitations in known-limitations.md still apply.

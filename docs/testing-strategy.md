# Verification plan

## Optional Piper engine

`tests/test_piper.py` covers discovery, exact Unicode/rate forwarding, voice
mismatch, MP3 encoding, offline/timeout/schema failures and the private service's
validation/privacy boundaries. `src/engines.test.tsx` covers selected-provider
restoration, unavailable defaults, switching and settings persistence.
`tests/engines.spec.ts` uses simulated providers for generation switching and
default persistence in Edge, then restores the previous test defaults.
`scripts/check_piper_live.py` separately exercises the real installed engine,
bulk reuse/export and direct MP3 recording with temporary project data.

## Bulk repetition verification

Run the existing commands; `npm.cmd run test:e2e` now includes the two bulk Edge
flows as well as release regression. `tests/test_bulk.py`, `src/bulk.test.ts` and
`src/BulkRepetition.test.tsx` cover import limits, settings, generation reuse and
pause/navigation/resume behavior. For an opt-in real-provider reuse check against
an already running local engine, run
`.venv\Scripts\python.exe scripts/check_bulk_live.py`. It uses temporary project
data and writes docs/bulk-live-check.json. Simulated browser timing and real
engine evidence remain distinct. See [the full report](bulk-repetition.md).

Bulk MP3 regression coverage includes exact WAV sample counts, decoded MP3
duration, manual/automatic pauses, playback rates, export reuse and duration
limits. Browser coverage downloads and decodes the practice MP3 and verifies
that the second repeat retains practice time before advancing. Fake clocks
also cover a paused combined line gap longer than 120 seconds.

## Phase 6 reproducible commands

Run pytest, Ruff, frontend lint/tests and the production build first. Then run
`npm.cmd run test:e2e`: Edge uses an isolated temporary database and deterministic
non-speech audio fixtures. This suite is explicitly simulation, not engine proof.
The browser server never uses the working data directory.

For live evidence, provision the native engine, ensure port 8000 is free and run
`.venv\Scripts\python.exe scripts/release_probe.py --live`. The probe starts the
real engine with owned lifecycle, a production UI/API with temporary data and
all four pre-existing live browser suites sequentially. Install optional
measurement tools in `.qa-tools` (`pip-audit` and `psutil`), not application
requirements. Resource samples include the engine process tree at 100 ms.

```powershell
.venv\Scripts\python.exe -m venv .qa-tools
.qa-tools\Scripts\python.exe -m pip install pip-audit psutil
.venv\Scripts\python.exe scripts/release_probe.py --live
```

It writes docs/phase6-measurements.json. Existing live tests are order-dependent:
editor creates clips required by practice; the isolated suite has no such data
dependency. A dedicated independent fixture refactor for every legacy live suite
is deferred.

See [Phase 6 report](phase6-report.md) for actual results, failed initial checks,
audit coverage, measurements and unexecuted gates. Historical measurements below
must not be treated as new Phase 6 results.

Phase 3 compared the 14 hand-labeled passages in tests/test_segment.py
against spaCy's blank German tokenizer with the sentencizer component.
Exact passage boundaries matched 14/14 for rules and 10/14 for spaCy.
On the local i5, ten passes over a 7,376-character sample averaged 9.4 ms
and 10.9 ms CPU time respectively. Approximate cold initialization was
0.07 s and 19.4 s in separate environments. The spaCy package directory
alone occupied 19.4 MB in the separate engine environment. Rules reuse the
existing regex dependency. This is a development sample, not a held-out
benchmark. Ambiguous initials, abbreviations at sentence ends, direct
speech and unconventional spacing still warrant manual review.

The following are proposed gates across phases.

| Layer | Fixtures and assertions |
|---|---|
| Pytest segmentation | Dr. Müller, z. B., 3,50 €, 12.03.2026, quoted questions, ellipses, URLs, CRLF, emoji, decomposed umlauts, ß, blank and long input. Assert exact round trip, expected boundaries and persistence after edits |
| Provider conformance | Two test doubles with distinct locales, rate limits and streaming support. Simulate disabled voices, stale cache, malformed inventory, timeout, cancellation, truncated bytes and wrong model revision. Verify no engine names in core decision paths |
| Audio | Generated test tones of known length at multiple sample rates. Check WAV frame counts, intermediate zeros, no final gap, repeated identical clips, seek at boundaries, no drift across 500 items. Decode MP3 and account for encoder delay. Check unavailable codec, disk full and interrupted writes |
| FastAPI integration | Temporary real SQLite and file root. Exercise migrations and restore, stale edits, duplicate job requests, cancellation races, restart, missing assets, shared clip cleanup, range responses and history after edits. Assert OpenAPI compatibility |
| Local boundaries | Reject foreign origins, invalid Host, missing token, path inputs, links, provider redirects and oversized payloads. Treat markup and shell characters literally. Inspect logs for text and secrets. Verify inference has no host port |
| Vitest and React Testing Library | Simulate media clocks and fake discovery. Exercise keyboard editing, focus return, live regions, unavailable states, repeat precedence, pause inside gap, stale events after seek and playback rejection |
| Playwright | Paste → edit → generate → repeat → change rate → export both formats → reopen offline → delete. Run real browser media decoding with deterministic fixtures. Check Chromium, Firefox and WebKit, desktop and narrow viewports, keyboard, reduced motion and zoom |

## Live German gate after approval

1. Record Windows build, CPU, RAM, optional GPU, WSL and Docker versions, image digest, model identities and engine settings. Check cold start, readiness, inventory, each checkpoint alone and both together, then repeat disconnected. Confirm text never leaves the local deployment.
2. Use 20 consent-free authored German prompts including numbers, compounds, names, dates, umlauts, abbreviations, questions and a multi-sentence passage. Generate each at 0.8×, 1× and 1.2× for each available candidate. Record time to first clip, real-time factor (generation seconds divided by audio seconds), median and p95 warm latency, peak memory, disk use and failures.
3. Have two proficient German listeners independently score randomized clips for intelligibility and naturalness from 1–5. Flag pronunciation, dropped words, accent concerns, clipping and assembled pauses. Proposed acceptance per voice is median ≥4 on both dimensions, no reproducible omissions and no unresolved meaning-changing errors. Document disagreements and retest after fixes.
4. Require at least one passing voice before German release. Report resource measurements for owner acceptance before setting hardware targets. Validate highlight transitions within 100 ms in foreground and check pause/seek on real hardware. Review keyboard and screen reader behavior manually. Preserve results by version and rerun after engine changes.

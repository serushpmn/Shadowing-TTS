# Verification plan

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

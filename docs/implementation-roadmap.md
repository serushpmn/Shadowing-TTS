# Delivery sequence

Planning ends here. Wait for explicit owner approval before creating application code or running model containers.

| Phase | Deliverable | Exit condition |
|---|---|---|
| 1. Feasibility | Pinned local CPU service on Windows, discovery captures, sample WAVs and listening trial | [Live gate](testing-strategy.md) reviewed. If German fails, evaluate another adapter before committing to this engine |
| 2. Contracts | Domain types, provider conformance, OpenAPI, migrations and private storage | Two test providers pass, a project survives restart and restore |
| 3. Vertical slice | Paste, preview, edit, save, discover and generate one playable sentence | Real German clip plays via local API with visible failure recovery |
| 4. Full reading | Durable jobs, cache, timeline, assembly, history, deletion and exports | Frame tests, cancellation, recovery and both downloadable formats pass |
| 5. Practice | Responsive reading surface, repeat, loop, silence, seek and saved position | Browser flows and manual accessibility checks pass |
| 6. Release | Compose packaging, offline restart, resource limits, backup guide and notices | Clean Windows installation and upgrade rehearsal with no external text traffic |

## Owner decisions

Approve the feasibility phase first. Proposed defaults are CPU-first Windows deployment, one local user, sentence assembly for full readings and local history retained until project deletion. Confirm acceptable latency and storage budget using measurements before release. If continuous narration quality is insufficient, investigate a separate aligned narration mode before expanding scope.

## Later milestones

- Add a second validated language and engine to prove portability. Evaluate Qwen3-TTS and Chatterbox against the same listening and resource criteria.
- Consider progressive previews only after cancellation, chunk decoding and final-file equivalence are verified.
- Add retention controls, portable project bundles and optional GPU profiles based on observed demand. Treat recording and scoring as a separate privacy review.

# Speech provider contract

## Optional Piper adapter (2026-12-30)

`PiperProvider` adds provider ID `piper` alongside the existing `local` Kokoro
provider. Its isolated HTTP service discovers the verified Thorsten CC0 German
voice, enforces exact identity/rate/input limits, and returns bounded WAV.
MP3 uses the application's existing encoder. Model commit, Piper and ONNX Runtime
versions identify the cache revision. See [research, deployment and live
evidence](piper-engine.md). This adds no schema migration or replacement voices.

## Evidence as of 2026-12-29

The [current upstream README](https://github.com/hangry-labs/kokoroTTS) describes native HTTP, OpenAI-compatible speech and optional MCP. Target native HTTP for discovery and WAV. The following findings come from inspecting the **v1.0** tag at commit 4705067088d5b07ae15b2727c60eb12998ba8bec. A running image may differ.

[Catalog and checkpoint bindings](https://github.com/hangry-labs/kokoroTTS/blob/4705067088d5b07ae15b2727c60eb12998ba8bec/kokorotts/catalog.py#L278-L293) establish two distinct pairs.

| Native ID | Model card | Weights | Speaker asset |
|---|---|---|---|
| dm_martin | [Martin](https://huggingface.co/kikiri-tts/kikiri-german-martin) | kikiri_german_martin_ep10.pth | voices/martin.pt |
| df_victoria | [Victoria](https://huggingface.co/kikiri-tts/kikiri-german-victoria) | kikiri_german_victoria_ep10.pth | voices/victoria.pt |

Neither pack is interchangeable with the standard checkpoint or its sibling. [Upstream notices](https://github.com/hangry-labs/kokoroTTS/blob/main/THIRD_PARTY_NOTICES.md) list both as Apache 2.0. Review bundled dependencies and redistribution separately before shipping images.

## Adapter protocol

Follow [routes](https://github.com/hangry-labs/kokoroTTS/blob/4705067088d5b07ae15b2727c60eb12998ba8bec/kokorotts/api.py#L681-L728) and [request schema](https://github.com/hangry-labs/kokoroTTS/blob/4705067088d5b07ae15b2727c60eb12998ba8bec/kokorotts/schemas.py#L15-L35).

1. GET /health/ready, then GET /tts/languages. Check the languages map for d (German). Map d to the requested de-DE practice locale. This mapping makes no regional accent guarantee.
2. GET /tts/speakers?language=d returns speakers filtered by served voices. Cross-check GET /tts/voices inventory. Expose only recognized, served pairs. A missing language or 404 means unavailable. An unexpected schema is a protocol failure. Cache successes 30 seconds, refresh on job start and invalidate on mismatch.
3. POST /tts/generate with e.g. `{"text":"Grüße aus Köln!","voice":"df_victoria","speed":1.0,"output_format":"wav"}`. Native speed range 0.5–2.0. Leave tempo unchanged. Validate decoded binary before use. Keep plain text mode. GET /tts/formats and /tts/stream-formats distinguish file and streaming outputs. POST /tts/stream exists. Keep streaming disabled until framing, cancellation and decoding pass integration tests.
4. Avoid forwarding system controls. Do not rely on /v1 API key enforcement for native routes. Restrict connectivity at deployment.

## Core port

All calls are asynchronous, deadline-bound and cancellable. One instance per configured provider. Types below describe behavior, without implementation.

| Operation | Return and guarantees |
|---|---|
| list_languages() | Sequence of {tag, label} with at least one selectable voice each |
| list_voices(language) | Sequence of {id, label, language} scoped to provider and BCP 47 tag |
| get_capabilities() | {revision, synthesisRate: {min,max,step} or null, maxChars or null, formats[], streaming}. Return conservative common limits and validate voice-specific constraints before dispatch |
| generate_audio(request) | Bounded audio bytes plus media type and provider revision for one utterance |
| generate_stream(request) | Async ordered chunks with declared format and explicit completion, or Unsupported before any bytes |
| health_check() | {state: ready / warming / unavailable, checkedAt, reasonCode?} |

Request carries text, language, opaque voiceId, synthesisRate, acceptable formats, correlation ID and deadline. Adapter translates stable opaque IDs to native identities. Reject unknown pairs, enforce neutral 1× when rate is absent and never silently truncate. Revision covers model, adapter and configuration. Disable cross-job reuse if identity cannot be established. Translate failures to the [public error contract](api-specification.md). Discard incomplete streams.

Register future Qwen3-TTS or Chatterbox adapters by trusted configuration and run the same conformance suite. Only expose features the port can express. Reference-audio enrollment would need separate consent and storage design.

## Phase 6 evidence

The native engine has been exercised with both Martin and Victoria through the
API and live Edge preview/download/editor/practice suites. This demonstrates
connectivity and playable output, not German listening quality. Resource and
dependency evidence lives in [Phase 6 report](phase6-report.md). The Docker image
and its digest remain unverified. Earlier "No live synthesis" statements below
describe the original planning pass, not the current evidence.

## Original evidence still needed

No live synthesis was performed. Verify the pinned image against the catalog, test both voices individually and with one disabled, capture sanitized discovery fixtures and check offline operation after restart. Measure CPU latency, memory, truncation and pronunciation per [test plan](testing-strategy.md). A healthy server alone proves none of these.

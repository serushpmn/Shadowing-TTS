
# EchoSpeak - Project Instructions

## Product

EchoSpeak is a local-first multilingual Text-to-Speech
and Shadowing Practice application.

Initial target language: German (de-DE).

The architecture must support adding new languages
and TTS providers without rewriting core application logic.

## Engineering Principles

- Use clean, modular, maintainable architecture.
- Use TypeScript strict mode.
- Follow separation of concerns.
- Avoid unnecessary dependencies.
- Keep frontend, backend, and TTS inference isolated.
- Never couple business logic directly to Kokoro.
- Use typed API contracts.
- Handle errors explicitly.
- Never silently swallow exceptions.

## Frontend

- React + TypeScript + Vite.
- Tailwind CSS and shadcn/ui.
- Reusable components.
- Accessible interactions.
- Responsive layouts.
- Consistent design tokens.
- Avoid unnecessary animations.
- Support reduced motion.

## Backend

- Python + FastAPI.
- Pydantic validation.
- SQLAlchemy and Alembic.
- SQLite for local persistence.
- Repository and service patterns.
- Separate TTS providers through adapters.

## TTS Architecture

- Kokoro is the initial provider.
- Provider implementations must follow a common interface.
- Language and voice capabilities must be discoverable.
- Never assume every provider supports every language.
- Preserve the original input text.
- Handle German Unicode characters correctly.
- Support sentence-level audio generation.
- Support MP3 and WAV exports.

## Shadowing

- Sentence segmentation must be editable.
- Each sentence must have an independent audio segment.
- Support repeat, loop, pause, skip and playback speed.
- Support configurable silence between sentences.
- Highlight the active sentence.
- Preserve synchronization between text and audio.

## Data and Storage

- Persist projects and generation settings.
- Store audio metadata in SQLite.
- Store generated audio as files.
- Do not store large audio blobs in SQLite.
- Use safe file paths.
- Support project deletion and cleanup.

## Testing

- Unit tests for sentence segmentation.
- Unit tests for audio assembly.
- Mocked TTS provider tests.
- API integration tests.
- Frontend component tests.
- End-to-end browser tests.
- Never claim tests passed without running them.

## Security

- Bind local services to localhost by default.
- Validate all incoming requests.
- Prevent path traversal.
- Avoid shell command injection.
- Restrict CORS.
- Do not expose local file-system access to the browser.
- Never expose model server credentials.

## Workflow

1. Inspect before modifying.
2. Create a technical plan.
3. Implement incrementally.
4. Run relevant tests after changes.
5. Review the final diff.
6. Update documentation.

Never sacrifice correctness for speed.
Never implement placeholder functionality
and describe it as complete.

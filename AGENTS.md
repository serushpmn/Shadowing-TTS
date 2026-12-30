# EchoSpeak engineering agreement

This is the canonical project guide. It carries forward the original Agenst.md. Planning only until the owner approves implementation. Inspect existing work first, plan a small change, test it, review the diff and update affected docs. Report checks actually run and gaps. Never ship stubs as functionality. Avoid unnecessary dependencies and custom skills.

- Keep React, strict TypeScript, Vite, Tailwind and shadcn/ui separate from Python inference. Use accessible responsive components, shared tokens, keyboard controls and reduced motion. Apply frontend-design, ui-ux-pro-max and web-design-guidelines when relevant.
- FastAPI and Pydantic own the versioned wire contract. Keep decisions in services, SQLAlchemy in repositories and SQLite changes in reviewed Alembic migrations.
- Engines live behind the async port in docs/tts-provider-design.md. Isolate Kokoro in its HTTP adapter and deployment configuration. Discover languages, voices and limits. Never substitute voices or claim quality from metadata.
- Preserve exact Unicode input and editable boundaries. Keep reusable sentence audio, sample-based timing and matching revisions together. Support repeat, loop, pause, skip, adjustable rates and gaps, highlighting and WAV/MP3 export.
- Store project settings, history and file metadata in SQLite. Use private managed files for audio, bounded processing and recoverable deletion.
- Default to loopback, trusted origins, validated requests and opaque IDs. No browser filesystem access, arbitrary inference URLs, exposed secrets, shell interpolation or text in logs. Surface failures explicitly.
- Cover segmentation, assembly, provider doubles, API integration, React interactions and browser flows per docs/testing-strategy.md. Separate live engine evidence from simulations.

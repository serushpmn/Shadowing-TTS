# Windows packaging decision

Keep the batch/Python launcher and production assets as the Phase 6 baseline.
FastAPI serves the UI and API on one origin; Vite is a build/development tool.
Kokoro remains a separate HTTP service. This avoids adding a second application
runtime or rewriting the existing persistence and provider boundaries.

Tauri is an optional future distribution layer. Its Windows build prerequisites
include Microsoft C++ build tools, WebView2 and Rust; its sidecar support can
bundle external executables. Sources: [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/)
and [external binaries](https://v2.tauri.app/develop/sidecar/).

An EchoSpeak wrapper would still need a packaged Python API, separately
provisioned inference/model assets, exact child ownership, origin/CSP review,
updates/migrations, signing and clean-machine QA. A wrapper alone would not
solve those requirements. Defer it until a measured installation benefit
justifies maintaining that toolchain. No Tauri dependency was introduced.

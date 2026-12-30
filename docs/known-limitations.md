# Known limitations

- One local user, one API process and one data volume owner. Direct custom
  Uvicorn invocations can bypass the launcher lock and are unsupported for daily use.
- Source installation only; no signed installer, automatic updater or clean
  Windows installation certification yet.
- Docker is optional and unverified on this host. Image digest, container user,
  runtime behavior and offline restart require a Docker-equipped rehearsal.
- CPU/model memory and quality vary with hardware and text. The short probe is
  not a long-duration soak, 500-sentence inference benchmark or listening study.
- Generation is sequential; browser disconnect does not cancel inference.
  Ctrl+C requests bounded API shutdown; forced termination bypasses job-state
  finalization. External inference may outlive HTTP cancellation.
- Exports are synchronous requests protected by an in-process file gate. PCM
  assembly uses disk staging, but individual generation responses and audio
  validation still use bounded in-memory buffers (up to about 90 MB each).
- A maximum 30-minute assembled export is enforced. Large histories and libraries
  are not paginated; repeated revisions and trash retain disk space.
- Cache identity covers the adapter profile, not a weight-file digest. Regenerate
  after model changes. Reuse is project-local, not shared across projects.
- Playback resume offsets remain browser-local; core practice settings are in
  SQLite. Browser storage loss can discard the saved position.
- Corrupted stored JSON produces a safe storage error; there is no automatic
  database repair or silent reset. Restore from a known good backup.
- Permanent deletion can partially remove files before a filesystem failure.
  Retry purge; restoring that tombstone may require regenerating removed clips.
- Local processes with your Windows account permissions can read plaintext data
  and call local services. This is not a multi-user authentication boundary.
- Native engine transitive dependencies/model downloads are not fully locked by
  hashes. License/redistribution notices and independent German listening review
  remain release gates. Automated tests do not establish speech quality.
- The installed native engine retains two unique setuptools advisories (three
  audit entries, including an alias duplicate). Fixed setuptools versions violate
  Torch 2.11's declared `<82` constraint. The CPU-tagged Torch wheel was skipped
  by pip-audit. This is a security release blocker, not a clean engine audit.

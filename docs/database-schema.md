# SQLite logical schema

Bulk Repetition Mode uses `preferences.options.bulk` for validated playback
settings and `options.inputMode=lines` for line imports. Revisions use the
`lines-1` splitter tag, retained through manual edits. Original text and per-unit
rows/assets use existing tables. No migration is needed. Browser resume data is
not written to SQLite on every media tick; settings and source remain SQLite-backed.

Phase 6 uses the existing projects.deleted_at column for recoverable Trash.
Restore clears it; permanent purge cascades metadata after file deletion. No
Phase 6 migration was introduced. A populated 0001→head upgrade, metadata drift
check and stopped-copy fixture restore are covered by test_hardening.py.

Migration 0003 adds app_settings (a singleton identified by local, with
validated JSON defaults) and nullable preferences.options. Project options
store voice and format, practice controls and export silence. Existing
preferences columns mirror core values. Historical exports are assets of
kind export. Sentence changes preserve previous revision and asset rows.

Migration 0002 adds nullable sentences.stable_id, original_text, updated_at,
audio (JSON metadata) and jobs.heartbeat. Phase 2 rows remain intact.
Each manual edit creates a revision snapshot. The physical sentence key
identifies that revision's row. The API exposes stable_id across snapshots.
Project ownership follows revision_id. Split retains the left ID, merge
retains the first ID and new rows receive new IDs. Null original_text marks
an inserted or newly split row. Original project input never changes.
The audio object holds state, settings, asset ID, duration and safe error.
Only metadata lives in SQLite. Clip bytes remain in managed project files.

Use SQLAlchemy repositories, Alembic revisions, foreign keys on every connection, WAL on a local volume and bounded busy waits. IDs are UUID text primary keys. All tables include created_at UTC. Columns required except ?. Arrows denote foreign keys.

| Table | Columns beyond id and created_at |
|---|---|
| projects | title TEXT, original_text TEXT immutable, version INTEGER, updated_at UTC, deleted_at UTC? |
| revisions | project_id → projects, number INTEGER, language TEXT, splitter_version TEXT |
| sentences | revision_id → revisions, ordinal INTEGER zero-based, text TEXT |
| preferences | project_id → projects unique, provider_id TEXT?, voice_id TEXT?, synthesis_rate REAL, playback_rate REAL, gap_ms INTEGER, plays INTEGER, loop BOOLEAN, resume_take_id → takes?, resume_frame INTEGER |
| jobs | project_id → projects, revision_id → revisions, sentence_id → sentences?, source_take_id → takes?, kind TEXT, settings_json TEXT, state TEXT, stage TEXT, completed INTEGER, total INTEGER, request_key TEXT, request_hash TEXT, error_code TEXT?, retryable BOOLEAN, started_at UTC?, finished_at UTC? |
| assets | project_id → projects, kind TEXT, format TEXT, fingerprint TEXT?, bytes INTEGER, checksum TEXT, frames INTEGER, sample_rate INTEGER, status TEXT |
| takes | job_id → jobs unique, revision_id → revisions, master_id → assets, gap_ms INTEGER |
| take_items | take_id → takes, sentence_id → sentences, clip_id → assets, ordinal INTEGER, start_frame INTEGER, end_frame INTEGER |
| exports | job_id → jobs unique, take_id → takes, asset_id → assets, gap_ms INTEGER |

## Invariants

- Latest revision is max(number) per project. Unique (project_id,number), (revision_id,ordinal), (take_id,ordinal) and (take_id,sentence_id). Create the revision and its full ordered snapshot in one transaction. Reconstruct working text by concatenation. Project version increments on edits and preference updates using compare-and-swap.
- Enforce same project and revision across references using composite keys or transactional service checks. A generation job has nullable sentence scope (null means all). Export jobs reference a completed take. Freeze typed settings including discovery labels, engine revision, rate and format for history. No live catalog FK.
- Unique (project_id,request_key). Index jobs(state,created_at), jobs(project_id,created_at), takes(revision_id,created_at), assets(project_id,fingerprint). Only one ready clip per project fingerprint via partial unique index. Repeated sentences may share assets. A sentence take can reuse its clip as master.
- Check state and kind enums per [API](api-specification.md), 0 ≤ completed ≤ total, positive rates and file lengths, valid gaps and plays, 0 ≤ start_frame < end_frame. Validate nonoverlap and master length before publishing take, items and job success together. Frames refer to canonical PCM even for MP3 derivatives.
- Project ownership cascades through revisions, sentences, jobs, takes, items, exports, preferences and assets. Use SET NULL for resume and deferred checks for cross-links during whole-project cleanup. No independent shared-clip deletion. See [storage sequence](architecture.md).
- Migrate from a stopped-volume backup. Test empty upgrade, populated upgrade, foreign_key_check, integrity_check and restore. Refuse writes on incompatible schema. Never silently reset a database.

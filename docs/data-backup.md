# Data storage, backup and recovery

The resolved `ECHO_DATA` root contains:

- `db/echo.sqlite3` and possible `-wal`/`-shm` sidecars: projects, revisions,
  settings, job state and audio metadata.
- `projects/<UUID>/audio/<UUID>.wav` or `.mp3`: generated and exported audio.
- UUID `.part` files: managed staging; cleanup can remove unregistered remnants.
- `launcher.lock`: OS-held ownership marker, not a backup lock.

Delete moves a project into Trash by setting its existing `deleted_at` field.
Its audio remains stored and protected from cleanup. Restore clears the
tombstone. Permanent deletion removes files and cascades rows; interrupted
deletion can be retried. There is no automatic trash expiry.

To back up:

1. Stop every EchoSpeak/API process and wait for shutdown.
2. Copy the complete data root to a new private backup directory. Include any
   SQLite sidecars; do not copy only the main SQLite file while processes run.
3. Record the repository revision, configuration and engine identities. Treat
   text and audio as private plaintext.
4. Keep executable engine files separate from project backups. The default
   `data/engine` tree and the user's model cache are installation assets; do not
   execute engine code recovered from an untrusted backup.

Restore into a separate directory, preserving the original damaged data.
Set `ECHO_DATA` to that copy and start a matching or supported newer checkout.
The launcher migrates and checks SQLite. Open several projects, verify settings,
play audio and export before replacing the main working copy. A tested database
fixture restore does not replace a rehearsal with your real backup medium.

Cleanup removes only recognized unreferenced files beneath managed audio
directories. It skips linked paths and unexpected filenames, and refuses while
generation or another file operation is active. It does not erase historical
audio, trash or engine/model caches. Disk usage therefore grows with retained
revisions, exports and deleted projects.

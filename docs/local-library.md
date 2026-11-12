# Local source-library browser

Open the project's **[index.html](../index.html)** directly in Chrome. It uses local scripts, fonts and the existing linen texture; no server, cloud model or network request is needed to browse. External source links open only when selected.

The three views are:

- **Library**: search exact captured text and titles; filter ByteByteGo versus newsletter/linked sources, access scope and newsletter. Read captured text, local diagrams, references, newsletter appearances, earlier versions, relationships and personal notes. Empty/title-only captures remain visibly limited by their recorded scope.
- **Runs & output**: inspect Running, Waiting, Idle, Partial or Error status, retrieval progress, readiness checks, run reports and versioned source-pack files. Packs include the upload checklist, text, event information, Notebook instructions, manifests and diagram companions.
- **SQL workspace**: run SELECT/WITH SQLite queries against a browser-local snapshot. Examples, CSV export and a linked offline schema diagram are included. `sources` selects the latest version of every document; `versions` also exposes historical captured text. See the diagram for joins. This is a normalized projection of the live JSON-backed catalog, rather than a separate source of truth.

Click **Refresh** or reload the page to load newly saved snapshots. The current view remains selected. Library and status timestamps are separate: a run updates its status while retrieving, and publishes a new library snapshot when its CLI invocation finishes. There is no background polling in the page. A running marker with no update for fifteen minutes becomes **Unconfirmed**, since a static page cannot inspect processes. The next snapshot export also detects a terminated process using its PID and process-start token.

For an initial snapshot, or after making changes outside the CLI:

```bash
.venv/bin/briefing browser export
```

The CLI automatically updates browser snapshots after run/build, scheduled checks, source indexing and personal-note changes. Browser export reads saved captures; it neither retrieves articles nor refreshes source packs. Snapshot errors print a warning and do not change collection success. Generated private files live in git-ignored `data/briefing/browser/`; the root page expects the default `data/briefing` state directory. Do not publish that directory: it contains captured text, provenance and personal notes.

SQL runs in a disposable worker against an in-memory, read-only copy. It has a 1,000-row display/export limit and ten-second timeout; **Cancel** terminates it and the next query reloads the snapshot. All versions retain exact body text. Original database and capture files are never edited through this page. The SQL view can inspect personal notes; creating them still uses `briefing sources note`.

The retired served/audio interface remains archived. This reader is a new static interface for the source-library workflow.

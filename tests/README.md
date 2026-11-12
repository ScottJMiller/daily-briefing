# Current regression tests

Run `.venv/bin/python -m unittest discover -s tests -v` from the project root. Tests use temporary mailboxes, mock transports and isolated state; they do not call cloud models or send mail.

- `test_collection.py`: initial collection floor, late synchronization, duplicates, deleted mail and read-only Thunderbird handling.
- `test_source_access.py`: MIME/link context, stable message identities, URL handling, extraction, redirects, capture limits, requests/curl fallback and cache evidence.
- `test_medium_rss.py`: feed matching, encoded content/snippet/title-only scope and cache behavior.
- `test_reading_rules.py`: known/observed paywalls and redirect policy.
- `test_retrieval.py`: transient failures, public-page fallback and browser request boundaries.
- `test_source_workflow.py`: immutable source versions, notes, search, background selection, exact deduplication, lossless splitting, BBG exchange, stable identities, offline reconstruction, atomic publication and scheduled routing.
- `test_state_and_cli.py`: preserved historical rows/settings, collection rollback, supported CLI commands and same-day scheduler protection.
- `test_mail_readiness.py`: fixed retry times, same-day expected newsletters, delayed Thunderbird synchronization, stale/duplicate/processed mail, empty final checks, receipt timezones and persistent catch-up.
- `test_calendar_export.py`: daily calendar publication, deduplication/stable UIDs, UTC conversion, all-day end dates, escaped/folded text and missing-schedule handling.

After cleanup, the 84 offline checks were supplemented with 12 mail-readiness/schedule-installation tests and five static-browser snapshot tests. The active suite has no imports from the retired model/evaluation/UI packages.

The obsolete model, editor, long-form narration, audio, browser UI, evaluation-phase and trial suites were deleted during cleanup. Relevant transport/collection tests were migrated here first. [HISTORY.md](../HISTORY.md) summarizes the former coverage; the archive manifest records removed paths/hashes. Historical test sources are not retained in the archive.

## Local browser coverage

`test_browser_snapshot.py` checks exact text, historical versions, notes, provenance joins, source-pack file links and run-state transitions without a browser. Run the optional file-based Chrome integration separately:

```bash
.venv/bin/python tests/browser_library.py
```

It uses isolated fixtures and checks browsing, SQL/CSV, cancellation and recovery, the schema diagram, manual status refresh, source-text escaping, M4A files added after snapshot export (single and numbered parts), playback speed, themes and narrow layouts. It asserts that the interface makes no network requests.

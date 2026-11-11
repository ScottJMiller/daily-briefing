# Current regression tests

Run `.venv/bin/python -m unittest discover -s tests -v` from the project root. Tests use temporary mailboxes, mock transports and isolated state; they do not call cloud models or send mail.

- `test_collection.py`: initial collection floor, late synchronization, duplicates, deleted mail and read-only Thunderbird handling.
- `test_source_access.py`: MIME/link context, stable message identities, URL handling, extraction, redirects, capture limits, requests/curl fallback and cache evidence.
- `test_medium_rss.py`: feed matching, encoded content/snippet/title-only scope and cache behavior.
- `test_reading_rules.py`: known/observed paywalls and redirect policy.
- `test_retrieval.py`: transient failures, public-page fallback and browser request boundaries.
- `test_source_workflow.py`: immutable source versions, notes, search, background selection, exact deduplication, lossless splitting, BBG exchange, stable identities, offline reconstruction, atomic publication and scheduled routing.
- `test_state_and_cli.py`: preserved historical rows/settings, collection rollback, supported CLI commands and same-day scheduler protection.

After cleanup, all **84** current offline tests pass. The active suite has no imports from the retired model/evaluation/UI packages.

The obsolete model, editor, long-form narration, audio, browser UI, evaluation-phase and trial suites were deleted during cleanup. Relevant transport/collection tests were migrated here first. [HISTORY.md](../HISTORY.md) summarizes the former coverage; the archive manifest records removed paths/hashes. Historical test sources are not retained in the archive.

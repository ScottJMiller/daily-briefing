# Current implementation

The active product is an original-source library and daily NotebookLM source pack, with a read-only local-file library browser. Earlier model-generated briefing, served browser and TTS implementations are retired; their history is summarized in [HISTORY.md](HISTORY.md), with implementation references under [archive/](archive/README.md).

## Implemented

- Read Thunderbird's synchronized newsletter mailbox without changing the mbox or `.msf`.
- Discover substantive links mechanically, excluding navigation/account actions.
- Retrieve with requests, eligible curl_cffi fallback, accepted Medium RSS behavior and bounded public rendering. Preserve access outcomes, abstracts/PDF links and source evidence.
- Preserve newsletter commentary and article captures without intermediate AI summaries.
- Store stable source IDs, immutable versions, appearances, references, personal notes and FTS5 search.
- Integrate the existing BBG archive read-only, including diagrams and its validated reference exchange. Keep existing IDs when newly available message identities enrich metadata.
- Deduplicate exact repeated captures in the daily pack while preserving all provenance.
- Add at most three conservative, explicitly dated historical background documents.
- Publish source text, diagram PDFs, optional event material, manifests and Notebook instructions atomically as immutable revisions.
- Check mail at 10:30 and 11:30 America/New_York, requiring two of the expected same-day early newsletters; process any pending mail at the 12:30 fallback and skip an empty queue. Admit late arrivals between retrievals within the bounded extension once processing begins.
- Support offline rebuilds, explicit retrieval retries and hash verification.
- Explore the shared library through [index.html](index.html), with full-text search, provenance, versions, run status, source-pack links and read-only SQL. A linked offline schema diagram explains the browser projection. CLI jobs maintain private snapshots; refresh the page manually. See [local browser instructions](docs/local-library.md).
- Export scheduled invitations as daily Thunderbird-compatible `events.ics`, deduplicating repeated events and reporting ambiguous schedules. Play manually added NotebookLM single/multipart M4A overviews from the local source-pack folders, including files added after snapshot generation.

The [operating guide](docs/source-workflow.md) defines behavior and limits. Settings are in `config/briefing.json`; machine paths belong in git-ignored `config/local.json`. Manual NotebookLM upload and Audio Overview generation remain outside this application. No cloud model credentials are needed by the current workflow.

## Next steps

1. Evaluate source coverage, extraction quality, duplicates and historical relevance in actual NotebookLM use.
2. Refine retrieval/background only from observed problems.
3. Design authenticated private hosting and remote access after the workflow is settled.
4. Integrate personal notes, questions and project connections with Logseq or another chosen system. Existing source/version IDs and provenance provide the foundation; embeddings and inferred factual graph relationships are not yet implemented.
5. Revisit local summarization/TTS experiments only if useful later.

## Preservation boundary

Project cleanup removes retired execution paths, obsolete test/trial scripts and stale configuration from active directories. It does not change original mail, source-library content, current packs, older exports/audio, spending records or personal notes. Historical databases retain their old rows/tables; the active state wrapper now handles only mail collection and scheduling. Archived code is reference material, not a supported alternate runtime.

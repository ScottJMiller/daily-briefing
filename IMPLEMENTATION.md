# Current implementation

The active product is an original-source library and daily NotebookLM source pack. Earlier model-generated briefing, browser and TTS implementations are retired; their history is summarized in [HISTORY.md](HISTORY.md), with implementation references under [archive/](archive/README.md).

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
- Run daily at 10:30 America/New_York; admit late arrivals between retrievals within the bounded extension.
- Support offline rebuilds, explicit retrieval retries and hash verification.

The [operating guide](docs/source-workflow.md) defines behavior and limits. Settings are in `config/briefing.json`; machine paths belong in git-ignored `config/local.json`. Manual NotebookLM upload and Audio Overview generation remain outside this application. No cloud model credentials are needed by the current workflow.

## Next steps

1. Evaluate source coverage, extraction quality, duplicates and historical relevance in actual NotebookLM use.
2. Refine retrieval/background only from observed problems.
3. Design authenticated private hosting and remote access after the workflow is settled.
4. Integrate personal notes, questions and project connections with Logseq or another chosen system. Existing source/version IDs and provenance provide the foundation; embeddings and inferred factual graph relationships are not yet implemented.
5. Revisit local summarization/TTS experiments only if useful later.

## Preservation boundary

Project cleanup removes retired execution paths, obsolete test/trial scripts and stale configuration from active directories. It does not change original mail, source-library content, current packs, older exports/audio, spending records or personal notes. Historical databases retain their old rows/tables; the active state wrapper now handles only mail collection and scheduling. Archived code is reference material, not a supported alternate runtime.

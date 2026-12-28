![Status: Experimental](https://shields.io)

> [!WARNING]
> **Experimental Project:** This repository is an active prototype. APIs, structure, and features may break or change without notice.

# Daily Briefing

Capture subscribed newsletters and linked articles, maintain a shared searchable source library, and produce original-text source packs for manual NotebookLM upload. ByteByteGo contributes its existing local archive, diagrams and references.

The daily user timer checks at **10:30 AM America/New_York**, retries at **11:30** if expected same-day mail is missing, and starts at **12:30** with any pending newsletter mail. An empty queue is skipped. The current workflow makes no model or TTS calls. Hosting and Logseq integration remain future work.

```bash
.venv/bin/briefing run
.venv/bin/briefing today --latest
.venv/bin/briefing search "speculative decoding"
.venv/bin/briefing sources show SOURCE_ID --text
.venv/bin/briefing sources note SOURCE_ID "My question"
.venv/bin/briefing sources verify
.venv/bin/briefing schedule status
.venv/bin/briefing browser export
.venv/bin/briefing calendar exports/source-packs/YYYY-MM-DD/revision-1/events.md
```

For a fresh installation, use Python 3.10+, create `.venv`, and install with `python -m pip install -e .`. Dependencies are defined in **requirements.txt**. Chrome is used for optional diagram PDFs and the existing bounded public-page fallback; unavailable rendering is recorded rather than replaced with invented content. Set local mailbox/BBG paths in git-ignored `config/local.json`, then choose the initial collection window with `briefing run --since YYYY-MM-DD` before installing the timer.

```json
{
  "mailbox": "/path/to/Thunderbird/Daily Briefing",
  "source_library": {
    "bbg_root": "/path/to/byte-byte-go_comp",
    "bbg_mailbox": "/path/to/Thunderbird/ByteByteGo"
  }
}
```

- [Operating guide](docs/source-workflow.md): capture, deduplication, historical background, uploads and recovery.
- [Implementation and remaining work](IMPLEMENTATION.md).
- [Scheduling](deployment/README.md).
- [Local library browser](docs/local-library.md): open [index.html](index.html) for source exploration, run status and SQL queries.
- [Historical summary and cleanup inventory](HISTORY.md).
- [Completed BBG integration contract](docs/BBG-AGENT-PROMPT.md).

## Project layout

| Path | Purpose |
| --- | --- |
| `briefing/` | CLI, mail collection state, source catalog, BBG adapter, packs and scheduling. |
| `briefing_access/` | MIME decoding, URL handling, HTTP/RSS access, extraction and bounded rendering. |
| `config/` | Current sender registry, retrieval rules and source-pack defaults. |
| `schemas/` | Current mail, retrieval and reading-rule contracts. |
| `tests/` | Current offline collection, retrieval, RSS and source-workflow regressions. |
| `archive/` | Retired implementation/configuration/documentation; excluded from packaging. |
| `data/briefing/source-library/` | Private source catalog, immutable blobs, provenance and personal notes. |
| `exports/source-packs/` | Versioned NotebookLM upload products. |

Original evidence, prior editions/audio, spending records and forensic reports remain private at their existing paths because stored provenance links refer to them. They are not shipped or included in Git. The source library reads original historical captures, never historical model-generated summaries. The former served browser, editor and TTS implementations are archived. The current browser is a read-only local-file library explorer.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

See [tests/README.md](tests/README.md) for retained coverage and retired-test history. Do not run the archive as current application code.

# Source packs and shared source library

Production workflow approved November 10, 2026. This supersedes model-generated reading notes, the narration editor, automatic TTS and the local web interface. Historical exports, audio, original evidence, personal records and accounting remain intact. Retired implementation/configuration is under `archive/`; see [HISTORY.md](../HISTORY.md). The active CLI and requirements now contain only the source-pack workflow.

```mermaid
flowchart TD
    A[Thunderbird newsletters] --> B[Mechanical link discovery and capture]
    B --> C[Shared local source library]
    BBG[Existing ByteByteGo archive and original reference lists] --> C
    C --> D[Daily source pack: preserved text and provenance]
    C --> E[Conservative historical retrieval]
    E --> D
    D --> F[Manual upload to NotebookLM and two-host Audio Overview]
    C --> G[Separate personal notes and questions]
```

## Daily operation

The user timer checks the Thunderbird mailbox at **10:30, 11:30 and 12:30 America/New_York**, tracking daylight saving time. At the first two checks, processing starts only when at least **two distinct expected newsletters** have eligible, unprocessed mail received on the run date. The configured early arrivals are **TLDR, The Code and AlphaSignal**. Receipt comes from the email's Received header, converted to New York time; sent date is the fallback when receipt is unavailable. Duplicate messages from one newsletter and older backlog do not satisfy the freshness check.

| Check | Behavior |
| --- | --- |
| 10:30 | Collect newly synchronized local mail. Run if the expected-mail minimum is met; otherwise defer to 11:30. |
| 11:30 | Collect again. Run if ready; otherwise defer to 12:30. |
| 12:30 | Collect again. Run with any eligible unprocessed newsletter mail, even older backlog, regardless of expected-mail presence. Skip if there is no eligible mail. |

The two retries use these fixed wall-clock times, anchored to the original 10:30 start. A deferred check exits immediately and records `waiting_for_mail`, the counts/present/missing newsletters and the next check. Once processing starts, later triggers do not start it again that day, including after a partial/failed processing attempt. Repeating a deferred trigger within the same time slot does not collect again. If the machine resumes after 12:30, the persistent timer applies the final fallback directly. Weekends and holidays with missing weekday newsletters use the same final fallback.

The job reads mail synchronized by Thunderbird; there is no custom IMAP login. After processing begins, new mail can still be admitted between retrievals during the existing 30-minute extension. This is separate from the fixed readiness retries and does not hold an otherwise completed job open. The former hourly event timer and web service remain disabled.

The two products are persistent source-library additions and an immutable directory under `exports/source-packs/YYYY-MM-DD/revision-N/`. No summarization, editor, cloud embedding or TTS requests run in this workflow. Old credentials, audio preferences and the spending ledger are preserved for historical use, but are not required by the new pipeline.

```bash
.venv/bin/briefing run                 # collect and retrieve new material
.venv/bin/briefing run --retry         # retry recorded transient fetch failures
.venv/bin/briefing today --latest      # locate the newest pack
.venv/bin/briefing schedule status
.venv/bin/briefing status              # includes latest mail-readiness state/check history
.venv/bin/briefing build --date 2026-11-10  # rebuild saved selection, offline
```

On a new installation, first collection requires `run --since YYYY-MM-DD`. The separately configured source-pack cutover prevents older imported sources flooding the current pack. An explicit saved selection can be rebuilt with `build --date ... --from-run RUN_ID`. Building never downloads sources. `--background-count 0` disables background; `--no-visuals` skips PDF rendering for that build.

`config/briefing.json` stores `mail_readiness.expected_newsletters`, `minimum_expected` (currently 2) and `retry_times` (11:30, 12:30). A threshold of 3 requires all three early newsletters. Direct `briefing run` remains an explicit manual run without the scheduled readiness gate. `briefing scheduled daily --force` bypasses the expected-mail and same-day guards but still requires eligible pending mail. A mailbox access failure is recorded as a failed check and does not consume a processing attempt; a later scheduled check can try again.

## Capture and access

1. Preserve original EMLs and normalized email text. Remove mechanically recognizable template/control lines from the upload copy, retaining cleanup provenance privately. Keep useful newsletter commentary separate from publisher articles.
2. Attempt every unique substantive HTTP link, without a model relevance/category gate. Exclude account/subscription actions, referral controls and navigation. This supersedes the earlier AI Report selective-link rule. Repeated anchors share a destination attempt while retaining email appearances.
3. Reuse `requests` and the eligible `curl_cffi` fallback. Retain original/resolved URLs, evidence hashes, scope and failures. Respect paywalls. Medium uses the accepted RSS method. arXiv captures remain abstracts with PDF links. One explicit announcement/aggregation hop is permitted; this is not an unrestricted recursive crawl.
4. Retain captured article text verbatim. Missing/full/excerpt/title-only/unavailable outcomes are explicit. Failed access never becomes an invented summary. Original HTML remains private evidence. BBG code blocks, tables, diagrams and original captions are preserved.
5. Index original historical captures and the existing BBG export. AI reading notes, editorial output and narration are never ingested as original source material.

Raw website extraction may contain noise. The pack records what was available; it cannot supply inaccessible articles. Remote images absent from the capture are not silently described or invented. Source links remain available; locally captured diagrams receive companions below.

## Pack files and NotebookLM upload

| File | Purpose |
| --- | --- |
| `index.md` | Upload checklist, coverage and companion links. |
| `source-pack.md` or numbered parts | Original newsletter/article text, source IDs, dates, scope, links and labeled historical background. |
| `companions/*.pdf` | Original locally captured diagrams and captions. Upload alongside text. HTML and image assets remain available if PDF rendering fails. |
| `events.md` | Optional original event-page material and supplied schedules. |
| `notebook-instructions.txt` | Suggested two-host discussion instructions emphasizing coverage and detail rather than a short runtime. |
| `manifest.json` | Access outcomes, exact duplicate ledger, historical matching evidence, companion availability and hashes. |
| `library-additions.json` | Versions/appearances associated with the daily batch, including reused versions; not all are first indexed today. |

Upload source-pack files and useful companion PDFs manually. Configurable bounds split oversized packs at source boundaries (default 200,000 words / 1.8 million characters); oversized individual sources split losslessly. These bounds govern upload artifacts, not podcast duration or meaning. The private catalog, raw EMLs and provenance ledgers can contain personalized links and mailbox metadata: they are not Notebook upload products.

The events file contains mechanically identified event pages. Invitations embedded in newsletter paragraphs remain in original text when no reliable mechanical boundary exists. Removing every invitation would require editorial interpretation; the manifest states this limitation.

## Deduplication, versions and historical retrieval

Exact repeated captured-text hashes appear once in a pack. All source identities and newsletter appearances remain in the catalog and duplicate ledger. Distinct commentary, different perspectives and partial/full captures are retained. Topic or URL similarity never silently collapses documents. Multiple immutable source versions do not overwrite personal notes.

Background selection uses SQLite FTS5 and specific phrases shared between readable current sources and older titles/headings. Explicit references take priority. Broad terms alone such as “AI”, “model” or “agents” do not qualify. Candidates require earlier known publication dates, cannot be future-dated captures, and cannot be current sources or exact duplicates. Same-title sources and very thin excerpts are excluded from background suggestions; they remain in the searchable archive. Select at most **three background documents**, at most one per matched current document; select none without qualifying matches.

The manifest records matched current IDs, phrases, terms and ranking. These are **retrieval suggestions**, not factual relationship assertions or proof that older information remains current. Background contains original wording and dates, never AI summaries. This conservative first version can miss useful material; refine it with observed matches before adding embeddings.

## Search and personal notes

```bash
.venv/bin/briefing sources index
.venv/bin/briefing search "speculative decoding"
.venv/bin/briefing sources show SOURCE_ID
.venv/bin/briefing sources show SOURCE_ID --text
.venv/bin/briefing sources note SOURCE_ID "How does this apply to my project?"
.venv/bin/briefing sources status
.venv/bin/briefing sources verify
```

`data/briefing/source-library/` contains SQLite/FTS5, content-addressed text/image blobs, private evidence, separate personal-note JSON and portable `library.json`. Stable document IDs, immutable version IDs and typed appearance/reference/pack links prepare for graph integration. Personal observations stay separate from publisher assertions. `verify` checks evidence/asset hashes. Back up this directory **and the original evidence paths it references**, alongside existing state/exports; the catalog alone is not a complete evidence backup.

## ByteByteGo boundary

Paths live in git-ignored `config/local.json`, under `source_library.bbg_root` and `source_library.bbg_mailbox`. The adapter reads existing HTML/search data without changing BBG or its updater. It recovers reference lists from original emails, copies diagrams locally, reports index hash/modification time/latest article date, and includes new entries from the cutover onward as current sources. Older entries are searchable background. Normal daily runs follow new BBG references one hop; offline builds preserve uncaptured URLs explicitly.

BBG now supplies `site/source-library.json`; its first completed exchange was verified November 10: **449 articles and 642 references across 172 articles**. The adapter accepts it when schema and search-index hash match, retaining original local source IDs even when a previously unavailable Message-ID becomes available. Article wording still comes from the existing rendered body; the exchange adds reference metadata. The HTML/mail fallback remains available if an export is missing or stale. See [the completed BBG agent task](BBG-AGENT-PROMPT.md). Freshness is observable, not guaranteed: this project does not run BBG’s updater or add another BBG schedule.

## Recovery and deferred work

Retrieval records are resumable and saved successes reused. Transient failures remain explicit access outcomes with retry available. Missing captures/unhandled transport errors produce partial reports. Pack publication privately stages and atomically renames each completed revision, retaining prior revisions. Identical inputs/settings reuse the revision. State/catalog locks exclude concurrent writers.

Hosting, remote authentication, phone note editing, Logseq integration, semantic retrieval and local-model experiments are deferred. Review coverage, extraction quality, duplicates and background in NotebookLM first. NotebookLM remains a generative transformation: removing intermediate summaries reduces stages where meaning can drift, without guaranteeing the final podcast wording.

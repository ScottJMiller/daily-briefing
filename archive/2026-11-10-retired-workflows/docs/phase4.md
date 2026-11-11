# Phase 4 — library and briefing CLI

**Implemented and verified October 31, 2026: 148 offline tests passed**, along with the earlier phases’ integrity validators, production source checks, portable asset checks and an interactive-menu smoke test.

The user selected **GPT-6 Luna** and explicitly completed Phase 3 on October 31, 2026. Phase 4 provides the production reading library, collection/briefing runner, terminal views, saved queue, bounded deep dives and portable exports. Scheduling, speech generation and calendar export are now implemented in [Phases 5–6](phase5-6.md); Obsidian integration remains version 2 work. This page retains the Phase-4 baseline and its original verification counts.

## Start here

The existing virtual environment has the `briefing` command installed. From this project:

```bash
.venv/bin/briefing                 # interactive menu
.venv/bin/briefing today --latest  # latest available edition, including archived dates
.venv/bin/briefing topics --date 2026-10-28
.venv/bin/briefing articles --category how-to
.venv/bin/briefing search "agent evaluation"
.venv/bin/briefing show <id-or-prefix>
```

The accepted Luna library has been imported into `data/briefing/`: 200 articles, 16 topics and 10 events, with independent copies of its source assets. Original evaluation artifacts are unchanged. The Phase-4 archived October 28 edition is in [exports/2026-10-28/revision-1/briefing.md](../exports/2026-10-28/revision-1/briefing.md), beside its complete reading index, narration text, saved queue and JSON library snapshot. `today` without `--latest` requires an edition for the actual New York date; an old briefing is never silently called today's.

Menu positions refer to the currently displayed list only. Persistent records use UUIDs, with unambiguous prefixes of at least eight characters accepted by commands. `show` distinguishes publisher/author metadata, source access, summaries and personal notes. Events retain their own identity, mode, schedule and recording status.

For a fresh development environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-phase4.txt
.venv/bin/python -m pip install -e . --no-deps
```

Use an editable installation: the command deliberately uses this checkout's configuration, schemas and private state. `bin/briefing` is also a launcher. The OpenAI API key already configured in `.env` is reused; it is never copied into library exports or request logs. API behavior and pricing were checked against the [official Luna documentation](https://developers.openai.com/api/docs/models/gpt-6-luna) and [Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs).

## First mailbox run and later runs

The previously supplied Thunderbird mailbox path is configured in git-ignored `config/local.json`. A different machine can set:

```json
{"mailbox": "/path/to/Thunderbird/Daily Briefing"}
```

The first collection requires a deliberately selected recent window:

```bash
.venv/bin/briefing run --since 2026-10-30
# Subsequent runs:
.venv/bin/briefing run
```

This example includes the preceding day's material; choose a different recent date if desired. No production collection window was silently selected during implementation. `--mailbox /path/to/file` overrides the machine setting. Use the mailbox file, never `.msf`.

Collection copies a quiet generation read-only and deletes the temporary mailbox copy. It filters the eight configured senders, distinguishes TLDR editions, ignores deleted messages and deduplicates stable Message-IDs. First-seen source files are immutable. Existing historical messages outside the initial window are remembered as excluded. Afterward, previously unseen identities remain eligible even when their Date header is older, so late synchronization cannot be lost behind a timestamp watermark. Source failures stay queued; a successful collection scan does not imply successful reading.

News-focused senders run first. The runner scans between messages and once at queue drain. If that final scan adds work, admission is bounded to 30 minutes beyond the initial drain; later work carries forward. It finishes immediately when nothing new remains and does not wait for noon publications. Manual runs start when invoked. The configured **10:30 AM America/New_York** start is the later scheduler's design; Phase 4 installs no scheduled job.

Useful controls:

```bash
briefing run --max-messages 2
briefing run --resume <run-uuid> --date <original-edition-date>
briefing run --retry
```

`--max-messages` leaves additional work queued and marks the limited run partial. Resume retains completed work and rejects changed code/configuration for the same run; start a new run after changing the pipeline. Each model task has at most two attempts; `--retry` explicitly permits a new bounded cycle for unfinished work. No-change reruns keep the existing edition. Later same-day revisions retain the previous edition's contributions while adding new work.

A focused file-based run is also available, without Thunderbird polling:

```bash
briefing --state data/my-trial run --eml path/to/message.eml \
  --date 2026-10-30 --output exports/my-trial
```

`--state` precedes the command. Trial state is separate, but the spending ledger is shared. These runs process the supplied files rather than unrelated pending mail.

## Reading and failure accounting

Luna identifies stories, classifies them, groups aliases and selects reads. Small utilities handle MIME, URL safety, immutable capture storage, stable IDs and transactions. The inventory schema has a required property for every supplied anchor; each slot names one story or explicitly ignores the link. Duplicate/missing slots cannot masquerade as complete inventory. Unknown story keys, unsafe control reads and missing exhaustive read tasks are rejected before retrieval.

KDnuggets/TDS/Medium retain every unique editorial reading task. The AI Report defaults routine news to email coverage, selecting concrete practical, paper, security or verification tasks with an explicit question/reason. The Phase-4 AI Report check selected two security sources and the cost-optimization article, rather than every news release. Commercial disclosure remains independent of category; the complete library can retain useful resources that the briefing omits.

All senders share `requests` with the tested `curl_cffi` Chrome fallback. Medium uses original email heading text for author-RSS title matching, preserving encoded body/snippet/title-only scope. Known paywalls make no publisher request and retain attributed email summaries, without fabricated attempt timestamps. arXiv PDF destinations are rewritten to their abstract pages before a GET, including after tracking redirects; abstracts and observed PDF links are retained without claiming PDF reading.

Reading-note schemas constrain the actual item ID, scope, record type and available evidence IDs. Thin excerpts can remain unclassified with honest limitations; title-only items cannot receive fabricated summaries. Long source text is split losslessly, all pieces are processed, and their notes are combined. Request-size limits leave work visibly unfinished rather than silently truncate it. Schema validity does not prove factual accuracy.

Source access failure can still yield useful newsletter-scoped notes, while its technical read remains retryable. A failed summary retains a saveable provisional article and its links. Per-item completion, exact-depth companion, source history and library checkpoint commit together. Invalid inventory never becomes accepted library state. A partial edition is labelled partial and lists unfinished work in the reading index/run report.

Confirmed canonical aliases consolidate article identity; distinct reporting remains separate. Identical confirmed captures reuse completed notes. Topics retain distinct articles through typed inferred relationships. Confirmed repeated invitations consolidate discoveries; a later replay page cannot overwrite a live invitation. Saved state, notes, event intent/registration and completed deeper reads survive ordinary regeneration.

## Save, annotate and research later

```bash
briefing save <id>
briefing saved
briefing note <id> "My own assessment or follow-up idea"
briefing dismiss <id>
briefing dive <article-or-topic-id> --question "What would implementation require?"
```

`dive` queues the request; it makes no model call or fetch by default. A topic queues its member articles. Execute a requested deeper read explicitly:

```bash
briefing dive <article-id> --run
briefing dive <article-id> --run --question "How does this compare?" \
  --url https://example.org/supporting-reference
```

A deep dive follows selected supporting/comparison links from the article, plus up to four explicit extra URLs. It uses at most four additional reads, safe GET-only transport and the same spending ceiling. It is bounded linked-source research, not a general web search. Findings distinguish added evidence, assumptions, abstract-only access and unresolved questions. Missing additional material produces a partial result. Deep-dive Markdown/source reports are versioned under `data/briefing/dives/`; article reading state and personal notes are preserved. Audio playback and calendar writes are not side effects.

## Briefing and exports

```bash
briefing build --date 2026-10-28   # use already-read library discoveries; no collection
briefing export                   # a new private, portable library snapshot
briefing usage
briefing status
```

Length scales with the amount of usable material, rather than imposing a fixed daily minimum. The starting budget is 75 words per substantive article/resource note, 125 per distinct represented email, and 100 per event, capped by available source-note substance. Failed/title-only articles and dismissed/archived articles do not inflate it. The per-briefing target has a 250-word floor for a small day's *allowance* and the configured 2,500-word ceiling (`briefing_word_target[1]`); these are ceilings, never requirements to pad. The old 1,800-word minimum is no longer enforced. Larger workloads can request up to two per-briefing targets in total.

`briefing_overage_percent` defaults to 10 (supported range 5–10). A draft up to 10% above its per-briefing target stays in one document. Above that, a draft strictly below 2.2× the target becomes two briefings, each within the per-part allowance. Whole categories are kept together when possible: News versus Analysis/How-to/Tools/Events is preferred; another balanced category division is used when that fits better. A dominant category can split at section or paragraph boundaries, preserving every paragraph and citation. Prose is never cut mid-paragraph. If neither two parts nor a safe paragraph boundary fits, the bounded model retry requests shortening. Word counts cover narration paragraphs; headings, links and complete-paper-abstract appendices do not consume the spoken-body budget.

For a 2,500-word target, 2,598 words now stays in one document; a suitable 3,905-word draft splits into two, and 5,500 words needs shortening. Quiet editions stay shorter. The document uses four categories and an optional event watch; narration uses “What changed” and “What's useful.” Source attribution remains in the spoken prose, with URLs/UUIDs excluded from narration. The reading index retains all library items, including items omitted from the selective script. Saved articles/topics receive additional weight; dismissed records are excluded from synthesis.

Each edition has a new revision directory with `briefing.md`, `reading-index.md`, `narration.txt`, `saved-queue.md`, `run-report.json`, `briefing-parts.json` and `library.json`. A split edition also supplies `briefing-part-1.md`, `briefing-part-2.md`, `narration-part-1.txt` and `narration-part-2.txt`. The combined document and reading index link to both parts; the original combined document/narration remain available. Each part has its own citations, source links and applicable paper appendices. `briefing-parts.json` and the run report record actual word counts, volume counts, limits and part paths. Portable library exports include these companions and relocate their links. Complete abstracts/PDF links accompany paper notes and cited-paper appendices. Files are created and validated before an edition pointer commits; an interruption may leave an orphan directory, never a falsely committed edition. Previous revisions are preserved.

`export` writes a new snapshot beneath `exports/library/`, with JSON, exact-depth history, source assets and ID-based Markdown for articles/topics/events/personal notes. Paths are relative to that export root. This is a **private reading-library backup**, including original source provenance and tracking links. Use the separate `briefing.md` as the NotebookLM document. Public-facing Markdown omits unresolved personalized wrappers; the local `show` command still exposes the privately saved link when needed. Exports prepare for a future Obsidian/knowledge-graph workflow without implementing synchronization.

## Budget and verification

Luna is the selected engine, with no automatic paid or local fallback. `data/usage.sqlite` imports Phase-3 reservations once and reserves a conservative maximum before every request. It enforces the shared **$12 per UTC month** project ceiling across regular runs, trials, retries, deep dives and audio. The user raised the original $5 ceiling on November 2, 2026 to accommodate audio without shortening briefings. Successful usage includes billed reasoning; ambiguous network outcomes keep reservations. `usage` shows both settled estimates and held reservations. Provider invoices remain authoritative, and other applications' spending is outside this local ledger.

The first production-path checks generated the archived October 28 edition, exercised a real newly captured webinar email, and processed one AI Report email against accepted cached sources in an isolated store. The webinar organizer page returned no useful body: the source remained retryable and the edition partial, while the invitation schedule was retained. The AI Report run exposed a citation typo and then a schema-construction aliasing bug during the fix; original rejected responses/partial revisions were retained. After correcting the schema copy and constraining actual IDs, retry completed the one unfinished item without regenerating completed notes. These are development checks, not an assertion that all future model judgments are accurate.

Offline verification:

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/validate_phase1.py --require-private
.venv/bin/python scripts/validate_phase2.py
.venv/bin/python -m briefing_eval verify
```

Tests cover real read-only collection, late mail, duplicate/deleted identities, shared-budget boundaries, response-cache reuse, exact inventory/evidence contracts, rollback of article/depth/completion, retained failed links, no-change reruns, private portable exports and supporting-source deep dives. Phase 6 still covers broader layouts, service outages, scheduling and longer unattended operation.

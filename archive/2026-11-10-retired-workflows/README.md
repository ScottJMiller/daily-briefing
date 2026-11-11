# Daily Briefing

A local source archive and daily NotebookLM source pack built from newsletter emails, linked articles and the ByteByteGo archive.

**Production now preserves source text directly.** There is no intermediate model summary, narration editor or automatic TTS. The daily timer starts at **10:30 AM America/New_York**, updates the searchable library and publishes a versioned source pack for manual NotebookLM upload. The local browser interface at port 8765 is retired; prior exports and audio remain intact.

```bash
.venv/bin/briefing run                         # capture mail, follow links, publish
.venv/bin/briefing today --latest              # find the pack
.venv/bin/briefing search "speculative decoding"
.venv/bin/briefing sources show SOURCE_ID --text
.venv/bin/briefing sources note SOURCE_ID "My question"
.venv/bin/briefing sources verify
.venv/bin/briefing schedule status
```

See the [current operating guide](docs/source-workflow.md) for uploads, provenance, conservative deduplication, historical retrieval, BBG freshness and recovery. Source packs are under `exports/source-packs/`; the independent library is under `data/briefing/source-library/`. The [BBG agent prompt](docs/BBG-AGENT-PROMPT.md) describes its separate reference/export improvements. Hosting and Logseq integration remain deferred.

The source-only pipeline makes **zero model/TTS calls**. Existing accounting and the earlier $12 cap remain historical records; NotebookLM subscription use is separate. First mailbox collection on a fresh installation requires an explicit `--since` window. Machine mailbox/BBG paths belong in git-ignored `config/local.json`. Original mailboxes are read-only.

Start with [IMPLEMENTATION.md](IMPLEMENTATION.md) for the agreed plan and phase checklist. Supporting documents:

- [Data contract](docs/data-contract.md) and [JSON Schema](schemas/library.schema.json)
- [Editorial policy](docs/editorial-policy.md)
- [Source registry](config/sources.json): eight sender addresses, nine newsletter identities (TLDR and TLDR AI share a sender)
- [Evaluation instructions and acceptance criteria](evaluation/README.md)
- [Approved Phase-3 testing procedure](docs/phase3-testing.md)
- [Phase-4 setup, commands and operating behavior](docs/phase4.md)
- [Listening, calendar export, scheduling and recovery](docs/phase5-6.md)
- [History-aware selection, repeats, updates and corrections](docs/briefing-history.md)
- [November 3 retrieval investigation and mitigation strategy](docs/retrieval-errors-2026-11-03.md)
- [Retrieval recovery, access limits and local PDF/text imports](docs/retrieval-recovery.md)
- [Audio voice selection and trials](docs/audio-voice-trials.md)
- [Google Cloud authentication and Algenib access check](docs/google-tts-setup.md)
- [Phase-3 measured results and recommendation](docs/phase3-results.md)
- [Phase-3 execution, commands and pilot review](docs/phase3.md)
- [Model selection, hardware fit, and daily workload costs](docs/model-selection.md)
- [Local infrastructure tests and selected model](docs/local-model-testing.md)
- [Evaluation manifest](evaluation/manifest.json) and [example records](examples/library.json)
- [Start reviewing the 16 emails](evaluation/private/review/index.md) (local-only)
- [Phase-2 usage and known access limitations](docs/phase2.md)

## Validate phase 1

Use Python 3.10+ in an environment with the phase-1 dependency installed:

```bash
python3 -m pip install -r requirements-phase1.txt
python3 scripts/validate_phase1.py --require-private
```

The validator reads local files, validates the schemas and references, and checks the evaluation fixtures and timezone example. It does not connect to mail, fetch articles, run a model, or modify Thunderbird. The private samples are local-only. On a checkout without them, omit `--require-private` to validate the portable contracts; the output explicitly reports missing samples.

Run the contract regression checks with:

```bash
python3 -m unittest discover -s tests -p 'test_phase1_contract.py'
```

## Accepted Phase 2 source package

Open [the review index](evaluation/private/review/index.md): **16 per-email documents plus a combined index** show source items, author/title text, original and last-reached links, destination metadata, access outcomes, duplicates, and excluded/unclassified links. The user has accepted this package and its corrections. Original notes and generated reports retain their historical review labels. Phase 3 now uses a frozen copy/reference bundle of these inputs for its separate model-output pilot.

The [corrections report](evaluation/private/phase2/corrections-applied.md) records what changed. [Event and paper source artifacts](evaluation/private/source-artifacts/index.md) combine captured schedules, registration/replay URLs, email context, abstracts, and PDF links. Phase 3 freezes this accepted package without refreshing sources; start its model-output review at [the blind pilot index](evaluation/private/phase3/pilot-review/index.md).

```bash
.venv/bin/python -m pip install -r requirements-phase2.txt
.venv/bin/python -m briefing_access review        # offline, uses existing captures
.venv/bin/python scripts/validate_phase2.py
.venv/bin/python -m unittest discover -s tests
```

To fetch/retry sources or refresh just the Medium RSS results, follow [the phase-2 instructions](docs/phase2.md). Original private fixtures and the inspected inventory are required; they are not distributed in a public checkout.

HTTP retrieval uses `requests` first and `curl_cffi` with Chrome impersonation for eligible failures. The refreshed review package records the client, redirect evidence, and preserved primary failures. Current access totals and the before/after comparison are in the phase-2 instructions.

[Global reading rules](config/reading-rules.json) apply across all senders: paywall stories stay eligible for email-only summaries, and arXiv source artifacts include the abstract and PDF link. To regenerate policy labels without fetching or re-extracting text, use `.venv/bin/python -m briefing_access review --policy-only`.

## Legacy retirement

The defective legacy Python pipeline, shell runner, IMAP configuration, and dependency list have been removed. Its source information is captured in the implementation plan, source registry, and evaluation set. The old 09:00 cron job remains retired; the replacement uses the separate Phase-6 user timers. There is no requirement to preserve legacy behavior or database compatibility.

`digests/` remains historical reference material with unverified legacy output. Original sample emails remain in `evaluation/private/`. Thunderbird's mailbox and account configuration are unchanged. `requirements-phase3.txt` includes the evaluation dependencies and earlier-phase requirements.

## Local data

`evaluation/private/` contains the selected original emails and normalized reading copies, including personalized links. It is excluded from version control, along with credentials, databases, generated briefings, and browser sessions. Never place Medium passwords, cookies, session tokens, or Gmail app passwords in the public source registry or exported documents.

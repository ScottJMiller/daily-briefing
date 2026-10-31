# Daily Briefing implementation plan

Status: **phases 1–4 complete**. The user explicitly selected GPT-6 Luna and completed Phase 3 on October 31, 2026. [Phase-3 results](docs/phase3-results.md) and original scores remain historical evidence; no individual human scores were invented. [Phase 4](docs/phase4.md) implements the production reading/library and briefing CLI, importing the accepted Luna library with independent source copies. Planning baseline: October 28, 2026. Latest update: October 31, 2026. User timezone: `America/New_York`.

## Product and scope

Build a local, agent-led reading library and a selective daily briefing from the user's subscribed newsletters. Preserve automatic email availability, all useful article links, on-demand deep dives, and a terminal interface. Produce coherent text suitable for Gemini Notebook and local text-to-speech.

The agent owns editorial judgment: identifying content, reading articles, filtering, classifying, consolidating coverage, and writing useful summaries. Small utilities own reliable mechanics: MIME decoding, URL handling, IDs, storage, validation, exports, scheduling, and retries. Replace the project's custom IMAP client and publication-specific HTML extraction with access to mail already synchronized by an established mail client.

The comprehensive library and curated briefing serve different attention budgets. Every editorial article in KDnuggets, Towards Data Science, and Medium receives a retrieval attempt and an access outcome; every successfully retrieved article receives a grounded summary. Daily selection does not determine whether an article is retained in the library.

## Decisions agreed so far

| Area | Decision |
| --- | --- |
| Mail | Read Thunderbird's locally synchronized Daily Briefing mailbox. Preserve the original messages and Thunderbird state. |
| Senders | AlphaSignal, The Code, TLDR, Superhuman, Towards Data Science, KDnuggets, Medium, and The AI Report. Exact addresses and edition recognition hints live in `config/sources.json`. |
| Editions | TLDR and TLDR AI share `dan@tldrnewsletter.com`; determine the edition from message content, not the address alone. |
| Article reading | Follow every unique editorial article/project link in KDnuggets, TDS, and Medium, including editor's picks, archive items, and partner-publication articles. Classify relevance after reading; unrelated items can remain out of the briefing. |
| Other newsletters | Use substantial embedded content, preserve useful embedded techniques/prompts, and follow linked research, tutorials, repositories, and material needed to support useful summaries. |
| The AI Report | Email-first summaries of routine coverage; follow selected links for technical depth, papers, consequential claims, and requested deep dives. Save useful links, resolve needed wrappers once, and reuse existing captures. Detailed rules are in `docs/editorial-policy.md`. |
| Categories | News & Developments; Analysis & Research; How-to & Engineering Practice; Tools & Resources. Events & Learning Opportunities is a separate view over event records. |
| Sponsorship | An independent attribute, with evidence. A relevant sponsored webinar or resource can be useful. Ordinary sales pitches are omitted from the briefing. |
| URL handling | Extract direct destinations from wrapper URLs when possible; otherwise resolve once and cache. Remove only known tracking parameters. Preserve original links privately, query parameters needed for access, and destination provenance. |
| HTTP clients | Use `requests` first, with one `curl_cffi` Chrome-impersonation fallback after eligible network/security/server failures. Apply the same redirect/read limits and preserve hashed primary-attempt evidence. Neither HTTP client executes page JavaScript. |
| Global reading rules | `config/reading-rules.json` applies to all senders: leave Reuters/WSJ/known and detected paywalls alone, retain their email coverage with newsletter_only scope, and keep items eligible if relevant. arXiv items retain their abstract plus PDF link. These rules do not require refetching/re-extracting existing captures. |
| Medium | Convert article URLs to author RSS feeds. Match the email headline, guarded by post ID. Return content:encoded as full_text; otherwise return the matched p.medium-feed-snippet; otherwise return only the title. Cache each feed once per run and retain RSS field/match/snapshot evidence. No cookies or login required. |
| Access failures | Distinguish full text, excerpts, login requirements, failed fetches, unavailable material, and pending work. Never summarize unseen full text or mark a failed fetch as completed research. |
| Models | Assess daily cloud cost and hardware fit first, then compare cloud-backed and fully local Ollama processing on identical samples. A good, inexpensive cloud model may be the default; local is still tested and has no automatic preference. Do not silently send a local-only job to a cloud model. |
| Cloud budget and existing plans | Additional cloud spend is capped at $5/month. The user has ChatGPT Plus and Google AI Pro. Recommend Luna API plus local Qwen3.5 9B; use included signed-in Sol allowance for a small quality reference if available. Subscription benefits and API billing are accounted for separately. |
| Selected local infrastructure | Qwen3.5 9B Q4_K_M via Ollama 0.40.2/llama.cpp and Vulkan on the Radeon 780M; 16K context, thinking off, eight CPU threads, one request at a time. Settings and exact manifest digest are in config/local-model.json. CPU fallback and faster 4B are explicit alternatives; there is no silent cloud fallback. |
| Human review | Phase 2 produces one source/link review document per sample email (16 total), plus one combined index. The user checks extraction, destinations, and access before the cloud/local summarization comparison in phase 3. |
| Storage | SQLite is the planned operational store, with a new schema. Portable, versioned JSON contracts are defined first. No v2 operational database has been created in phases 1–2; source/access artifacts are local JSON and content snapshots. |
| Deep dives | Keep a durable saved queue. Research beyond the initial article: supporting references, comparisons, limitations, and practical walkthroughs. |
| Audio | Text quality first. Export to Gemini Notebook and trial local Piper narration. Start with a single narrator; evaluate voices on real briefing prose. |
| Calendar | Extract event candidates, show local times, offer calendar export, and track registration separately. Direct calendar integration is optional later work. |
| Knowledge graph | Prepare stable identities, provenance, tags, typed links, and separate personal notes now. Defer graph storage and Obsidian synchronization to version 2. |
| Legacy implementation | The user considers all legacy code defective. Preserve captured requirements and useful source data; remove obsolete code/configuration rather than maintain compatibility or port its behavior. Historical digests are unverified reference material only. |

## Evidence from the mailbox review

The user-provided local source is:

```text
~/.thunderbird/pwbp4k35.default-esr/ImapMail/imap.gmail.com/Daily Briefing
```

This is an mbox file, about 213 MiB at inspection. `Daily Briefing.msf` beside it is Thunderbird's companion index; the new reader should not edit either file or depend on parsing `.msf` as its source of message content. Keep the absolute mailbox path in private machine configuration when the runtime is built.

The read-only review selected two emails per sender, 16 total, dated October 20–28, 2026. The folder held 2,637 messages at inspection. The AI Report samples were October 20 and 27; other sources were October 27–28, with two TLDR editions and both a KDnuggets roundup and webinar on October 28. This is a small evaluation sample, not proof that every historical layout is supported.

Observed pitfalls include duplicated AlphaSignal contents/body links, sponsored Signals entries, multiple TLDR editions sharing an address, TDS webinars mixed with articles, KDnuggets standalone commercial messages, and Medium cards with separate author/publication links and truncated headline/deck combinations. The legacy digest also admitted trial offers, subscription controls, generic placeholder blurbs, and headline fragments as author names.

Representative browsing read the direct KDnuggets `ijson` tutorial, but failed on sampled Medium pages and multiple opaque tracking endpoints. Those failures do not establish that the content is inaccessible through an authenticated local browser. Authenticated reading, redirect resolution, and full-article coverage remain phase-2/3 validation work.

The LangChain event email advertises October 29, 2026, 11:00–12:00 CET / 10:00–11:00 GMT, which converts to **06:00–07:00 EDT** in New York. It promises a recording to registrants. These are email-sourced details, not a confirmed live landing-page schedule. Event discovery must run more frequently than the morning briefing because invitations can arrive after one morning's run for an event before the next.

## Development phases

### Phase 1 — Contracts, editorial rules, and evaluation set (complete)

- [x] Capture the agreed architecture, scope, phases, and deferred choices in this document.
- [x] Register all eight senders and distinguish the two TLDR editions.
- [x] Define versioned records for sources, messages, articles, topics, events, relationships, personal notes, runs, and briefing editions.
- [x] Define reading depth, source attribution, relevance, sponsorship, URL provenance, and summary-generation metadata.
- [x] Preserve the 16 original sampled emails and normalized text/link copies privately, with checksums and stable sample IDs.
- [x] Annotate complete editorial-link groups for the sampled KDnuggets roundup, TDS issues, and Medium issues, and targeted checks for the remaining samples.
- [x] Define evaluation gates and validate the contracts, examples, fixture integrity, references, and event conversion.

Outputs: `schemas/`, `config/sources.json`, `docs/`, `examples/library.json`, `evaluation/manifest.json`, local `evaluation/private/`, and `scripts/validate_phase1.py`.

Phase-1 completion means the specification and evaluation assets are usable. It does not mean an agent has read the linked articles or passed the editorial evaluation.

### Phase 2 — Safe source access (complete; accepted October 30, 2026)

Implemented in `briefing_access/`; usage and access limitations are documented in [docs/phase2.md](docs/phase2.md). [The local review index](evaluation/private/review/index.md) links to the 16 per-email documents and correction sidecars. The reviewed inventory has 224 items and accounts for 274 unique source URLs; no model comparison has started.

- [x] Generic MIME decoding, stable message IDs, shared-sender edition evidence, and source-bound link contexts.
- [x] Stable read-only live mailbox snapshot: all 16 fixture identities found; original fixtures preserved.
- [x] Bounded GET-only source access, conservative tracking cleanup, explicit HTTP/HTML redirects, captured metadata/content and hashes, and honest blocked/deferred outcomes.
- [x] Recover explicitly supplied destinations from plain-text MIME alternatives using unique exact normalized link labels, retain raw-source/hash provenance, and inspect explicitly linked published copies where accessible. Do not assume alternate MIME destinations prove what an encrypted tracker hides.
- [x] Dedicated browser profile and ordinary Chrome manual Google-sign-in path prepared. The user reported a Cloudflare block before account access was verified; precise limitation recorded privately.
- [x] 16 source/link review documents, a combined index, complete link inventories, and separately preserved correction notes.
- [x] Source-access schemas, artifact/coverage validator, and offline regression checks.
- [x] Medium RSS workflow replaces the blocked browser/cookie approach: 30 article outcomes across 26 author feeds (five encoded bodies, eight snippets, 17 title-only results). Browser/member-only verification is optional future work, not an acceptance gate.
- [x] User review notes implemented: explicit completeness decisions, format-aware extraction, preferred/supporting source links, grouping/category corrections, paper/PDF references, and combined event details. See the local corrections report; source-access limitations remain explicit.
- [x] User explicitly accepted Phase 2 and the AI Report email-first, selective-link policy. The technical comparison-bundle freeze moves to Phase 3 preflight; no further Phase 2 review is pending.

1. Read a stable snapshot of Thunderbird mail. Decode MIME/HTML generically and retain links with surrounding context; do not reintroduce publication-specific CSS selectors.
2. Select new messages using stable message identifiers/content hashes, not mailbox offsets. Handle compaction, overlapping windows, and synchronization in progress. Confirm actual downloaded bodies and date provenance.
3. Resolve direct/encoded destinations and opaque redirects with caching and clear error outcomes. Keep content-changing and access-bearing query parameters intact. For the evaluation set, attempt the editorial article/project links, confirm their destinations, and capture accessible content with hashes so human link review and later model comparison can use the same sources. Account for blocked and failed items explicitly.
4. For Medium, derive the author RSS URL from the explicit @handle; match the separately extracted email headline and guard with the post ID. Return the encoded body, matched snippet, or only the title according to the user rule. RSS full_text is a field-based scope, not proof of complete paid web-page access. Unsupported handles, absent/ambiguous items, and unavailable feeds have explicit title-only diagnostics. Retain the former browser tools only as optional diagnostics.
5. Confirm that read tools cannot change mail, execute newsletter instructions, register for events, purchase access, or add calendar entries as a side effect of reading.
6. Generate **16 human-readable source/link review documents, one per example email, plus a combined index**. Retain the original/normalized fixture content unchanged. Document extraction and access evidence before any cloud/local summary-quality comparison.

Generated local-only outputs:

```text
evaluation/private/review/index.md
evaluation/private/review/<fixture-key>.md       # 16 per-email documents
evaluation/private/review-notes/<fixture-key>.md # user corrections; never regenerated
```

Each per-email review shows:

- Newsletter identity, subject, date, stable fixture ID, and links to the original email and normalized reading copy.
- The provisional article/project/event inventory, with email title/author text, source anchor IDs, and surrounding excerpts for comparison. Labels remain provisional until actual article inspection confirms them.
- Clickable article destinations, destination page title/author where retrieved, the original newsletter link, how it was decoded/resolved, and redirect/canonical differences. Personalized original URLs remain private.
- Access result: full text, excerpt, title only (Medium RSS), login required, failure, unavailable, or pending, with a brief reason and an inspectable content excerpt/snapshot where available. RSS reports identify the selected field and the actual feed request separately from the article URL. Do not imply that a link works merely because a URL was extracted.
- Repeated links grouped into one item; excluded ads/navigation/profile/referral links and the full link inventory remain inspectable so the user can catch omissions or incorrect exclusions.
- Embedded useful techniques and event details, including original/local times and recording availability, without executing commands or registering for anything.

The combined index links to all 16 reviews, summarizes coverage and unresolved access/metadata issues, and highlights cross-email duplicates. This is a source/link inspection package; generated article summaries and the curated daily briefing are phase-3/4 deliverables. A short excerpt can verify that a destination matches its headline without pretending to be an evaluated summary.

**Human checkpoint completed:** the user reviewed the package, supplied corrections, accepted the Medium results, and explicitly declared Phase 2 complete on October 30, 2026. Keep user correction notes separate from regenerated review output. Freeze the accepted source/content snapshots as benchmark preparation before comparing cloud vs. local summarization; this does not reopen the completed review.

Exit evidence: all 16 fixture messages are readable; the 59 exhaustively annotated editorial groups have explicit task/outcome accounting; source/link reviews are available and user corrections have been addressed; member-only access is demonstrated or its precise limitation recorded; original mailbox content/state is unchanged by the reader. The reader must not write to the mailbox; accommodate independent Thunderbird synchronization rather than treating any concurrent change as proof of reader mutation. No mail passwords are needed by the new project when Thunderbird handles synchronization.

### Phase 3 — Agent reading and library creation (complete; accepted October 31)

The [approved testing procedure](docs/phase3-testing.md) separates fixed-content summarization, editorial/link decisions, and operational behavior. Local infrastructure and candidate selection are complete. Freeze the accepted inputs, policy versions, and hashes; verify cloud access/budget; then use a small pilot before the full 16-email comparison. Local diagnostic inference does not replace the editorial benchmark or reopen Phase 2.

The [execution manual](docs/phase3.md) and [results](docs/phase3-results.md) record the complete work. Frozen inputs contain 16 emails and 224 items, including the explicit omission. Three candidates completed their bounded pilot attempts; user feedback approved usability and prioritized time/money. Luna advanced to the full 223-item run and two repeated summary pilots. Blind link decisions, cached execution, independent held-out live reads, topic inference, event consolidation, abstract/PDF retention and transactional library persistence were exercised separately. The archived October 28 experimental briefing is 2,228 words. The user selected Luna and explicitly completed Phase 3 on October 31; individual numerical scores were not invented.

1. Implement the shared editorial instructions and validated result contract.
2. Use the phase-2 source/link review corrections and captured content as the initial reading baseline. Maintain retryable access states and refresh/retrieve new or changed articles as needed. Preserve embedded techniques from other newsletters.
3. Extract accurate titles/authors/publishers and original publication dates; classify format, category, relevance, and sponsorship independently.
4. Deduplicate the same article while preserving distinct reporting and viewpoints on the same event. Group coverage into topics with supporting references.
5. Write grounded summaries with findings, actionable value, limitations, and explicit reading depth.
6. After the user's phase-2 link review and corrections, compare cloud-backed and fully local processing using the same frozen fixtures, access snapshots, rubric, and output budget. Capture model/prompt versions, errors, elapsed time, and cost where measurable. Evaluate model/tool-driven discovery separately from summarization of the reviewed content.
7. Implement SQLite persistence and transactional completion/checkpoint behavior for validated records.

Exit evidence: the gates in `evaluation/README.md` pass. Choose candidate models/runtimes for testing after inspecting available hardware; choose the production default and any hardware investment from the comparison evidence. Local-only processing may fetch requested public pages but must keep source text/model inference on the local machine.

Model/runtime tradeoffs to measure:

| Option | Practical benefit | Cost or constraint |
| --- | --- | --- |
| Locally running, cloud-backed agent (e.g. Codex) | A candidate for strong synthesis/tool use with less local inference hardware | Supplied source text is sent to the model provider; requires connectivity and applicable account limits/costs |
| Fully local inference through Ollama and a local runner | Source text and inference remain on the user's machine; can process already captured content offline | Speed, context capacity, and quality depend on model/hardware; large reading batches need bounded context and careful evaluation |

The October 30 [model-selection report](docs/model-selection.md) records the supplied Ryzen 7 7840HS/Radeon 780M hardware, roughly 25 GiB OS-visible memory (17 GiB initially available), and Ollama 0.40.2. Host-level testing confirms the existing service and the project-isolated CPU/Vulkan paths work. [Local selection tests](docs/local-model-testing.md) choose Qwen3.5 9B Q4_K_M; cloud model-account access remains unverified. Within the user's $5/month additional budget, use GPT-6 Luna API as the paid cloud candidate, plus a small GPT-6.1 Sol pilot reference using existing ChatGPT Plus allowance if available. No paid Sol fallback is implied. Measured delivery volume is 170 target-sender messages over October 2–29; the planning token budget gives Luna approximately $1.50/month, heavy $3, before taxes/other optional work. The production winner remains a Phase-3 decision. Google AI Pro's documented $10/month Cloud-credit benefit is a possible alternative route, not assumed activated or universally applicable. The phase-2 Medium account attempt is documented separately and was blocked before access verification. A Gmail connector was discovered as an optional alternative, but is not connected and is not the selected mail-access path. No new connector is required for the Thunderbird design.

### Phase 4 — Briefing, library views, and CLI (complete)

Provide commands such as:

```text
briefing run
briefing today
briefing topics --date 2026-10-28
briefing articles --category how-to
briefing search "agent evaluation"
briefing save <id>
briefing dive <id>
```

These commands are implemented; setup and complete usage are in [docs/phase4.md](docs/phase4.md). With no arguments, `briefing` presents an interactive menu in a terminal. Numeric positions resolve only against its displayed list; persistent identities remain UUIDs. `dive` queues research by default and `dive --run` performs bounded supporting-source reads.

Generate a curated daily briefing, complete reading index, and saved queue. Start near 1,800–2,500 narration words and tune from listening. A two-act audio structure can remain: “What changed” and “What's useful,” while document/CLI views use the four categories. Include older recommendations as learning material rather than fresh news. Deep dives research supporting references and comparisons beyond the article already read, reporting partial access honestly.

**Agreed October 30: Afternoon Briefing.** Begin processing at **10:30 AM America/New_York**, using timezone-aware scheduling across daylight-saving changes. Collect mail since the previous successful collection, including the previous evening's Towards Data Science. Process news first, check for new arrivals between messages, and check once before final assembly. Bound the late-arrival extension to an initial configurable 30 minutes beyond queue drain; checkpoint successfully processed work and carry later arrivals into the next edition. Do not deliberately wait for noon newsletters when cloud processing finishes earlier. No publication-time guarantee is implied by the local runtime projection. Scheduling remains a later-phase deliverable; [the configuration](config/phase3.json) records the design with the scheduled job disabled.

### Phase 5 — Listening and events (pending)

Export `briefing.md`, `narration.txt`, and separate `audio-instructions.txt`. Keep source citations and the source appendix in the document; use spoken attribution without raw URLs in narration. Gemini Notebook upload/audio generation remains a user step initially; do not assume embedded text controls host behavior or guarantees an exact duration.

Trial Piper with real briefing prose. Evaluate pronunciations, transitions, voice, runtime, and listening quality before adding dialogue or more elaborate audio production.

Provide `briefing listen`, `briefing events --upcoming`, and `briefing event <id> --export-ics`. Store original event time wording and timezone, normalize real instants with `America/New_York`, and flag unknown/contradictory schedules. Track candidate/saved/dismissed intent separately from registration. Treat on-demand recordings as resources without inventing future event times. Calendar export does not register a user. A connected-calendar write requires an explicit user action or subsequently agreed standing rule.

### Phase 6 — Automation and optional history import (pending)

- Start the Afternoon Briefing at **10:30 AM `America/New_York`**, including daylight-saving changes, with the agreed news-first/straggler handling above. Keep more frequent event discovery; its exact interval remains to be selected.
- Start from an explicitly selected recent window. Process missed/late mail with overlap and stable message identities; receipt time alone must not exclude a previously unseen message that Thunderbird synchronized late. Do not automatically backfill the historical mailbox.
- Add retries, partial-run reports, bounded resource use, and atomic publication of validated editions. Advance checkpoints only for successfully handled records; retain failed article tasks for retry.
- Preserve prior edition versions and keep personal notes independent of regeneration.
- Schedule the replacement only after it passes validation. The obsolete legacy job is retired separately; continued operation of defective legacy code is not a requirement.
- Import useful historical links only if needed, with original provenance and quality flags. Re-read/re-summarize from original sources as necessary; legacy blurbs and scraper completion flags are not trusted summaries. Legacy database formats and behavior impose no compatibility requirement.
- Keep historical digests as unverified reference data unless the user chooses to discard them. Do not delete live user mail or personal notes.

## Daily data flow

```text
Thunderbird-synchronized mail -> stable read-only snapshot -> agent candidate inventory
  -> unique article retrieval / event extraction -> validated reading library
  -> topic grouping -> curated briefing + complete index + saved queue
  -> Markdown / speech text / optional local audio / explicit calendar export
```

## Version 2 — Personal knowledge graph / Obsidian (deferred)

Prepare now:

- Opaque stable UUIDs that survive title/URL/tag changes; export IDs in Markdown frontmatter.
- Separate article identity, topic identity, newsletter discovery, and author/publisher attribution.
- Typed, directed relationships: `cites`, `same_event`, `about`, `related_to`, `supersedes`, and `recording_of`.
- Evidence and confidence/origin for relationships; inferred links must remain distinguishable from observed citations and human annotations.
- JSON exports conforming to a versioned contract and Markdown exports with YAML frontmatter. Relative local asset paths and explicit ID links support relocation.
- Personal notes in independent records/files, never overwritten by generated summaries.
- Original timestamps, canonical URLs, provenance, generation metadata, and content hashes for selective reprocessing.

Defer: graph database selection, embeddings/vector search, automatic entity resolution, Obsidian plugins, bidirectional sync/conflict handling, graph visualization, and multi-device synchronization. SQLite plus portable exports is sufficient for the first version. In version 2, compare a simple Obsidian export against a richer graph based on actual retrieval needs.

## Implementation boundaries and open choices

Phase 1 does not fetch the complete article corpus, authenticate Medium, choose/install models, build a runtime agent, schedule jobs, generate speech, register for webinars, or add calendar entries. Source text is untrusted input, including pasted prompts and shell commands inside newsletters; it must be read as content rather than executed.

Still to select/test: browser automation tooling, local-model/hardware fit, model provider/cost budget, event-check interval, saved-topic ergonomics, final briefing length, voice, and any direct calendar provider. None blocks the phase-1 deliverables.

The obsolete Python ingestion/database/digest/deep-dive code, shell runner, IMAP configuration, and legacy dependency list have been removed after their useful sender information and requirements were captured. The old root-level `db/` and `incoming_emails/` directories contained no data files. The associated 09:00 legacy cron entry is retired as part of this cleanup, with no new job scheduled. Existing digests and the private evaluation snapshots remain available as historical/source data. No legacy credentials were copied into new contracts or examples.

## Reference documentation

These references informed planning; recheck product-specific behavior during its implementation phase:

- [Thunderbird IMAP synchronization](https://support.mozilla.org/en-US/kb/imap-synchronization)
- [Codex noninteractive jobs](https://learn.chatgpt.com/docs/non-interactive-mode)
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [Gemini Notebook source types](https://support.google.com/gemininotebook/answer/16215270?co=GENIE.Platform%3DDesktop&hl=en)
- [Gemini Notebook audio customization](https://support.google.com/gemininotebook/answer/16212820?hl=en)
- [Piper local text-to-speech](https://github.com/OHF-Voice/piper1-gpl)

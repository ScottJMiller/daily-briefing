# Daily Briefing implementation plan

Status: **source-pack workflow promoted November 10, 2026**. The current products are raw-source NotebookLM packs and a shared searchable source library, including read-only ByteByteGo integration. The daily timer starts at **10:30 AM America/New_York**. No model summarization, editor, narration or TTS runs in this pipeline. The local browser service and hourly events timer are retired. Prior outputs, original captures, personal notes and accounting are retained.

The [current operating guide](docs/source-workflow.md) defines capture, exact deduplication, versioning, source provenance, bounded historical retrieval, diagrams, events and recovery. The [BBG agent task](docs/BBG-AGENT-PROMPT.md) prepares its reference lists and machine export without changing that project's working pipeline here. Hosting, phone access and Logseq integration follow after reviewing this workflow. **All earlier phase/model/browser descriptions below are implementation history and are superseded where they conflict with this workflow.**

Completed transition:

- [x] Source-only scheduled worker, independent of Luna/Chirp credentials.
- [x] Immutable source versions, appearances, FTS5 search, personal notes and portable JSON.
- [x] Import original saved evidence and read-only BBG content/references/diagrams.
- [x] Daily source packs, exact duplicate ledger, dated historical background and optional companions.
- [x] Offline rebuild and recorded retrieval outcomes/retries.
- [x] BBG handoff prompt and operating documentation.

## Product and scope

The local browser interface was approved November 2, 2026: green-on-dark-green
terminal styling with Unicode/ASCII elements, a compact realistic recessed bezel,
and a five-line vertically scrolling narration window beneath the player. It is
loopback-only and starts with chunk-based synchronization. The implementation
reuses the library, audio, writer lock, budget and workers; it adds Today, Library,
Saved, Events, Activity and Settings views. See [operation and synchronization
limits](docs/browser-interface.md). Personal knowledge graph/Obsidian remains v2.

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
| Cloud budget and existing plans | Additional cloud spend is capped at $12 per UTC month, raised from $5 at the user's request on November 2, 2026. Preserve briefing length rather than shorten it to meet the earlier budget. The user has ChatGPT Plus and Google AI Pro. Recommend Luna API plus local Qwen3.5 9B; use included signed-in Sol allowance for a small quality reference if available. Subscription benefits and API billing are accounted for separately. |
| Selected local infrastructure | Qwen3.5 9B Q4_K_M via Ollama 0.40.2/llama.cpp and Vulkan on the Radeon 780M; 16K context, thinking off, eight CPU threads, one request at a time. Settings and exact manifest digest are in config/local-model.json. CPU fallback and faster 4B are explicit alternatives; there is no silent cloud fallback. |
| Human review | Phase 2 produces one source/link review document per sample email (16 total), plus one combined index. The user checks extraction, destinations, and access before the cloud/local summarization comparison in phase 3. |
| Storage | SQLite is the planned operational store, with a new schema. Portable, versioned JSON contracts are defined first. No v2 operational database has been created in phases 1–2; source/access artifacts are local JSON and content snapshots. |
| Deep dives | Keep a durable saved queue. Research beyond the initial article: supporting references, comparisons, limitations, and practical walkthroughs. |
| Audio | Direct single-narrator speech using Google Cloud **Chirp 3: HD**, initially **Algenib**, selected November 2. Voice remains configurable within this family. Use ADC, preserve edited punctuation and sign-off, cache/retry bounded chunks, retain optional Gemini Notebook instructions, and share the $12 monthly cap with summarization using conservative full-list-price Google estimates. |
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

Generate a curated daily briefing, complete reading index, and saved queue. Scale narration length with substantive article notes, represented emails and events, capped by source-note substance. Use a configurable per-briefing ceiling (initially 2,500 words), allow 10% overage, and split larger drafts below 2.2× that ceiling into two coherent briefings at category/section/paragraph boundaries. Prefer News versus the remaining categories; retain citations, combined output and separate Markdown/narration for both parts. Quiet days have no mandatory minimum. See the [implemented length policy](docs/phase4.md#briefing-and-exports). A two-act audio structure can remain: “What changed” and “What's useful,” while document/CLI views use the four categories. Include older recommendations as learning material rather than fresh news. Deep dives research supporting references and comparisons beyond the article already read, reporting partial access honestly.

**Agreed October 30: Afternoon Briefing.** Begin processing at **10:30 AM America/New_York**, using timezone-aware scheduling across daylight-saving changes. Collect mail since the previous successful collection, including the previous evening's Towards Data Science. Process news first, check for new arrivals between messages, and check once before final assembly. Bound the late-arrival extension to an initial configurable 30 minutes beyond queue drain; checkpoint successfully processed work and carry later arrivals into the next edition. Do not deliberately wait for noon newsletters when cloud processing finishes earlier. No publication-time guarantee is implied by the local runtime projection. Scheduling remains a later-phase deliverable; [the configuration](config/phase3.json) records the design with the scheduled job disabled.

### Phase 5 — Listening and events (complete)

Implemented `briefing listen`, versioned combined/part MP3s, source-preserving narration, and separate `audio-instructions.txt` alongside the cited Markdown. Optional Gemini Notebook upload remains manual. Full edited November 1 narration generated in Ash: ten chunks, 9:38, estimated $0.2391542; cached reuse made no additional calls. Audio preserves successful chunks, rejects excessive silences or model-transcript wording changes, and holds ambiguous charges for inspection. Automated checks do not guarantee perfect pronunciation or catch every small audible glitch.

Listening trials completed November 1: the user preferred direct narration to Gemini Notebook dialogue, slides and infographics, and selected Ash with Marin a close second among OpenAI voices. On November 2, after a successful Algenib audition, the user selected **Google Cloud Chirp 3: HD** for production, initially **Algenib**, with other voices in this family configurable. The production renderer implements punctuated section labels, heading-to-paragraph joins, and “See you next time on the Daily Briefing!” Google requests use ADC and the shared $12 ledger at full list price; free allowance may lower actual billing. Google has no transcript, so its automatic checks cover format, duration and silence rather than wording. See [Google setup](docs/google-tts-setup.md) and [earlier voice trials](docs/audio-voice-trials.md). Original auditions/recordings remain private.

Implemented `briefing events --upcoming`, `events --recordings`, `events --check`, and `event <id> --export-ics`. Original schedules/timezones, New York local time, uncertainty, recording availability, intent and registration remain distinct. RFC 5545 calendar files use stable UIDs and UTC instants; unknown/changed/cancelled schedules and recordings do not receive invented live slots. The event scanner requires quoted invitation evidence, excludes ordinary demos/videos, and leaves article work queued. Export and registration-status recording perform no organizer contact, registration or connected-calendar write.

### Phase 6 — Automation and optional history import (complete)

- Start the Afternoon Briefing at **10:30 AM `America/New_York`**, including daylight-saving changes, with the agreed news-first/straggler handling above. Run event discovery hourly at minute 15.
- Start from an explicitly selected recent window. Process missed/late mail with overlap and stable message identities; receipt time alone must not exclude a previously unseen message that Thunderbird synchronized late. Do not automatically backfill the historical mailbox.
- Add retries, partial-run reports, bounded resource use, and atomic publication of validated editions. Advance checkpoints only for successfully handled records; retain failed article tasks for retry.
- Preserve prior edition versions and keep personal notes independent of regeneration.
- Schedule the replacement only after it passes validation. The obsolete legacy job is retired separately; continued operation of defective legacy code is not a requirement.
- Import useful historical links only if needed, with original provenance and quality flags. Re-read/re-summarize from original sources as necessary; legacy blurbs and scraper completion flags are not trusted summaries. Legacy database formats and behavior impose no compatibility requirement.
- Keep historical digests as unverified reference data unless the user chooses to discard them. Do not delete live user mail or personal notes.

Implemented and enabled two validated **user systemd timers**: daily at **10:30 AM America/New_York**, and event discovery **hourly at minute 15**. Both persist missed-run timestamps for catch-up after the user session resumes. Service start deadlines (two hours daily / 15 minutes events), a 4 GiB memory ceiling, message bounds, exclusive-writer handling, private reports, and three automatic failure cycles with 24-hour cooldowns bound unattended work. Ambiguous identical Luna requests cannot be automatically redelivered under a new retry root. Original message IDs and first-window exclusions remain authoritative; planned inventories and completed notes are reused. Existing notes, revisions, original mail and accepted benchmark inputs remain intact.

`briefing import-history --eml <original.eml>` provides explicit source-based history queuing; no optional historical backfill was needed or performed. Legacy blurbs are never imported as trusted summaries. Both installed services were exercised through the real user manager, and the portable export includes audio/calendar assets. See [operating commands, verification and limits](docs/phase5-6.md). The user raised the shared monthly ceiling to $12 on November 2 to accommodate daily audio without shortening the briefing. At November 1's measured length, recurring text, events and audio project to approximately $9.80–$10.50 over 30–31 days including a 5–10% audio retry allowance; longer editions can cost more. Budget exhaustion is reported rather than bypassed.

## Daily data flow

```text
Thunderbird-synchronized mail -> stable read-only snapshot -> agent candidate inventory
  -> unique article retrieval / event extraction -> validated reading library
  -> topic grouping -> earlier published coverage / novelty decisions
  -> curated briefing + complete index + saved queue
  -> Markdown / speech text / optional local audio / explicit calendar export
```

## History-aware briefing (November 3 refinement)

Implemented the approved developing-story memory: new, update, repeat, perspective,
correction and contradiction decisions against earlier published coverage. Pure
repeats stay in the library/index and are omitted from selected prose/audio. Updates
receive concise context; corrections remain explicit and unresolved disagreements
are not mislabeled as established corrections. Publication is distinct from listening,
and narration-only revisions do not multiply coverage events. Existing written
editions are indexed locally without fetching or trusting legacy article blurbs.

Stable story IDs, immutable prose/source snapshots, dated questions, edition links,
transactional persistence and portable sidecars prepare for the future knowledge
graph. Candidate history is bounded; semantic matching remains a model judgment.
See [behavior, limits and verification](docs/briefing-history.md). The separate
[retrieval investigation](docs/retrieval-errors-2026-11-03.md) categorizes November 3's
errors. Its mitigations are implemented: placeholder-URL privacy repair, explicit
promotion inventory, curl_cffi for eligible empty responses, bounded public rendering
for Nature/TK, cause-specific retry/hold/completion handling, deduplicated reporting
and explicit local PDF/text source import. See [retrieval recovery](docs/retrieval-recovery.md).

## Medium browser shelf (implemented)

The browser's Today view now has a Medium shelf alongside Briefing and Reading
Index. It shows original email titles/links, bylines/publications, available blurbs
and edition-specific inclusion indicators even for unread/title-only items.
Medium links move out of the browser briefing display while selected material
remains eligible for narration. RSS reading policy and retained written provenance
are unchanged; see [the browser guide](docs/browser-interface.md).

## Assembly and narration recovery (November 6 refinement)

Implemented a separate semantic edit of every selected paragraph before publication,
with immutable structure/source metadata and a private audit of removed commentary
and retained qualifications. Reading notes allow zero limitations. Bounded model
repairs receive the actual rejected draft as untrusted data, while known trailing
UUID citations can be repaired locally. Volatile history-generation provenance stays
in saved records but no longer changes composition cache identity.

Activity separates unfinished email reading, assembly and audio. A reading-only
retry uses the exact saved run selection; rebuilding afterward publishes the
recovered material. Partial publication remains available and is reported as partial.
The shared $12 budget and unknown-outcome holds remain enforced. A live text-only
review of November 6's saved draft changed six of eleven paragraphs for $0.004282875;
no historical edition or audio was replaced. See the [investigation and verification](docs/briefing-investigation-2026-11-06.md),
[narration contract](docs/narration.md) and [recovery controls](docs/browser-interface.md).

## Discovery-first redesign (November 7 trial)

**Production default approved November 10:** the discovery workflow now replaces
the daily legacy inventory/reading/assembly path. The Editor supplies explicit
topic boundaries; scheduled Chirp narration cycles Algenib, Laomedeia and Umbriel
in en-US as topics change. Each edition also exports
`narration_for-notebook.txt`, omitting greeting, sign-off, pauses and event notices.
Events are processed within the daily run, replacing the separate hourly scan.
See the [production operating guide](docs/discovery-pipeline.md). The paragraphs
below preserve the initial trial decisions and their chronology.

The user approved a simpler pipeline: retrieve substantive links before editorial
classification; combine identification and free-form reading notes; retain one
complete source document and provenance; compare history; write discovery-focused
narration with complete coverage accounting; generate audio. Sponsored technical
content, useful reports/downloads and opinions remain eligible. The familiar
November 6 corpus is the initial trial, with user annotations preserved.

On November 9 the user approved a targeted automatic final editorial pass before
TTS, tested on that day's emails. It addresses redundant qualifications,
source-supported attribution and repeated wording within fixed paragraphs, with the untouched draft,
before/after changes and coverage retained. Dated trials require an accepted,
current editorial audit before audio. This replaces sample-specific assistant
wording repairs in the new trial path; the scheduled pipeline remains unchanged
pending evaluation. See the [trial procedure](docs/discovery-trial.md).

The isolated runner and [trial procedure](docs/discovery-trial.md) use Luna and
Chirp under the existing shared budget. They do not replace the scheduled workflow
or publish over historical editions. Review broader coverage, factual attribution,
deduplication, recorded repairs and narration before production rollout. Fully
local/free summarization, editing and speech are the subsequent objective; local
backend experimentation is deferred until the workflow is satisfactory.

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

Selected and implemented: Luna, the tested local 9B comparison infrastructure, Google Cloud Chirp 3: HD with Algenib, volume-aware briefing length, the shared $12 budget and hourly event checks. Future refinements include listening ergonomics, pronunciation, budget/frequency tuning, optional authenticated browser access, and a direct calendar provider. Personal knowledge graph / Obsidian integration remains version 2 work.

The obsolete Python ingestion/database/digest/deep-dive code, shell runner, IMAP configuration, and legacy dependency list were removed after their useful requirements were captured. The old root-level `db/` and `incoming_emails/` directories contained no data files. The 09:00 legacy cron entry remains retired; Phase 6 now uses separate user timers. Existing digests and private evaluation snapshots remain historical/source data. No legacy credentials were copied into contracts or examples.

## Reference documentation

These references informed planning; recheck product-specific behavior during its implementation phase:

- [Thunderbird IMAP synchronization](https://support.mozilla.org/en-US/kb/imap-synchronization)
- [Codex noninteractive jobs](https://learn.chatgpt.com/docs/non-interactive-mode)
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [Gemini Notebook source types](https://support.google.com/gemininotebook/answer/16215270?co=GENIE.Platform%3DDesktop&hl=en)
- [Gemini Notebook audio customization](https://support.google.com/gemininotebook/answer/16212820?hl=en)
- [Piper local text-to-speech](https://github.com/OHF-Voice/piper1-gpl)

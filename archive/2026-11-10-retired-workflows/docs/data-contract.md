# Data contract — version 1.0.0

The normative interchange format is [library.schema.json](../schemas/library.schema.json), using JSON Schema draft 2020-12. The initial evaluation manifest has a separate [schema](../schemas/evaluation.schema.json). This contract version is `1.0.0`; the redesigned application is the project's second implementation, not schema version 2.

## Bundles and identities

A bundle has `schema_version`, `bundle_kind`, and optional arrays named `sources`, `messages`, `articles`, `topics`, `events`, `relationships`, `notes`, `runs`, and `editions`. An omitted array is empty. `bundle_kind` distinguishes a source registry, an illustrative example, an actual export, and evaluation input. Public examples are structural demonstrations, not completed agent work.

Every record has a UUID `id`, `created_at`, and `updated_at`. UUIDs are globally unique across record types and stable across edits; they are never a title slug, menu number, mutable URL, or mailbox position. The initial source IDs are UUIDv5 values seeded once from internal source keys. Sample-message IDs are UUIDv5 values seeded from exact Message-ID headers. These assigned IDs are thereafter immutable; changing a display name does not regenerate an ID. Future new content can receive UUIDv4 IDs, with external identities/aliases used for matching and deduplication.

All timestamps are ISO 8601 date-times with explicit offsets. Unknown values are null, never invented timestamps or empty strings. Preserve date-only source wording in `publication_date_text` when the exact publication time is unavailable. Paths in portable records are project-relative POSIX paths without `..` traversal. Absolute mailbox and browser-profile locations belong in private machine configuration.

Every bundle must resolve its references internally. Exports include their referenced sources/messages/articles/topics/events and evidence records, or explicitly become a future versioned partial-export format. The source registry is independently valid because it contains no external references. Validation rejects unknown fields and dangling references.

## Entities

| Collection | Purpose and important fields |
| --- | --- |
| `sources` | Publication/newsletter/person identity: name, kind, sender addresses, recognition hints, reading policy. A sender is not a unique publication key; TLDR has two identities. |
| `messages` | Newsletter provenance: source ID, sender, subject, sent/received timestamps and receipt-time basis, hashed external message identity, original/normalized paths and SHA-256 hashes, inventory state. Actual private Message-ID and personalized URLs stay in the private snapshot. |
| `articles` | One readable content item: title and provisional/confirmed status, authors, publisher name, discovery references, publication dates, content kind, category, tags, URL provenance, retrieval outcome, sponsorship, relevance, summary, reading state, saved-queue state, and deep-dive state. |
| `topics` | A grouped subject/briefing story across one or more articles, with its own category, tags, summary, and saved state. Distinct reporting remains separately attributable. |
| `events` | Invitations and recordings: organizer, kind, live/on-demand mode, source messages, tags, description, registration/replay URLs, recording availability, original schedule wording/timezone, normalized start/end, schedule-verification state, disclosure/evidence, user intent, registration state, and calendar-export path. |
| `relationships` | Directed ID links with a controlled predicate, origin, optional confidence, supporting evidence, and generation metadata for inferences. |
| `notes` | User-owned Markdown annotations targeting one or more records. Generated text never overwrites these records. |
| `runs` | Processing stage/status, selected/completed messages, timestamps, engine/model/prompt/policy, errors, elapsed time, tokens, and cost where measurable. Null metrics mean unmeasured, not zero cost/time. |
| `editions` | A dated, revisioned briefing in `America/New_York`, its contributing run, categorized article/topic IDs, event IDs, output paths, word count, and generation provenance. |

## Reading and provenance

`discovery` records identify the message or article that led to an item, its source, and a locator such as `L8` or a section/paragraph. `evidence` uses a record ID, locator, and optional short excerpt. Evidence should point to the source of a claim, not a generated summary that merely repeats it. Exact supporting documents are retained as private snapshots where appropriate.

Article `urls` preserve original wrappers/aliases, a directly extracted destination, a resolved destination, a canonical URL, resolution method, and resolution timestamp. The fields can remain null before access. Multiple original URLs can discover the same article. Do not compute permanent article identity solely from a URL; store URL aliases and merge carefully when canonical evidence is established. Personalized originals are retained privately and omitted or redacted from public-facing exports; public exports are not a full private-library backup.

Retrieval states:

| State | Meaning |
| --- | --- |
| `pending` | Full reading has not been attempted. |
| `full_text` | The linked item's substantive text was obtained and snapshotted. |
| `excerpt_only` | Some substantive text was obtained, with incomplete coverage. |
| `embedded_text` | A complete self-contained item lives inside the newsletter (e.g. an inline technique/prompt). Method must be `newsletter`; this does not claim to have followed a linked article. |
| `login_required` | Access was attempted but the reading session lacks required authorization. |
| `fetch_failed` | A technical/redirect/extraction failure prevented retrieval. |
| `unavailable` | The material is unavailable to the current workflow for an established reason. |

Successful full/excerpt/embedded retrieval requires attempted/retrieved timestamps, a relative snapshot path, and a content hash. Failed/blocked outcomes require an attempt timestamp and reason. Reasons must describe observed outcomes rather than infer a paywall from any network error.

The phase-2 source-access contract additionally has `method: medium_rss` and `status: title_only`. Its RSS metadata records the matched field and source feed evidence. Under the user's RSS policy, a nonempty `content:encoded` body is labelled `full_text` without the normal HTML reader's 200-word threshold; a `medium-feed-snippet` is `excerpt_only`. A title-only item has no captured article body and must not receive an article summary. The operational library schema has not yet been extended for these phase-2 fields; phase 3 must explicitly map/migrate them while retaining the RSS scope and diagnostic reason, rather than copying incompatible records into a 1.0.0 library bundle.

The Phase-3 [candidate library adapter](phase3.md#expanded-evaluation-and-remaining-production-work) now provides an explicit 1.0-compatible mapping for evaluation previews: RSS bodies/snippets retain full/excerpt depth with HTTP transport and RSS provenance in a mandatory companion; title-only maps to unavailable with no summary; complete abstract pages and video descriptions map to excerpt/partial reading. The companion preserves exact original access records, RSS diagnostics, granular model citations, complete abstract text and PDF links. This avoids changing the frozen 1.0 schema or pretending its narrower enums directly represent the newer source-access records. These paired evaluation artifacts remain unaccepted until the Phase-3 quality/coverage gates pass.

Reviewed phase-2 records also identify `content_kind` and `content_scope`: complete short posts, model cards, release notes, and small tools can be full_text below 200 words. A paper record can describe a complete **abstract page**, with the PDF retained as a related link and never implicitly read. Videos retain title/description scope. `human_review` binds a completeness decision to its original note and hash; `retry_from` retains explicit retry history, including HTTP-200 pages. Phase 3 must preserve these source scopes when selecting summary evidence and deciding whether an article/paper itself has been completely read.

`reading_policy` is separate from the measured retrieval outcome. Known paywalls and observed gates receive `summary_scope: newsletter_only` and `retry_policy: do_not_retry`; their briefing items remain eligible. A policy skip makes no publisher request and has no fabricated attempt timestamp. Previously captured outcomes retain their original timestamps, status, and snapshots. The phase-2 report binds `config/reading-rules.json` by hash so policy-only regeneration is auditable without changing captured text. Newsletter-only summarization is phase-3 work, not a completed full-article read.

Summary scopes are `full_text`, `excerpt`, `newsletter_only`, and (for topic/deep-dive synthesis) `multiple_sources`. Each summary has a takeaway, findings, practical takeaways, limitations, evidence, and generation metadata. Generated summaries record provider, actual model, prompt version, policy version, input hashes, and creation time. Human-authored reference records use engine `human`, with model/provider/prompt fields null as appropriate.

An article marked `completed` requires a category, summary, and successful full or embedded reading. Linked full-text completion requires summary scope `full_text`; complete embedded work remains `newsletter_only`. A failed linked fetch may retain a scoped newsletter summary but cannot become completed linked research. `excerpt` summaries require actual excerpt/full content. Articles cannot use `multiple_sources` to disguise missing source access; group synthesis belongs on topics or deep dives.

Keep editorial/reading state separate from `queue_state` (`inbox`, `saved`, `dismissed`, `archived`) and deep-dive status. A saved article can still require login; a read article need not be saved; a failed deep dive can still have a good initial summary.

## Classification and relationships

Primary categories are `news`, `analysis`, `how_to`, and `tools`. Article `content_kind` identifies format independently: article, tutorial, repository, paper, video, prompt, dataset, course, tool, or unknown. Tags are unique lower-case hyphen-separated values. Pending articles may have category null. Events use their own collection and view.

Sponsorship is `declared`, `not_declared`, or `unknown`, accompanied by sponsor name/evidence where available. The values describe what was observed, not a guarantee of independence. Relevance has a level and reason; unknown relevance is valid before reading.

Allowed relationship predicates:

| Predicate | Meaning |
| --- | --- |
| `cites` | Subject explicitly references the object. |
| `same_event` | Separate content covers the same underlying announcement/event. |
| `about` | An article/resource addresses a topic. |
| `related_to` | A useful relationship that is not an explicit citation or identity claim. |
| `supersedes` | Newer content/revision replaces the object. |
| `recording_of` | A recording/resource belongs to an event. |

Observed relationships need evidence. Inferred relationships need generation metadata and remain labeled as inferred. Optional numerical confidence is not a substitute for evidence. Do not merge records merely because an agent proposes a relationship.

## Events, runs, and editions

Store an event's original schedule and the corresponding timezone-aware instants. `source_timezone` preserves wording such as `CET` or `PT`; user display uses `America/New_York`. `email_only` means the invitation was read but the organizer's live page has not confirmed its schedule. Unknown times stay null; end must follow start when both exist. A recording does not need an invented future timestamp.

Event `intent` is candidate/saved/dismissed. `registration_status` is independent: unknown/not_registered/registered/recording_requested. A calendar-export path records an artifact, not successful registration or a write to a connected calendar. Recorded user intent changes require a user action/standing preference, never a newsletter's call to action.

Run completion IDs must be a subset of selected IDs. A finished run requires a finish time; a partial/failed run must retain an error explanation. Checkpoints advance for completed work only, with failed article tasks kept retryable. Editions have revision numbers so regeneration preserves an identifiable history; their sections reference existing articles/topics and never ephemeral menu numbers.

## Markdown and version-2 readiness

Phase 4 will export one Markdown document per useful record with YAML frontmatter containing at least:

```yaml
schema_version: "1.0.0"
id: "<persistent UUID>"
record_type: article
title: "<confirmed or explicitly provisional title>"
category: how_to
tags: [python, data-engineering]
canonical_url: null
published_at: null
reading_scope: newsletter_only
source_ids: ["<newsletter UUID>"]
```

Exports must use an actual YAML serializer or correctly quote arbitrary titles; the illustration above is not a renderer. Use stable ID links/metadata for relationships and separate personal-note files. The export format is specified here; the Markdown renderer and Obsidian integration are not implemented in phase 1.

Version breaking changes deliberately: major for incompatible contracts, minor for planned compatible additions, patch for documentation/corrections. Since schemas reject unknown fields, consumers must dispatch by declared schema version rather than assume older validators accept newer minor exports. Retain migration functions and input hashes when future versions require selective reprocessing.

## Validation limits

`scripts/validate_phase1.py` checks schema shape/formats, record identities, typed references, temporal/state invariants, source coverage, manifest annotations, fixture checksums/header identities, and the known timezone conversion. It cannot establish factual correctness, discover all missed content in a new layout, confirm authenticated access, or judge editorial quality. Those are phase-2/3 evaluation tasks with explicit evidence and human review.

## Phase-4 operational store

The user accepted Phase 3 and selected Luna. The production store uses the same 1.0 schema plus a required exact-depth/history companion, rather than altering the frozen baseline. Article/depth/work completion commit together; personal state survives generation. Source files are independent of evaluation storage. Private portable exports relocate assets relative to their export directory, retain stable IDs and distinguish inferred topic links. See [Phase 4](phase4.md).

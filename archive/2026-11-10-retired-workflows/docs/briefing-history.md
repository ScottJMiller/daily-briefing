# History-aware briefing

The briefing now distinguishes a newly discovered article from a new development.
It compares useful current reading notes with earlier **published briefing prose**,
then selects the current edition. Reading an article does not mean it was covered;
publication does not mean the user listened.

History comparisons run in batches of at most 12 articles. Each response-schema
branch binds one source ID to that source's supplied prior-story candidates (or
null for new material). Each batch includes only the earlier stories it can use;
semantic validation still checks the classification and supported change. Accepted
batches are cached independently. This addresses November 4's failed 88-article
comparison, where free-form references crossed article candidate boundaries.
The schema uses nested `anyOf` and enums supported by the
[official OpenAI Structured Outputs documentation](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses).

## Daily behavior

- **New:** a new specific development or technical argument.
- **Update:** changed facts, availability, measurements or methods in an existing
  story. Give brief context, then emphasize the change.
- **Repeat:** no substantive addition. Keep the article and link in the library
  and complete reading index, but omit it from narration and selected briefing
  prose. Another newsletter repeating one announcement is not independent proof.
- **Perspective:** a materially distinct argument about an existing story.
- **Correction:** current evidence supports correcting earlier coverage. Make the
  correction explicit rather than silently replacing the old account.
- **Contradiction:** the sources disagree and the evidence does not establish a
  correction. Preserve that distinction.

All incoming items remain subject to normal source quality and editorial selection.
A new item or update is not automatically worth narrating. A day with only repeats
can publish a short no-new-material edition; the system does not pad to a minimum.
Events keep their existing schedule-aware handling rather than this story classifier.

Rebuilding a date compares against earlier dates, not an earlier revision of the
same day, so a revised briefing remains a complete edition. Narration-only revisions
with the same written coverage count as one coverage event. Every edition retains
its own narration snapshot/hash for audit, including manual spoken edits.

## Memory and evidence

Four SQLite tables hold stories, dated coverage, per-source editorial decisions,
and edition snapshots. Story IDs are stable UUIDs, independent of mutable titles.
Existing specific topic groups can seed a new story; broad shared subjects alone
are insufficient. Each published story retains its actual paragraphs, cited item
IDs, source-summary snapshots, dates and edition link. Earlier facts are not
reconstructed from current mutable article notes.

Unresolved questions form a dated log tied to source IDs. New decisions may append
questions but do not silently erase old ones or declare them answered. This is a
foundation for a later claim/entity graph, not a complete question-resolution or
fact-checking system. Inferred story matches remain inspectable decisions.

On first use, existing published Markdown exports are indexed locally from their
paragraph citations. This performs no mailbox backfill, network retrieval or paid
model call, and does not alter original exports. Drafts are excluded. Older novelty labels are `legacy`,
meaning unknown, rather than inferred new/update classifications. Missing exports
cannot supply history. Legacy notes are never substituted for published prose.

History and its edition record commit in the same SQLite transaction. A failed or
interrupted publication does not advance coverage. Narration-only edits made outside
the application are picked up when their separate edition is indexed. Manually
changing a historical file in place is not a supported way to correct memory: create
a new written edition when facts change. A narration-only edit is not treated as a
new factual report.

## Bounds, model calls and limitations

An unchanged previously cited source is omitted deterministically, without a model
call. Other potentially related items use a bounded Luna classification call before
composition. Candidates come from specific shared terms in titles, takeaways and
published prose over the preceding 45 days; exact source identity has no age limit.
At most four candidates per item and 24 story contexts are supplied, each with up to
1,800 characters of earlier prose. The full original prose remains in local memory.
This lexical retrieval can miss renamed stories or relationships without shared
terms; it is not a guarantee of semantic deduplication across the entire archive.

Decisions must cover each requested source once, reference a supplied candidate,
and provide a concrete change for updates/perspectives/corrections/contradictions.
The composer receives those decisions and the earlier prose; new claims must still
be supported by current reading notes. Repeats are removed before calculating the
volume-aware length budget. Existing paragraph citation and length checks remain.
Model judgments can still be wrong; retained decisions allow review.

Classification uses the existing cache, bounded attempts, privacy guard and shared
**$12 monthly cap**. It adds token usage only when candidate comparisons are needed;
no cloud comparison or regeneration was run just to install this feature.

## Files and graph preparation

- `exports/<date>/revision-<n>/story-history.json`: this edition's decisions and
  published coverage packet.
- `data/briefing/story-history.json`: complete private memory snapshot, refreshed
  with the library dump.
- `briefing export` includes `story-history.json` with portable document paths,
  alongside the existing library, depth and Markdown assets.
- `run-report.json` records decision, omitted-repeat and published-story counts.

The sidecar has its own `briefing-history-1` version, leaving the strict library
1.0 contract intact. Stable story/source/edition IDs, dated evidence, unresolved
questions and correction/contradiction decisions are available to the future
knowledge graph or Obsidian export. A graph database, embeddings, entity extraction,
story merging, question resolution and graph UI remain deferred.

Verification uses deterministic models and temporary libraries: repeated sources,
cross-source repetition, updates and disagreements, same-day rebuilds, narration-only
revisions, legacy indexing, publication rollback and portable exports. Retrieval
mitigations are a separate proposal in the [November 3 audit](retrieval-errors-2026-11-03.md).

Installation verification: **233 offline tests passed**, including 19 history
regressions. Phase-1/Phase-2 validators and the frozen Phase-3 baseline check passed.
The local index contains seven editions, 65 story records and 78 dated coverage
events. November 3's two revisions share 13 coverage events. Production references
and original source hashes passed; initialization made no network or paid calls.
The first live model-based history judgments will be produced by a subsequent run.

## Stable model context

As of November 6, history decisions retain full generation provenance in stored
coverage, but generation metadata is omitted from the composition request. A change
only to `generation.created_at` therefore reuses the accepted draft and semantic
editorial review. Changes to actual story decisions, prior prose or source notes
still change the request identity. Regression tests reproduce the timestamp-only
difference observed in November 6's original and rebuilt requests.

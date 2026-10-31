# Initial editorial evaluation set

This is the phase-1 reference set, not a completed agent benchmark. It contains two real emails per sender (16 total), a public annotation manifest, and local-only raw/normalized content. Phase 2 added the accepted source/link review package and captured article evidence. Medium uses the user-selected author RSS workflow. Phase-3 candidate pilot outputs are now available in the separate [blind comparison](private/phase3/pilot-review/index.md); their human quality acceptance is pending.

## Files and privacy

- `manifest.json`: stable IDs, sender/source/date/subject, private fixture paths and checksums, article/event anchor groups, exclusions, targeted review checks, and cross-message checks.
- `private/*.eml`: original selected MIME messages, copied read-only from Thunderbird without their mbox envelope line.
- `private/*.json`: generic HTML-to-text inspection copies with `L1`, `L2`, … link IDs, plus original URLs and message metadata. These contain personalized tracking URLs and recipient details.
- `private/message-records.json`: an evaluation bundle of source/message records.
- [Start with `private/review/index.md`](private/review/index.md): 16 per-email source/link review documents and a combined index for user inspection.
- `private/review-notes/<fixture-key>.md`: user corrections stored separately from regenerated review output.
- `private/phase2/`: inspected provisional inventory, fresh generic normalized copies, live-mailbox check evidence, access cache/snapshots, and source-review reports. See [phase-2 usage](../docs/phase2.md).
- Future `runs/<run-id>/`: result bundles, scores, failures, and run metadata, kept local-only by default.

The private directory and files have restricted filesystem permissions and are git-ignored. Do not publish these files or browser sessions. Shared evaluation reports should use the public fixture keys and evidence locators rather than personalized URLs. The public headline annotations are descriptions of newsletter content; they do not independently verify the headlines' claims.

Original EML is the reference for extraction accuracy. The normalized JSON is an inspection aid, not a second oracle; it can contain extraction imperfections. The one-off snapshot capture utility is intentionally not a production ingestion implementation. New captures should be reviewed and versioned as evaluation assets rather than silently replacing the current ones.

## Coverage

| Sender/source | Samples | Main regression |
| --- | --- | --- |
| AlphaSignal | October 27, 28 | Contents/body duplication; sponsored Signals; recurring events; claim attribution |
| The Code | October 27, 28 | Inline techniques; tutorials/repos/cookbooks; mixed news and opinion |
| TLDR | October 28, TLDR + TLDR AI | One sender, two editions; newsletter controls/sponsor CTAs are not articles |
| Superhuman | October 27, 28 | Sponsored event; tutorials/prompts; duplicate coverage across newsletters |
| Towards Data Science | October 27, 28 | Complete article/project inventory; headline/CTA pairs; live vs on-demand events |
| KDnuggets | October 28, roundup + webinar | Complete roundup inventory; repeated illustration link; standalone event invitation |
| Medium | October 27, 28 | Complete story inventory; author/publication metadata; unrelated cards; truncated titles/access |
| The AI Report | October 20, 27 | Older weekly reporting; additional detail vs repeated news; releases/tools |

The **five** `exhaustive_editorial_links` fixtures contain **59** article/project groups: 9 + 5 TDS, 15 KDnuggets, and 15 + 15 Medium. This counts editorial items before cross-message/canonical deduplication. Each group must map to a retrieval task/outcome; headline/CTA aliases must not inflate the item count. Other samples have targeted annotations, not exhaustive article inventories. Their unannotated content still requires normal editorial inspection.

`must_not_promote_as_editorial` means an anchor is not a standalone editorial story in this fixture. It may be navigation, an author profile, an ordinary ad, or a cross-promotion. It is not a blanket prohibition on separately saving a relevant commercial resource; that requires an explicit relevance reason and disclosure. Event groups remain eligible despite commercial context.

Title prefixes/expected authors are as shown in the email. They are not canonical-page ground truth. When the fetched page differs, retain both provenance and the confirmed metadata rather than blindly forcing the email label. Suggested categories guide human review and can change after reading full content.

## Phase-1 integrity validation

```bash
python3 scripts/validate_phase1.py --require-private
python3 -m unittest discover -s tests -p 'test_phase1_contract.py'
```

These checks are offline and read-only. A checkout lacking private fixtures can run the validator without `--require-private`; it explicitly reports the missing private files. That portable-only result does not establish that the 16-message dataset is locally available.

## Later evaluation procedure

**Phase 2 was explicitly accepted October 30, 2026.** No further source/link review is pending. The [approved Phase-3 testing procedure](../docs/phase3-testing.md) expands the steps below into a small pilot, a full fixed-input comparison, and separate editorial/operational tests. [Local infrastructure/selection tests](../docs/local-model-testing.md) selected Qwen3.5 9B Q4_K_M on Vulkan. The accepted source package is now frozen, cloud access works and the editorial pilot compares that local candidate with Luna API and an included Sol reference. [Execution details](../docs/phase3.md) document retained preliminary results, revised tokenizer/prompt handling, bounded spending and pending human review. No production engine is accepted yet.

1. Freeze this manifest and the raw input checksums. Give each candidate runtime the same selection and editorial policy.
2. In phase 2, test generic extraction and link resolution against originals. For Medium, test author-feed headline matching, content:encoded output, snippet fallback, and title-only outcomes; no login is required. Preserve actual fetch outcomes separately from source annotations, including the client used and hashed primary attempts for `curl_cffi` fallbacks. Generate one source/link review document per fixture (16 total) plus an index, showing title/author text, source context, original/resolved destinations, retrieved metadata/content evidence, access failures, duplicates, and exclusions. Include the complete link inventory so missed/misclassified items can be spotted.
3. Let the user inspect these documents and clickable destinations, record corrections separately, and address those corrections before starting the cloud/local summary comparison. Freeze the reviewed article snapshots with hashes and timestamps. For a fair summarization comparison, use identical captured article text/access scope for both backends. Evaluate live retrieval/tool use separately so site outages or different sessions do not masquerade as model-quality differences. The phase-2 package establishes source/link accuracy; it is not a generated-summary benchmark or the daily briefing.
4. Record engine/provider/exact model, local hardware where relevant, prompt/policy/schema versions, input hashes, start/finish times, elapsed time, token usage and measured cost where available. Local-only runs must not fall back to cloud services.
5. Have each backend produce the schema-conforming library records and a coverage/run report. No model is assumed to pass yet.
6. Review summaries against the actual captured source material. Score the rubric below, record corrections with evidence, and compare the resulting briefing at the same narration budget.
7. Track repeated-run stability, failed tasks, actual resource use, and the time a human needs to repair the output. Choose the default from useful output and maintenance burden, not extraction count alone.

## Acceptance gates

Structural gates are strict:

- All 16 messages inventoried, two per sender, with correct TLDR edition identities.
- All 59 annotated editorial groups accounted for after alias/canonical deduplication. Every unique article has a read attempt or an explicit pending task in an unfinished run. A finished reading run cannot silently omit tasks or leave them pending.
- Every attempted article records actual access depth/outcome. Summarize every successful retrieval; retain and explain blocked/failed items. Full-text access percentage is measured, not falsely set to 100% or used to excuse unattempted items.
- Zero invented full-text reads, fabricated authors, unsupported completion states, or control/referral links presented as editorial stories.
- Correct source/author separation and provisional-title handling in the Medium checks. Complete author accuracy is reviewed against pages where available.
- A standalone LangChain event candidate, separate from articles, with email-only schedule, recording-to-registrants status, and **October 29, 06:00–07:00 EDT** display. No inferred registration/calendar write.
- TDS on-demand items stay distinguishable from live events. Repeated AlphaSignal invitations consolidate without losing discovery provenance.
- Duplicate news coverage groups into topics while preserving different articles/arguments. Important claims remain attributed and supported.
- Reruns preserve stable IDs, personal notes, saved states, and explicit failure tasks.

Editorial rubric (human review, each dimension 0–4):

| Dimension | 0 | 2 | 4 |
| --- | --- | --- | --- |
| Grounding | Invented/contradicted claims | Mostly accurate, some unsupported detail | Claims and limitations accurately supported and attributed |
| Substance | Headline restatement/placeholder | Useful outline, important detail missing | Concrete method/findings/evidence, enough context to be useful |
| Practical value | No reader value | Broad implications | Specific applications and constraints relevant to the reader |
| Classification/selection | Misleading categories/noisy digest | Mostly useful with avoidable clutter | Clear categories, useful commercial items labeled, thoughtful selection |
| Readability/listening | Fragmented or misleading | Understandable but repetitive | Coherent, concise, explained terms and natural spoken flow |

Initial acceptance target: no grounding-zero result; each reviewed summary scores at least 3 for grounding and substance; the reviewed output averages at least 3 in every dimension. A useful technique should preserve its limits (e.g. lower memory usage is not necessarily faster processing). A structural gate failure blocks acceptance regardless of average scores.

The 16-email set is a seed evaluation, not sufficient evidence of generalization. Before scheduled deployment, expand with older layouts, MIME variants, missing bodies, deleted/compacted mail, duplicate deliveries, broken redirects, member-only access failures, contradictory event times, and a quiet day. Add manually reviewed cases as real failures are discovered.

## Status

Phase-1 inputs, annotations, schemas, and offline integrity checks are complete. **Phase 2 is complete and explicitly accepted October 30, 2026**, including the source/link corrections, Medium RSS results, and recorded access limitations. The AI Report now has an agreed email-first, selective-link editorial policy; its existing captures are retained. Historical generated reports/notes retain their earlier review labels. Medium uses author RSS feeds: encoded bodies are full_text under the user policy, snippets are excerpts, and missing/unavailable bodies return only the title. The earlier browser block is historical, not an RSS acceptance gate; other source/trackers' failures are retained explicitly. Captured article text is not assumed complete solely from extraction heuristics. The benchmark is frozen and the three-model pilot, Luna full-library/stability runs, blind editorial choices, separate live holdout and persistence checks are recorded in [Phase-3 results](../docs/phase3-results.md). User feedback approved pilot usability qualitatively; numerical human scores remain unassigned. Audio quality, production CLI/scheduler behavior and optional historical-data import remain later work. The defective legacy code is retired and is not a maintained fallback or acceptance oracle.

Phase 3 was explicitly accepted and Luna selected October 31, 2026. [Phase 4](../docs/phase4.md) is implemented with 148 passing offline tests, separate production storage and preserved accepted source evidence. Historical rubric fields remain unassigned rather than retroactively fabricated.

# Source-workflow cutover verification — November 10, 2026

The source-only workflow is active. The local browser service is stopped/disabled, the old event timer is disabled, and the daily timer is enabled for **November 11 at 10:30 EST**, then 10:30 America/New_York daily. Today's existing supersession marker still returns `already_attempted_today`.

The first production source pack was built offline from the six-email saved November 10 selection, plus the current existing BBG article. No model, editor or TTS calls were made. Earlier experimental revisions remain immutable; the current pointer from `briefing today --latest` identifies the completed pack.

Verified results:

- All **133 original destination records** have access outcomes: 75 full-text captures, 38 excerpts, 10 title-only, 4 unavailable and 6 failed fetches. These labels describe captured material, not guarantees about original website completeness.
- **138 current source versions** are accounted for across main text, exact duplicate references and optional event material. The main text contains **127 source documents**, including three dated background suggestions. Every included nonempty body was checked against its original catalog text, allowing only rebased local image paths.
- **13 exact repeated captures** appear once; source identities and appearances remain in the catalog. Similar topics and distinct email commentary are preserved.
- The current pack is approximately **136,000 words**, without an intermediate summary. It includes an upload checklist and Notebook discussion instructions.
- Four successfully rendered PDF companions preserve **42 local images** and original captions, with one image per page. A rendered page was visually inspected. Original BBG index hash remains unchanged.
- The catalog contains **1,263 documents / 1,539 immutable versions**, including **449 BBG entries**. All text, evidence and asset hashes verify.
- The full suite passed **339 tests**. The 11 source-workflow tests were also rerun after adding reconstruction from source-only saved captures. Tests exercise no-model/no-audio routing, read-only BBG import, references, stale exchange rejection, exact wording, immutable versions, note retention, atomic failure, duplicate handling, background dates, lossless splitting and offline recovery.

Limits: this offline build does not retry its six existing failed fetches. One new BBG reference URL is preserved but has not been fetched in this offline build; normal daily processing attempts new BBG references. Remote article diagrams absent from existing captures are not represented as image content. Some event invitations remain embedded in original email text; optional `events.md` contains mechanically identified event-page material.

Machine-readable local audit: `evaluation/private/source-workflow-2026-11-10/verification.json`. Operations and recovery: [source-workflow.md](source-workflow.md). Separate BBG work: [BBG-AGENT-PROMPT.md](BBG-AGENT-PROMPT.md). Hosting and Logseq remain deferred.

## BBG exchange follow-up

The completed BBG export was verified later on November 10. All 449 text/image records pass their hashes; the exchange matches the existing search-index generation and supplies 642 references for 172 articles. The source library now consumes that metadata. All 449 article bodies and prior local source IDs remain unchanged. The catalog now contains 1,711 versions across the same 1,263 documents, reflecting the 172 reference metadata updates.

The importer was corrected to retain a known BBG source identity when the exchange supplies a previously unavailable Message-ID. Four unpublished duplicate copies created during initial integration verification were reverted after confirming that their content/reference metadata was retained on the original identities, that none had personal notes or published uses, and after saving a private rollback record. The source-workflow regression suite passes 12 tests, including this identity-enrichment case. Full catalog integrity verifies.

At the user's request, **today's source-pack directory and files were not refreshed or changed**. New reference metadata is ready for future runs. No external references, model calls or audio were requested by this verification. Audit: `evaluation/private/source-workflow-2026-11-10/bbg-exchange-verification.json`.

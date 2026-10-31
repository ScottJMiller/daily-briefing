# Proposed Phase 3 testing procedure

Status: **Phase 3 complete and accepted by the user October 31, 2026; Luna selected. See [results](phase3-results.md) and [Phase 4](phase4.md)**. Phase 2 was explicitly accepted October 30, 2026. Its reviewed content and access limitations are the reference evidence; no further extraction is needed to accept it. The AI Report's [email-first, selective-link policy](editorial-policy.md#the-ai-report-email-first-selective-links) is agreed. [Local tests](local-model-testing.md) select Qwen3.5 9B Q4_K_M on Vulkan with thinking off and 16K context. The user explicitly approved the rest of [model-selection.md](model-selection.md) once the local model was chosen; no further confirmation of that plan is needed. [Execution details and the pilot checkpoint](phase3.md) record the implementation, retained preliminary results and revised prompt/context handling. The user approved pilot usability qualitatively and prioritized time/money. Luna completed the full comparison; human numerical rubric scores and full-run human review remain unassigned.

The comparison should answer three questions separately: can each model write useful grounded summaries, can the agent choose and follow the right material, and can the implementation preserve correct library state? A model should not win because it happened to receive a more complete article or a different day's website response.

## 1. Freeze the reference and prepare candidates

- Create a versioned, local comparison bundle containing the 16 original email references, reviewed inventory, accepted source text, actual access scopes, event/paper evidence, and policy/schema versions. Record input hashes and timestamps. Preserve the Phase-2 originals; later corrections create a new baseline version.
- Keep reference annotations, review notes, expected classifications, and scoring guidance separate from model inputs. Use them to evaluate outputs, not as answers supplied to the agent. Build identical sanitized input packets for both candidates containing only the required source text and evidence identifiers, without account data, browser sessions, personal notes, or personalized tracking tokens. Map opaque evidence IDs back to private originals locally.
- For The AI Report, prepare routine-news items from email coverage only, and a smaller set of technical/paper/verification items with the selected supporting captures. Give both candidates exactly the same packet for each summary test. Extra Phase-2 captures remain available as reference evidence, not automatic additions to the routine-news prompt.
- Local hardware/backend fit is demonstrated and [the local profile](../config/local-model.json) is selected. Following the user's $5/month incremental budget and existing ChatGPT Plus/Google AI Pro subscriptions, the cloud candidates are GPT-6 Luna API for recurring processing and a small GPT-6.1 Sol quality reference through included signed-in Codex allowance. Both routes now respond successfully in the pilot. Sol's paid API route is outside the recurring budget; the reference can be skipped if included access becomes unavailable. Spare recurring subscription allowance remains unverified. Record exact model/build/settings and prompt versions; do not buy hardware to begin the comparison.
- Use the same instructions, schema, item boundaries, evidence, and requested output budget. Split long inputs into the same bounded batches for both engines. Report context failures explicitly instead of silently truncating the local input. Keep local inference offline during this fixed-content test; no cloud fallback.

Deliverable: an auditable baseline manifest and run configuration, with no new live retrieval needed for this part of the comparison.

## 2. Small pilot: approximately 12–16 items per candidate

Select the pilot before inspecting model outputs. Cover all eight senders and the following behaviors; one item can cover multiple behaviors:

| Case | What to check |
| --- | --- |
| Ordinary news and duplicate coverage | Attribution, useful detail, one topic without losing distinct reporting |
| How-to, embedded technique, repository/model card | Concrete method, prerequisites and limitations; no headline-only filler |
| Medium encoded body, snippet, and title-only result | Summary stays within the supplied RSS scope; title-only items get no invented article summary |
| AI Report routine news and selected technical link | Email-only claims remain attributed; linked material adds useful substance |
| Reuters/WSJ or another paywall | Use email coverage only; no claim of reading the blocked article |
| arXiv paper | Preserve the abstract and PDF link; do not claim to have read the PDF |
| Live invitation and on-demand replay | Correct original/local dates, event mode, sponsorship, and recording limitations |
| Short post/video description and a failed read | Respect actual format/scope; retain failures without fabricating content |

Each candidate produces structured records plus a readable per-item review sheet: takeaway, findings/method, practical value, limitations, category, scope, and clickable evidence. Include brief non-summary records for title-only/failed items. Do not require a minimum summary length when the evidence is too thin.

Present pairs as A/B with model names hidden and order varied. Two candidates produce roughly 24–32 outputs initially; the recommended three-candidate pilot produces 36–48, compared in pairs against the quality reference. Mark unsupported or missing information and score the five rubric dimensions. Keep an unrevised first-run result. If the instructions need improvement, version them and rerun every affected candidate on the same inputs; record the changes rather than silently replacing an unfavorable result.

This checkpoint settles whether the summaries are useful, detailed enough, and pleasant to read before expanding the evaluation. It also identifies whether a local candidate is practical on the available machine. If neither passes, revise or replace candidates and repeat the pilot.

## 3. Full comparison on the accepted 16 emails

Run the passing candidates over the whole baseline using the source policies. Account for all 224 reviewed items and all 59 exhaustive editorial groups; the 274 captured URLs include aliases/supporting pages and are not 274 independent summaries. Retain excluded items and access outcomes in coverage accounting. Summarize eligible, readable content into the library even when it will not appear in the briefing.

Produce per-email summary documents plus an index, a complete coverage/error report, and a paired score sheet. For a manageable scored review, preselect approximately 24 items across senders, categories, and access scopes; inspect every automatically flagged grounding/coverage error and all paper/event outputs too. Keep all outputs available for broader inspection and report the actual reviewed count. Human sampling does not establish that every other summary is accurate.

Generate one experimental briefing from the October 28 subset at the same requested word budget, initially 1,800–2,500 words without padding. Treat it as an archived October 28 edition: do not present the October 20/27 recommendations as fresh October 28 news or suggest a past event is upcoming today. This tests selection, repetition, transitions, and listening-friendly prose. The production briefing CLI and audio integration remain Phases 4–5.

Record quality scores, omissions, repairs and human review minutes, elapsed time, failures/retries, output lengths, token usage/cost when measurable, and local peak memory/VRAM when available. Mark unavailable measurements explicitly; do not equate provider subscription cost or local electricity estimates with measured per-run cost.

Repeat the pilot twice more for finalists, for three runs total per finalist, with unchanged inputs and settings. Compare factual errors, omissions, and selection stability; identical wording is not required. Preserve all runs and report their variation.

## 4. Test editorial and link decisions separately

Provide original email bodies and link inventories without the corrected Phase-2 item inventory, expected answers, or review notes. Compare what the agents identify, classify, deduplicate, omit, and choose to read against the accepted annotations. Use the same cached retrieval responses initially, so differing network conditions do not affect this test.

Require explicit accounting for every KDnuggets/TDS/Medium editorial link. For The AI Report, evaluate whether a selected link adds needed evidence or practical detail, and whether routine stories remain useful from the email alone. Record unnecessary reads and missed valuable reads as well as successful summaries. Reusing another newsletter's confirmed capture should avoid a second fetch.

Then test a small, newly selected set of emails that was not used to tune the prompt. Capture and review reference outcomes separately. Exercise live transport/tool use with the same tools and limits, recording changes, outages, and new access restrictions independently of model quality. Both candidates keep the shared requests/curl_cffi fallback, Medium RSS, paywall, and arXiv rules. Do not refresh the frozen summary baseline in place.

The original 16 emails are development/regression fixtures, not an independent test of generalization. Broader layout, MIME, compaction, quiet-day, and failure cases remain required before scheduled deployment in Phase 6.

## 5. Test persistence and recovery during Phase 3 implementation

Verify schema/evidence validation before completion; stable identities and topic links on rerun; no duplicate article summaries for aliases; preservation of saves and personal notes; bounded retries; partial runs; and interruption/resume without losing work or falsely marking unread sources complete. Exercise a real interrupted transaction/checkpoint and an invalid model response. The evaluation implements real isolated SQLite stores and a bounded runner; the production collection/library CLI remains Phase 4.

## 6. Acceptance and default selection

Use the existing [evaluation rubric and gates](../evaluation/README.md#acceptance-gates):

- **Grounding, substance, practical value, classification/selection, readability/listening**, each scored 0–4.
- Each reviewed summary needs at least **3 for grounding and substance**, with an average of at least **3 in every dimension** across reviewed outputs. Title-only/failed records are checked for honest accounting rather than scored as article summaries.
- Structural failures block acceptance regardless of averages: missing required items, materially unsupported claims, invented authors/full-text reads, wrong evidence, misleading event times, or lost personal state. Correct scope matters even when a summary sounds convincing.
- Compare useful output, human repair time, runtime/resource use, privacy, and cost together. Local has no automatic preference: a sufficiently good, inexpensive cloud model may be the most useful default. Still test the local candidate as requested. If no candidate passes, do not declare a winner or schedule production runs. Keep the choice explicit, with no silent cloud fallback.

The result is a comparison report, retained reviewable outputs, and a recommendation for the default engine. The final CLI, audio, calendar export, scheduling, and version-2 knowledge graph remain in their agreed later phases. The user's incremental cloud ceiling is **$5/month**; the **$1 API pilot allowance counts toward that ceiling**. Verify access and enforce bounded spending before requests, without paid fallback when included quota is exhausted. Record exact pilot items, model digests/settings and any runtime ceiling before the first run. The user has not chosen a firm runtime cutoff, so the current configuration records null and reports measured runtime.

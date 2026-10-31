# Phase 3 results and model recommendation

**Accepted October 31, 2026: GPT-6 Luna is the chosen model; the user explicitly completed Phase 3 and authorized Phase 4.** The user found the pilot summaries usable and asked to prioritize time and money. Luna is substantially faster than the tested local model and projects to **$2.12/month**, within the $5 incremental ceiling. Qwen3.5 9B remains an explicit local option for further development, not an automatic fallback. Sol was useful as a subscription-backed quality reference; recurring spare subscription capacity was not established.

Evaluation ran October 30–31 UTC, still October 30 in New York. The fixed comparison used the accepted Phase-2 source package. No accepted email, capture or correction was refreshed. Separate held-out emails and live reads have their own directory and hashes.

## Pilot comparison

Same 16 items, evidence, prompt and schema; Qwen3.5 9B Q4_K_M/Vulkan, Luna low reasoning, Sol low reasoning through signed-in Codex.

| Candidate | First-pass valid | After bounded retries | Measured model-call time, including retries | Additional API estimate |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5 9B local | 12/16 | 12/16 | 30m 37s | No API charge; electricity unmeasured |
| GPT-6 Luna | 15/16 | 16/16 | 94s | $0.00982 |
| GPT-6.1 Sol reference | 16/16 | 16/16 | 144s | Existing Codex allowance; allocation cost unmeasured |

Times sum actual inference/CLI calls, not the hours spent waiting for user feedback. Sol's CLI input includes route overhead and is not directly comparable to API input tokens. All preliminary `v1` outputs are retained separately; the table uses the revised tokenizer/prompt `v2` comparison.

The local failures persisted after one retry each: three used `access_only` instead of an article record for a video description, paper abstract and Medium excerpt; the title-only case also supplied extra content/invalid evidence. These are mostly protocol failures rather than invented article bodies. The paper response nevertheless omitted the useful dataset/results, and source checking found an unsupported “future US releases” detail in the local Chinese export-control takeaway. The source concerns future open-weight releases. The combination of repairs, omissions and latency makes local unattractive at Luna's measured cost; this does not establish that every local summary is poor or that the model cannot improve with a different harness.

Luna's one pilot failure cited a newsletter anchor rather than the opaque evidence ID. A retry passed. Sol had no pilot validation failures. The user approved usability qualitatively; no numerical human scores, exact inspected count or review minutes were supplied, and none have been inferred.

## Full library and validation correction

Luna processed **223 included items across all 16 emails**; the remaining reviewed item is an explicit omission, so all **224 inventory items** have coverage. There were **231 calls**, including eight bounded retries, totaling **19m 24s of model-call time**, **634,552 input tokens**, **103,316 billed output tokens** and **$0.130977** at the conservative rate used by the ledger.

The original validator rejected eight first-pass outputs. Four citation failures passed a retry. Four excerpt responses correctly declined to make substantive claims but left category null. Rejecting those was overly strict: a subheading or login gate does not justify inventing a category. The validator now permits an unclassified **excerpt article** only when there are no findings/practical claims and an explicit limitation is present. Article identity/type, scope, citation membership, title-only restrictions and event rules remain required. The identical correction was applied to every current candidate's saved responses. It accepted those four unchanged Luna answers without another model call; it did not resolve the local failures. Raw answers and the pre-correction summary are preserved in `validator-v2-revalidation.json` and `summary-before-validator-v2.json`.

Canonical persistence produces **200 distinct articles, 10 events, 16 inferred topics and 39 topic relationships**. The original 211 article and 12 event item records remain in the preview/depth artifacts. Distinct reporting stays separate; confirmed aliases share identity. The four Genie-announcement source contributions resolve to two articles within one topic. Repeated AlphaSignal Google Cloud invitations resolve to one event with both messages.

The common library adapter adds already captured organizer metadata with provenance. It supplies missing confirmed times and preserves raw newsletter-only model notes separately. A current on-demand landing page cannot replace the original LangChain live invitation: October 29, **06:00–07:00 EDT**, with the email's recording-to-registrants promise. The distinct held-out November 5 invitation is **13:00–14:00 EST**. No calendar or registration write occurred.

All four paper records retain the complete supplied abstract and PDF URL. PDFs are linked, not claimed read. The archived briefing includes the complete abstract/PDF reference for its cited paper in a non-narrated appendix.

## Quality, editorial decisions and independent checks

A deterministic source-only sample selected 24 records, with every paper/event added, yielding **37 distinct source checks**. Codex compared notes with targeted verbatim passages and inspected attribution, important numbers, scope and event information. No material unsupported claim was found in those checked Luna passages. This was an agent review of relevant passages, not a complete reread of every long source or a human numerical rubric. It does not certify all 223 records. Forty notes exceeded 250 words; these are retained style flags, while the selective briefing has its own word budget.

The blind editorial test received original email bodies/link inventories, without corrected inventories or expected answers. It accounted for **59/59 exhaustive KDnuggets/TDS/Medium groups** and selected a read for each. Two real anchor-accounting errors required one source-only repair: a duplicate anchor in Superhuman and a missing forward link in AlphaSignal. A separate validator bug confused Medium's post-shaped Careers/Privacy/Terms footer URLs with mandatory articles; fixing the footer guard required no extraction. Initial answers and unnecessary diagnostic repair calls remain preserved and billed in the evaluation ledger.

Offline execution of the chosen reads used the accepted captures: **142 intents, 126 unique cached results, 3 reused results and 13 uncached intents**. Uncached selections remain explicit; they were not silently fetched. Some selected commercial resources were outside the accepted inventory, so the editorial test is not a claim of perfect precision. In particular, AI Report selected six and seven links in its two samples; it preserved email-first routine coverage, but the cost/value of extra technical selections remains worth monitoring in Phase 4.

Both additional Luna summary pilots passed **16/16** with no retries, taking **79s each** and costing **$0.00939 / $0.00933**. Scope and category were identical across all three pilots; event mode/instants were stable. Source checks on the paper, export-control draft and code-review cost/quality tradeoff preserved their central quantities and limitations. Wording varied. Separate link-choice repeats exposed a real limitation. Medium and KDnuggets selected the same 15 links in all three runs. The Code selected 9/9/13; one inventory still duplicated an anchor after its allowed repair and remains a failed result. AI Report selected 6/14/15 links with the initial instruction, which was too broad for the agreed selective policy. All raw outputs remain available; no invalid inventory was accepted into the library.

A versioned **AI Report v3** instruction was then tested on both affected development emails, three times each, without fetching sources or supplying expected answers. It makes routine release/pricing/business coverage email-only and asks for concrete practical or security reasons for reads. Selections narrowed to **3/4/3** and **5/3/5**, all structurally valid. The core security disclosures and practical tutorial/cost study recur, but optional choices still vary; some release/workforce-data reads remain broader than necessary. This is an improvement, not a claim of perfect policy compliance or independent validation. Phase 4 must preserve rejected/pending inventories, enforce safe tool/accounting boundaries and expose optional reading choices for inspection. The cost projection conservatively uses the earlier measured choices, not assumed savings from v3.

Three newly selected messages exercised the shared live reader separately: KDnuggets webinar, Medium, and The Code. Medium returned **2 encoded bodies, 8 snippets and 5 title-only records**; The Code returned **6 full-text captures and one title-only video**. These are capture classifications, not independent publisher-completeness guarantees. All observed transports were `requests`; the existing `curl_cffi` fallback remained available. Five representative summaries passed validation and agent source checks, including the November 5 event date, a Medium snippet and title-only result. This small holdout is not evidence of scheduled-production reliability.

## Costs and limits

The measured reading calls, weighted by the observed 28-day delivery counts, project to:

| Component | Estimated 30-day cost |
| --- | ---: |
| Reading/library notes, including observed retries | $1.52 |
| Newsletter inventory/link decisions | $0.27 |
| Topic grouping and briefing synthesis allowance | $0.33 |
| **Total** | **$2.12** |

Synthesis conservatively charges the full 16-email topic-call cost and the October 28 briefing-call cost every day. The full reading set cost 13.1 cents, topic grouping 0.28 cents, and the 2,228-word briefing 0.81 cents. This replaces the original character-based workload proxy with provider-measured tokens, while retaining uncertainty from just two selected fixtures per sender, article availability and daily variability. It excludes taxes, audio, separately requested deep dives, and other applications' API use. The original heavy planning case is still useful as a stress scenario; no estimate guarantees a bill below $5.

The ledger reserves maximum cost before calls and bounds retries/output. It enforces **$1 total Phase-3 evaluation spending within $5 per UTC calendar month** for this project. Paid Sol fallback, hosted search, subscription upgrades and credit top-ups are disabled. Actual evaluation spending, including preliminary experiments, retries and stability checks, is in the private results/budget files; provider billing is authoritative. Electricity and human repair time were not measured.

## Review artifacts and next phase

- [Consolidated event review](../evaluation/private/phase3/runs/2026-10-31T031256-967604+0000-luna-full/events.md)
- [Full per-email summary index](../evaluation/private/phase3/runs/2026-10-31T031256-967604+0000-luna-full/index.md)
- [Archived October 28 briefing](../evaluation/private/phase3/runs/2026-10-31T031256-967604+0000-luna-full/experimental-briefing/briefing.md) and [narration text](../evaluation/private/phase3/runs/2026-10-31T031256-967604+0000-luna-full/experimental-briefing/narration.txt)
- [Measured results and monthly projection](../evaluation/private/phase3/results.json)
- [Blind pilot review](../evaluation/private/phase3/pilot-review/index.md)
- [Source review scope/findings](../evaluation/private/phase3/runs/2026-10-31T031256-967604+0000-luna-full/source-audit-review.json)
- [Editorial/cached execution](../evaluation/private/phase3/editorial-v2/cached-execution.json), [selection stability](../evaluation/private/phase3/editorial-stability.json), [AI Report v3 trials](../evaluation/private/phase3/ai-report-selection-v3/report.json), [separate live holdout](../evaluation/private/phase3/holdout-v1/report.json)

Phase 3's implementation and measured evaluation are available for review, and Luna is the recommended default for Phase 4. The numerical human rubric and full-run human review remain unscored; the explicit pilot usability approval authorizes expansion, not a claim that every full-library record has human approval. Nothing has been scheduled or deployed. Phase 4 builds the production library/briefing CLI, collection checkpoints and 10:30 AM straggler policy; Phase 5 adds audio; Phase 6 exercises operational failures and scheduling. Knowledge-graph/Obsidian work remains version 2, prepared by stable IDs, typed inferred topic links, provenance and preserved personal state.

Verification: **123 offline tests passed**, along with the private Phase-1 validator, Phase-2 source/capture integrity and all 59 groups, and the frozen Phase-3 baseline verification. These validate mechanics and input integrity, not every model claim.

The subsequent explicit user acceptance is recorded separately in `evaluation/private/phase3/user-acceptance.json`. It completes the phase without retroactively inventing individual rubric scores or changing the preserved test outcomes. See [Phase 4](phase4.md) for the implemented CLI.

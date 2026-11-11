# November 6 briefing and narration investigation

The initial investigation made no processing retry, model call, speech generation
or historical artifact edit. The implementation and separate text-only trial are
recorded below. Times are America/New_York.

## What happened

| Stage | Outcome |
| --- | --- |
| Scheduled run, 10:30–10:59 AM | Partial; 8 of 9 emails completed. No edition published by this run. |
| Assembly attempt 1 | Rejected by the new editorial check for “figures are reported, not independently validated.” |
| Assembly attempt 2 | Rejected because source UUIDs appeared in prose, often as parenthesized citations. |
| Browser rebuild, 11:06–11:08 AM | Published November 6 revision 1 and completed its audio. Edition remains partial because one email is unfinished. |

The published edition uses `briefing-v7-editorial`; this is not an old-prompt or
stale-audio issue. Its saved synthesis source matches `narration.txt`. Audio is
338.56 seconds (5:39), using en-GB Algenib.

Evidence:

- Scheduled run: `data/briefing/runs/267eda47-7ea7-4c6c-b6d2-18bda0bc5f06/report.json`.
- Browser rebuild: `data/briefing/web-jobs/bf0747bb-91f3-4baf-a1cb-55ff880bc920/job.json`.
- Published edition: `exports/2026-11-06/revision-1/`.
- Original composition attempts: `data/briefing/calls/briefing/b319ee8712d97890a12815993c818ff1a4dee9551d47ffae112569b501c0b941/`.
- Accepted rebuild: `data/briefing/calls/briefing/ce78899d5681a083716cb9aa59dc835a98505c45ffa5dcaf9c13dd1c3521c9b8/`.

## Unfinished email: inventory bookkeeping

The pending message is TLDR AI, ID `a7fbb7fd-af08-5cab-a707-9b029d262998`.
Both attempts assigned its sponsored Virtru November 17 invitation a read goal of
`event_details`, but selected no link to read. The assignments explicitly kept the
invitation and registration CTA as unread event links. Inventory validation requires
`read_goal: none` when no read is selected, and rejected the entire email.

There are currently zero article discoveries associated with that email. This is
an inconsistent model inventory, not an HTTP retrieval or paywall failure. The
assembly-only rebuild intentionally reused saved reading and therefore did not
repair the inventory failure. Similar event/read-goal bookkeeping also occurred in
another inventory attempt earlier in the run.

## Why the disclaimer check failed to deliver the intended style

The accepted November 6 script produces zero findings from the current checker,
but contains semantic equivalents of the rejected November 4/5 commentary:

| Published wording | Editorial treatment |
| --- | --- |
| “The reports provide no benchmark methodology” | Omit the generic evidence inventory. |
| “not as a settled forecast of stalled construction” | Omit the closing warning; retain the earlier, specific uncertainty about causes. |
| “Treat the result as a signal … not a precise forecast” | Omit the closing instruction; retain METR's estimate, interval and causal uncertainty. |
| “these are proposed projects, not demonstrated mitigations” | Introduce the projects as proposals, without repeating the qualification. |
| “it does not specify criteria for safely automating…” | Omit source-deficiency commentary; describe the useful roadmap. |
| “the latency and quality comparisons are author-reported” | Omit the repeated attribution; the paragraph already says the author reports the results. |

Concrete conditions still belong in speech: the OpenSSH configuration requirements,
CI test-state leakage, restricted access, and genuine uncertainty about METR's causal
attribution. The absence of an event start time affects attendance and can be stated
briefly. Eliminating every qualification would change the substance.

Three mechanisms contribute:

1. The check recognizes a finite set of phrases. Different wording with the same
   meaning passes. The prior offline tests established recognition of reviewed
   wording and bounded retry/cache behavior, not general editorial quality.
2. Source takeaways and limitations already contain the unwanted commentary. For
   example, the agent-security takeaway says “suggested builds, not validated
   solutions,” and the Phonon takeaway adds “not independently verified benchmarks.”
   The underlying reading prompt requests 1–2 limitations for substantive summaries,
   encouraging a limitation even when the source is simply a tutorial or proposal.
3. `Luna.call` retries with the original source payload plus a validation error; it
   does not supply the rejected draft. This is fresh composition rather than a
   focused edit. The second scheduled draft added UUID citations throughout its
   prose. The instruction to preserve source IDs does not establish why the model
   did this, but should explicitly confine IDs to unchanged metadata.

The original drafts were 730 and 1,048 words; the accepted rebuild was 689 words.
All received the same 75 articles. This illustrates that retry composition can
change coverage, rather than merely remove the offending sentence; it does not
prove that the editorial check caused a particular omission.

## Additional reliability findings

- Comparing the original and rebuild composition payloads reveals exactly 71
  changed fields, all `coverage_history.decisions[*].generation.created_at`.
  Instructions, output limits and substantive evidence were otherwise identical.
  Fresh provenance timestamps therefore invalidate the composition cache and change
  the request identity despite unchanged evidence.
- The browser rebuild reports `succeeded` because the build command exits zero after
  publication, even when the edition is partial. The scheduled service separately
  retains its failed result from 10:59 AM. These statuses describe different
  operations, but can suggest contradictory overall outcomes.

## Recommended corrections

1. Give inventory repair the exact offending item and the two valid alternatives:
   keep an email-only invitation with `read_goal: none`, or select a permissible
   detail link. Preserve controls/registration protections and exhaustive article
   requirements. Retry the unfinished email separately from assembly.
2. Make source limitations optional when no genuine limitation exists; preserve
   evidence/access scope in the library without inventing a closing warning.
3. Implement actual editorial revision of the selected draft, with paragraph IDs and
   immutable source metadata. Supply the draft and enough evidence to preserve its
   facts. Require concrete reasons for retaining qualifications, rather than relying
   on a growing phrase blacklist. Keep calls and total spending bounded.
4. Separate prose-format repair from editorial revision. Keep citation metadata out
   of speech, and avoid regenerating every paragraph to repair one defect.
5. Retain history-generation provenance in saved records but omit volatile provenance
   timestamps from the model-facing semantic context/cache identity.
6. Show “published, partial reading” separately from complete success, while keeping
   the original failed run visible as history.

Regression coverage should include the actual November 6 rejected and accepted
draft patterns, paraphrases of generic caveats, and contrasting material constraints.
Any live model trial should be explicitly distinguished from offline/mocked tests.

## Implemented and verified

The six corrections above are implemented. The new policy is
`briefing-v8-semantic-editor`; see [the narration contract](narration.md) and
[Activity recovery instructions](browser-interface.md). It adds a separate model
edit to a nonempty new briefing, with independent caching and bounded repair.
Every paragraph is reviewed, with exact excerpts and concrete reasons recorded
for retained qualifications. Structure and source metadata stay under application
control. Numeric-token validation is an additional guard, not proof of complete
semantic preservation.

Known UUID-only trailing citations are repaired locally when each ID already exists
in that paragraph's metadata. Other prose defects still require validation/repair.
Inventory errors identify the item and valid read-goal alternatives; reading-only
retry neither scans the mailbox nor assembles/publishes an edition or audio.
Live reading counters and partial publication are now distinguished from historical
failed attempts, and partially published editions can be rebuilt from saved reading.

Verification:

- The full offline suite passed: 289 tests. Subsequent targeted editorial and web
  checks cover the final review audit and recovery interface changes, including
  rejected-draft input, numerical preservation, immutable citations, timestamp-only
  cache reuse, reading-only retries and partial-build exit status.
- Desktop and mobile browser checks passed in both themes, with no JavaScript
  errors. Recovery confirmations were opened and cancelled; no production job was
  started by browser verification.
- A real Luna text-only editorial call on November 6's saved accepted draft changed
  **6 of 11 paragraphs**, costing **$0.004282875** within a separate five-cent ceiling
  and the existing shared monthly budget. It removed all six identified boilerplate
  passages. It retained OpenSSH configuration conditions, CI state-leak safeguards,
  METR's confidence interval/causal uncertainty and the missing event start time.
  Source metadata and numerical tokens were unchanged; the before/after prose was
  also reviewed manually.

Private trial evidence is in
`evaluation/private/editorial-review-2026-11-06/comparison.md`, with its audit,
accepted draft and usage report beside it. This is a diagnostic comparison, not
a published revision. November 6 revision 1 and its audio remain untouched; the
unfinished TLDR AI email has not been retried as part of implementation verification.

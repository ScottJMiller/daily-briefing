# Narration style

The November 3 `narration-tweaked.txt` review sets the style for future editions.
The November 4/5 review further tightens attribution, qualifications and generic
test/verify advice. Historical narration and recordings are not rewritten by these rules.

## Editorial instructions

Use direct, concise prose for listening. Attribute claims economically: “OpenAI
claims,” “AlphaSignal reports,” or “the author argues” is usually enough. Do not
follow this with another sentence saying that the claim is not independently
verified, that the figures are vendor claims, or that the listener must verify
everything. Remove throat-clearing and repeated qualifications. Omit highly dubious
or insufficiently supported claims during selection rather than narrate them with
a warning. A quiet day may have no selected sections.

The editorial contract is: **State the development, attribute it once, and explain
what is useful. Include a qualification only when removing it would materially
mislead the listener or change a decision.** End an item when its useful content
ends; it needs neither a closing caution nor an assignment. Distinct reports or
disagreements still need their own attribution.

Put scope and uncertainty inside the claim: “up to 44% faster on GB300,” “proposed
cuts,” “candidate patches,” or “in a 12-person study.” State a concrete condition
directly instead of adding a general reminder to be careful. Do not copy defensive
commentary from reading-note takeaways or limitations just because it is supplied.

Examples from the reviewed briefings:

| Replace | With |
| --- | --- |
| “OpenAI's reported 50% speed improvement is a claim, not a workflow benchmark.” | “OpenAI reports a 50% speed improvement.” |
| “Unblocked reports faster tasks… Those are vendor claims.” | Keep the attributed finding; omit the repeated qualification. |
| “The framework comparisons are architectural guidance, not measured rankings.” | Explain the useful architectural distinction, then stop. |
| “The article offers project ideas and measurement plans, not results.” | Describe the project and the measurements it teaches. |
| “The release drops Python 3.10 support. Check compatibility before upgrading.” | “The release drops Python 3.10 support.” |
| “Online format is not specified.” | Omit the unknown format, without inventing one. |

Practical advice should name a concrete action and purpose. Recording dataset/code/
seed identifiers for reproducibility, measuring throughput while implementing a
serving stack, or verifying a particular refusal/fallback behavior is useful. A
routine “test it on your own workload before relying on it” is not. Tutorials about
testing and benchmarking still retain their actual instructions and metrics.

Keep limitations that change a practical decision: experimental status, expiry
times, a meaningful methodological flaw, sample size, compatibility, data exposure,
permissions, or a security boundary. Do not turn an attributed claim into a fact.
The article library keeps detailed evidence/access limitations. These instructions
apply to the shared briefing prose; source notes are not edited or stripped by a
disclaimer-removal regular expression.

Events normally need one concise sentence each: what the session covers, its date
and New York time, and online/in-person status when known. Do not recite absent
recordings or registration bookkeeping. Keep a scheduling qualification when it
affects attendance, and never invent a live start or available replay.

## Drafting, format repair and semantic editing

`briefing-v8-semantic-editor` separates composition from editorial revision. The
writer selects the material and returns cited paragraphs. A separate Luna editor
then receives those exact paragraphs and their relevant source notes, even when
none of the known boilerplate phrases appears. It edits meaning, including new
paraphrases of redundant caveats, rather than relying on a phrase blacklist.

The editor returns text under fixed paragraph keys plus private review metadata:
exact excerpts of retained qualifications with a concrete decision effect, and
removed commentary with reasons. Python preserves section order, categories and
source IDs; the editor cannot change source metadata or select a new set of
articles. Numerical tokens must remain unchanged, and source IDs/URLs must stay out
of speech. Real constraints, attribution, uncertainty and useful measurement
instructions remain part of the editorial contract. The focused phrase check is
now a secondary regression guard after semantic editing.

`editorial-review.json` beside the exported briefing keeps that audit. Neither
reasons nor removed commentary are spoken. The normal run report records reviewed
and changed paragraph counts. Automated checks constrain structure and quantities;
semantic preservation and judgment still depend on the model and should be checked
with live examples rather than inferred from mocked tests alone.

Format repair is distinct from style editing. A trailing parenthesized UUID list
can be removed locally only when every UUID is already in that paragraph's source
metadata. Unknown IDs, URLs, inline identifiers and ordinary parenthetical prose
are not stripped. Raw provider responses and rejected results remain available.

When a validation attempt fails, the next bounded attempt receives the rejected
JSON itself, the localized error, and the original evidence. Repair data stays in
an untrusted `_repair` input field, not in higher-priority instructions. This
applies to inventory, composition and editorial repair. IDs remain metadata.

A nonempty new briefing normally needs one draft call and one editorial call.
Each stage uses the existing maximum-attempt count (currently two) and shared $12
monthly ledger; there is no unlimited revision loop. Accepted drafts and reviews
are cached independently. Unknown charge/outcome holds remain blocked. If bounded
attempts fail, reading work and rejected drafts are retained rather than silently
publishing them as accepted. Existing briefings/audio and user-edited narration
are not rewritten by a code update.

History generation provenance stays in saved records but is excluded from the
model-facing context, so regenerated timestamps alone do not invalidate the draft
or editorial cache. Source-note prompts now allow zero meaningful limitations;
existing library notes retain their original evidence/access annotations. A thin
excerpt that needs an explicit scope limitation still retains it.

`tests/test_editorial.py` includes November 4/5 examples, November 6 paraphrases that
escaped the phrase gate, contrasting material constraints, rejected-draft repair,
immutable citations, numerical preservation and cache stability. Explicit live,
text-only checks can be run with `scripts/check_editorial_revision.py --live`; they
save a comparison, never publish or synthesize, and enforce a maximum five-cent
additional ledger allowance within the existing monthly cap. The prompt/schema
approach follows [official OpenAI Structured Outputs guidance](https://developers.openai.com/api/docs/guides/structured-outputs).

## Spoken structure

The renderer adds the configured `narration_greeting` (currently “Good afternoon,
Scott.”) and a short pause. Every section has a clear, varied category introduction:
“First, the news,” “More news,” “Some analysis,” “Turning to how-tos,” or “Now, tools
and resources.” Choices vary deterministically across section/edition titles, so
rebuilding the same input does not randomly change its wording. A long pause
separates the category from its heading; a normal pause separates heading from body.
Generic “What changed”/“What's useful” banners and repeated category labels are
omitted from speech. A `[pause long]` immediately precedes the existing sign-off.

For example, narration may start:

```text
Good afternoon, Scott. [pause short]

First [pause short] the news [pause long] Agent infrastructure and persistent context [pause] Two reports converge on a practical consequence of coding agents [pause short] infrastructure that used to be adequate can become the bottleneck once many agents push concurrently.
```

Prose colons followed by whitespace become short pauses in narration. Markdown
keeps its punctuation, headings and source citations. The model produces clean
prose; the renderer supplies structural pause tags and introductions.

## Synthesis and display

Only `[pause short]`, `[pause]`, and `[pause long]` are accepted. A Google audio
chunk containing a tag is sent as `input.markup`; a chunk without tags is sent as
`input.text`. The existing chunker preserves tags intact, normalizes whitespace,
and checks the character/word bounds without discarding words or punctuation.
Malformed pause tags fail before a paid request. The edited November 3 example
fits in 15 chunks with the current bounds: eight markup and seven plain chunks.

Markup requests keep the existing quota-project authentication, budget reservation,
charge settlement and unknown-outcome recovery rules. Character estimates include
markup conservatively. Markup chunks allow up to six seconds of silence by default
(`maximum_markup_silence_seconds` can explicitly override this in the audio
profile); plain chunks retain the existing three-second check. Pauses are natural
model instructions, not exact-duration guarantees. No automatic fallback strips
tags or changes provider.

The retained input JSON and narration source snapshot preserve every tag. The
browser narration/timing text removes tags, since they are instructions, not spoken
words. Chunk durations still determine synchronization; within-chunk line progress
remains approximate, including during intentional pauses. The displayed text and
the saved markup therefore serve different purposes.

Marked narration has a distinct cache identity from an older text-mode rendering
of the same tagged string. Existing plain-text audio remains reusable. Running
audio generation preserves a user-edited source file; changing editorial
instructions takes effect when the next edition is composed.

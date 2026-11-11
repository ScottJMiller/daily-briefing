# Discovery-first workflow trial

Promoted to the [production discovery workflow](discovery-pipeline.md) on
November 10, 2026, with topic-based voice rotation and a separate Notebook export.
The trial descriptions below record the earlier evaluations.

The user approved this redesign on November 7, 2026. Test it on the familiar
November 6 material before replacing the scheduled workflow. Keep Luna and Chirp
for this test; fully local reading, editing and speech experiments come afterward.
The annotated forensic workbook is evidence and must not be regenerated.

## Pipeline

```text
Frozen original emails
  -> all substantive links, aliases and bounded retrieval
  -> combined reading/identification, free genre/topics, prose summaries
  -> daily-sources.md with complete provenance
  -> earlier published history and same-day duplicate consolidation
  -> one editor pass: narration.txt plus complete coverage ledger
  -> targeted automatic final editorial pass (November 9 trial onward)
  -> current Chirp voice and existing audio assembly
```

The purpose is discovery across the email subjects, not a narrow AI/software
interest filter or a miniature selection of long essays. Short announcement
bundles are acceptable. Do not discard detailed meaning to save a few words.
Sponsorship is independent of usefulness and item kind. Opinion, useful reports,
downloads, scientific material and practical resources remain eligible.

## What the trial does

`briefing/discovery_trial.py` and `scripts/trial_discovery.py` operate under
`evaluation/private/discovery-trial-2026-11-06/`. They read the original saved run
selection: eight November 6 arrivals plus one November 5 carryover. They do not
change production collection, library records, timers, editions or audio settings.

Collection/retrieval happens before editorial classification. Only mechanical
account, navigation, profile, recruitment and feedback links are excluded.
Every other unique destination receives a capture outcome. Eligible HTTP failures
use the existing curl_cffi fallback; existing Medium RSS and paywall policies
remain in force. Papers retain abstract/PDF references. A thin social/aggregation
page can have one explicit follow-up; the Cartesia URL supplied by the user is
recorded as a human source hint, not an expected summary or answer label.

Frozen forensic captures are reused when present. Other pages are retrieved at
trial time. The resulting comparison is a workflow test on familiar emails,
not a frozen-content quality benchmark. Capture dates and full texts are retained.

Reading uses bounded per-email batches, one logical stage combining item discovery,
classification and summarization. The prose summary replaces forced takeaway,
findings, practical points and limitations arrays. Article/event/promotion remain
basic kinds; genre and topics are free text. No minimum/maximum summary word count
is a validation gate. Roughly 10–20% of longer material is guidance; short blurbs
can remain substantially intact. Scope and event bookkeeping stay in provenance.

Some first batches can identify items from the full email whose fetched sources
appear in a later batch. Same-email versions of the same article are consolidated;
all source references and alternative summaries remain available. Different linked
articles are not merged merely because their titles are similar. Raw accepted
model responses stay unchanged.

The existing history matcher runs against an in-memory copy of the production
database, with coverage dates restricted to before November 6. Its backfill helper
can write only to that in-memory copy. New trial items are never published into
production history.

One editor pass receives all reader items, their alternative summaries, history
and explicit conversational preferences. User inclusion checkboxes are evaluated
afterward: they mean offered to the editor, not guaranteed narration. Every item
needs an editor coverage decision and reason. The narration may use free sections,
bundled announcements and terse blurbs. Only attribution and concrete conditions
belong in speech; no generic disclaimers or verification assignments are requested.
There is no minimum runtime. Plan under 55 minutes at 135 words/minute and reject
assembled audio longer than one hour.

The final editor output uses short source keys, paragraph references and an explicit
omission list. Application code derives covered/grouped status from those actual
references; included-item audit reasons point to the passages. Omission reasons
come from the model. This avoids asking the model to generate two potentially
contradictory included-item ledgers alongside the speech.

The initial November 6 workflow had the editor generate pause markup and the
sign-off directly, without a second rewriting stage. The approved November 9
extension adds the targeted final pass described below. Its accepted paragraph
text joins verbatim into `narration.txt`. Source IDs remain in a sidecar. Chirp retains its existing chunking,
markup and accounting behavior.
Trial audio uses an isolated edition/state adapter; it cannot attach a recording
to an existing production edition.

During this trial, the initial editor output required a focused missing-item repair
and a reviewer-directed wording/attribution repair. These are recorded separately,
with the earlier script preserved. The final sample therefore does not establish
that an unattended single editor call already meets the desired quality. See the
private review for remaining duplication and source-attribution findings.

The user’s longer-term objective is fully local, free summarization, editing and
speech. Backend comparisons are deferred until this discovery workflow and its
outputs have been reviewed. Keep the familiar source captures, narration and
coverage records as the comparison baseline; do not substitute models during this
Luna/Chirp trial.

## Automatic final editorial pass — November 9 extension

The user approved adding a targeted final pass and retesting it on November 9
emails. This remains isolated from scheduled production. Dated preparation reads a
stable Thunderbird snapshot, selects by the Received header's New York calendar
day, and freezes raw/normalized email copies locally. It does not substitute old
emails when the requested day is absent. No November 6 annotation labels or E04
preferences are applied to another day's email identifiers.

The reader and draft editor run as before. The new `briefing/discovery_review.py`
stage receives the whole script, cited summaries, captured title/author/publisher
metadata, and clearly labeled opening excerpts (first 1,600 source characters).
This is targeted editing, not another full-article read. It removes redundant
qualifications and evidence-deficiency commentary, corrects supported attribution,
and removes redundant wording within paragraphs while preserving distinctive details.
It has no product-specific correction or November 6 paragraph target list.

Every original paragraph must appear exactly once in the final origin mapping,
with its item citations retained. The final pass cannot merge/split paragraphs or
move story content between them. Existing numeric values must survive in their
original paragraph, and new quantities are rejected.
Changed paragraphs require audit reasons. Attribution corrections require exact
quotations from an associated captured source; an adjacent story or generated
summary is insufficient. These checks establish accounting and quote membership,
not whether the model interpreted the evidence correctly. Meaningful constraints
remain in context; removing detail simply to eliminate uncertainty is prohibited.

`editor-draft.json` and `narration-draft.txt` preserve the untouched draft.
`final-editorial.json` records the automatic audit and input/output hashes;
`editorial-comparison.md` shows changed paragraphs before and after.
Unresolved source issues block promotion to final narration. New dated trials
cannot generate audio without a current accepted review, and changes to the draft,
items, source records or final script invalidate that approval. The final script
then goes directly through existing Chirp chunking and assembly, with no further
model rewriting. The original November 6 phrase-specific repair remains a
historical trial tool, not part of this new path.

```bash
.venv/bin/python scripts/trial_discovery.py prepare --date 2026-11-09
.venv/bin/python scripts/trial_discovery.py retrieve --date 2026-11-09 --live
.venv/bin/python scripts/trial_discovery.py read --date 2026-11-09 --live
.venv/bin/python scripts/trial_discovery.py history --date 2026-11-09 --live
.venv/bin/python scripts/trial_discovery.py edit --date 2026-11-09 --live
.venv/bin/python scripts/trial_discovery.py final-edit --date 2026-11-09 --live
.venv/bin/python scripts/trial_discovery.py audio --date 2026-11-09 --live
.venv/bin/python scripts/trial_discovery.py review --date 2026-11-09
```

The November 9 sample completed with six selected emails, 140 identified item
records and 118 cited records. The accepted final pass changed two paragraphs;
all 22 original paragraphs and their citations remain. The final script has
4,946 spoken-text words and its Chirp recording lasts 35 minutes 7 seconds.
Measured text usage was $0.148452625 and gross audio $1.02969, totaling
$1.178142625 before any Google free-allowance credit. The private review includes
the failed merge attempts, exact accepted changes and residual wording/repetition
findings. This test does not establish that the qualification problem is fully
resolved; no production rollout was made.

## Completed sample

The isolated November 6 sample is ready in
`evaluation/private/discovery-trial-2026-11-06/review.md`, including the audio link,
source summaries, per-item decisions and exact before/after repairs. It contains
4,025 spoken-text words and runs 30 minutes 9 seconds using
`en-GB-Chirp3-HD-Algenib`. All 49 positively checked source items reached the
editor; 43 have cited narration passages. This measures item accounting, not
factual accuracy or the percentage of useful information retained.

Measured text-model usage cost $0.1776745, including repairs and rejected attempts.
Audio was recorded at $0.86094 full list price, for $1.0386145 combined. Google's
verified free allowance can reduce the audio invoice; this conservative total is
not an assertion of the final invoice charge.

Offline verification checked the annotation and capture hashes, all 167 coverage
decisions and their citations, exact saved narration versus the 33 TTS request
inputs modulo whitespace, audio hashes, and local review links. Audio fidelity
checks do not include transcribing the generated speech. Remaining duplication,
preview-versus-source distinctions and the need for reviewer-directed repairs
are documented in the review. The scheduled workflow remains unchanged pending
evaluation of this sample.

## Commands

```bash
.venv/bin/python scripts/trial_discovery.py prepare
.venv/bin/python scripts/trial_discovery.py retrieve --live
.venv/bin/python scripts/trial_discovery.py read --live
.venv/bin/python scripts/trial_discovery.py history --live
.venv/bin/python scripts/trial_discovery.py edit --live
.venv/bin/python scripts/trial_discovery.py audio --live
.venv/bin/python scripts/trial_discovery.py review
```

Each stage retains its evidence and accepted caches. `--live` is required for
network/model stages. Text calls use the shared usage ledger and the existing
$12 monthly cap, plus a persistent $0.75 trial allowance within that cap. Resume
does not reset that allowance. Unknown outcomes remain held; accepted responses
are reused. Chirp uses the same shared monthly cap and list-price accounting,
with the user's verified free allowance shown separately by existing accounting.

## Evaluation artifacts

- `daily-sources.md`: all identified summaries, unrestricted classifications,
  original links, capture scopes and provenance.
- `narration.txt` / `briefing.md`: exact proposed speech and readable source-linked
  presentation.
- `coverage.md`: every offered item and its covered/grouped/repeat/omitted/overflow
  decision with a reason.
- `resources.md`: retained reports, downloads and practical resources, including
  original links and paper PDF references.
- `review.md` / `annotation-comparison.json`: comparison with the user's checked
  items, without treating blank checks as rejection.
- `prepared.json`, `retrieval/`, `reading.json`, `history.json`, `editor.json`,
  `calls/`, and `status.json`: input identities, complete raw evidence and measured
  usage. Original annotation hashes must still match when review is generated.

Validate coverage and accuracy against the familiar sources before production
rollout. Structural validation establishes accounting and provenance, not factual
correctness; the user’s review remains the quality checkpoint. The existing Luna
client supplies strict JSON responses and bounded repair using the actual rejected
draft. See the [official OpenAI structured-output documentation](https://developers.openai.com/api/docs/guides/structured-outputs).

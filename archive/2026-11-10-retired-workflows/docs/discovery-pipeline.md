# Discovery briefing workflow

> Historical workflow. Superseded November 10, 2026 by the [source-pack workflow](source-workflow.md); the browser, model/editor narration and automatic audio are retired.

Production default from November 10, 2026. Luna and Chirp remain the selected
models; fully local model experiments remain deferred.

```text
Thunderbird (read-only) → substantive links and captures
  → combined item identification + free-genre summaries
  → complete source document → published-history comparison
  → topical narration draft → targeted final editorial pass
  ├─ narration.txt + topic/kind segments → three-voice Chirp → MP3 + timing
  └─ content segments only → narration_for-notebook.txt → manual Notebook upload
```

The briefing is a discovery mechanism. Broad coverage, concise announcements and
meaningful technical detail take priority over a short fixed word target. There
is no minimum length. The existing 55-minute planning buffer and one-hour assembled
audio ceiling apply to direct narration; Notebook's generated conversation can
have a different duration.

## Reading and editing

`briefing/discovery.py` runs the promoted discovery core. It retrieves substantive
destinations before classification, then identifies and summarizes in one logical
reading stage. Genre/topic labels are free text. `summary.takeaway` stores the
prose summary in the existing library contract; compatibility arrays remain empty
and are not model-requested limitations. The optional article `genre` preserves
the free label; no constrained editorial category is forced onto those records.
Source scopes, original links, paper abstracts/PDF references, captures and raw
model calls remain inspectable.

The Editor records coverage/omission decisions for every item. It writes specific
topic labels and content/event/greeting/signoff kinds on each paragraph. Events
must have separate paragraphs and citations. Consecutive paragraphs continuing a
topic reuse its label; unrelated subjects need different labels. Greeting and
sign-off remain separate. The final pass edits within these boundaries, retaining
citations and numerical values and requiring capture quotations for attribution
corrections. Its audit preserves the draft and exact changes. These structural
checks do not prove semantic accuracy; known style/repetition findings from the
November trials remain useful review criteria.

Every item has a required coverage slot. Actual paragraph citations establish
inclusion; conflicting omission text is retained in the format-repair audit.
Missing decisions trigger a bounded accounting pass that adds only missing
passages or explicit omission reasons, preserving the existing draft prose.
Typed event/content citation fields keep event notices separate for the Notebook
export. Both the original response and accounting repairs remain available.

Routine event processing is part of the daily pipeline. The old hourly timer is
disabled on schedule installation. The daily start remains 10:30 AM New York time.
Mailbox checks between email readings can admit stragglers within the existing
30-minute admission window. Retrieval is sequential after a native transport crash
was observed during concurrent retrieval; completed captures are reused on resume.

The cutover starts with November 10 arrivals. Older queued legacy work remains in
the database for provenance and explicit rebuilds; it is not automatically
backfilled or presented as current unfinished work. Saved items, notes, existing
editions, event intentions and source evidence are retained.

## Listening and Notebook comparison

Default voice order, all `en-US-Chirp3-HD`:

1. Algenib
2. Laomedeia
3. Umbriel
4. Repeat from Algenib on the next topic change.

The greeting uses Algenib; the first topic also starts with Algenib. A topic keeps
its voice across provider chunks and consecutive paragraphs. The sign-off keeps
the last topic's voice. Provider request metadata, manifests and browser timing
record each actual voice and topic. Chunking preserves all narration text modulo
whitespace; voice changes do not require generating three complete recordings.

Settings provides **Alternate by topic · en-US** and **Single voice** modes. The
existing six-voice selector applies to single-voice mode. A CLI `--voice` override
also explicitly selects one voice. Archived editions without topic segmentation
require single-voice mode when generating new audio; existing recordings play as
before. The browser player displays the active chunk's narrator.

Each new edition exports `narration_for-notebook.txt`. It removes pause tags,
greeting, sign-off and event-only segments deterministically, preserving other
prose and paragraph order. This is a second text presentation of the accepted
narration, not another model summary. Event dates mentioned in ordinary reporting
are not indiscriminately deleted. The user's November 9 example still contained
event notices; this implementation follows the explicit request to exclude them.
Use **NOTEBOOK TEXT ↓** under TODAY or the exported file directly. Optional
`audio-instructions.txt` describes a substantive two-host overview. No upload or
Notebook generation is automated.

## Files and operations

Work and paid-call caches live under `data/briefing/discovery/<date>/`. Publication
uses the usual `exports/<date>/revision-N/` folder and library/edition pointers.

- `briefing.md`, `reading-index.md`, `daily-sources.md`, `resources.md`.
- `narration.txt`, `narration-segments.json`, `narration_for-notebook.txt`.
- `narration-draft.txt`, `editorial-comparison.md`, `final-editorial.json`.
- `coverage.md`, `document-accounting.md`, source/reading metadata and library map.
- `audio-manifest.json`, MP3 and chunk-level timing/voice provenance.

```bash
.venv/bin/briefing run --date 2026-11-10
.venv/bin/briefing build --date 2026-11-10 --from-run <run-id>
.venv/bin/briefing retry-reading --from-run <run-id>
.venv/bin/briefing listen --latest --no-play
.venv/bin/briefing schedule install
```

Use `listen --help` for playback options; generation uses the selected mode by
default. Retry-reading refreshes failed captures/reading without publishing;
rebuild then regenerates history, narration and the final audit from the saved
selection. Completed request caches are reused. Unknown charges remain held.
The existing shared $12 ceiling and conservative Google list-price accounting
remain in force; the invoice estimate separately applies the verified free
character allowance.

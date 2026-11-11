# Narration and voice trials

## Selected voice

User selection on November 1, 2026: **Ash** (`ash`) on
`gpt-realtime-2.1-mini` is the first choice for briefing narration. **Marin**
(`marin`) is a close second, retained as a comparison and possible alternative.
The selection is used by the production `briefing listen` workflow. Preserve the
single-narrator style and the speech-preparation conventions below.

## Speech preparation

The user's edited November 1 narration is the speech-preparation reference:
`exports/2026-11-01/revision-1/narration.txt`. Preserve that file. Compared with the
cached generated prose, the edits add periods to “What changed” and “What's useful,”
join section headings to their first paragraph with a colon and a space, and add
“See you next time on the Daily Briefing!” Paragraph spacing remains useful for
pauses. Future speech preparation should retain these choices, with the written
briefing's facts, numbers, attribution and qualifications unchanged. These choices
are recorded here and now implemented in the production narration renderer.
Audio generation preserves any existing manually edited narration.

The initial preferred format is one narrator reading the curated briefing. The
user preferred TTS-1 Shimmer to the tested local/free voices and found podcast
dialogue distracting for this material. The old TTS-1 samples/script were later
deleted at the user's request; the Realtime comparisons remain private. The same
voice name on another model does not establish identical sound.

## Input and output limits

The [Speech API reference](https://developers.openai.com/api/reference/python/resources/audio/subresources/speech/methods/create)
specifies a 4,096-character `input` limit for `/audio/speech`, used by TTS-1.
The Realtime text-input documentation does not specify that same character cap;
its `response.create` input-text schema permits up to 256,000 characters per
text field. This field limit does not supersede the model's token budget.
The [requested model's page](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini)
instead lists a 128,000-token context window and 32,000 maximum output tokens.
These are model-level limits, not character counts or a guarantee of complete
spoken output. Audio and text consume output tokens. The
[Realtime request reference](https://developers.openai.com/api/reference/resources/realtime/client-events)
also describes `max_output_tokens`: a numeric cap from 1 to 4,096, or `inf` to
use the model's maximum. The audition deliberately sets a 3,072-output-token cap
for short samples. Full-briefing generation will need its own output allowance,
completion/fidelity checks and budget reservation. Paragraph-based chunks can
still aid recovery and voice consistency; they need not use TTS-1's character cap.

## Realtime audition

The [official Realtime API voice list](https://developers.openai.com/api/reference/resources/realtime/client-events)
contains alloy, ash, ballad, coral, echo, sage, shimmer, verse, marin and cedar.
Use the specifically requested `gpt-realtime-2.1-mini`, not a fallback model. The
[WebSocket guide](https://developers.openai.com/api/docs/guides/voice-websockets)
describes the authenticated connection; audio arrives as PCM deltas and is saved
as WAV, then encoded to MP3 locally. No microphone input is collected.

```bash
.venv/bin/python -m pip install -r requirements-audio-trials.txt
.venv/bin/python scripts/trial_realtime_voices.py --prepare-only
.venv/bin/python scripts/trial_realtime_voices.py
# Audition just selected voices; completed samples are reused:
.venv/bin/python scripts/trial_realtime_voices.py --voices shimmer marin cedar
```

The default private output is `audio/voice-trials/2026-11-01-realtime-mini/`.
Open `index.html` in a browser for all ten players. Each voice gets the same
82-word excerpt, instructions and speed. The excerpt retains the edited opening,
technical names, numerical range, section transition, and sign-off. A copy of the
full edited narration, the sample text, model settings, transcripts and usage are
saved with the trial. Compare pacing, pronunciation, pauses and fatigue, then
test the preferred voice on a complete briefing. The model-provided transcript
can flag wording changes; it is not independent proof of the spoken audio's fidelity.

The script opens a fresh session for each voice and verifies the returned model.
No tools, audio input, external article retrieval, or automatic model fallback are
used. Successful samples are cached; an ambiguous generation attempt is not retried
automatically. Connection/configuration failures before generation incur no local
reservation. Unknown generation outcomes retain a reservation for inspection.

All sample calls use `data/usage.sqlite`, the configured shared monthly project
limit ($5 during the original auditions; $12 since November 2, 2026), and an
additional $0.75 ceiling for this trial identity. Requests are capped at 3,072
output tokens. The [model's published rates](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini)
are $0.60 per million input text tokens, $2.40 per million output text tokens, and
$20 per million output audio tokens (checked November 1, 2026). The script uses
the reported modality breakdown and conservatively prices cached input as uncached.
Generated files are git-ignored and private. The earlier standalone TTS-1 experiment
was separate and did not enter this project ledger.

The first ten-voice audition completed for an estimated **$0.1557628**. All MP3s
decoded without errors. Model-provided transcripts preserved the passage's words
for eight voices; Alloy spelled numeric values out, while Marin added a short
introductory sentence despite the verbatim-reading instruction. These differences
are noted in the player, without regenerating or concealing the samples. Realtime
speech generation therefore needs a fidelity check before production narration.
The user reported that Shimmer only spoke the opening. Analysis confirmed a
24-second silent gap despite a full model-provided transcript. A first fresh retry
also had long silences. The replacement in `2026-11-01-shimmer-retry-2/` uses the same
words as continuous prose, without blank-line pause cues, and explicitly requests
brief normal sentence pauses. It lasts about 36 seconds and passes a check for
silences of three seconds or longer. The main player points to this replacement;
both prior recordings remain available as rejected attempts. The script now rejects
new samples with excessive silent gaps before marking them accepted. This is a
technical check, not an independent transcription of the audio. Listening
preference remains the user's decision. Including these retries, the audition
cost estimate is $0.1870012.

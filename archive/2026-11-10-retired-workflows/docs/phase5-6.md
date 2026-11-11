# Listening, events, and unattended operation

> Historical workflow. Superseded November 10, 2026 by the [source-pack workflow](source-workflow.md); the browser, model/editor narration and automatic audio are retired.

Phases 5–6 implement direct narration and local event/calendar tools, plus the
10:30 AM Afternoon Briefing schedule. Source mail remains read-only. Stable IDs,
reading evidence, personal notes, saved queues and prior revisions are preserved.

## Install and launch

```bash
.venv/bin/python -m pip install -r requirements-phase6.txt
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/briefing
```

The system also needs `ffmpeg` and, for immediate playback, `ffplay`. The existing
private `.env` API key is reused for Luna; Google narration uses the saved ADC
credentials described in [Google setup](google-tts-setup.md). Credentials are never
copied into audio manifests or service files. The Phase 4 CLI remains in use.

## Listening

```bash
briefing listen                         # generate/reuse and play the latest revision
briefing listen --date 2026-11-01 --no-play
briefing listen --date 2026-11-01 --part 2 --no-play
briefing listen --voice Kore            # explicit Chirp 3: HD alternative
briefing listen --retry --no-play       # new bounded attempts for known rejections
briefing run --no-audio                 # collect/read/publish text only
briefing build --date 2026-11-01 --no-audio
```

Algenib on Google Cloud **Chirp 3: HD** is selected as of November 2. There is no
automatic voice/model fallback. `config/audio.json` records the provider, model,
voice, language, chunk bounds, pricing and bounded retry count. Changing its `voice`
changes the default; `--voice Algenib` or a full identifier overrides one command.
The earlier Ash/Marin audition results remain historical in the
[voice trial notes](audio-voice-trials.md).

New narration uses a personal greeting, varied spoken category introductions and
explicit Chirp pause tags, retains paragraph breaks, and ends with “See you next
time on the Daily Briefing!” Prose uses concise attribution instead of repetitive
disclaimers, while preserving decision-relevant limitations. See the detailed
[narration rules](narration.md), based on the November 3 edited example. Markdown
retains its separate headings, punctuation and citations.
Existing edited narration is read as-is and is never rewritten by audio generation.
Each new edition also exports `audio-instructions.txt` for optional Gemini Notebook
use. Direct audio generation does not create a podcast dialogue.

Audio text is split losslessly at sentence/paragraph boundaries (or a clause if a
sentence exceeds the configured bounds), then whitespace is normalized for smooth
reading. There is no TTS-1 4,096-character restriction in this implementation. The
current bounds are 140 words / 1,200 characters per chunk, 50 chunks maximum, with
an additional 4,800 UTF-8-byte input guard. Oversized indivisible clauses are
reported rather than silently truncated.

Each chunk sends its exact normalized content to Google's synthesis endpoint,
using `input.markup` when it contains pause tags and `input.text` otherwise,
with the selected Chirp 3: HD voice and ADC quota project. Returned WAV format,
duration and excessive silent gaps are checked, then PCM is assembled losslessly
and encoded once into MP3. Google returns no transcript: these checks cannot
verify every spoken word or prove perfect pronunciation. No extra transcription
service or paid model is invoked. Existing OpenAI audio retains its original
transcripts and manifests.

Artifacts live beneath the edition's `audio/<input-and-profile-hash>/` directory:
source snapshot, configuration, per-chunk attempts/transcripts/usage, WAVs, part MP3s,
combined `briefing.mp3`, and `manifest.json`. Audio for a split briefing includes
separate part files; generating only a requested part does not replace the combined
edition audio. Successful chunks are reused. Known rejected generations get at
most two automatic attempts; further retries require `--retry`. Ambiguous outcomes
retain their spending reservation and block automatic redelivery pending inspection.
Only complete audio advances the edition's audio pointer. Portable library exports
include the audio, instructions and supplementary manifest with relocated paths.

The full edited November 1 narration was generated in Ash: 1,270 words, ten chunks,
578.15 seconds (9:38), estimated $0.2391542. A repeated command reused it without new
API calls. The original narration hash still matches the user's audition snapshot.
The three old TTS-1 MP3s and `scripts/trial_openai-tts.py` were removed as requested;
the Realtime voice comparisons remain available privately.

## Event watch and calendar export

```bash
briefing events --upcoming
briefing events --recordings
briefing events --check --max-messages 10
briefing event <id>
briefing event <id> --export-ics
briefing event <id> --export-ics exports/events/my-event.ics
briefing event <id> --registration registered
```

The event watch collects unseen local mail and performs a lightweight, separately
checkpointed invitation scan. It never completes ordinary article work or builds
an unnecessary briefing. Every accepted candidate must quote actual invitation
evidence; ordinary videos, product demos and comparison videos remain resources.
Checks occur once per admitted message, with bounded retries for failures. The
daily reader reuses event identities discovered in the same message.

Views show original schedule wording, New York local time with EDT/EST, schedule
evidence, recording availability, intent and registration separately. Unknown,
changed or cancelled schedules are flagged. On-demand recordings have no invented
future slot. Original source information remains in the normalized records.

Calendar export writes a private RFC 5545 `.ics` file with stable UID, UTC instants,
escaped/folded UTF-8 text, source details, and tentative status for email-only times.
Unknown/changed/cancelled live schedules and on-demand recordings cannot be exported
as live events. An email-only schedule with a clear instant may be exported with
its uncertainty preserved. No missing duration is invented. Exporting or recording
registration status does not contact organizers, register the user or write to a
connected calendar. Calendar import is an explicit user action outside this tool.

## Schedule

```bash
briefing schedule preview   # inspect deployment/systemd/ before installation
briefing schedule install
briefing schedule status
briefing schedule remove    # disable both timers; other jobs remain untouched
```

The user timers are:

| Job | Schedule | Bound |
| --- | --- | --- |
| Daily Briefing | 10:30 AM, America/New_York | 30 emails, two hours |
| Event discovery | Hourly, at minute 15, America/New_York | 10 emails, 15 minutes |

Both use `Persistent=true` for missed-run catch-up after the user session resumes,
an explicit timezone for DST, a private umask, reduced CPU priority, and a 4 GiB
service memory ceiling. No root service or legacy cron job is installed. These
user services require an active user systemd manager; they do not wake a powered-off
machine. User lingering is not changed. An existing edition covers installation
day only, preventing an unnecessary immediate daily rerun; future daily jobs still
run even if an earlier manual edition exists.

The daily job processes news first, checks for stragglers between emails and once
at queue drain, and bounds late admission to the existing 30-minute extension.
It publishes a partial edition when accessible evidence is useful but some source
tasks remain unfinished. It generates audio without playing it through speakers.
Audio errors are reported separately from retained text. Writers use one exclusive
lock; a timer that encounters a busy reader records that outcome and exits promptly.

Automatic failed-message/event retries wait 24 hours and stop after three failed
cycles. A manual `run --retry` remains an explicit new bounded cycle. Completed
article work and planned inventories are reused. Unknown Luna charges block
identical requests even across new retry roots. Reports/checkpoints remain private
under `data/briefing/runs/`, `event-checks/`, `automation/` and the usage ledger.

Useful diagnostics:

```bash
briefing status
briefing usage
systemctl --user list-timers 'daily-briefing-*'
journalctl --user -u daily-briefing-daily.service -n 50
journalctl --user -u daily-briefing-events.service -n 50
```

Changing code/configuration invalidates exact-run `--resume`; start a new run to
reuse validated completed items. A source fetch failure can remain partial without
being a model/contract failure. The recovery smoke check found an empty event URL;
the mapper now stores null rather than an invalid empty string, with a regression
test. The TabPFN destination remained unavailable; its scoped newsletter notes and
retryable source outcome were preserved.

## Budget and history

For cross-day story memory and repeat/update/correction handling, see
[History-aware briefing](briefing-history.md). The history import command below
concerns original emails; it is separate from memory of already published editions.

All Luna, event-discovery and audio calls share a **$12 per UTC month** ledger.
The user raised the cap from $5 on November 2, 2026, preferring extra spending to
shorter briefings. The existing volume-aware length and splitting rules remain
unchanged. New CLI commands and scheduled jobs load the cap from
`config/briefing.json`; timer reinstallation is unnecessary.

Each request reserves a conservative ceiling before sending and settles reported
usage afterward. Failed known generations still cost money; unknown charges stay
reserved. No subscription benefit is assumed. For 30 days, measured workload
projects to $2.12 for reading/briefing generation and approximately $0.15 for event
checks. At November 1's 8,787-character narration length, Google audio is about
**$7.91 list price for 30 days**, or approximately **$10.97 total** including a 10%
audio retry allowance. Google's published one-million-character monthly Chirp
allowance could reduce audio billing to zero, if available; it is not assumed by
the conservative ledger. Earlier Ash figures ($7.17 audio/month) remain historical.
This excludes tax, electricity, existing subscriptions and discretionary deep dives.
Longer/split editions or additional generations can exceed this estimate. The cap
stops new requests when the remaining allowance cannot cover their reservations;
it does not guarantee a complete month of audio. Saved text/audio remain usable.

No historical mailbox backfill was performed. The existing initial floor remains
October 30, with overlap, stable message IDs and late-sync handling. To import useful
older material explicitly:

```bash
briefing import-history --eml /path/to/original-newsletter.eml
```

This queues original EMLs with original dates and source hashes; it does not trust
legacy digest blurbs, scraper completion flags or old database formats. Reading and
summarization occur in a subsequent run. Existing digests, original mail, personal
notes, and source snapshots are preserved.

## Verification

Run the complete offline suite and accepted-source validators:

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/validate_phase1.py --require-private
.venv/bin/python scripts/validate_phase2.py
.venv/bin/python -m briefing_eval verify
```

Additional live checks cover the complete Ash narration, cached reuse, calendar-file
export, read-only event scanning, corrected demo exclusion, a bounded production
reading/recovery run, portable audio exports and actual systemd unit validation.
No live calendar write, registration, email send, or history backfill is part of the
checks. The existing experimental gTTS and huggingface-hub packages have incompatible
Click requirements in the shared virtual environment; this pre-existing optional
experiment conflict is separate from the installed production dependency closure.

Completion evidence: **183 offline tests passed**, both earlier-phase validators
and the frozen Phase-3 baseline passed, production source hashes and portable
audio/edition asset paths passed, and both installed services returned exit status
zero through the user manager. The daily worker correctly skipped installation
day's existing edition; the event worker completed its pending invitation checks.
The next daily timer is November 2, 2026 at 10:30 AM EST. The verification record is
private at `data/briefing/phase5-6-verification.json`.

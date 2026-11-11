# Local browser interface

> Historical workflow. Superseded November 10, 2026 by the [source-pack workflow](source-workflow.md); the browser, model/editor narration and automatic audio are retired.

Open **http://127.0.0.1:8765** on this computer. The interface uses the existing
SQLite library, exported briefings and completed recordings. It does not generate
new summaries or speech simply because a page is opened.

The green terminal uses a compact recessed bezel, monospaced typography, box-drawing
glyphs and an optional scanline finish. On a large desktop window the screen and
player remain in place while the reading pane scrolls. Smaller windows use normal
page scrolling. Display effects and larger reading text are browser preferences.

The masthead uses the exact ASCII artwork from `tests/font_test.html`. Screen text
and background use its #1fff22 / #011101 palette. Workbench from Google Fonts is
bundled locally for headings/titles, with its OFL license; body/narration text stays
monospaced. One border surrounds the player and five-line narration pane together.
New spoken headings use explicit pause markup and varied category introductions
without rewriting Markdown headings or older narration/audio artifacts. The
[narration rules](narration.md) describe the concise spoken style. Pause tags are
hidden from the five-line display while retained in the synthesis input.

The **Light mode / Dark mode** button beside the clock switches appearances and
remembers the choice in this browser, including on the audition page. Dark mode
keeps the terminal design. Light mode replaces the bezel and ASCII masthead with
a classic title and darker linen paper background (`linen-darker.png`, sourced from
`linen-darker-2.png`, fallback #c9c3a2). Panels and controls use #d5cfaf parchment,
with #b4ab87 selection highlights and #9c9475 borders to match the darker texture.
Yeseva One supplies headings; Josefin Sans at weight 300 supplies body text, using
#2b2a27 primary and #575349 secondary text. Fonts and texture are bundled locally.
The layout, player, and five-line narration behavior remain the same.

Under **Settings → Browser Display Preferences**, the light-mode font checkbox
switches to **Fraunces headings / Epilogue Light 300 body**. Leave it unchecked for
Yeseva One / Josefin Sans Light 300. It applies immediately, persists in this browser
across both pages, and does not require Save settings. The light-mode Daily Briefing
masthead scales up to 76px on desktop. Scanlines apply only in dark mode; the font
pair preference applies only in light mode. Both pairs are bundled locally.

## Start and stop

```bash
.venv/bin/python -m pip install -r requirements-web.txt
.venv/bin/briefing web                  # foreground, port 8765
.venv/bin/briefing web --port 8766      # explicit alternative port
.venv/bin/briefing web --install-service
```

The optional install command writes the concrete unit into `deployment/systemd/`,
validates it, backs up any existing matching unit, and installs/enables only
`daily-briefing-web.service` in the current user's systemd manager. It does not
modify the existing daily/event timers or enable user lingering. The app starts
with the user manager. Stop/disable it with:

```bash
systemctl --user stop daily-briefing-web.service
systemctl --user disable daily-briefing-web.service
journalctl --user -u daily-briefing-web.service -n 50
```

The server binds only to `127.0.0.1`; there is no LAN/public hosting. Host and
same-origin checks protect local actions. API credentials stay in the Python
process. Source/user Markdown is rendered with raw HTML and remote images disabled.
Only edition-linked artifacts beneath configured export directories are served.

## Listening

The player supports play/pause, ±15 seconds, seeking, speed, volume and edition
history. Playback continues across navigation views. Position, speed and volume
are stored locally in this browser. Space toggles playback outside controls/forms.

The narration pane is exactly **five text lines tall**, wraps to its width and
scrolls vertically. Chunk boundaries use retained WAV durations and submitted
text. Within-chunk line progress is estimated; this is not word alignment or an
independent transcript. Small MP3 duration differences are scaled across the
combined playback timeline. Moving the seek control updates the visible passage.

Wheel/touch/keyboard scrolling suspends following. Select **Resume follow** to
return. Double-click a passage to seek to its chunk boundary. A split edition has
part shortcuts over the combined audio. Existing recordings derive timing from
their saved input files without paid calls. New audio also saves chunk text and
`timing.json`; successful cached audio remains reusable.

## Reading and actions

- **Selected:** Briefing, Reading Index and Medium, latest or archived revision. Article source
  references open the corresponding library file. **Pop out briefing** opens the
  current edition in a scrolling reading dialog while audio continues. Source
  files open above it; closing a source returns to the briefing. Escape or Close
  dismisses the pop-out. With Fraunces/Epilogue, edition documents use 14px body
  text (16px with Larger Reading Text), including the pop-out.
- **Library:** Search/filter articles and related topics. Files retain scope,
  limitations, complete paper abstracts/PDF links where captured, and personal notes.
- **Saved:** Saved articles and topics, with removal from the queue and note entry.
- **Events:** Upcoming, recordings and all-event views; original schedule evidence,
  external event/replay links and local calendar downloads. No automatic registration
  or external calendar write.
- **Activity:** Separate email-reading, today's briefing, and selected-edition audio
  sections. A completed email queue does not imply a published briefing. Assembly
  failures show a **Retry briefing assembly** action that keeps the original run's
  exact email selection, including older arrivals, and skips mailbox collection and
  article retrieval. The confirmation explains new model/audio charges. Audio controls
  display the selected date/revision and distinguish generating/resuming from retrying
  failed chunks. Completed/partial reports retain their detailed errors. Deeper research
  can be queued or run for a concrete question from a reading file.
- **Settings:** Persistent Chirp 3: HD voice, automatic audio and monthly allowance
  up to the already approved $12. Display preferences affect this browser only.

The **Transmission loaded** selector sits beneath the main navigation, before the
audio panel, and remains available across views. Dark-mode document tabs invert
their colors to show the current selection. The sidebar contains **Statistics**,
**Automation**, then **AI Usage**; its decorative heading prefixes appear only in
dark mode. The redundant edition manifest and slogan have been removed.

Automation reports **Running**, **Queued**, **Idle**, or **Status unavailable**,
refreshing every 15 seconds while the page is open. Running reflects the actual
shared processing lock, including daily/event jobs, CLI work and audio generation;
a stale persisted daily-run marker cannot keep the indicator lit. Idle describes
current processing, rather than confirming that systemd timers are enabled.

To recover November 4's failed assembly from the CLI, using all eight original
emails (six November 4 and two older arrivals):

```bash
.venv/bin/briefing build --date 2026-11-04 \
  --from-run a11e460b-772c-4cba-9239-467f0617f34a --retry
```

For an email inventory/reading failure, use **Retry unfinished email reading** in
Activity before rebuilding. This retries only the unfinished emails in the saved
run selection; it does not scan Thunderbird, assemble an edition, or generate
speech. Rebuild from saved reading afterward to publish the recovered material.
The same action is available from the CLI:

```bash
.venv/bin/briefing retry-reading \
  --from-run 267eda47-7ea7-4c6c-b6d2-18bda0bc5f06
```

Activity keeps a partially published edition available and shows reading counts
from the live queue. Its rebuild action remains available for a partial edition.
Builds exit with status 2 when published with incomplete reading or failed audio,
so the browser job reports partial rather than complete success. Historical failed
runs remain visible; old rebuild jobs are displayed against the edition actually
published during their run without changing the original job files.

The build reuses saved reading and accepted model results. `--retry` permits a new
bounded cycle for known failed model responses; unknown charge/outcome holds remain
blocked. Automatic audio follows publication if enabled; add `--no-audio` for text
only. This recovery does not need `run --resume`, whose code/config fingerprint must
match the original run. The original failed report remains available for inspection.

The **Medium** tab lists the original email recommendations, including title-only
and unread articles. Titles open their exact original email URLs in a new tab.
Author, publication (such as “Fareed Khan in Level Up Coding”), explicit topic labels
and a one-sentence teaser are taken from the email when present. An existing supported
takeaway can supply a blurb when the email has none; no model call is made for this
view. A publication label is distinct from the app's News/Analysis categories.

**IN THIS BRIEFING** marks articles cited by the selected edition, including archived
revisions. Reading an article later does not change that historical indicator. The
list covers digests processed with that edition plus available digests sent on its
date; older backlog is grouped by email date, and repeat recommendations appear once
with the latest email link. Medium marketing messages without article cards are
excluded.

Medium source links are removed from the browser's **Briefing** view and pop-out;
their selected summaries remain in the prose and audio. The Reading Index, library,
original Markdown exports and citation provenance remain intact. Viewing the tab
performs no article retrieval, ingestion, summary generation or speech synthesis.

The voice selector offers Algenib, Laomedeia and Umbriel in both en-US and en-GB.
**Save settings** records the voice and matching locale for future audio jobs.
Selecting or saving does not regenerate existing recordings or make a speech API
call. Existing audio continues to display the voice it was actually generated with.

The existing 10:30 AM America/New_York and hourly event schedules are displayed
read-only. Changing their time still requires CLI/configuration and timer reinstall;
the UI does not present a time field that would leave the installed units unchanged.

Long actions run through the existing CLI in a background worker, preserving
budget reservations, source policies and the exclusive writer lock. Requests return
promptly while reading/playback stay available. Per-task logs/reports are private
under `data/briefing/web-jobs/`. Known failed generations use the existing bounded
retry rules. Unknown charges are not automatically redelivered. Audio actions use
the exact selected edition ID, including earlier revisions of a date.

## Voice auditions

Open `/auditions` for Algenib, Laomedeia and Umbriel in both en-US and en-GB.
The six cached samples use one identical passage. Shared playback speed, sequential
playback, optional relative-position switching, local shortlists and listening
notes help comparisons. Favorites/notes remain in this browser; auditions do not
change the production voice. The page makes no synthesis requests on load or replay.

To prepare or reuse the complete comparison with existing ADC credentials:

```bash
.venv/bin/python scripts/trial_chirp_voices.py
# Optional new passage; a separate cache identity preserves existing samples:
.venv/bin/python scripts/trial_chirp_voices.py --text-file /path/to/passage.txt
```

Generation verifies all six voice IDs with Google, reserves their full list-price
cost in the shared ledger, and retains private inputs, WAV/MP3s, hashes and usage
under `data/briefing/voice-auditions/`. Unknown/failed started attempts require
inspection and are not automatically redelivered. The November 3 comparison uses
564 characters per voice, costing $0.10152 at full list price for all six; actual
billing may be lower with Google's remaining free allowance.

## Verification

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python tests/browser_web.py
```

The browser check uses installed Chrome/Playwright and a running local server. It
makes no paid calls or library edits. Screenshots and its report are private under
`data/web-verification/`. Unit tests use isolated libraries and cover range seeking,
origin/host checks, source Markdown, writer locking, saved notes and task dispatch.

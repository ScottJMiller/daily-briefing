# Daily source-pack timer

The active daily user timer checks at **10:30, 11:30 and 12:30 America/New_York**. The first two checks require same-day mail from at least two of TLDR, The Code and AlphaSignal. At 12:30 it processes any eligible pending newsletter mail; an empty queue is skipped. Once processing starts, later triggers skip that day. The job captures mail/articles, indexes the library and publishes source packs; no model or TTS requests run.

```bash
.venv/bin/briefing schedule preview
.venv/bin/briefing schedule install
.venv/bin/briefing schedule status
systemctl --user status daily-briefing-daily.timer
journalctl --user -u daily-briefing-daily.service
```

Definitions live in `briefing/automation.py`. Preview writes the two daily service/timer files to git-ignored `deployment/systemd/`. Installation validates them, privately backs up existing daily definitions and enables the daily timer. It disables the former event timer if present. The retired web service remains stopped/disabled; neither retired service is part of the active project.

All three checks are `OnCalendar` entries on the same daily timer. They use fixed local times rather than sleeping in the service. The machine must be awake and the user service manager available. A persistent catch-up after 12:30 uses the final nonempty-mail fallback. Thunderbird must have synchronized. `briefing status` includes the last readiness check and next attempt. See the [operating guide](../docs/source-workflow.md) for collection and recovery; see [HISTORY.md](../HISTORY.md) for retired deployment behavior.

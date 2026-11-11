# Daily source-pack timer

The active daily user timer starts at **10:30 America/New_York**. It captures mail/articles, indexes the library and publishes source packs; no model or TTS requests run.

```bash
.venv/bin/briefing schedule preview
.venv/bin/briefing schedule install
.venv/bin/briefing schedule status
systemctl --user status daily-briefing-daily.timer
journalctl --user -u daily-briefing-daily.service
```

Definitions live in `briefing/automation.py`. Preview writes the two daily service/timer files to git-ignored `deployment/systemd/`. Installation validates them, privately backs up existing daily definitions and enables the daily timer. It disables the former event timer if present. The retired web service remains stopped/disabled; neither retired service is part of the active project.

The machine must be awake and the user service manager available. The persistent timer can catch missed starts. Thunderbird must have synchronized. See the [operating guide](../docs/source-workflow.md) for collection and recovery; see [HISTORY.md](../HISTORY.md) for retired deployment behavior.
